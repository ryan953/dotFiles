import fs from 'node:fs/promises'
import path from 'node:path'
import { backup, lstat } from './files.mjs'

/**
 * What is at dest, compared with the repo file it should link to:
 *
 *   linked    already right (also when a parent directory is the link)
 *   missing   nothing there
 *   stale     a dangling link, safe to replace
 *   same      a regular file with the repo's content, safe to replace
 *   conflict  anything else. Never touched without being told to
 */
export async function inspect(source, dest) {
  const stat = await lstat(dest)
  if (!stat) return 'missing'
  const target = await fs.realpath(dest).catch(() => null)
  if (target === (await fs.realpath(source))) return 'linked'
  if (stat.isSymbolicLink()) return target ? 'conflict' : 'stale'
  if (!stat.isFile()) return 'conflict'
  const [ours, theirs] = await Promise.all([fs.readFile(source), fs.readFile(dest)])
  return ours.equals(theirs) ? 'same' : 'conflict'
}

/** Links dest to source when nothing would be lost. Returns the state it found. */
export async function link(source, dest) {
  const state = await inspect(source, dest)
  if (state !== 'linked' && state !== 'conflict') await replace(source, dest)
  return state
}

/** Takes the repo's version. Returns where the old file went, if there was one. */
export async function forceLink(source, dest) {
  const state = await inspect(source, dest)
  const saved = state === 'conflict' ? await backup(dest) : null
  if (state !== 'linked') await replace(source, dest)
  return saved
}

/** Takes the machine's version: copies it into the repo, then links it. */
export async function adopt(source, dest) {
  const state = await inspect(source, dest)
  if (state === 'conflict') {
    if (!(await fs.stat(dest)).isFile()) throw new Error(`${dest} is not a file`)
    await fs.writeFile(source, await fs.readFile(dest)) // keeps the repo file's mode
  }
  if (state !== 'linked') await replace(source, dest)
}

async function replace(source, dest) {
  await fs.mkdir(path.dirname(dest), { recursive: true })
  const tmp = `${dest}.${process.pid}.tmp`
  await fs.symlink(source, tmp)
  await fs.rename(tmp, dest)
}
