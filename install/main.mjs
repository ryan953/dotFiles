import { parseArgs } from 'node:util'
import { chalk, useBash } from 'zx'
import { lstat } from './lib/files.mjs'
import * as log from './lib/log.mjs'
import { extendPath, home } from './lib/platform.mjs'
import { runSteps, select } from './lib/task.mjs'
import { steps } from './steps.mjs'
import { adoptLink, checkLinks, diffLink, forceLinkTo } from './tasks/dotfiles.mjs'

const HELP = `Usage: ./install.sh [step | step:task]...

With no arguments, runs every step:
${steps.map((s) => `  ${s.name.padEnd(10)} ${s.description}`).join('\n')}

Options:
  --list                 Show the tasks in each step, without running them
  link --check           Report files that aren't linked. Exits 1 if there are any
  link --diff <file>     Compare a file in ~ with the repo's version
  link --adopt <file>    Copy a file from ~ into the repo, then link it
  link --force <file>    Back up a file in ~, then link the repo's version`

async function main() {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      help: { type: 'boolean', short: 'h' },
      list: { type: 'boolean' },
      check: { type: 'boolean' },
      diff: { type: 'string' },
      adopt: { type: 'string' },
      force: { type: 'string' },
    },
  })
  useBash()
  extendPath()

  if (values.help) {
    console.log(HELP)
    return 0
  }

  const linkOptions = ['check', 'diff', 'adopt', 'force'].filter((name) => values[name] !== undefined)
  if (linkOptions.length) {
    if (positionals.join() !== 'link' || linkOptions.length > 1) {
      throw new Error(`Use it as: ./install.sh link --${linkOptions[0]}`)
    }
    if (values.check) return checkLinks()
    if (values.diff) return diffLink(values.diff)
    if (values.adopt) return adoptLink(values.adopt)
    return forceLinkTo(values.force)
  }

  const selected = select(steps, positionals)
  if (values.list) {
    for (const s of selected) console.log(`${s.name}\n${s.tasks.map((t) => `  ${s.name}:${t.name}`).join('\n')}`)
    return 0
  }

  const { results, attention } = await runSteps(selected)
  await summarize(results, attention)
  return results.some((r) => r.status === 'failed') ? 1 : 0
}

async function summarize(results, attention) {
  log.heading('Summary')
  const marks = { ok: chalk.green('✔'), skipped: chalk.dim('-'), blocked: chalk.yellow('✘'), failed: chalk.red('✘') }
  for (const { id, status, reason } of results) {
    console.log(` ${marks[status]} ${id}${reason ? chalk.dim(` (${reason})`) : ''}`)
  }
  if (attention.length) {
    console.log('\nNeeds a decision from you:')
    for (const text of attention) console.log(` ${chalk.yellow('!')} ${text}`)
  }
  console.log('\nExtend this setup by editing:')
  for (const name of ['.zprofile', '.gitconfig.local', '.ssh/config.local']) {
    console.log(` ${(await lstat(home(name))) ? chalk.green('✔') : chalk.red('✘')} ~/${name}`)
  }
  console.log('\nStart a new zsh session to load changes.')
}

try {
  process.exitCode = await main()
} catch (err) {
  log.error(err.message)
  process.exitCode = 1
}
