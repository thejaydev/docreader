#!/usr/bin/env bash
# PreToolUse (Write|Edit): block writes to secret files and secrets in content.
# Exit 2 blocks the edit and returns stderr to Claude.

input="$(cat)"
file="$(jq -r '.tool_input.file_path // empty' <<<"$input")"
content="$(jq -r '(.tool_input.content // .tool_input.new_string // empty)' <<<"$input")"

block() {
  echo "Blocked: $1" >&2
  exit 2
}

base="$(basename "$file")"

case "$base" in
  .env.example|.env.sample|.env.template) ;;
  .env|.env.*|*.pem|*.key|*.p12|*.pfx|id_rsa|id_rsa.*|id_ed25519|id_ed25519.*|credentials.json|secrets.json|secrets.yml|secrets.yaml)
    block "'$base' is a secrets file. Never write secrets from here; use .env.example with dummy values (security.md)." ;;
esac

case "$file" in
  */.git/*) block "do not edit files inside .git/." ;;
esac

if [ -n "$content" ]; then
  if grep -Eq -- '-----BEGIN [A-Z ]*PRIVATE KEY-----' <<<"$content"; then
    block "content contains a private key. Never commit secrets (security.md)."
  fi
  if grep -Eq 'AKIA[0-9A-Z]{16}' <<<"$content"; then
    block "content looks like an AWS access key. Use environment variables instead (security.md)."
  fi
fi

exit 0
