import { PLATFORM } from './platform.mjs'
import * as log from './log.mjs'

class Skip extends Error {}

/** Call inside a task to end it early without it counting as a failure. */
export const skip = (reason) => {
  throw new Skip(reason)
}

/**
 * One thing to install or set up.
 *
 *   task('fzf', async () => {})                      same everywhere
 *   task('tools', { darwin: fn, linux: fn })         a flavor for each OS
 *   task('touch-id', { darwin: fn })                 left out on Linux
 *
 * `needs` names tasks that must not have failed earlier in the same run. It does
 * not pull them in: `install.sh agents` won't reinstall Homebrew first.
 *
 * A task function gets `{ options, attention }`. attention(text) adds a line to
 * the closing summary, for things only a person can settle.
 */
export function task(name, flavors, { needs = [] } = {}) {
  return { name, needs, run: typeof flavors === 'function' ? flavors : flavors[PLATFORM] }
}

/** A named group of tasks, which is what the command line selects. */
export function step(name, description, tasks) {
  return { name, description, tasks: tasks.filter((t) => t.run) }
}

/** Resolves `link` or `packages:homebrew` arguments, in the order steps are declared. */
export function select(steps, names) {
  if (names.length === 0) return steps
  const unknown = names.filter(
    (name) => !steps.some((s) => s.name === name || s.tasks.some((t) => `${s.name}:${t.name}` === name)),
  )
  if (unknown.length) throw new Error(`Unknown step: ${unknown.join(', ')}`)
  return steps
    .map((s) => (names.includes(s.name) ? s : { ...s, tasks: s.tasks.filter((t) => names.includes(`${s.name}:${t.name}`)) }))
    .filter((s) => s.tasks.length)
}

/** Runs everything. A failure is recorded and only stops the tasks that need it. */
export async function runSteps(steps, options = {}) {
  const results = []
  const attention = []
  const broken = new Set()

  for (const { name: stepName, tasks } of steps) {
    for (const { name, needs, run } of tasks) {
      const id = `${stepName}:${name}`
      log.heading(id)
      const blocker = needs.find((need) => broken.has(need))
      if (blocker) {
        broken.add(name)
        log.warn(`Skipped, ${blocker} failed`)
        results.push({ id, status: 'blocked', reason: `needs ${blocker}` })
        continue
      }
      try {
        await run({ options, attention: (text) => attention.push(text) })
        results.push({ id, status: 'ok' })
      } catch (err) {
        if (err instanceof Skip) {
          log.info(`Skipped: ${err.message}`)
          results.push({ id, status: 'skipped', reason: err.message })
          continue
        }
        broken.add(name)
        const reason = describe(err)
        log.error(reason)
        results.push({ id, status: 'failed', reason })
      }
    }
  }
  return { results, attention }
}

// zx puts the whole stack and stderr in err.message; the last line of stderr
// and the exit code say enough for a summary.
function describe(err) {
  if (err.exitCode === undefined) return err.message
  const lastLine = (err.stderr ?? '').trim().split('\n').at(-1)
  return `exit ${err.exitCode}${lastLine ? `: ${lastLine}` : ''}`
}
