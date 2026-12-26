#!/bin/bash
#
# PreToolUse hook: stops an install with a different package manager from the one the
# project uses, because it rewrites the lockfile or adds a second one.
# On exit 2 the command doesn't run, and Claude sees stderr as the reason.

set -euo pipefail

INPUT=$(cat)
[[ "$INPUT" =~ (npm|yarn|bun)[^a-zA-Z] ]] || exit 0

source "$(dirname "$0")/hook-commands.sh"

# Prints the package managers of the nearest project: the declared one, or one for each lockfile
project_managers() {
  local dir="$1" declared
  while true; do
    if [[ -f "$dir/package.json" ]]; then
      declared=$(jq -r '(.packageManager // .devEngines.packageManager.name)? // empty | strings' "$dir/package.json" 2> /dev/null || true)
      if [[ -n "$declared" ]]; then
        echo "${declared%%@*}"
        return
      fi
    fi
    {
      [[ ! -f "$dir/pnpm-lock.yaml" ]] || echo pnpm
      [[ ! -f "$dir/yarn.lock" ]] || echo yarn
      [[ ! -f "$dir/package-lock.json" && ! -f "$dir/npm-shrinkwrap.json" ]] || echo npm
      [[ ! -f "$dir/bun.lock" && ! -f "$dir/bun.lockb" ]] || echo bun
    } | grep . && return
    # A project ends at its git root
    [[ -e "$dir/.git" || "$dir" == "$HOME" || "$dir" != */* || "$dir" == / ]] && return
    dir=$(dirname "$dir")
  done
}

# Prints where `cd $2` goes from $1, or nothing if only the shell can tell
resolve() {
  local path="$2"
  path="${path/#\~/$HOME}"
  path="${path/#\$HOME/$HOME}"
  [[ "$path" == /* ]] || path="${1:+$1/$path}"
  [[ "$path" == *'$'* ]] || (cd "$path" 2> /dev/null && pwd) || true
}

DIR=$(jq -r '.cwd' <<< "$INPUT")

while read -r -a words; do
  [[ "${words[0]}" != corepack ]] || words=("${words[@]:1}")
  tool="${words[0]:-}"
  if [[ "$tool" == cd || "$tool" == pushd ]]; then
    DIR=$(resolve "$DIR" "${words[1]:-~}")
    continue
  fi
  [[ "$tool" =~ ^(npm|pnpm|yarn|bun)$ ]] || continue

  dir="$DIR"
  verb=""
  i=1
  while ((i < ${#words[@]})); do
    word="${words[i]}"
    case "$word" in
      -g | --global | --location=global | --help | --version | -v) continue 2 ;;
      -C | --prefix | --dir | --cwd) i=$((i + 1)) && dir=$(resolve "$DIR" "${words[i]:-}") ;;
      --prefix=* | --dir=* | --cwd=*) dir=$(resolve "$DIR" "${word#*=}") ;;
      -*) ;;
      *) verb="${verb:-$word}" ;;
    esac
    i=$((i + 1))
  done

  # The subcommands that write a lockfile. `yarn` alone installs.
  case "$tool $verb" in
    "yarn " | *" "install | *" "add | *" "remove | *" "rm | *" "update | *" "up | *" "upgrade | *" "dedupe) ;;
    *npm" "i | *npm" "uninstall | *npm" "un | bun" "i | bun" "a | npm" "ci | npm" "clean-install) ;;
    *) continue ;;
  esac

  [[ -n "$dir" ]] || continue
  managers=$(project_managers "$dir")
  if [[ -n "$managers" ]] && ! grep -qx "$tool" <<< "$managers"; then
    echo "This project uses ${managers//$'\n'/ or }, not $tool. Run the same step with ${managers%%$'\n'*}. If the user asked to switch package managers, set \`packageManager\` in package.json first." >&2
    exit 2
  fi
done < <(hook_commands "$INPUT")
