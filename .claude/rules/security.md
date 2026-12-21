# Security

## Secrets
- Never commit secrets, keys, tokens, or `.env` files. Commit a `.env.example` with dummy values and keep `.env` in `.gitignore`.
- Read secrets from environment variables or a secret manager, never from source code.
- Never put sensitive data in URLs, query strings, auth tokens, or logs.

## Input Validation
- Validate all external input (requests, uploaded documents, file contents) before using it.
- Validate in this order, cheapest first:
  1. Existence: not null or empty
  2. Size: within a limit
  3. Lexical: allowed characters and encoding
  4. Syntax: correct format
  5. Semantics: makes sense against system state (for example the ID exists in the database)
- Treat uploaded and opened documents as untrusted: enforce size limits, validate file type, never execute embedded content.
- Sanitize document content before rendering it as HTML.
- Resolve and validate file paths to prevent path traversal.
- Never build shell commands or SQL from user input. Use argument arrays and parameterized queries.

## Access and Crypto
- Give each service, user, and database account only the permissions it needs (least privilege). A read-only path gets read-only access.
- Use TLS for all network traffic.
- Use secure algorithms only: SHA-256 or stronger, AES-128 or stronger, RSA 2048 or larger. Never use MD5 or SHA1.
- Encrypt sensitive data at rest.

## Abuse Protection
- Apply rate limiting to all API endpoints.
- Rate-limit login attempts and lock the account for a period after repeated failures.

## Dependencies
- Review new dependencies before adding them and prefer well-maintained packages.
- Pin versions and keep them updated. Check for known vulnerabilities regularly.
