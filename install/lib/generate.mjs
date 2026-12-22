import { createHash } from 'node:crypto'
import { $ } from 'zx'
import { backup, readIfExists, writeAtomic } from './files.mjs'

const hash = (content) => createHash('sha256').update(content).digest('hex')

/**
 * Runs an executable generator and writes its stdout to dest. dest is untouched
 * when the generator fails or prints nothing.
 *
 * `written` maps dest to the hash of what we last put there. Anything else found
 * at dest is somebody's own edit and is backed up first.
 */
export async function generate(source, dest, written) {
  const { stdout } = await $({ quiet: true })`${source}`
  if (!stdout.trim()) throw new Error(`${source} printed nothing`)

  const current = await readIfExists(dest)
  let saved = null
  if (current?.toString() !== stdout) {
    if (current && written[dest] !== hash(current)) saved = await backup(dest)
    await writeAtomic(dest, stdout)
  }
  written[dest] = hash(stdout)
  return saved
}
