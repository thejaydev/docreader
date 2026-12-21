# Git Workflow

## Safety
- Never commit or push unless explicitly asked.
- Never force-push to `main` and never skip hooks (`--no-verify`).
- Stage specific files by name. Avoid `git add -A`.

## Branches and Commits
- Branch names: `feat/<short-name>`, `fix/<short-name>`, `chore/<short-name>`.
- Use Conventional Commits: `<type>: <summary>` with types `feat`, `fix`, `docs`, `refactor`, `test`, `chore`. Example: `feat: add ability to delete user profile`.
- Write the summary in imperative mood, under 72 characters. Use the body to explain why.
- One logical change per commit. Don't mix refactors with behavior changes.

## Hooks and PRs
- Run lint, format, and tests in pre-commit or pre-push hooks. Fix failures instead of bypassing them.
- PRs need a summary and a test plan.
