#!/usr/bin/env bash
# One-command setup for macOS and Fedora Linux:   bash setup.sh
#
# Checks for Python 3.10+, Git, adb and GitHub's gh tool. If any are missing it
# lists them and asks before installing (Homebrew on macOS, dnf on Fedora).
# Then it runs scripts/setup.py, which signs you in to GitHub, gets your robot
# code repo, writes the settings and starts the helper. Safe to run again.
#
# Options are passed on to scripts/setup.py (try: bash setup.sh --help).
set -euo pipefail
cd "$(dirname "$0")"

YES=0
for arg in "$@"; do
  if [ "$arg" = "--yes" ]; then YES=1; fi
done

ask() {  # ask "Question?"  -> success when the answer is yes (the default)
  if [ "$YES" = 1 ]; then return 0; fi
  local reply
  read -r -p "$1 [Y/n] " reply || return 1
  case "$reply" in ""|[Yy]|[Yy][Ee][Ss]) return 0 ;; *) return 1 ;; esac
}

python_ok() {  # python_ok CMD -> success when CMD is Python 3.10 or newer
  command -v "$1" >/dev/null 2>&1 &&
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}

find_python() {
  for p in python3 python3.13 python3.12 python3.11 python3.10 \
           /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if python_ok "$p"; then echo "$p"; return 0; fi
  done
  return 1
}

have() {  # have TOOL -> success when TOOL works (macOS ships a git stub that doesn't)
  case "$1" in
    python) find_python >/dev/null ;;
    git) command -v git >/dev/null 2>&1 && git --version >/dev/null 2>&1 ;;
    *) command -v "$1" >/dev/null 2>&1 ;;
  esac
}

load_brew() {
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$b" ]; then eval "$("$b" shellenv)"; return 0; fi
  done
  command -v brew >/dev/null 2>&1
}

missing=()
for tool in python git adb gh; do
  have "$tool" || missing+=("$tool")
done

if [ "${#missing[@]}" -gt 0 ]; then
  echo "These tools are missing: ${missing[*]}"
  case "$(uname -s)" in
    Darwin)
      if ! load_brew; then
        echo "They install with Homebrew (https://brew.sh), which isn't on this Mac yet."
        if ! ask "Install Homebrew now? It runs Homebrew's official installer and may ask for your Mac password."; then
          echo "Nothing installed. Install the tools yourself (see the README), then run setup again."
          exit 1
        fi
        /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
        load_brew || { echo "Homebrew didn't install. See https://brew.sh"; exit 1; }
      fi
      formulas=(); casks=()
      for tool in "${missing[@]}"; do
        case "$tool" in
          python) formulas+=(python) ;;
          git) formulas+=(git) ;;
          gh) formulas+=(gh) ;;
          adb) casks+=(android-platform-tools) ;;
        esac
      done
      echo "Setup will run:"
      if [ "${#formulas[@]}" -gt 0 ]; then echo "  brew install ${formulas[*]}"; fi
      if [ "${#casks[@]}" -gt 0 ]; then echo "  brew install --cask ${casks[*]}"; fi
      if ! ask "Install them now?"; then
        echo "Nothing installed. Install them yourself (see the README), then run setup again."
        exit 1
      fi
      if [ "${#formulas[@]}" -gt 0 ]; then brew install "${formulas[@]}"; fi
      if [ "${#casks[@]}" -gt 0 ]; then brew install --cask "${casks[@]}"; fi
      ;;
    Linux)
      if ! command -v dnf >/dev/null 2>&1; then
        echo "This starter installs with dnf (Fedora). Install the tools above with your"
        echo "package manager (see the README), then run setup again."
        exit 1
      fi
      pkgs=()
      for tool in "${missing[@]}"; do
        case "$tool" in
          python) pkgs+=(python3) ;;
          git) pkgs+=(git) ;;
          adb) pkgs+=(android-tools) ;;
          gh) pkgs+=(gh) ;;
        esac
      done
      echo "Setup will run:  sudo dnf install ${pkgs[*]}"
      if ! ask "Install them now? It may ask for your password."; then
        echo "Nothing installed. Install them yourself (see the README), then run setup again."
        exit 1
      fi
      sudo dnf install -y "${pkgs[@]}"
      ;;
    *)
      echo "Unsupported system: $(uname -s). Use setup-windows.cmd on Windows."
      exit 1
      ;;
  esac
  hash -r
  still=()
  for tool in "${missing[@]}"; do
    have "$tool" || still+=("$tool")
  done
  if [ "${#still[@]}" -gt 0 ]; then
    echo "Still missing after installing: ${still[*]}. Open a new terminal and run setup again."
    exit 1
  fi
fi

chmod +x start-helper.sh start-helper.command 2>/dev/null || true  # a ZIP download drops this
PY="$(find_python)"
exec "$PY" scripts/setup.py "$@"
