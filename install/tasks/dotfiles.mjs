import fs from 'node:fs/promises'
import path from 'node:path'
import { only } from '../config.mjs'
import { forPlatform, listFiles, readIfExists, writeAtomic } from '../lib/files.mjs'
import { generate } from '../lib/generate.mjs'
import { adopt, forceLink, inspect, link } from '../lib/link.mjs'
import * as log from '../lib/log.mjs'
import { HOME, PLATFORM, ROOT, home, tilde } from '../lib/platform.mjs'
import { ask } from '../lib/shell.mjs'
import { task } from '../lib/task.mjs'

// [{ source, dest }] for every file of templates/ or generators/ used on this OS.
async function entries(dir) {
  const files = forPlatform(await listFiles(path.join(ROOT, dir)), only, PLATFORM)
  return files.map((file) => ({ source: path.join(ROOT, dir, file), dest: path.join(HOME, file) }))
}

export const linkTemplates = task('templates', async ({ attention }) => {
  const count = { linked: 0, new: 0, conflict: 0 }
  for (const { source, dest } of await entries('templates')) {
    const state = await link(source, dest)
    if (state === 'linked') {
      count.linked++
    } else if (state === 'conflict') {
      count.conflict++
      log.warn(`Left alone, differs from the repo: ${tilde(dest)}`)
      attention(`${tilde(dest)} is not linked: ./install.sh link --diff ${tilde(dest)}, then --adopt it or --force it`)
    } else {
      count.new++
      log.info(`Linked: ${tilde(dest)}`)
    }
  }
  log.info(`${count.linked} already linked, ${count.new} newly linked, ${count.conflict} left alone`)
})

export const generateConfigs = task('configs', async () => {
  // Remembers what we wrote, to tell our own output from an edit made since.
  const stateFile = home('.local/state/dotfiles/generated.json')
  const written = JSON.parse((await readIfExists(stateFile)) ?? '{}')
  const failures = []
  for (const { source, dest } of await entries('generators')) {
    try {
      const saved = await generate(source, dest, written)
      if (saved) log.warn(`Backed up: ${tilde(saved)}`)
      log.info(`Generated: ${tilde(dest)}`)
    } catch (err) {
      failures.push(tilde(dest))
      log.error(`Kept the old ${tilde(dest)}: ${err.stderr?.trim() || err.message}`)
    }
  }
  await writeAtomic(stateFile, JSON.stringify(written, null, 2) + '\n')
  if (failures.length) throw new Error(`could not generate ${failures.join(', ')}`)
})

// The `link --check`, `--diff`, `--adopt` and `--force` options. Each returns an exit code.

export async function checkLinks() {
  let wrong = 0
  for (const { source, dest } of await entries('templates')) {
    const state = await inspect(source, dest)
    if (state === 'linked') continue
    wrong++
    log.warn(`${state.padEnd(8)} ${tilde(dest)}`)
  }
  log.info(wrong ? `${wrong} not linked` : 'Everything is linked')
  return wrong ? 1 : 0
}

export async function diffLink(file) {
  const { source, dest } = await find(file)
  process.stdout.write((await ask`diff -u ${source} ${dest}`).stdout)
  return 0
}

export async function adoptLink(file) {
  const { source, dest } = await find(file)
  // git is the undo for this, so it has to know the version being replaced.
  const { stdout, exitCode } = await ask`git -C ${ROOT} status --porcelain -- ${source}`
  if (exitCode !== 0 || stdout) throw new Error(`Commit or discard the changes to ${source} first`)
  await adopt(source, dest)
  log.info(`${tilde(dest)} is now in the repo, and linked. Review it with git diff.`)
  return 0
}

export async function forceLinkTo(file) {
  const { source, dest } = await find(file)
  const saved = await forceLink(source, dest)
  if (saved) log.info(`Backed up: ${tilde(saved)}`)
  log.info(`Linked: ${tilde(dest)}`)
  return 0
}

async function find(file) {
  const dest = path.resolve(file.replace(/^~(?=\/)/, HOME))
  const entry = (await entries('templates')).find((e) => e.dest === dest)
  if (!entry) throw new Error(`${file} is not one of the linked files`)
  await fs.lstat(dest).catch(() => {
    throw new Error(`${file} does not exist. Run: ./install.sh link`)
  })
  return entry
}
