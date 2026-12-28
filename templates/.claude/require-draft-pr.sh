#!/bin/bash
#
# PreToolUse hook: stops `gh pr create` unless it says whether the PR is a draft.
# On exit 2 the command doesn't run, and Claude sees stderr as the reason.

set -euo pipefail

INPUT=$(cat)
[[ "$INPUT" == *"gh pr "* ]] || exit 0

source "$(dirname "$0")/hook-commands.sh"

while read -r -a words; do
  [[ "${words[*]:0:3}" =~ ^gh\ pr\ (create|new)$ ]] || continue
  for word in "${words[@]:3}"; do
    # -d can be joined with the other short flags that take no value
    [[ "$word" =~ ^(--draft(=.*)?|-[efw]*d[efw]*|--help|-h)$ ]] && continue 2
  done
  echo "Add --draft: PRs open as drafts, so the user can review them first. Pass --draft=false only if the user asked for a PR that is ready for review, or if the repo doesn't support drafts." >&2
  exit 2
done < <(hook_commands "$INPUT")
