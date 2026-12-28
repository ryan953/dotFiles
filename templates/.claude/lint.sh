#!/bin/bash
#
# PostToolUse hook script for auto-linting changed files
# Tries linting strategies in order:
# 1. prek (if .venv/bin/prek exists)
# 2. pre-commit (if .pre-commit-config.yaml exists and pre-commit is available)
# 3. oxlint/oxfmt/eslint/prettier via package.json (using pnpm, yarn, or npm)
#
# Claude sees a hook's output only when it is on stderr and the hook exits 2. So
# errors that the linters can't fix go there, and everything else stays quiet.
#

set -euo pipefail

# Read hook input from stdin
INPUT=$(cat)

# Extract file path from tool_input
FILE_PATH=$(echo "$INPUT" | jq -r '.tool_input.file_path // .tool_input.path // empty')

SKIP_EXTENSIONS='\.md$|\.txt$|\.json$|\.yaml$|\.yml$|\.lock$|\.svg$|\.png$|\.jpg$|\.gif$|\.ico$'

should_skip_file() {
  local f="$1"
  [[ ! -f "$f" ]] && return 0
  echo "$f" | grep -qE "$SKIP_EXTENSIONS" && return 0
  return 1
}

# Build FILE_LIST from explicit path or git state
FILE_LIST=()

if [[ -n "$FILE_PATH" ]]; then
  if should_skip_file "$FILE_PATH"; then
    exit 0
  fi
  FILE_LIST=("$FILE_PATH")
else
  # No file provided — discover from git state
  RAW_FILES=()

  # 1. Staged files
  while IFS= read -r f; do
    [[ -n "$f" ]] && RAW_FILES+=("$f")
  done < <(git diff --cached --name-only --diff-filter=d 2>/dev/null)

  # 2. Unstaged modified files (fallback)
  if [[ ${#RAW_FILES[@]} -eq 0 ]]; then
    while IFS= read -r f; do
      [[ -n "$f" ]] && RAW_FILES+=("$f")
    done < <(git diff --name-only --diff-filter=d 2>/dev/null)
  fi

  # 3. Most recent commit (fallback)
  if [[ ${#RAW_FILES[@]} -eq 0 ]]; then
    while IFS= read -r f; do
      [[ -n "$f" ]] && RAW_FILES+=("$f")
    done < <(git diff --name-only --diff-filter=d HEAD~1 HEAD 2>/dev/null)
  fi

  for f in "${RAW_FILES[@]}"; do
    should_skip_file "$f" || FILE_LIST+=("$f")
  done

  if [[ ${#FILE_LIST[@]} -eq 0 ]]; then
    exit 0
  fi
fi

# Find project root by walking up directories
find_project_root() {
  local dir="$1"
  while [[ "$dir" != "/" ]]; do
    # Check for common project root indicators
    if [[ -f "$dir/package.json" ]] || \
       [[ -f "$dir/pyproject.toml" ]] || \
       [[ -f "$dir/.pre-commit-config.yaml" ]] || \
       [[ -d "$dir/.git" ]]; then
      echo "$dir"
      return 0
    fi
    dir=$(dirname "$dir")
  done
  return 1
}

# Detect package manager from project
detect_package_manager() {
  local project_root="$1"
  
  # Check packageManager field in package.json first
  if [[ -f "$project_root/package.json" ]]; then
    local pm=$(jq -r '.packageManager // empty' "$project_root/package.json" 2>/dev/null | cut -d'@' -f1)
    if [[ -n "$pm" ]]; then
      echo "$pm"
      return 0
    fi
  fi
  
  # Check for lockfiles
  if [[ -f "$project_root/pnpm-lock.yaml" ]]; then
    echo "pnpm"
  elif [[ -f "$project_root/yarn.lock" ]]; then
    echo "yarn"
  elif [[ -f "$project_root/package-lock.json" ]]; then
    echo "npm"
  elif [[ -f "$project_root/bun.lockb" ]]; then
    echo "bun"
  else
    echo "npm"
  fi
}

# Check if one of the given files is in the directory, or in one above it
find_up() {
  local dir="$1" name
  shift
  while true; do
    for name in "$@"; do
      [[ -e "$dir/$name" ]] && return 0
    done
    [[ "$dir" == "/" ]] && return 1
    dir=$(dirname "$dir")
  done
}

# What the linters could not fix. Shown to Claude at the end.
ERRORS=""

# Run a command, and keep its output only if it fails
check() {
  local out
  out=$("$@" 2>&1 < /dev/null) || ERRORS+="$out"$'\n'
}

# Same, for commands that also fail when they fixed everything
check_twice() {
  "$@" > /dev/null 2>&1 < /dev/null || check "$@"
}

# Print the prek command, if it is installed and the project uses it
get_prek_cmd() {
  local project_root="$1"

  # Without a config prek only fails, and the JS linters would never get a turn
  find_up "$project_root" .pre-commit-config.yaml .pre-commit-config.yml prek.toml || return 1

  for venv in "$project_root/.venv" "$project_root/venv" "$project_root/.virtualenv"; do
    if [[ -x "$venv/bin/prek" ]]; then
      echo "$venv/bin/prek"
      return 0
    fi
  done

  command -v prek
}

# Print the pre-commit command, if it is installed and the project uses it
get_precommit_cmd() {
  local project_root="$1"

  [[ -f "$project_root/.pre-commit-config.yaml" ]] || return 1

  command -v pre-commit && return 0

  for venv in "$project_root/.venv" "$project_root/venv" "$project_root/.virtualenv"; do
    if [[ -x "$venv/bin/pre-commit" ]]; then
      echo "$venv/bin/pre-commit"
      return 0
    fi
  done

  return 1
}

# Check if package.json has any of the given packages
has_dep() {
  local pkg="$1" name
  shift
  for name in "$@"; do
    jq -e --arg name "$name" '.devDependencies[$name] // .dependencies[$name]' "$pkg" &>/dev/null && return 0
  done
  return 1
}

# Check if package.json has the given script
has_script() {
  jq -e --arg name "$2" '.scripts[$name]' "$1" &>/dev/null
}

# Get relative path from project root
get_relative_path() {
  local project_root="$1"
  local file_path="$2"

  # Use realpath to resolve any symlinks and get canonical paths
  local real_root=$(realpath "$project_root")
  local real_file=$(realpath "$file_path")

  # Remove project root prefix to get relative path
  echo "${real_file#$real_root/}"
}

# Run JS linters (oxlint over eslint, oxfmt over prettier) on file(s), given
# relative to the current directory
run_js_linters() {
  local pkg="package.json"
  local pm=$(detect_package_manager "$PWD")

  command -v "$pm" > /dev/null || return 0

  # npm needs -- before arguments for the script. The others pass it on to the
  # linter, which then takes --fix for a file name.
  local sep=""
  [[ "$pm" == "npm" ]] && sep="--"

  # yarn 1 drops the flags after exec. Its run also takes installed tools.
  local exec=exec
  [[ "$pm" == "yarn" || "$pm" == "bun" ]] && exec=run

  local ran_something=false

  if has_script "$pkg" lint:fix; then
    check "$pm" run lint:fix $sep "$@"
    ran_something=true
  elif has_script "$pkg" lint; then
    check "$pm" run lint $sep --fix "$@"
    ran_something=true
  fi

  if has_script "$pkg" format; then
    check "$pm" run format $sep "$@"
    ran_something=true
  fi

  [[ "$ran_something" == "true" ]] && return 0

  # Prefer oxlint over eslint when both are present
  if has_dep "$pkg" oxlint; then
    check "$pm" $exec $sep oxlint --fix "$@"
  elif has_dep "$pkg" eslint; then
    check "$pm" $exec $sep eslint --fix "$@"
  fi

  # Prefer oxfmt over prettier when both are present
  if has_dep "$pkg" oxfmt; then
    check "$pm" $exec $sep oxfmt --write "$@"
  elif has_dep "$pkg" prettier; then
    check "$pm" $exec $sep prettier --write "$@"
  fi
}

# Main execution
main() {
  local project_root cmd f
  project_root=$(find_project_root "$(dirname "${FILE_LIST[0]}")") || exit 0

  local rel_paths=()
  for f in "${FILE_LIST[@]}"; do
    rel_paths+=("$(get_relative_path "$project_root" "$f")")
  done

  cd "$project_root"

  if cmd=$(get_prek_cmd "$PWD") || cmd=$(get_precommit_cmd "$PWD"); then
    check_twice "$cmd" run --files "${rel_paths[@]}"
  elif [[ -f package.json ]] && find_up "$PWD" node_modules .pnp.cjs; then
    # Before an install every linter fails, and that says nothing about the edit
    run_js_linters "${rel_paths[@]}"
  fi

  [[ -n "$ERRORS" ]] || exit 0

  # A linter that checks the whole project can print a lot
  printf 'The linters could not fix these errors. Fix the ones your edit caused.\n%s\n' "$(tail -n 100 <<< "$ERRORS")" >&2
  exit 2
}

main
