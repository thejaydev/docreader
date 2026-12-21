# Code Style

## Naming
- Name things by purpose: `calculateUserDiscount(user)`, not `calc(d)`.
- Never use generic names (`temp`, `data`, `obj`) or unclear abbreviations.
- Follow the language's convention (camelCase, PascalCase, snake_case) consistently.

## Structure
- One responsibility per function, class, and module. Keep data logic and side effects (email, payments) in separate units.
- Keep functions short. Use early returns instead of deep nesting.
- Split long functions into named helpers so the top-level function reads as a sequence of steps.
- Follow DRY: each piece of knowledge or business rule lives in one place. Never copy and paste logic; extract it into a shared function.
- Extract only when the copies change for the same reason. Don't merge code that merely looks similar.
- Prefer composition over inheritance.
- Don't add abstractions, config options, or handling for hypothetical cases.
- Remove dead code, commented-out code, and unused imports.

## Errors and Logging
- Never swallow exceptions. Handle them where the code can act on them, otherwise let them propagate.
- Error and log messages state what failed and the relevant ID.
- Use structured logging with levels. Never log document contents or secrets.
- Validate input only at system boundaries (user input, external APIs, file parsing).
- Define custom error classes for distinct failure types (for example `DocumentNotFoundError`, `UnsupportedFileTypeError`). Catch and handle them by type, not by message text.

## Return Values
- Give every function one clear, typed return type. Never return different types from different branches.
- Avoid returning `null` or `undefined` to signal failure. Throw a specific error, or return an explicit result or optional type.
- Use the same verb for the same kind of action across the codebase (`get_users`, `get_documents`, not `fetchDocuments`).

## Comments and Docs
- Default to no comments. Comment only the WHY: hidden constraints, workarounds, surprising behavior.
- Never comment WHAT the code does.
- Give public functions and API endpoints a one-line docstring.

## Types
- Prefer statically typed code. Enable strict type checking.
- Never use an untyped escape hatch (`any` in TypeScript, for example). Define a real type.
- Name complex conditions and magic values with descriptive variables or constants.

## Formatting and Linting
- Follow the project's formatter and linter. Fix warnings; don't silence them.
- Keep lint rules strict. Do not weaken them to make code pass.
