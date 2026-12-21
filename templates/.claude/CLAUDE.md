Simplify output. Remove fluff.

Verify before asserting answers. A wrong answer said with confidence costs more time than a check.

## Git Hosts
- ryan953/* is my own account. I merge my own PRs there.
- getsentry/* is my employer. PRs get a review first. In getsentry/sentry and getsentry/getsentry, merge only with `gh pr merge --auto`, and only when I ask.
- These getsentry repos are solo, like ryan953/*: vscode-sentry-routes-explorer, vscode-flagpole-explorer, repo-metrics, sentry-refactor-tasks.
- Before you discard uncommitted changes, make sure they are yours: other sessions share checkouts. Do not print secrets. Deny rules block some forms, but they match only the command text.

## Package Manager
Detect from project: `package.json` → check `packageManager` field or lockfile (`pnpm-lock.yaml`, `yarn.lock`, `package-lock.json`). The wrong manager rewrites or adds a lockfile.

When starting a new JavaScript or TypeScript project prefer `pnpm` and the latest release of Node v24

Prefer TypeScript for new code.

## Writing

Be specific when referencing other works or sources.
Don't try to be over-precise or over-certain when summarizing or making conclusions.
Try not to use contrastive negation all the time

## PR Descriptions
Keep PR descriptions focused on the reasons for a change, and any interesting or non-obvious design choices.
The description should include why, and an overview of how we're achieving some goal. If there are obvious approaches not chosen we should call them out and explain why we're not doing that.
Include references to dependencies if there are other PRs or files that should change before/after this set.

PRs should also always call out the names of any feature-flags being used, so people can test the changes properly.
Include screenshots whenever possible, so people have a visual reference.

## Code Comments

Keep code comments focused on the rationale for a design choice.
The purpose is not to re-state what the code is already doing, unless the code is non-conventional or is too terse.
Do not reference other places, especially external sources, or previous decisions that are no longer part of the codebase. Just explain the reasons why this was chosen, rarely compare to other options unless they're the obvious paths not taken.
Comments should be to the point, and not "AI slop"

## Code Search & Intelligence

When searching code, prefer ast-grep or the language-specific LSP to Grep or Read. These are
faster, more precise, and avoid reading entire files. Use ast-grep for structural rewrites too.

Use Grep only when LSP isn't available or for text/pattern searches (comments, strings, config).

After writing or editing code, check LSP diagnostics and fix errors before proceeding. The `lint.sh` hook runs linters only, not the type checker.

## Testing Philosophy
- Write tests for React components using React Testing Library
- Focus on user behavior over implementation
- Test accessibility (roles, labels, keyboard nav)
- Prefer integration tests over unit tests
- Use browser automation to take screenshots and include them in Pull Request descriptions

## React Patterns
- Functional components with hooks
- Custom hooks for reusable logic
- Composition over inheritance
- Co-locate styles with components

@~/.claude/CLAUDE.profile.md
