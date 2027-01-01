# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
#
# CI only: does setup-windows.ps1 leave a PATH that a NEW PowerShell window can use, without harming what was there?
# It changes this user's saved PATH, so don't run it on a computer that you use.
param([string]$Setup = 'scripts/setup-windows.ps1', [string]$From = '.')
if (-not $env:CI) { throw 'This changes the saved PATH. It is only for CI.' }

$bin = Join-Path $env:USERPROFILE '.local\bin'
$keep = '%USERPROFILE%\my tools;C:\Other Tools'  # what a student might already have: one entry with a variable in it
$key = 'registry::HKEY_CURRENT_USER\Environment'
$script:bad = 0
function Check([string]$what, [bool]$ok) { if ($ok) { "  ok    $what" } else { "  WRONG $what"; $script:bad++ } }
function Saved { (Get-Item $key).GetValue('Path', '', 'DoNotExpandEnvironmentNames') }
function Run([string[]]$options) { powershell -NoProfile -ExecutionPolicy Bypass -File $Setup -From $From -NoShortcut @options }
# A new window starts with the saved PATH, not with the one this process has.
function NewWindowFinds([string]$command) {
    $now = $env:Path
    try {
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        $found = & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "(Get-Command $command -ErrorAction SilentlyContinue).Source"
    } finally { $env:Path = $now }
    return [bool]$found
}
function KeptEntries { (Saved).EndsWith($keep) -and (Get-Item $key).GetValueKind('Path') -eq 'ExpandString' }

'A computer without uv'
if (Test-Path $bin) { Remove-Item -Recurse -Force $bin }
Set-ItemProperty -Type ExpandString -LiteralPath $key Path $keep
Remove-Item -Recurse -Force "$env:LOCALAPPDATA\Programs\MinGit" -ErrorAction SilentlyContinue
$text = Run '-ForceGitInstall'
Check 'a new window finds uvx' (NewWindowFinds 'uvx')
Check 'the PATH entries that were there are unchanged' (KeptEntries)
Check 'the last lines say to open a new window' ([bool](($text | Select-Object -Last 4) -match 'new PowerShell window'))
"  saved PATH: $(Saved)"

'uv is there, but not on the saved PATH'
Set-ItemProperty -Type ExpandString -LiteralPath $key Path $keep
Check 'a new window does not find uvx yet' (-not (NewWindowFinds 'uvx'))
$text = Run '-Check'
Check '-Check changes nothing' ((Saved) -eq $keep)
Check '-Check says that PowerShell can not find uvx' ([bool]($text -match "ACTION  uv: .*not on your PATH"))
$text = Run @()
Check 'a new window finds uvx' (NewWindowFinds 'uvx')
Check 'the PATH entries that were there are unchanged' (KeptEntries)
$once = Saved
$text = Run @()
Check 'running it again changes nothing' ((Saved) -eq $once)
"  saved PATH: $(Saved)"

'Only WPILib 2027'
$w = Join-Path $env:PUBLIC 'wpilib\2027'
New-Item -ItemType Directory -Force "$w\jdk", "$w\advantagescope" | Out-Null
Set-Content "$w\advantagescope\AdvantageScope (WPILib).exe" 'stand-in'
$text = Run '-Check'
Remove-Item -Recurse -Force $w
Check 'it does not ask for WPILib or AdvantageScope' (-not ($text -match 'ACTION  (WPILib|AdvantageScope)'))
$text | Where-Object { $_ -match 'WPILib|AdvantageScope' }

"$($script:bad) wrong"
exit $script:bad
