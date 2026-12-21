#!/usr/bin/env bash
# Stop: run the type check and test suite if source files changed this session.
# Exit 2 keeps Claude working and returns the failing output. Does nothing when no setup exists.

input="$(cat)"
session="$(jq -r '.session_id // "none"' <<<"$input")"
already_blocked="$(jq -r '.stop_hook_active // false' <<<"$input")"
marker="${TMPDIR:-/tmp}/docreader-claude-dirty-$session"

# Avoid an endless loop: if Claude is already continuing because of this hook, let it stop.
[ "$already_blocked" = "true" ] && exit 0
[ -f "$marker" ] || exit 0

root="${CLAUDE_PROJECT_DIR:-$PWD}"
cd "$root" || exit 0

ran=0
failed=0
report=""

run_check() {
  local name="$1"; shift
  ran=1
  local out
  if ! out="$("$@" 2>&1)"; then
    failed=1
    report+=$'\n'"== $name failed: $* =="$'\n'"$(tail -n 40 <<<"$out")"$'\n'
  fi
}

if [ -f tsconfig.json ] && [ -x node_modules/.bin/tsc ]; then
  run_check "type check" node_modules/.bin/tsc --noEmit
fi

cmd=()
if [ -f package.json ] && jq -e '.scripts.test and (.scripts.test | test("no test specified") | not)' package.json >/dev/null 2>&1; then
  if [ -f pnpm-lock.yaml ]; then cmd=(pnpm test)
  elif [ -f yarn.lock ]; then cmd=(yarn test)
  elif [ -f bun.lockb ] || [ -f bun.lock ]; then cmd=(bun run test)
  else cmd=(npm test --silent)
  fi
elif [ -f pytest.ini ] || [ -f conftest.py ] || [ -d tests ] || grep -qs '\[tool.pytest' pyproject.toml 2>/dev/null; then
  if [ -x .venv/bin/python ]; then cmd=(.venv/bin/python -m pytest -q)
  elif command -v pytest >/dev/null 2>&1; then cmd=(pytest -q)
  fi
fi

[ "${#cmd[@]}" -gt 0 ] && run_check "tests" "${cmd[@]}"

[ "$ran" -eq 0 ] && exit 0

if [ "$failed" -eq 1 ]; then
  { echo "Checks failed. Fix them before finishing:"; echo "$report"; } >&2
  exit 2
fi

rm -f "$marker"
exit 0
