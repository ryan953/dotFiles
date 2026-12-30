import { expect, mock, test } from 'claude-code/testing'

const PANE = {
  plugin: 'pr-picker',
  component: 'Pane',
  requestId: 'pr-picker',
  props: { title: 'Pull requests', isFocused: false, bodyColumns: 80, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const
const URL = 'https://github.com/o/r/pull/7'

const node = (over: object = {}) => ({
  number: 7,
  title: 'Fix the form',
  url: URL,
  isDraft: false,
  additions: 12,
  deletions: 3,
  reviewDecision: null,
  headRefOid: 'head',
  repository: { nameWithOwner: 'o/r' },
  author: { __typename: 'Bot', login: 'helper' },
  viewerLatestReview: null,
  commits: { nodes: [{ commit: { statusCheckRollup: { state: 'FAILURE' } } }] },
  ...over,
})

type World = { blockedList?: string; nodes?: object[]; draft?: string; nitExit?: number; page?: string; diff?: { out: string[]; err?: string; code: number }; store?: Record<string, unknown> }

function engine(on: any, world: World = {}) {
  const seen = { queries: [] as string[], fills: [] as any[], toasts: [] as string[], spawned: [] as string[][], opened: [] as string[] }
  mock.store(on, world.store ?? {})
  on('session.start', (_: unknown, e: any) => ({ cwd: e.cwd }))
  on('command.register', () => ({ value: { command: 'prs' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.toast', (_: unknown, e: any) => {
    seen.toasts.push(e.text)
    return { value: undefined }
  })
  on('prompt.read', () => ({ value: { text: world.draft ?? '', cursor: 0 } }))
  on('prompt.fill', (_: unknown, e: any) => {
    seen.fills.push(e)
    return { isFilled: true, text: e.text, cursor: 0 }
  })
  on('process.hookEnv', () => ({ value: { CLAUDE_PLUGIN_ROOT: '/mod' } }))
  on('process.run', (_: unknown, e: any) => {
    const ok = (stdout: string) => ({ value: { exitCode: 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })
    if (e.argv[0] === 'open') {
      seen.opened.push(e.argv[1])
      const exitCode = world.nitExit ?? 0
      return { value: { ...ok('').value, exitCode, stderr: exitCode ? 'No application knows how to open it.\n' : '' } }
    }
    if (e.argv[0] === 'curl') return ok(world.page ?? '<html></html>')
    seen.queries.push(e.argv.find((a: string) => a.startsWith('q=')).slice(2))
    const isBlocked = world.blockedList && seen.queries.at(-1)!.includes(world.blockedList)
    if (isBlocked) {
      const errors = [{ message: 'SAML', extensions: { saml_failure: true } }]
      return ok(`HTTP/2.0 200 OK\r\n\r\n${JSON.stringify({ data: { search: { issueCount: 1, nodes: [null] } }, errors })}`)
    }
    const nodes = world.nodes ?? [node()]
    return ok(`HTTP/2.0 200 OK\r\n\r\n${JSON.stringify({ data: { search: { issueCount: nodes.length, nodes } } })}`)
  })
  on('process.spawn', async function* (_: unknown, e: any) {
    seen.spawned.push([...e.argv])
    for (const text of world.diff?.out ?? []) yield { stream: 'stdout', text }
    if (world.diff?.err) yield { stream: 'stderr', text: world.diff.err }
    return { value: { code: world.diff?.code ?? 0, signal: null } }
  })
  return seen
}

// The kit has timers, but its types leave them out.
const wait = () => new Promise(resolve => (globalThis as any).setTimeout(resolve, 5))
const prs = ($: any, args = '') => $.command.run({ command: 'prs', args })

const until = async (check: () => boolean) => {
  for (let i = 0; i < 200 && !check(); i++) await wait()
}

async function openPane($: any, surface: 'desktop' | 'terminal' = 'desktop') {
  await prs($)
  const ui = await $.ui.mount({ ...PANE, surface })
  for (let i = 0; i < 200 && !(await ui.find({ type: 'Button', text: /^Refresh/ })); i++) await wait()
  return ui
}

for (const surface of ['desktop', 'terminal'] as const) {
  test(`/prs lists the PRs on ${surface}`, async ($, on) => {
    const seen = engine(on)
    const ui = await openPane($, surface)
    expect(seen.queries.length).toBe(2)
    expect(seen.queries[0]).toMatch(/user-review-requested:@me OR assignee:@me/)
    expect((await ui.find({ type: 'Button', key: 'list:teams' }))?.text).toBe('My teams 1')
    expect(await ui.find({ type: 'Text', text: /#7 Fix the form/ })).toBeTruthy()
    expect(await ui.find({ type: 'Text', text: 'o/r · helper (bot) · +12 −3 · checks fail' })).toBeTruthy()
    await ui.unmount()
  })
}

test('Look and Approve wait in the prompt box, and one replaces the other', async ($, on) => {
  const world: World = {}
  const seen = engine(on, world)
  const ui = await openPane($)
  await $.ui.press({ plugin: 'pr-picker', key: `look:${URL}` })
  world.draft = `/code-review low ${URL}`
  await $.ui.press({ plugin: 'pr-picker', key: `approve:${URL}` })
  expect(seen.fills.map(f => f.text)).toEqual([`/code-review low ${URL}`, `/approve-pr ${URL}`])
  await ui.unmount()
})

test('a draft the person typed is kept', async ($, on) => {
  const seen = engine(on, { draft: 'half a thought' })
  const ui = await openPane($)
  await $.ui.press({ plugin: 'pr-picker', key: `look:${URL}` })
  expect(seen.fills).toEqual([])
  expect(seen.toasts[0]).toMatch(/Send or clear it first/)
  await ui.unmount()
})

test('Diff says where revdiff is, then puts the notes in the prompt box', async ($, on) => {
  const seen = engine(on, { diff: { out: ['main:3\n', '## a.ts:4 (+)\nuse the ', 'helper\n'], code: 0 } })
  const ui = await openPane($)
  await $.ui.press({ plugin: 'pr-picker', key: `diff:${URL}` })
  await until(() => seen.fills.length > 0)
  expect(seen.spawned[0]?.slice(-2)).toEqual(['/mod/scripts/revdiff-pr.sh', URL])
  expect(seen.toasts[0]).toBe('#7 is open in tmux window main:3')
  expect(seen.fills[0]).toMatchObject({ mode: 'append', text: `My review notes on ${URL}:\n\n## a.ts:4 (+)\nuse the helper\n` })
  await ui.unmount()
})

test('Diff shows why it did not open', async ($, on) => {
  const seen = engine(on, { diff: { out: [], err: 'tmux is not running. Start it in a terminal first.\n', code: 1 } })
  const ui = await openPane($)
  await $.ui.press({ plugin: 'pr-picker', key: `diff:${URL}` })
  await until(() => seen.toasts.length > 0)
  expect(seen.toasts).toEqual(['#7: tmux is not running. Start it in a terminal first.'])
  expect(seen.fills).toEqual([])
  await ui.unmount()
})

test('Nit opens the PR in the Nit app', async ($, on) => {
  const seen = engine(on)
  const ui = await openPane($)
  await $.ui.press({ plugin: 'pr-picker', key: `nit:${URL}` })
  await until(() => seen.opened.length > 0)
  expect(seen.opened).toEqual(['nit://github.com/o/r/pull/7'])
  expect(seen.toasts).toEqual([])
  await ui.unmount()
})

test('Nit says how to install it when no app takes the link', async ($, on) => {
  const seen = engine(on, { nitExit: 1 })
  const ui = await openPane($)
  await $.ui.press({ plugin: 'pr-picker', key: `nit:${URL}` })
  await until(() => seen.toasts.length > 0)
  expect(seen.toasts[0]).toMatch(/brew install sidwebworks\/tap\/nit.*No application knows/)
  await ui.unmount()
})

test('drafts start folded and open on a press', async ($, on) => {
  engine(on, { nodes: [node({ isDraft: true })] })
  const ui = await openPane($)
  expect(await ui.find({ type: 'Text', text: /Fix the form/ })).toBeFalsy()
  await $.ui.press({ plugin: 'pr-picker', key: 'group:drafts' })
  expect(await ui.find({ type: 'Text', text: /Fix the form/ })).toBeTruthy()
  await ui.unmount()
})

test('a saved view is added from its link, listed, and removed', async ($, on) => {
  const seen = engine(on, { page: '{"savedView":{"name":"Conventions","query":"is:pr label:x"}}' })
  expect((await prs($, 'add https://github.com/o/r/issues/views/abc')).text).toBe('Added "Conventions": repo:o/r is:pr label:x')
  const ui = await openPane($)
  expect(seen.queries.some(q => q.startsWith('repo:o/r is:pr label:x'))).toBe(true)
  expect(await ui.find({ type: 'Button', key: 'list:saved:Conventions' })).toBeTruthy()
  expect((await prs($, 'remove Conventions')).text).toBe('Removed "Conventions".')
  expect(await ui.find({ type: 'Button', key: 'list:saved:Conventions' })).toBeFalsy()
  await ui.unmount()
})

test('a view page that cannot be read asks for the search instead', async ($, on) => {
  engine(on)
  const { text } = await prs($, 'add https://github.com/o/r/issues/views/abc')
  expect(text).toMatch(/\/prs add <name> repo:o\/r <search>/)
})

test('missing SSO access is named on every list, also one that came back empty', async ($, on) => {
  engine(on, { nodes: [], blockedList: '-user-review-requested:@me' })
  const ui = await openPane($)
  expect(await ui.find({ type: 'Text', text: /^PRs can be missing here/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /Nothing to review/ })).toBeFalsy()
  await $.ui.press({ plugin: 'pr-picker', key: 'list:teams' })
  expect(await ui.find({ type: 'Text', text: /^1 PRs are hidden/ })).toBeTruthy()
  await ui.unmount()
})
