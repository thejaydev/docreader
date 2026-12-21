# Architecture

## Dependencies
- Dependencies between modules go one way. Never create circular imports.
- Depend on abstractions at boundaries (file access, network, parsers) so they can be swapped in tests.
- Pass dependencies in as arguments or constructor parameters instead of creating them inside a module.
- Keep modules independent. A change in one should rarely force changes in others.
- Don't reach into another module's internals; use its public interface.

## Project Organization
- Group files by purpose (for example parsers, services, api, utils), and keep related code together.
- Follow the existing structure and naming when adding files. Don't create new top-level directories without a clear reason.
- Name files after what they contain. Avoid catch-all names like `helpers` or `misc`.
- Place tests next to the code they cover or in a mirrored `tests/` tree, whichever the project already uses.
- When a directory or file grows unfocused, split it by responsibility.
- Update `CLAUDE.md` when the structure changes.
