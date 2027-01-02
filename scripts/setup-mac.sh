#!/bin/bash
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026, The Pioneer Robotics Developers
# setup-mac.sh: prepare a Mac for cad2ascope development (Phases 0 to 3, run locally).
#
#   scripts/setup-mac.sh               Install what can be installed without prompts, check the
#                                      rest, and print a summary. Safe for Claude Code to run.
#                                      Re-run any time; it skips what is already done.
#   scripts/setup-mac.sh --check       Check only. Installs nothing.
#   scripts/setup-mac.sh --store-keys  Save the Onshape API key pair in the macOS Keychain.
#                                      Interactive. Bill runs this himself in Terminal, never
#                                      Claude Code. It refuses to run without a terminal.
#
# Installs without prompts (no sudo, everything under your home folder):
#   uv (Python manager), Python 3.12 through uv, GitHub CLI (Homebrew if present, else ~/.local/bin)
# Checks and tells you what to do for (a NOTE is optional and doesn't fail the check):
#   Xcode command line tools, WPILib 2027 (now a beta), AdvantageScope, gh sign-in, and that private/ is
#   gitignored in this repo.
# Notes, for the maintainer only: Claude Code, Onshape keys in the Keychain, private/TEAM-CONTEXT.md.
#
# Exit code: 0 when everything is ready, 1 when something still needs a person.
# Never prints, logs, or writes API key values.

set -u

MODE="install"
case "${1:-}" in
  "") ;;
  --check) MODE="check" ;;
  --store-keys) MODE="store-keys" ;;
  -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
  *) echo "Unknown option: $1 (try --help)"; exit 2 ;;
esac

USER="${USER:-$(id -un)}"
KEY_NAMES="ONSHAPE_ACCESS_KEY ONSHAPE_SECRET_KEY"
WPILIB_YEAR="2027"
LOCAL_BIN="$HOME/.local/bin"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This script is for macOS. On other systems, follow docs/design-history/PLAN.md §8 by hand."
  exit 2
fi

# ---------------------------------------------------------------------------
# --store-keys: interactive, for Bill only
# ---------------------------------------------------------------------------
if [ "$MODE" = "store-keys" ]; then
  if [ ! -t 0 ] || [ ! -t 1 ]; then
    echo "--store-keys must be run by a person in Terminal, not by Claude Code or a script."
    exit 2
  fi
  echo "Saving the Onshape API key pair (read-only key) to your login Keychain."
  echo "Typing is hidden. Press Return on an empty line to keep an existing value."
  for name in $KEY_NAMES; do
    printf "%s: " "$name"
    IFS= read -rs value
    echo
    if [ -z "$value" ]; then
      echo "  kept existing value (if any)"
      continue
    fi
    # -U updates the item if it already exists.
    if security add-generic-password -U -a "$USER" -s "$name" -w "$value" >/dev/null 2>&1; then
      echo "  saved"
    else
      echo "  could not save $name to the Keychain"
    fi
    value=""
  done
  unset value
  echo "Done. Load the keys into a terminal with:  source scripts/onshape-env.sh"
  exit 0
fi

# ---------------------------------------------------------------------------
# Helpers for install and check modes
# ---------------------------------------------------------------------------
REPORT=""
NEEDS_PERSON=0

ok()     { REPORT="${REPORT}  OK      $1\n"; }
action() { REPORT="${REPORT}  ACTION  $1\n"; NEEDS_PERSON=1; }
note()   { REPORT="${REPORT}  NOTE    $1\n"; }
info()   { echo "-> $1"; }

ensure_local_bin_on_path() {
  case ":$PATH:" in
    *":$LOCAL_BIN:"*) ;;
    *) export PATH="$LOCAL_BIN:$PATH" ;;
  esac
}
ensure_local_bin_on_path

# ---------------------------------------------------------------------------
# 1. Xcode command line tools (git)
# ---------------------------------------------------------------------------
if xcode-select -p >/dev/null 2>&1 && command -v git >/dev/null 2>&1; then
  ok "Xcode command line tools and git ($(git --version | awk '{print $3}'))"
else
  if [ "$MODE" = "install" ]; then
    info "Opening the Xcode command line tools installer (a macOS dialog)."
    xcode-select --install >/dev/null 2>&1
  fi
  action "Xcode command line tools: finish the macOS installer dialog (or run 'xcode-select --install'), then re-run this script"
fi

# ---------------------------------------------------------------------------
# 2. Claude Code (optional; cannot install itself from inside a session)
# ---------------------------------------------------------------------------
if command -v claude >/dev/null 2>&1; then
  ok "Claude Code ($(claude --version 2>/dev/null | head -1))"
else
  note "Claude Code (optional): run 'curl -fsSL https://claude.ai/install.sh | bash', open a new terminal, check 'claude --version'"
fi

# ---------------------------------------------------------------------------
# 3. uv and Python 3.12
# ---------------------------------------------------------------------------
if ! command -v uv >/dev/null 2>&1 && [ "$MODE" = "install" ]; then
  info "Installing uv into $LOCAL_BIN"
  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1
  ensure_local_bin_on_path
fi
if command -v uv >/dev/null 2>&1; then
  ok "uv ($(uv --version | awk '{print $2}'))"
  if uv python find 3.12 >/dev/null 2>&1; then
    ok "Python 3.12 (managed by uv)"
  elif [ "$MODE" = "install" ]; then
    info "Installing Python 3.12 with uv"
    if uv python install 3.12 >/dev/null 2>&1; then
      ok "Python 3.12 (installed by uv)"
    else
      action "Python 3.12: 'uv python install 3.12' failed; run it in Terminal to see why"
    fi
  else
    action "Python 3.12: run 'uv python install 3.12'"
  fi
else
  action "uv: run 'curl -LsSf https://astral.sh/uv/install.sh | sh', then open a new terminal"
fi

# ---------------------------------------------------------------------------
# 4. GitHub CLI and sign-in
# ---------------------------------------------------------------------------
install_gh_without_brew() {
  local arch_tag tag ver url tmp
  tag=$(curl -fsSL https://api.github.com/repos/cli/cli/releases/latest 2>/dev/null \
        | sed -n 's/.*"tag_name": *"\(v[^"]*\)".*/\1/p' | head -1)
  [ -n "$tag" ] || return 1
  ver="${tag#v}"
  arch_tag="universal"
  url="https://github.com/cli/cli/releases/download/${tag}/gh_${ver}_macOS_${arch_tag}.zip"
  tmp=$(mktemp -d)
  curl -fsSL "$url" -o "$tmp/gh.zip" || { rm -rf "$tmp"; return 1; }
  unzip -q "$tmp/gh.zip" -d "$tmp" || { rm -rf "$tmp"; return 1; }
  mkdir -p "$LOCAL_BIN"
  cp "$tmp"/gh_*/bin/gh "$LOCAL_BIN/gh" && chmod +x "$LOCAL_BIN/gh"
  rm -rf "$tmp"
  command -v gh >/dev/null 2>&1
}

if ! command -v gh >/dev/null 2>&1 && [ "$MODE" = "install" ]; then
  if command -v brew >/dev/null 2>&1; then
    info "Installing GitHub CLI with Homebrew"
    brew install gh >/dev/null 2>&1
  else
    info "Installing GitHub CLI into $LOCAL_BIN"
    install_gh_without_brew
  fi
fi
if command -v gh >/dev/null 2>&1; then
  ok "GitHub CLI ($(gh --version | head -1 | awk '{print $3}'))"
  if gh auth status >/dev/null 2>&1; then
    ok "GitHub CLI signed in"
  else
    action "GitHub sign-in: run 'gh auth login' yourself in Terminal (it opens a browser)"
  fi
else
  action "GitHub CLI: install from https://cli.github.com, then run 'gh auth login'"
fi

# ---------------------------------------------------------------------------
# 5. WPILib 2027 (JDK + Gradle for the 2027 robot repo) and AdvantageScope
# ---------------------------------------------------------------------------
WPILIB_DIR="$HOME/wpilib/$WPILIB_YEAR"
if [ -d "$WPILIB_DIR/jdk" ]; then
  ok "WPILib $WPILIB_YEAR ($WPILIB_DIR)"
else
  # A beta is not the "latest" release, so link its own page.
  action "WPILib $WPILIB_YEAR: download the macOS installer from https://github.com/wpilibsuite/allwpilib/releases/tag/v2027.1-1.0-beta and run it"
fi
if [ ! -d "$HOME/wpilib/2026/jdk" ]; then
  note "WPILib 2026 is not installed (optional). Without it, the tests of 2026 Java code are skipped"
fi

# The one that came with this WPILib first, then one installed on its own.
ascope=""
if [ -d "$WPILIB_DIR" ]; then
  ascope=$(find "$WPILIB_DIR" -maxdepth 3 -iname "AdvantageScope*.app" -print -quit 2>/dev/null)
fi
if [ -z "$ascope" ]; then
  for candidate in /Applications/AdvantageScope*.app "$HOME/Applications"/AdvantageScope*.app; do
    [ -d "$candidate" ] && ascope="$candidate" && break
  done
fi
ascope_get="comes with the WPILib installer, or download it from https://github.com/Mechanical-Advantage/AdvantageScope/releases"
if [ -n "$ascope" ]; then
  ok "AdvantageScope ($ascope)"
  major=$(defaults read "$ascope/Contents/Info" CFBundleShortVersionString 2>/dev/null | cut -d. -f1)
  if [ -n "$major" ] && [ "$major" -lt 27 ] 2>/dev/null; then
    note "That AdvantageScope is version $major. For WPILib 2027, use AdvantageScope 27: it $ascope_get"
  fi
else
  action "AdvantageScope: $ascope_get"
fi

# ---------------------------------------------------------------------------
# 6. Onshape API keys in the Keychain (existence only; values never read here)
# ---------------------------------------------------------------------------
missing_keys=""
for name in $KEY_NAMES; do
  if ! security find-generic-password -a "$USER" -s "$name" >/dev/null 2>&1; then
    missing_keys="$missing_keys $name"
  fi
done
if [ -z "$missing_keys" ]; then
  ok "Onshape key pair is in the Keychain"
else
  note "Onshape keys (only the maintainer needs them) are not in the Keychain:${missing_keys}. To save them: scripts/setup-mac.sh --store-keys"
fi

# ---------------------------------------------------------------------------
# 7. This repo: private/ must never be committed
# ---------------------------------------------------------------------------
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  repo_root=$(git rev-parse --show-toplevel)
  if [ -n "$(git -C "$repo_root" ls-files private 2>/dev/null)" ]; then
    action "private/ is tracked by git. Run 'git rm -r --cached private' and commit BEFORE pushing"
  elif git -C "$repo_root" check-ignore -q "private/TEAM-CONTEXT.md"; then
    ok "private/ is gitignored and untracked"
  else
    action "private/ is not ignored. Add 'private/' to .gitignore before the first commit"
  fi
  if [ -f "$repo_root/private/TEAM-CONTEXT.md" ]; then
    ok "private/TEAM-CONTEXT.md is present"
  else
    note "private/TEAM-CONTEXT.md is not here. Only the maintainer needs it"
  fi
else
  action "Not inside a git repo. Clone FRC1076/cad2ascope and run this script from there"
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo
echo "cad2ascope Mac setup ($MODE mode)"
printf "%b" "$REPORT"
echo
if [ "$NEEDS_PERSON" -eq 0 ]; then
  echo "Ready. Run 'uv run pytest' from the repo root."
  exit 0
else
  echo "Some items need a person (see ACTION lines). Re-run this script after doing them."
  exit 1
fi
