import fs from 'node:fs/promises'
import path from 'node:path'

/** Files (and symlinks) under dir, as sorted relative paths. */
export async function listFiles(dir) {
  const entries = await fs.readdir(dir, { recursive: true, withFileTypes: true })
  return entries
    .filter((entry) => !entry.isDirectory())
    .map((entry) => path.relative(dir, path.join(entry.parentPath ?? entry.path, entry.name)))
    .sort()
}

/** lstat, or null when there is nothing there. Sees dangling links. */
export const lstat = (file) => fs.lstat(file).catch(orNull)
export const readIfExists = (file) => fs.readFile(file).catch(orNull)

const orNull = (err) => {
  if (err.code === 'ENOENT') return null
  throw err
}

/** Moves file aside under a name no earlier backup can have. Returns that name. */
export async function backup(file) {
  const stamp = new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').slice(0, 15)
  let dest = `${file}.${stamp}.bak`
  for (let n = 1; await lstat(dest); n++) dest = `${file}.${stamp}-${n}.bak`
  await fs.rename(file, dest)
  return dest
}

/** Writes beside the target and renames, so a crash never leaves half a file. */
export async function writeAtomic(file, content) {
  await fs.mkdir(path.dirname(file), { recursive: true })
  const mode = (await lstat(file))?.mode ?? 0o644
  const tmp = `${file}.${process.pid}.tmp`
  await fs.writeFile(tmp, content, { mode })
  await fs.rename(tmp, file)
}

/**
 * Drops the files config.mjs reserves for the other OS. A rule ending in / covers
 * a directory; anything else is an exact path.
 */
export function forPlatform(files, only, platform) {
  const matches = (rule, file) => (rule.endsWith('/') ? file.startsWith(rule) : file === rule)
  return files.filter((file) =>
    Object.entries(only).every(([os, rules]) => os === platform || !rules.some((rule) => matches(rule, file))),
  )
}
