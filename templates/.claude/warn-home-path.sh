#!/bin/bash
#
# PostToolUse hook: tells Claude when an edit adds the full path of the home folder,
# because that path only works on machines with the same username and OS.
# On exit 2 Claude sees stderr. The edit stays, since some files need a full path.

set -euo pipefail

INPUT=$(cat)

FILE=$(jq -r '.tool_input.file_path // empty' <<< "$INPUT")
[[ -n "$FILE" ]] || exit 0

# Only files that git would share. Fails for an ignored file or outside a repo.
status=0
git -C "$(dirname "$FILE")" check-ignore -q "$FILE" 2> /dev/null || status=$?
[[ $status == 1 ]] || exit 0

# Compares with the old text, so a path that was already there is not reported again
# A container can have a home folder that isn't named after the user
ADDED=$(jq -r --arg home "$HOME" --arg user "$(id -un)" '
  ($home | split("/") | last) as $name
  | ([$home, ("/Users/", "/home/") + ($name, $user)] | unique
    | map(gsub("(?<c>[^\\w/])"; "\\\(.c)")) | join("|")) as $paths
  | def found: [strings | match("(\($paths))(?![\\w.-])"; "g").string];
    ((.tool_input.content // .tool_input.new_string) | found) as $new
  | ((.tool_input.old_string // .tool_response.originalFile?) | found) as $old
  | if ($new | length) > ($old | length) then $new[0] else empty end
' <<< "$INPUT")
[[ -n "$ADDED" ]] || exit 0

echo "$FILE: this edit adds $ADDED, which only exists on some machines. Use \$HOME, ~ or a path relative to the project if the file supports it. Leave it if the file needs a full path, such as a LaunchAgent." >&2
exit 2
