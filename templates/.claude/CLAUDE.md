Keep replies short: lead with the answer, and leave out filler.

Check claims against the code, docs or command output before you state them. Say what you couldn't check.

Build only what the task needs. Before you add a fallback, a setting or a check, see whether something already covers it, and whether the case can really happen.

Don't hard-code machine-specific paths such as `/Users/<name>` in code, config or docs. Use `$HOME`, `~` or a path relative to the project, so they work on every machine.

Keep instruction files such as `CLAUDE.md` and skills short. Leave out what Claude already knows or a tool already does.

## Git Hosts

- `ryan953/*` is my own account. I merge my own PRs there.
- `getsentry/*` is my employer. PRs get a review first. In `getsentry/sentry` and `getsentry/getsentry`, merge only with `gh pr merge --auto`, and only when I ask.
- These getsentry repos are solo, like `ryan953/*`: `vscode-sentry-routes-explorer`, `vscode-flagpole-explorer`, `repo-metrics`, `sentry-refactor-tasks`.
- Before you discard uncommitted changes, make sure they are yours: other sessions share checkouts.
- Don't print secrets.

## Package Manager

Use the one the project already uses: the `packageManager` field in `package.json`, or the lockfile. The wrong one rewrites the lockfile or adds a second.

For a new JavaScript project, use `pnpm` and the latest stable Node.

## Writing

- Name the exact work or source you refer to.
- Don't sound more precise or certain than the evidence allows, above all in summaries and conclusions.
- Use contrastive negation ("not X, but Y") rarely.

## PRs

- Open a separate PR for each independent change. The steps of one feature can share a PR.
- Commit and push as you go, but open PRs as drafts, so I can review them first.
- In the description, say why the change is needed, and give an overview of how it gets there.
- Explain design choices that aren't obvious. If an obvious approach wasn't chosen, say why.
- Describe each PR as an independent change against the base branch, even when it was split out of a larger PR. The smaller one is what gets reviewed, and it is often better scoped.
- Mention other PRs or files only when they must change before or after this one.
- Name any feature flags, so people can test the change.
- For visual changes, include screenshots. Take them with `agent-browser` where it is installed.

## Code Comments

- Explain why the code is this way. Say what it does only when it is unconventional or too terse to follow.
- Describe the code as it is now. Leave out external sources and past decisions that are no longer in the code, because readers can't see them.
- Compare with another option only when it is the obvious path not taken.
- Keep them to the point, with no "AI slop".

## Code Search

Prefer the LSP or `ast-grep` for finding and rewriting code: they match structure, and save reading whole files. Use Grep for text such as comments, strings and config, or when no LSP is available.

## Tests and React

- Write both unit and integration tests where possible. Unit tests suit complex logic with interesting inputs and outputs. Integration tests suit modules working together, and stay stable when the code inside them changes.
- Make sure CI runs the tests you add.
- Test components with React Testing Library: what the user sees and does, including accessibility: roles, labels and keyboard navigation.
- Prefer composition and custom hooks for shared logic. Keep styles next to their component.
