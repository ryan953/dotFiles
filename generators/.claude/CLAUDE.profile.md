#!/usr/bin/env bash
# Writes the host part of ~/.claude/CLAUDE.md. The shared file imports it.
set -euo pipefail
root="${0%/generators/*}"
cat "$root/claude/profiles/$("$root/templates/bin/dotfiles-profile").md"
