Keep replies short: lead with the answer, and leave out filler.

Check claims against the code, docs or command output before you state them. Say what you couldn't check.

## Package Manager

Use the one the project already uses: the `packageManager` field in `package.json`, or the lockfile. The wrong one rewrites the lockfile or adds a second.

For a new JavaScript project, use TypeScript 7, `pnpm` and the latest stable Node. In an existing one, keep the versions it pins.

## Writing

- Name the exact work or source you refer to.
- Don't sound more precise or certain than the evidence allows, above all in summaries and conclusions.
- Use contrastive negation ("not X, but Y") rarely.

## PR Descriptions

- Say why the change is needed, and give an overview of how it gets there.
- Explain design choices that aren't obvious. If an obvious approach wasn't chosen, say why.
- Describe each PR as an independent change against the base branch, even when it was split out of a larger PR. The smaller one is what gets reviewed, and it is often better scoped.
- Mention other PRs or files only when they must change before or after this one.
- Name any feature flags, so people can test the change.
- For visual changes, include screenshots. Take them with browser automation.

## Code Comments

- Explain why the code is this way. Say what it does only when it is unconventional or too terse to follow.
- Describe the code as it is now. Leave out external sources and past decisions that are no longer in the code, because readers can't see them.
- Compare with another option only when it is the obvious path not taken.
- Keep them to the point, with no "AI slop".

## Code Search

Prefer the LSP or `ast-grep` for finding and rewriting code: they match structure, and save reading whole files. Use Grep for text such as comments, strings and config, or when no LSP is available.

## Tests and React

- Write both unit and integration tests where possible. Unit tests suit complex logic with interesting inputs and outputs. Integration tests suit modules working together, and stay stable when the code inside them changes.
- Test components with React Testing Library: what the user sees and does, including accessibility: roles, labels and keyboard navigation.
- Prefer composition and custom hooks for shared logic. Keep styles next to their component.
