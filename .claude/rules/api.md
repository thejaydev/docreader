# API

## Design
- Use one standard response shape, one standard error shape, and one standard pagination method across all endpoints.
- Return meaningful HTTP status codes and error messages. Never expose stack traces or internals to clients.
- Keep endpoint handlers thin: validate input, call a use case, map the result to a response.

## Validation
- Validate every request body, query, and path parameter at the API boundary. Follow the validation order in `security.md`.
- Use request DTOs or schemas to define and validate input shapes.

## Versioning
- Don't change the behavior of a published endpoint in a breaking way. Add a new version instead (for example `/v2/users`).
- Keep the old version running until clients migrate.
- Use semantic versioning for packages and libraries.

## Documentation
- Document every endpoint with OpenAPI (or the GraphQL schema): description, request and response examples, and possible errors.
- Update the API docs in the same change that modifies the endpoint.
- Keep `README.md` current: what the app does, how to set it up, and available commands.
