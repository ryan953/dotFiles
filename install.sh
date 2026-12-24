#!/usr/bin/env bash
# Bootstrap: gets git, uv and Python in place, then hands over to install/main.py.
#
#   ./install.sh [step...] [options]      see ./install.sh --help
#
# On a new machine:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/ryan953/dotFiles/main/install.sh)"
#
# Keep this file small. Anything that can wait until Python is running belongs in
# install/. It needs no Homebrew, and sudo only when git or curl is missing.
set -euo pipefail

# renovate: datasource=github-releases depName=astral-sh/uv
UV_VERSION="0.14.0"
UV="$HOME/.local/bin/uv"

CLONE_DIR="$HOME/.dotFiles"
REPO_URL="https://github.com/ryan953/dotFiles.git" # https: no ssh keys yet

say () { printf '###### %s\n' "$*" >&2; }
die () { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
has () { command -v "$1" > /dev/null 2>&1; }

apt_install () {
  local sudo=""
  has apt-get || die "Install these, then run this again: $*"
  if [ "$(id -u)" != "0" ]; then
    has sudo || die "sudo not found. Install these as root, then run this again: $*"
    sudo="sudo"
  fi
  say "Installing $*"
  # stdout is for the callers' return values
  $sudo apt-get update >&2
  $sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y "$@" >&2
}

ensure_base_tools () {
  case "$(uname)" in
    Darwin)
      if [ "$(sysctl -in sysctl.proc_translated 2> /dev/null)" = "1" ]; then
        die "Running under Rosetta 2. Re-run with: arch -arm64 $0"
      fi
      if ! xcode-select -p > /dev/null 2>&1; then
        xcode-select --install || true
        die "Finish installing the Apple Command Line Tools, then run this again."
      fi
    ;;
    Linux)
      if has git && has curl; then return; fi
      apt_install ca-certificates curl git
    ;;
    *) die "Unsupported OS: $(uname)" ;;
  esac
}

# Prints the checkout to install from: the one this script is in, or a clone
# when it was piped from curl.
find_checkout () {
  local here
  here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
  if [ -f "$here/install/main.py" ]; then
    echo "$here"
    return
  fi
  if [ -d "$CLONE_DIR" ]; then
    say "Updating $CLONE_DIR"
    git -C "$CLONE_DIR" pull --ff-only >&2 \
      || say "Could not update $CLONE_DIR, continuing with what is there"
  else
    say "Cloning into $CLONE_DIR"
    git clone -b "${BRANCH:-main}" "$REPO_URL" "$CLONE_DIR" >&2
  fi
  echo "$CLONE_DIR"
}

# Puts uv at UV_VERSION. "Unmanaged" means it leaves shell profiles alone, and
# that `uv self update` is off, so the pin here decides the version.
ensure_uv () {
  if [ "$("$UV" --version 2> /dev/null | cut -d' ' -f2)" = "$UV_VERSION" ]; then return; fi
  say "Installing uv $UV_VERSION"
  curl -fsSL "https://astral.sh/uv/$UV_VERSION/install.sh" \
    | UV_UNMANAGED_INSTALL="$(dirname "$UV")" sh >&2
}

# Prints the path of the Python that install/.python-version asks for. Always
# uv's own build, whatever the OS or an active virtualenv has.
ensure_python () { # <checkout>
  local version
  version="$(cat "$1/install/.python-version")"
  if ! "$UV" python find --managed-python --system "$version" 2> /dev/null; then
    say "Installing Python $version"
    # --no-bin: python3 keeps meaning what it did on this machine
    "$UV" python install --managed-python --no-bin "$version" >&2
    "$UV" python find --managed-python --system "$version"
  fi
}

main () {
  local checkout python
  ensure_base_tools
  checkout="$(find_checkout)"
  ensure_uv
  python="$(ensure_python "$checkout")"
  exec "$python" "$checkout/install/main.py" "$@"
}

main "$@"
