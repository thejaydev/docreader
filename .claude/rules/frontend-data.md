---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
---

# Frontend: API and Async Behavior

## API Client
- Centralize the API base URL, transport config, error normalization, response parsing, and request cancellation in one shared client. Never scatter URLs or fetch boilerplate through components.
- Generate or maintain request and response types from the backend OpenAPI spec when available.
- Keep server field names at the transport boundary. Map to view models only when it clearly helps.
- Check the HTTP status and validate the response schema before using the data.
- Never interpolate unvalidated values into request paths.
- Never treat CORS as authorization. The server authorizes every protected resource.

## UI States
- Represent each of these where meaningful: initial loading, refreshing, empty, success, error, disconnected, partial result.
- Never show an empty screen while loading. Never show a failed request as "no results".
- Show distinct messages for validation errors, service unavailable, unauthorized, timeout, and unexpected failures.

## Requests and Mutations
- Cancel requests where supported, and ignore late responses for obsolete IDs or filters. Data from document A must never appear after switching to document B.
- Prevent duplicate submissions (disable the control or use an in-flight guard).
- Keep user input after a recoverable failure. Handle conflicts and stale data explicitly.
- Include every relevant parameter in query keys. After a mutation, invalidate or refetch the affected records.
- Retry only transient errors, with bounded backoff. Never auto-retry bad requests, authorization failures, or mutations that could create duplicates.
- Debounce expensive search input, paginate large datasets on the server, and run independent requests in parallel to avoid waterfalls.
