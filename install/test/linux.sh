#!/usr/bin/env bash
# Installs the working tree into a clean container, twice, and checks the result.
#   install/test/linux.sh [image]       e.g. debian:12, ubuntu:22.04
set -euo pipefail
cd "$(dirname "$0")/../.."
tar -c --exclude=.git --exclude=__pycache__ . | docker run --rm -i "${1:-ubuntu:latest}" bash -c '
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

python="$(~/.local/bin/uv python find --managed-python --system "$(cat ~/.dotFiles/install/.python-version)")" || fail "no managed Python"
[ -z "$(ls ~/.local/bin/python* 2> /dev/null)" ] || fail "changed the default Python"
"$python" ~/.dotFiles/install/test/test_lib.py || fail "unit tests"

[ "$(git -C ~/.fzf describe --tags --exact-match)" = "$(sed -n "s/.*junegunn.fzf., .\(v[0-9.]*\).*/\1/p" ~/.dotFiles/install/config.py)" ] || fail "fzf is not at its pin"
for repo in ~/.fzf ~/.tmux/tmux-*; do git -C "$repo" pull -q --ff-only || fail "$repo cannot be pulled"; done

echo "=================== second run"
find ~ -name "*.bak" | sort > /tmp/before
~/.dotFiles/install.sh < /dev/null || fail "second run"
find ~ -name "*.bak" | sort | diff /tmp/before - || fail "second run made backups"

echo "=================== update, without sudo"
export PATH="/tmp/nosudo:$PATH"
mkdir /tmp/nosudo && printf "#!/bin/sh\ntouch /tmp/used-sudo; exit 1\n" > /tmp/nosudo/sudo && chmod +x /tmp/nosudo/sudo
rm ~/.local/bin/bat ~/.zshrc
sed -i "s/\"theme\": \"dark\"/\"theme\": \"light\"/" ~/.claude/settings.json
~/.dotFiles/install.sh --update < /dev/null || fail "update"
[ ! -e /tmp/used-sudo ] || fail "the update used sudo"
[ -x ~/.local/bin/bat ] && [ -L ~/.zshrc ] || fail "the update did not repair"
grep -q "\"theme\": \"light\"" ~/.claude/settings.json || fail "the update undid a change Claude made"

[ ! -e ~/Library ] && [ ! -e ~/.config/alacritty ] || fail "macOS files on Linux"
export PATH="$HOME/bin:$HOME/.local/bin:$PATH" LANG=en_US.UTF-8
for tool in bat fd eza delta fnm rg ag jq tmux vim zsh direnv; do $tool --version > /dev/null 2>&1 || $tool -V > /dev/null 2>&1 || $tool version > /dev/null || fail "$tool"; done
fnm exec --using=default node --version | grep -qx "v[0-9.]*" || fail "no default Node"
[ "$(cat ~/.config/dotfiles/profile)" = srv ] || fail "profile is not srv"
jq -e ".permissions.allow | length > 0" ~/.claude/settings.json > /dev/null || fail "Claude settings"
[ -s ~/.claude/CLAUDE.profile.md ] && [ -e ~/.claude/skills/commit/SKILL.md ] || fail "Claude profile or skills"
claude --version > /dev/null || fail "claude"
for mod in ~/.dotFiles/claude/mods/*/; do claude plugin test "$mod" || fail "tests of $mod"; done
~/.dotFiles/claude/mods/pr-picker/scripts/revdiff-pr.test.sh || fail "tests of revdiff-pr.sh"
case "$(git version)" in *" 2.34."*) style=diff3 ;; *) style=zdiff3 ;; esac
[ "$(git config merge.conflictstyle)" = "$style" ] || fail "conflictstyle is not $style"
git -C ~/.fzf checkout -q -b test && git -C ~/.fzf checkout -q - || fail "git checkout"
dangling="$(find ~ -path ~/.dotFiles -prune -o -path ~/.vim -prune -o -path "$HOME/.tmux/tmux-*" -prune -o -xtype l -print)"
[ -z "$dangling" ] || fail "dangling links: $dangling"
tmux new-session -d && sleep 3
tmux show-messages | grep -iE "error|unknown|returned|no such" && fail "tmux config"
tmux source-file ~/.tmux.conf 2>&1 | grep -i invalid && fail "tmux option this version does not have"
[ "$(PATH=/usr/bin:/bin bash -lc "command -v delta")" = ~/.local/bin/delta ] || fail "bash login shell skipped ~/.profile"
[ "$(tmux show -gv prefix)" = C-a ] || fail "tmux config not loaded"
echo "ALL CHECKS PASSED"
CHECK
su - me -c "bash /tmp/check"'
