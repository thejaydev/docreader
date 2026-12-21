#!/usr/bin/env bash
# PreToolUse (Bash, only for `git commit`): a headless Claude agent runs the built-in
# security-review skill on the staged changes. Exit 2 blocks the commit when issues are found.
# Skip once with DOCREADER_SKIP_SECURITY_REVIEW=1.

# The nested review session loads the same hooks; this stops it from recursing.
[ -n "$DOCREADER_SECURITY_REVIEW" ] && exit 0
[ -n "$DOCREADER_SKIP_SECURITY_REVIEW" ] && exit 0

command -v claude >/dev/null 2>&1 || exit 0
cd "${CLAUDE_PROJECT_DIR:-$PWD}" || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
git diff --cached --quiet && exit 0

prompt='Run the security-review skill on the staged changes (git diff --cached). Look for injection, XSS and unsafe Markdown or document rendering, path traversal, missing authorization, hardcoded secrets, insecure crypto, and vulnerable dependencies. Report only high-confidence issues, each with file, line, severity, and a fix. If the skill cannot load (for example the repo has no origin/HEAD), review the staged diff directly instead. Do not modify any files. End your reply with exactly one final line: "SECURITY_VERDICT: PASS" if there are no high or medium severity issues, otherwise "SECURITY_VERDICT: FAIL".'

out="$(DOCREADER_SECURITY_REVIEW=1 timeout 540 claude -p "$prompt" \
  --allowedTools "Read" "Grep" "Glob" "Skill" "Bash(git diff:*)" "Bash(git status:*)" "Bash(git log:*)" \
  --permission-mode dontAsk \
  --no-session-persistence 2>&1)"

verdict="$(grep -E '^SECURITY_VERDICT: (PASS|FAIL)' <<<"$out" | tail -n 1)"

case "$verdict" in
  *PASS) exit 0 ;;
  *FAIL)
    { echo "Security review found issues in the staged changes. Fix them, re-stage, and commit again:"; echo "$out" | tail -n 80; } >&2
    exit 2 ;;
  *)
    jq -nc '{systemMessage: "Security review did not finish (timeout or error); commit was not blocked."}'
    exit 0 ;;
esac
