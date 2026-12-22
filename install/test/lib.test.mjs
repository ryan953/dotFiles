// Run with: node --test install/test/   (after ./install.sh --list has fetched zx)
import assert from 'node:assert/strict'
import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { beforeEach, test } from 'node:test'
import { execFileSync } from 'node:child_process'
import { ensureRepo } from '../lib/fetch.mjs'
import { forPlatform } from '../lib/files.mjs'
import { generate } from '../lib/generate.mjs'
import { adopt, forceLink, inspect, link } from '../lib/link.mjs'
import { runSteps, select, skip, step, task } from '../lib/task.mjs'

let dir, source, dest
beforeEach(async () => {
  dir = await fs.mkdtemp(path.join(os.tmpdir(), 'dotfiles-'))
  source = path.join(dir, 'repo')
  dest = path.join(dir, 'home/nested/file')
  await fs.writeFile(source, 'repo')
})
const put = async (content) => {
  await fs.mkdir(path.dirname(dest), { recursive: true })
  await fs.writeFile(dest, content)
}
const siblings = () => fs.readdir(path.dirname(dest))

test('link creates parents, and is a no-op the second time', async () => {
  assert.equal(await link(source, dest), 'missing')
  assert.equal(await fs.readlink(dest), source)
  assert.equal(await link(source, dest), 'linked')
})

test('link replaces an identical file', async () => {
  await put('repo')
  assert.equal(await link(source, dest), 'same')
  assert.equal(await inspect(source, dest), 'linked')
  assert.deepEqual(await siblings(), ['file'])
})

test('link replaces a dangling link, but not one to something else', async () => {
  await fs.mkdir(path.dirname(dest), { recursive: true })
  await fs.symlink('/nowhere', dest)
  assert.equal(await link(source, dest), 'stale')
  await fs.rm(dest)
  await fs.symlink(os.tmpdir(), dest)
  assert.equal(await link(source, dest), 'conflict')
  assert.equal(await fs.readlink(dest), os.tmpdir())
})

test('link leaves the repo alone when a parent directory is the link', async () => {
  await fs.mkdir(path.join(dir, 'repodir'))
  await fs.writeFile(path.join(dir, 'repodir/file'), 'repo')
  await fs.symlink(path.join(dir, 'repodir'), path.join(dir, 'linked'))
  assert.equal(await link(path.join(dir, 'repodir/file'), path.join(dir, 'linked/file')), 'linked')
  assert.equal(await fs.readFile(path.join(dir, 'repodir/file'), 'utf8'), 'repo')
})

test('an edited file is left alone until forced or adopted', async () => {
  await put('mine')
  assert.equal(await link(source, dest), 'conflict')
  assert.equal(await fs.readFile(dest, 'utf8'), 'mine')

  const saved = await forceLink(source, dest)
  assert.equal(await fs.readFile(saved, 'utf8'), 'mine')
  assert.equal(await fs.readFile(dest, 'utf8'), 'repo')

  await fs.rm(dest)
  await put('mine again')
  const second = await forceLink(source, dest)
  assert.notEqual(second, saved)
  assert.equal(await fs.readFile(saved, 'utf8'), 'mine')

  await fs.rm(dest)
  await put('adopted')
  await adopt(source, dest)
  assert.equal(await fs.readFile(source, 'utf8'), 'adopted')
  assert.equal(await inspect(source, dest), 'linked')
})

test('generate backs up edits but not its own output, and survives a failure', async () => {
  const written = {}
  const script = async (body) => fs.writeFile(source, `#!/bin/sh\n${body}\n`, { mode: 0o755 })
  await fs.chmod(source, 0o755)
  await script('echo one')
  assert.equal(await generate(source, dest, written), null)
  await script('echo two')
  assert.equal(await generate(source, dest, written), null)
  assert.equal(await fs.readFile(dest, 'utf8'), 'two\n')

  await script('echo partial; exit 1')
  await assert.rejects(generate(source, dest, written))
  assert.equal(await fs.readFile(dest, 'utf8'), 'two\n')

  await put('mine')
  await script('echo three')
  assert.equal(await fs.readFile(await generate(source, dest, written), 'utf8'), 'mine')
})

test('forPlatform drops only the other OS', () => {
  const only = { darwin: ['Library/', 'bin/gs'], linux: ['bin/inotify'] }
  const files = ['.zshrc', 'Library/a', 'bin/gs', 'bin/gs2', 'bin/inotify']
  assert.deepEqual(forPlatform(files, only, 'linux'), ['.zshrc', 'bin/gs2', 'bin/inotify'])
  assert.deepEqual(forPlatform(files, only, 'darwin'), ['.zshrc', 'Library/a', 'bin/gs', 'bin/gs2'])
})

test('a failure blocks what needs it, transitively, and nothing else', async () => {
  const ran = []
  const ok = (name, opts) => task(name, () => void ran.push(name), opts)
  const steps = [
    step('one', '', [task('bad', () => { throw new Error('no') }), ok('child', { needs: ['bad'] }), ok('grandchild', { needs: ['child'] })]),
    step('two', '', [task('skipped', () => skip('done')), ok('after-skip', { needs: ['skipped'] })]),
  ]
  const { results } = await runSteps(steps)
  assert.deepEqual(ran, ['after-skip'])
  assert.deepEqual(results.map((r) => r.status), ['failed', 'blocked', 'blocked', 'skipped', 'ok'])
})

test('select takes steps or single tasks, and rejects typos', () => {
  const steps = [step('a', '', [task('x', () => {}), task('y', () => {})]), step('b', '', [task('z', () => {})])]
  assert.deepEqual(select(steps, ['a:y', 'b']).flatMap((s) => s.tasks.map((t) => t.name)), ['y', 'z'])
  assert.throws(() => select(steps, ['a:nope']), /Unknown step: a:nope/)
})

test('ensureRepo moves to the pin, forwards and back, and the clone can still be pulled', async () => {
  const origin = path.join(dir, 'origin')
  const clone = path.join(dir, 'clone')
  const git = (...args) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.com', ...args], { encoding: 'utf8' }).trim()
  const commit = () => (git('-C', origin, 'commit', '-q', '--allow-empty', '-m', 'x'), git('-C', origin, 'rev-parse', 'HEAD'))
  const head = () => git('-C', clone, 'rev-parse', 'HEAD')
  git('init', '-q', origin)
  git('-C', origin, 'config', 'uploadpack.allowFilter', 'true') // as GitHub does
  const [first, second] = [commit(), commit()]
  git('-C', origin, 'tag', '-a', 'v1', '-m', 'v1')
  const third = commit()
  const url = `file://${origin}`
  git('clone', '-q', '--depth', '1', url, clone) // how install-zsh.sh leaves it

  for (const [ref, expected] of [[first, first], ['v1', second], [third, third], ['v1', second], [first, first]]) {
    await ensureRepo({ url, ref }, clone)
    assert.equal(head(), expected)
  }
  git('-C', clone, 'pull', '-q', '--ff-only')
  assert.equal(head(), third)

  const fresh = path.join(dir, 'fresh')
  await ensureRepo({ url, ref: 'v1' }, fresh)
  assert.equal(git('-C', fresh, 'rev-parse', 'HEAD'), second)
})

test('Renovate can see every pin', async () => {
  const root = path.resolve(import.meta.dirname, '../..')
  const { customManagers } = JSON.parse(await fs.readFile(path.join(root, 'renovate.json'), 'utf8'))
  const config = await fs.readFile(path.join(root, 'install/config.mjs'), 'utf8')
  const code = config.replace(/^\/\/.*$/gm, '')
  const count = (text, patterns) => patterns.reduce((n, p) => n + [...text.matchAll(new RegExp(p, 'g'))].length, 0)
  const patterns = customManagers.filter((m) => m.managerFilePatterns[0].includes('config')).flatMap((m) => m.matchStrings)
  assert.equal(count(code, patterns), count(code, ['\\b(?:github|git|npm)\\(']))

  const bootstrap = await fs.readFile(path.join(root, 'install.sh'), 'utf8')
  assert.equal(count(bootstrap, customManagers.at(-1).matchStrings), 1)
})

test('dotfiles-pull fast-forwards, and leaves local work alone', async () => {
  const root = path.resolve(import.meta.dirname, '../..')
  const git = (cwd, ...args) => execFileSync('git', ['-C', cwd, '-c', 'user.name=t', '-c', 'user.email=t@example.com', ...args], { encoding: 'utf8', stdio: 'pipe', env: { ...process.env, GIT_CONFIG_GLOBAL: '/dev/null' } }).trim()
  const origin = path.join(dir, 'origin')
  const clone = path.join(dir, 'clone')
  await fs.mkdir(path.join(origin, 'templates/bin'), { recursive: true })
  await fs.copyFile(path.join(root, 'templates/bin/dotfiles-pull'), path.join(origin, 'templates/bin/dotfiles-pull'))
  await fs.writeFile(path.join(origin, 'install.sh'), '#!/bin/sh\necho "installed $*"\n', { mode: 0o755 })
  const publish = async (content) => {
    await fs.writeFile(path.join(origin, 'rc'), content)
    git(origin, 'add', '-A')
    git(origin, 'commit', '-q', '-m', content)
  }
  git(dir, 'init', '-q', '-b', 'main', origin)
  await publish('one')
  git(dir, 'clone', '-q', origin, clone)
  await fs.symlink(path.join(clone, 'templates/bin/dotfiles-pull'), path.join(dir, 'pull')) // as in ~/bin
  const pull = () => execFileSync(path.join(dir, 'pull'), { encoding: 'utf8', stdio: 'pipe' })
  const rc = () => fs.readFile(path.join(clone, 'rc'), 'utf8')

  assert.equal(pull(), '')
  await publish('two')
  assert.match(pull(), /two\ninstalled link\n$/)
  assert.equal(await rc(), 'two')

  await fs.writeFile(path.join(clone, 'other'), 'unrelated work')
  await publish('three')
  pull()
  assert.equal(await rc(), 'three')

  await fs.writeFile(path.join(clone, 'rc'), 'mine')
  await publish('four')
  assert.throws(pull)
  assert.equal(await rc(), 'mine')
  assert.match(git(clone, 'status', '-sb'), /behind 1/)

  git(clone, 'checkout', '-q', '-b', 'topic')
  assert.match(pull(), /is on topic/)
  assert.equal(await rc(), 'mine')
})
