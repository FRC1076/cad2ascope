# setup-windows.ps1: set up a Windows computer to use cad2ascope. No admin rights needed.
#
# Run it in PowerShell (the -ExecutionPolicy Bypass applies to this one run only, and needs no admin):
#
#   powershell -ExecutionPolicy Bypass -File setup-windows.ps1            Install and check, then make the shortcut
#   powershell -ExecutionPolicy Bypass -File setup-windows.ps1 -Check     Check only. Installs nothing.
#   powershell -ExecutionPolicy Bypass -File setup-windows.ps1 -Dev       Also set up for working on cad2ascope itself
#
# Installs for this Windows user only (everything under your user folder):
#   uv (runs cad2ascope), Python 3.12 through uv, Git (MinGit, only if no git is found), and cad2ascope itself
#   at the pinned release, with the gamepad drive extra. With -Dev, also the GitHub CLI.
# Makes a desktop shortcut, "cad2ascope app", that opens the cad2ascope page (P4 and docs/design-history/local-app-plan.md).
# Checks and tells you what to do for: AdvantageScope, and WPILib 2027, now a beta (only a note when
# AdvantageScope is installed, since checking models doesn't need it; with -Dev it is required). For 2026 robot
# code, add -WpilibYear 2026. With -Dev: Claude Code, GitHub sign-in, and that private/ is gitignored in this repo.
#
# Re-run any time; it skips what is already done. Exit code: 0 when ready, 1 when something needs a person.
# This file must stay plain ASCII: Windows PowerShell 5.1 reads a script without a byte order mark as ANSI.

[CmdletBinding()]
param(
    [switch]$Check,           # check only, install nothing
    [switch]$Dev,             # also set up for cad2ascope development
    [switch]$NoShortcut,      # don't make the desktop shortcut
    [switch]$NoDrive,         # leave out the gamepad drive extra (pyntcore, pygame-ce)
    [string]$From = 'https://github.com/FRC1076/cad2ascope/archive/refs/tags/v0.10.7.zip',  # the pinned release; for testing, a folder or a git+ address
    [int]$WpilibYear = 2027,  # without -Dev, a newer WPILib on this computer is used instead
    [switch]$ForceGitInstall  # for CI: install MinGit even when git is already present
)

# Continue, not Stop: on Windows PowerShell 5.1, Stop turns any stderr line from a native program (uv prints
# progress there) into a terminating error when it is redirected. Cmdlets that must stop say -ErrorAction Stop.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'  # Invoke-WebRequest is very slow with its progress bar on 5.1
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

if ($env:OS -ne 'Windows_NT') {
    Write-Host 'This script is for Windows. On a Mac, use scripts/setup-mac.sh.'
    exit 2
}

$Mode = if ($Check) { 'check' } else { 'install' }
$LocalBin = Join-Path $env:USERPROFILE '.local\bin'
$AppHome = Join-Path $env:LOCALAPPDATA 'cad2ascope'
$Arch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') { 'arm64' } else { 'amd64' }

$Report = New-Object System.Collections.Generic.List[string]
$script:NeedsPerson = $false
function Ok([string]$msg) { $Report.Add("  OK      $msg") }
function Note([string]$msg) { $Report.Add("  NOTE    $msg") }
function Action([string]$msg) { $Report.Add("  ACTION  $msg"); $script:NeedsPerson = $true }
function Info([string]$msg) { Write-Host "-> $msg" }
function Have([string]$cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# Whether a new PowerShell window will have a folder on its PATH. It gets its PATH from the registry, not from here.
function Test-SavedPath([string]$dir) {
    foreach ($scope in 'Machine', 'User') {
        foreach ($entry in ([string][Environment]::GetEnvironmentVariable('Path', $scope) -split ';')) {
            if ($entry.TrimEnd('\') -eq $dir.TrimEnd('\')) { return $true }
        }
    }
    return $false
}

# Put a folder on PATH for this run, and with -Persist for this user's future terminals too.
function Add-ToPath([string]$dir, [switch]$Persist) {
    if (-not (($env:Path -split ';') -contains $dir)) { $env:Path = "$dir;$env:Path" }
    if ($Persist -and -not (Test-SavedPath $dir)) {
        # Read and write the registry value itself. [Environment]::GetEnvironmentVariable would turn an entry such as
        # %USERPROFILE%\bin into today's folder, and writing that back would lose the %USERPROFILE%.
        $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
        try {
            $user = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString
            if ($user) { $kind = $key.GetValueKind('Path') }
            $key.SetValue('Path', (($dir, $user) -join ';').TrimEnd(';'), $kind)
        } finally { $key.Close() }
        # Setting and removing a variable this way tells Windows that the environment changed, so new windows see it.
        [Environment]::SetEnvironmentVariable('CAD2ASCOPE_SETUP', '1', 'User')
        [Environment]::SetEnvironmentVariable('CAD2ASCOPE_SETUP', $null, 'User')
    }
}
Add-ToPath $LocalBin

# Download a GitHub release asset whose name matches $pattern, check its SHA-256 when GitHub publishes one, and
# unzip it into $dest (replacing what is there). Returns $true on success.
function Install-GitHubZip([string]$repo, [string]$pattern, [string]$dest) {
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("cad2ascope-" + [guid]::NewGuid())
    try {
        $rel = Invoke-RestMethod -ErrorAction Stop -Uri "https://api.github.com/repos/$repo/releases/latest" -Headers @{ 'User-Agent' = 'cad2ascope-setup' }
        $asset = $rel.assets | Where-Object { $_.name -match $pattern } | Select-Object -First 1
        if (-not $asset) { return $false }
        New-Item -ErrorAction Stop -ItemType Directory -Path $tmp | Out-Null
        $zip = Join-Path $tmp $asset.name
        Invoke-WebRequest -ErrorAction Stop -Uri $asset.browser_download_url -OutFile $zip -UseBasicParsing
        if ($asset.PSObject.Properties.Name -contains 'digest' -and $asset.digest -like 'sha256:*') {
            $want = $asset.digest.Substring(7)
            $got = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash
            if ($got -ne $want) { Write-Host "   $($asset.name): checksum does not match, not installed"; return $false }
        }
        if (Test-Path $dest) { Remove-Item -ErrorAction Stop -Recurse -Force $dest }
        Expand-Archive -ErrorAction Stop -Path $zip -DestinationPath $dest
        return $true
    } catch {
        Write-Host "   download from $repo failed: $($_.Exception.Message)"
        return $false
    } finally {
        if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    }
}

# ---------------------------------------------------------------------------
# 1. Git (for your robot code repo and for -Dev; cad2ascope itself is downloaded as a zip, without Git)
# ---------------------------------------------------------------------------
$MinGit = Join-Path $env:LOCALAPPDATA 'Programs\MinGit'
if (Test-Path (Join-Path $MinGit 'cmd\git.exe')) { Add-ToPath (Join-Path $MinGit 'cmd') }
if (((-not (Have 'git')) -or $ForceGitInstall) -and $Mode -eq 'install') {
    Info "Installing Git (MinGit, for this user) into $MinGit"
    $gitPattern = if ($Arch -eq 'arm64') { '^MinGit-[\d.]+(\.windows\.\d+)?-arm64\.zip$' } else { '^MinGit-[\d.]+(\.windows\.\d+)?-64-bit\.zip$' }
    if (Install-GitHubZip 'git-for-windows/git' $gitPattern $MinGit) {
        Add-ToPath (Join-Path $MinGit 'cmd') -Persist
    }
}
if (Have 'git') {
    Ok "Git ($((git --version) -replace '^git version ', ''))"
} else {
    Action 'Git: install Git for Windows from https://git-scm.com (choose "Only for me" if it asks), then re-run this script'
}

# ---------------------------------------------------------------------------
# 2. uv and Python 3.12
# ---------------------------------------------------------------------------
if (-not (Have 'uv') -and $Mode -eq 'install') {
    Info "Installing uv into $LocalBin"
    # Astral's official installer. It installs for this user only and adds $LocalBin to the user PATH.
    & powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex' *> $null
}
# uv can be here without being on the saved PATH, and then only this script would find it.
$HaveLocalUv = Test-Path (Join-Path $LocalBin 'uvx.exe')
if ($HaveLocalUv -and $Mode -eq 'install') { Add-ToPath $LocalBin -Persist }
if ($HaveLocalUv -and -not (Test-SavedPath $LocalBin)) {
    Action "uv: it is in $LocalBin, but that folder is not on your PATH, so PowerShell can't find uvx. Run this script without -Check"
}
if (Have 'uv') {
    Ok "uv ($((uv --version) -replace '^uv ', ''))"
    & uv python find 3.12 *> $null
    if ($LASTEXITCODE -eq 0) {
        Ok 'Python 3.12 (managed by uv)'
    } elseif ($Mode -eq 'install') {
        Info 'Installing Python 3.12 with uv'
        & uv python install 3.12 *> $null
        if ($LASTEXITCODE -eq 0) { Ok 'Python 3.12 (installed by uv)' }
        else { Action "Python 3.12: 'uv python install 3.12' failed; run it in PowerShell to see why" }
    } else {
        Action "Python 3.12: run 'uv python install 3.12'"
    }
} else {
    Action "uv: run  powershell -ExecutionPolicy ByPass -c `"irm https://astral.sh/uv/install.ps1 | iex`"  then open a new PowerShell window"
}

# ---------------------------------------------------------------------------
# 3. cad2ascope itself, at the pinned release
# ---------------------------------------------------------------------------
# A folder (for testing) becomes a file:// URL so the drive extra can be named on it.
$Base = if ($From -like 'git+*' -or $From -like 'https://*') { $From } else { ([Uri](Resolve-Path $From).Path).AbsoluteUri }
$Spec = if ($NoDrive) { "cad2ascope @ $Base" } else { "cad2ascope[drive] @ $Base" }
# A zip address doesn't tell uv which Python cad2ascope needs, so every command names it. Otherwise uv takes the
# newest Python on the computer, and the drive extra has no package for 3.15.
$Uvx = $null
if (Have 'uvx') { $Uvx = (Get-Command 'uvx').Source }
$NeedsGit = $From -like 'git+*'  # uv fetches a git+ address with Git
if ($Uvx -and (-not $NeedsGit -or (Have 'git'))) {
    if ($Mode -eq 'install') { Info "Fetching cad2ascope ($Spec); the first time takes a minute" }
    $uvxArgs = @('--python', '3.12', '--from', $Spec, 'cad2ascope', '--version')
    if ($Mode -eq 'check') { $uvxArgs = @('--offline') + $uvxArgs }
    $version = (& $Uvx @uvxArgs 2>$null | Select-Object -Last 1)
    if ($LASTEXITCODE -eq 0 -and $version) {
        Ok "$version (uvx --python 3.12 --from `"$Spec`")"
    } elseif ($Mode -eq 'check') {
        Action 'cad2ascope: not fetched yet. Run this script without -Check'
    } else {
        Action "cad2ascope: 'uvx --python 3.12 --from `"$Spec`" cad2ascope --version' failed; run it in PowerShell to see why"
    }
} else {
    $needs = if ($NeedsGit) { 'uv and Git' } else { 'uv' }
    Action "cad2ascope: needs $needs first (see above)"
}

# ---------------------------------------------------------------------------
# 4. Desktop shortcut for the cad2ascope page
# ---------------------------------------------------------------------------
$Launcher = Join-Path $AppHome 'cad2ascope-app.cmd'
$Desktop = [Environment]::GetFolderPath('Desktop')
$Link = Join-Path $Desktop 'cad2ascope app.lnk'
if (-not $NoShortcut) {
    if ($Mode -eq 'install' -and $Uvx) {
        New-Item -ItemType Directory -Force -Path $AppHome | Out-Null
        $cmd = @(
            '@echo off',
            'rem Opens the cad2ascope page in the browser. Made by setup-windows.ps1; re-run it to update.',
            'rem If uv already has cad2ascope, start it with --offline, so it also works without internet.',
            'rem If not (first run, or uv''s cache was cleared), uv downloads it, which needs the internet.',
            "`"$Uvx`" --offline --python 3.12 --from `"$Spec`" cad2ascope --version >nul 2>&1",
            'if errorlevel 1 (',
            "  `"$Uvx`" --python 3.12 --from `"$Spec`" cad2ascope app",
            ') else (',
            "  `"$Uvx`" --offline --python 3.12 --from `"$Spec`" cad2ascope app",
            ')',
            'if errorlevel 1 pause'
        )
        Set-Content -Path $Launcher -Value $cmd -Encoding ASCII
        $shell = New-Object -ComObject WScript.Shell
        $lnk = $shell.CreateShortcut($Link)
        $lnk.TargetPath = $Launcher
        $lnk.WorkingDirectory = $env:USERPROFILE
        $lnk.Description = 'Build an AdvantageScope robot model from an Onshape export (cad2ascope app)'
        $lnk.Save()
    }
    if ((Test-Path $Launcher) -and (Test-Path $Link) -and (Select-String -Path $Launcher -SimpleMatch -Quiet $Spec)) {
        Ok "Desktop shortcut 'cad2ascope app' ($Spec)"
    } elseif ($Mode -eq 'check') {
        Action "Desktop shortcut: run this script without -Check to make it"
    } else {
        Action 'Desktop shortcut: not made, because cad2ascope could not be set up (see above)'
    }
}

# ---------------------------------------------------------------------------
# 5. WPILib and AdvantageScope (GUI installers; this script only checks)
# ---------------------------------------------------------------------------
if (-not $Dev -and -not $PSBoundParameters.ContainsKey('WpilibYear')) {
    $newest = Get-ChildItem -Path (Join-Path $env:PUBLIC 'wpilib') -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^20\d\d$' -and [int]$_.Name -gt $WpilibYear } | Sort-Object Name | Select-Object -Last 1
    if ($newest) { $WpilibYear = [int]$newest.Name }
}
$WpilibDir = Join-Path $env:PUBLIC "wpilib\$WpilibYear"
$ascope = $null
foreach ($dir in @($WpilibDir, (Join-Path $env:LOCALAPPDATA 'Programs'), $env:ProgramFiles)) {
    if ($dir -and (Test-Path $dir)) {
        $ascope = Get-ChildItem -Path $dir -Filter 'AdvantageScope*.exe' -Recurse -Depth 3 -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notlike '*Uninstall*' } | Select-Object -First 1
        if ($ascope) { break }
    }
}
# Checking a model (the app, the sweep log, drive) needs only AdvantageScope. WPILib is for robot code, and for
# running cad2ascope's own Java tests, so it is required only with -Dev or when AdvantageScope is missing too.
$wpilibPage = 'https://github.com/wpilibsuite/allwpilib/releases'
if ($WpilibYear -eq 2027) { $wpilibPage = "$wpilibPage/tag/v2027.1-1.0-beta" }  # a beta is not the "latest" release
$wpilibInstall = "download the Windows installer from $wpilibPage and run it"
$ascopeInstall = 'comes with the WPILib installer, or download it from https://github.com/Mechanical-Advantage/AdvantageScope/releases'
$Has2026 = Test-Path (Join-Path $env:PUBLIC 'wpilib\2026\jdk')
if (Test-Path (Join-Path $WpilibDir 'jdk')) {
    Ok "WPILib $WpilibYear ($WpilibDir)"
} elseif ($Dev) {
    Action "WPILib ${WpilibYear}: $wpilibInstall (cad2ascope's tests compile the generated Java against it)"
} elseif ($ascope) {
    Note "WPILib $WpilibYear is not installed. Checking models doesn't need it; for robot code, $wpilibInstall"
} else {
    Action "WPILib ${WpilibYear}: $wpilibInstall (needed for robot code, and it includes AdvantageScope)"
}
if ($ascope) {
    Ok "AdvantageScope ($($ascope.FullName))"
    $major = $ascope.VersionInfo.ProductMajorPart
    if ($WpilibYear -ge 2027 -and $major -gt 0 -and $major -lt 27) {
        Note "That AdvantageScope is version $major. For WPILib 2027, use AdvantageScope 27: it $ascopeInstall"
    }
} else {
    Action "AdvantageScope: $ascopeInstall"
}
if ($WpilibYear -eq 2027 -and -not (Test-Path (Join-Path $WpilibDir 'jdk')) -and $Has2026 -and -not $Dev) {
    Note 'WPILib 2026 is installed. If your robot code still uses it, run this script with -WpilibYear 2026'
}
if ($Dev -and -not $Has2026) {
    Note "WPILib 2026 is not installed (optional). Without it, the tests of 2026 Java code are skipped"
}

# ---------------------------------------------------------------------------
# 6. -Dev: working on cad2ascope itself
# ---------------------------------------------------------------------------
if ($Dev) {
    if (Have 'claude') {
        Ok "Claude Code ($((claude --version 2>$null) | Select-Object -First 1))"
    } else {
        Action "Claude Code: run  irm https://claude.ai/install.ps1 | iex  in PowerShell, open a new window, check 'claude --version'"
    }

    $GhDir = Join-Path $env:LOCALAPPDATA 'Programs\gh'
    if (Test-Path (Join-Path $GhDir 'bin\gh.exe')) { Add-ToPath (Join-Path $GhDir 'bin') }
    if (-not (Have 'gh') -and $Mode -eq 'install') {
        Info "Installing GitHub CLI into $GhDir"
        if (Install-GitHubZip 'cli/cli' "^gh_[\d.]+_windows_$Arch\.zip$" $GhDir) {
            Add-ToPath (Join-Path $GhDir 'bin') -Persist
        }
    }
    if (Have 'gh') {
        Ok "GitHub CLI ($(((gh --version) | Select-Object -First 1) -replace '^gh version (\S+).*$', '$1'))"
        & gh auth status *> $null
        if ($LASTEXITCODE -eq 0) { Ok 'GitHub CLI signed in' }
        else { Action "GitHub sign-in: run 'gh auth login' yourself in PowerShell (it opens a browser)" }
    } else {
        Action 'GitHub CLI: install from https://cli.github.com, then run gh auth login'
    }

    # This repo: private/ must never be committed. The Onshape API route is set aside (DECISIONS #17), so this
    # script doesn't store Onshape keys.
    $repoRoot = $null
    if (Have 'git') {
        $repoRoot = (& git -C $PSScriptRoot rev-parse --show-toplevel 2>$null)
        if ($LASTEXITCODE -ne 0) { $repoRoot = $null }
    }
    if ($repoRoot) {
        $tracked = (& git -C $repoRoot ls-files private 2>$null)
        & git -C $repoRoot check-ignore -q 'private/TEAM-CONTEXT.md' 2>$null
        $ignored = ($LASTEXITCODE -eq 0)
        if ($tracked) { Action "private/ is tracked by git. Run 'git rm -r --cached private' and commit BEFORE pushing" }
        elseif ($ignored) { Ok 'private/ is gitignored and untracked' }
        else { Action "private/ is not ignored. Add 'private/' to .gitignore before the first commit" }
        if ($Mode -eq 'install' -and (Have 'uv')) {
            Info 'Installing the development environment (uv sync --all-extras)'
            Push-Location $repoRoot
            try { & uv sync --locked --all-extras *> $null } finally { Pop-Location }
            if ($LASTEXITCODE -eq 0) { Ok 'Development environment (uv sync)' }
            else { Action "Development environment: 'uv sync --locked --all-extras' failed; run it in the repo to see why" }
        }
    } else {
        Action 'Repo: run this script from a clone of FRC1076/cad2ascope (git clone, then scripts\setup-windows.ps1 -Dev)'
    }
}

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
Write-Host ''
Write-Host "cad2ascope Windows setup ($Mode mode)"
$Report | ForEach-Object { Write-Host $_ }
Write-Host ''
if (-not $script:NeedsPerson) {
    Write-Host "Ready. Double-click 'cad2ascope app' on the desktop, or open a new PowerShell window and run:"
    Write-Host "  uvx --python 3.12 --from `"$Spec`" cad2ascope --help"
    Write-Host 'Without internet, such as at a competition, put --offline right after uvx.'
    exit 0
} else {
    Write-Host 'Some items need a person (see ACTION lines). Re-run this script after doing them.'
    Write-Host 'To use uv or uvx, open a new PowerShell window first. Windows that were already open may not find them.'
    exit 1
}
