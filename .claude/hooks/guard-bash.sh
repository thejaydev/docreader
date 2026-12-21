#!/usr/bin/env bash
# PreToolUse (Bash): block destructive commands and enforce git-workflow.md rules.
# Exit 2 blocks the command and returns stderr to Claude.

cmd="$(jq -r '.tool_input.command // empty')"
[ -z "$cmd" ] && exit 0

block() {
  echo "Blocked: $1" >&2
  exit 2
}

# Recursive force delete
if grep -Eq '(^|[;&|[:space:]])rm[[:space:]]+(-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|--recursive[[:space:]]+--force|--force[[:space:]]+--recursive)\b' <<<"$cmd"; then
  block "'rm -rf' is destructive. Ask the user before deleting recursively."
fi

if grep -Eq '(^|[;&|[:space:]])git[[:space:]]' <<<"$cmd"; then
  # Force push
  if grep -Eq 'git[[:space:]]+push\b.*([[:space:]]--force|[[:space:]]-f\b|[[:space:]]\+[^[:space:]]+)' <<<"$cmd"; then
    block "force-push is not allowed (git-workflow.md). Ask the user to run it."
  fi
  # Skipping hooks or signing
  if grep -Eq 'git[[:space:]]+(commit|push|merge|rebase|am)\b.*(--no-verify|--no-gpg-sign)' <<<"$cmd"; then
    block "never skip hooks or signing (--no-verify, --no-gpg-sign). Fix the underlying failure."
  fi
  # Blanket staging
  if grep -Eq 'git[[:space:]]+add[[:space:]]+(-A|--all|\.)([[:space:]]|$)' <<<"$cmd"; then
    block "stage specific files by name instead of 'git add -A' or 'git add .' (git-workflow.md)."
  fi
  # Conventional Commits
  if grep -Eq 'git[[:space:]]+commit\b' <<<"$cmd" && grep -Eq '(^|[[:space:]])(-[a-zA-Z]*m|--message)([[:space:]=]|$)' <<<"$cmd"; then
    if ! grep -Eq '(feat|fix|docs|refactor|test|chore|perf|build|ci|style|revert)(\([^)]+\))?!?: [^[:space:]]' <<<"$cmd"; then
      block "commit message must follow Conventional Commits, e.g. 'feat: add document search' (git-workflow.md)."
    fi
  fi
fi

exit 0
