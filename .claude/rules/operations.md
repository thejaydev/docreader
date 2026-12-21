# Operations

## Configuration
- Put all configurable values in config files. Don't hardcode literals such as URLs, limits, and timeouts in code.
- Split config by area (database, API, jobs) and group it in sections.
- Read secrets and environment-specific values from environment variables.
- Fail at startup with a clear error if a required variable is missing or invalid.

## Logging
- Use a mature logger, not `print` or `console.log`.
- Write logs to stdout as structured JSON. Don't write to files or cloud services from the app.
- One log line per event. Include timestamp, level, message, and context such as user ID, entity ID, and correlation ID.
- Use levels consistently: `debug` for development detail, `info` for meaningful production events, `warn` and `error` for unwanted behavior.
- Pass a correlation ID through every request and include it in all related logs.
- Never log passwords, tokens, personal data, or document contents.

## Monitoring
- Provide a health check endpoint.
- Track error rate, response time, CPU, memory, and storage usage.
- Add tracing or timing around slow or external operations (network calls, database queries, document parsing).

## Graceful Shutdown
- On a termination signal: stop accepting new requests, wait for in-flight requests to finish, close database and network connections, then exit.

## Setup and Deployment
- Make setup possible with one or a few commands (scripts, Makefile, or docker-compose). Document them in `README.md`.
- Automate deployment with CI/CD. Run lint, tests, and vulnerability checks in the pipeline and stop the deploy if any fail.
- Prefer deployments that can roll back quickly (for example blue-green).
