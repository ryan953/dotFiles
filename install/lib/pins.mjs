// Ways to write down a pinned version. See the note in ../config.mjs before
// changing how these are called.

const repo = (name) => ({ repo: name, name: name.split('/')[1], url: `https://github.com/${name}.git` })

/** A GitHub release. */
export const github = (name, tag) => ({ ...repo(name), ref: tag, tag, version: tag.replace(/^v/, '') })

/** A commit, for repos without releases. Renovate follows `branch`. */
export const git = (name, branch, commit) => ({ ...repo(name), ref: commit, branch })

/** An npm package, as the spec npm and npx take. */
export const npm = (name, version) => `${name}@${version}`

export const releaseUrl = ({ repo, tag }, file) =>
  `https://github.com/${repo}/releases/download/${tag}/${file.replaceAll('{tag}', tag)}`
