#!/usr/bin/env bash
# PostToolUse (Write|Edit): format and lint the edited file with the project's own tools.
# Does nothing when no tool is installed. Exit 2 returns remaining lint errors to Claude.

input="$(cat)"
file="$(jq -r '.tool_response.filePath // .tool_input.file_path // empty' <<<"$input")"
session="$(jq -r '.session_id // "none"' <<<"$input")"

[ -z "$file" ] || [ ! -f "$file" ] && exit 0

root="${CLAUDE_PROJECT_DIR:-$PWD}"
cd "$root" || exit 0

ext="${file##*.}"
bin="$root/node_modules/.bin"
status=0
touched_source=0

case "$ext" in
  ts|tsx|js|jsx|mjs|cjs|json|css|scss|html|md|mdx|yml|yaml)
    if [ -f "$root/biome.json" ] || [ -f "$root/biome.jsonc" ]; then
      if [ -x "$bin/biome" ]; then
        out="$("$bin/biome" check --write "$file" 2>&1)" || { echo "$out" >&2; status=2; }
      fi
    else
      [ -x "$bin/prettier" ] && "$bin/prettier" --write --log-level warn "$file" >/dev/null 2>&1
      case "$ext" in
        ts|tsx|js|jsx|mjs|cjs)
          if [ -x "$bin/eslint" ]; then
            out="$("$bin/eslint" --fix "$file" 2>&1)" || { echo "$out" >&2; status=2; }
          fi ;;
      esac
    fi
    case "$ext" in ts|tsx|js|jsx|mjs|cjs) touched_source=1 ;; esac
    ;;
  py)
    ruff_bin="$(command -v ruff || true)"
    [ -z "$ruff_bin" ] && [ -x "$root/.venv/bin/ruff" ] && ruff_bin="$root/.venv/bin/ruff"
    if [ -n "$ruff_bin" ]; then
      "$ruff_bin" format "$file" >/dev/null 2>&1
      out="$("$ruff_bin" check --fix "$file" 2>&1)" || { echo "$out" >&2; status=2; }
    fi
    touched_source=1
    ;;
esac

# Tell the Stop hook that source changed and tests should run.
[ "$touched_source" = 1 ] && touch "${TMPDIR:-/tmp}/docreader-claude-dirty-$session"

exit $status
