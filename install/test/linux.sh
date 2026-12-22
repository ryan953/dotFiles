#!/usr/bin/env bash
# Installs the working tree into a clean container, twice, and checks the result.
#   install/test/linux.sh [image]       e.g. debian:12, ubuntu:22.04
set -euo pipefail
cd "$(dirname "$0")/../.."
tar -c --exclude=.git --exclude=node_modules . | docker run --rm -i "${1:-ubuntu:latest}" bash -c '
set -euo pipefail
apt-get update -qq && apt-get install -y -qq sudo > /dev/null 2>&1
useradd -m -s /bin/bash me && echo "me ALL=(root) NOPASSWD:ALL" > /etc/sudoers.d/me
mkdir /home/me/.dotFiles && tar -x -C /home/me/.dotFiles && chown -R me: /home/me
cat > /tmp/check <<"CHECK"
set -euo pipefail
cd ~
fail () { echo "FAIL: $*"; exit 1; }
echo "edited" > ~/.tmux.conf

~/.dotFiles/install.sh < /dev/null || fail "first run"
[ "$(cat ~/.tmux.conf)" = edited ] || fail "overwrote an existing file"
~/.dotFiles/install.sh link --check && fail "--check missed the conflict"
~/.dotFiles/install.sh link --force ~/.tmux.conf
~/.dotFiles/install.sh link --check || fail "--check after --force"

node="$(echo ~/.nvm/versions/node/*/bin/node)"
[ ! -e ~/.nvm/alias/default ] || fail "changed the default Node"
"$node" --test ~/.dotFiles/install/test/lib.test.mjs || fail "unit tests"

[ "$(git -C ~/.fzf describe --tags --exact-match)" = "$(sed -n "s/.*junegunn.fzf., .\(v[0-9.]*\).*/\1/p" ~/.dotFiles/install/config.mjs)" ] || fail "fzf is not at its pin"
for repo in ~/.fzf ~/.tmux/tmux-*; do git -C "$repo" pull -q --ff-only || fail "$repo cannot be pulled"; done

echo "=================== second run"
find ~ -name "*.bak" | sort > /tmp/before
~/.dotFiles/install.sh < /dev/null || fail "second run"
find ~ -name "*.bak" | sort | diff /tmp/before - || fail "second run made backups"

[ ! -e ~/Library ] && [ ! -e ~/.config/alacritty ] || fail "macOS files on Linux"
export PATH="$HOME/bin:$HOME/.local/bin:$PATH" LANG=en_US.UTF-8
for tool in bat fd eza delta rg ag jq tmux vim zsh direnv; do $tool --version > /dev/null 2>&1 || $tool -V > /dev/null 2>&1 || $tool version > /dev/null || fail "$tool"; done
dangling="$(find ~ -path ~/.dotFiles -prune -o -path ~/.vim -prune -o -path "$HOME/.tmux/tmux-*" -prune -o -xtype l -print)"
[ -z "$dangling" ] || fail "dangling links: $dangling"
tmux new-session -d && sleep 3
tmux show-messages | grep -iE "error|unknown|returned|no such" && fail "tmux config"
[ "$(tmux show -gv prefix)" = C-a ] || fail "tmux config not loaded"
echo "ALL CHECKS PASSED"
CHECK
su - me -c "bash /tmp/check"'
