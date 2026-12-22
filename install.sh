#!/usr/bin/env bash
# Bootstrap: gets git, nvm, Node and zx in place, then hands over to install/main.mjs.
#
#   ./install.sh [step...] [options]      see ./install.sh --help
#
# On a new machine:
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/ryan953/dotFiles/main/install.sh)"
#
# Keep this file small. Anything that can wait until Node is running belongs in
# install/. It needs no Homebrew, and sudo only when git, curl or
# a library that Node links to are missing.
set -euo pipefail

# renovate: datasource=github-releases depName=nvm-sh/nvm
NVM_VERSION="v0.42.0"
export NVM_DIR="$HOME/.nvm" # where .zshrc and zsh-nvm look for it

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
  if [ -f "$here/install/main.mjs" ]; then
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

# Puts nvm at NVM_VERSION. This is the "git install" from nvm's README, so
# zsh-nvm takes it as its own, and it copes with a ~/.nvm that already has Nodes.
ensure_nvm () {
  if [ -f "$NVM_DIR/nvm.sh" ] \
    && [ "$(git -C "$NVM_DIR" describe --tags --exact-match 2> /dev/null)" = "$NVM_VERSION" ]; then
    return
  fi
  say "Installing nvm $NVM_VERSION"
  git init --quiet "$NVM_DIR"
  git -C "$NVM_DIR" remote add origin https://github.com/nvm-sh/nvm.git 2> /dev/null || true
  git -C "$NVM_DIR" fetch --quiet --depth 1 origin "refs/tags/$NVM_VERSION:refs/tags/$NVM_VERSION"
  git -C "$NVM_DIR" -c advice.detachedHead=false checkout --quiet "$NVM_VERSION"
}

# Prints the path of the latest Node, installing it with nvm when it's new.
# Only the installer uses it: nvm's default is left as it was, even when unset.
ensure_node () {
  local version node
  # One small request, so nvm (slow to load) is only needed for a new version
  version="$(curl -fsSL --max-time 10 https://nodejs.org/dist/latest/SHASUMS256.txt \
    | sed -n 's/.* node-\(v[0-9.]*\)\.tar\.gz$/\1/p')" || version=""
  if [ -z "$version" ]; then
    version="$(ls "$NVM_DIR/versions/node" 2> /dev/null | sort -V | tail -n 1)" || true
    [ -n "$version" ] || die "Could not look up the latest Node, and none is installed"
    say "Could not look up the latest Node, using $version"
  fi
  node="$NVM_DIR/versions/node/$version/bin/node"

  if [ ! -x "$node" ]; then
    # Node links to libatomic since 25, and bare servers don't have it
    if [ "$(uname)" = "Linux" ] && ! /sbin/ldconfig -p | grep -q 'libatomic\.so\.1'; then
      apt_install libatomic1
    fi
    # nvm.sh isn't written for `set -eu`, and its exit code also covers things
    # that don't matter here, so check for the result instead
    (
      set +eu
      [ -e "$NVM_DIR/alias/default" ] && had_default=1 || had_default=""
      . "$NVM_DIR/nvm.sh" --no-use
      nvm install "$version"
      # nvm makes the first Node it installs the default
      [ -n "$had_default" ] || rm -f "$NVM_DIR/alias/default"
    ) >&2 || true
  fi
  "$node" --version > /dev/null || die "nvm could not install Node $version"
  echo "$node"
}

# Installs what install/package-lock.json pins (zx), when that changed.
ensure_modules () { # <checkout> <node>
  local dir="$1/install"
  if cmp -s "$dir/package-lock.json" "$dir/node_modules/.installed-lock.json"; then return; fi
  say "Installing zx"
  # npm is a script that looks up node on the PATH
  PATH="$(dirname "$2"):$PATH" npm ci --prefix "$dir" --ignore-scripts --no-audit --no-fund >&2
  cp "$dir/package-lock.json" "$dir/node_modules/.installed-lock.json"
}

main () {
  local checkout node
  ensure_base_tools
  checkout="$(find_checkout)"
  ensure_nvm
  node="$(ensure_node)"
  ensure_modules "$checkout" "$node"
  exec "$node" "$checkout/install/main.mjs" "$@"
}

main "$@"
