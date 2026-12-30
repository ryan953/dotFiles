import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Pr, PrList, Search, View } from '../types'
import { BUILT_IN, group, parseAdd, parseResponse, parseView, QUERY } from './github'

const PANE = 'pr-picker'
const SEARCHES = 'searches'
const USAGE = [
  '/prs: open the lists',
  '/prs add <link to a saved GitHub view>',
  '/prs add <name> <GitHub search>. Put a name with spaces in "quotes".',
  '/prs remove <name>',
].join('\n')

const START: View = { isLoading: false, active: 'me', lists: [], openGroups: [] }
const view = atom({ plugin: 'pr-picker', key: 'view' } as const, START, { shape: 'view-1' })

const message = (err: unknown) => String((err as Error)?.message ?? err)

// Mac apps start without Homebrew in PATH.
const withPath = (argv: string[]) => ['/bin/sh', '-c', 'PATH="$PATH:/opt/homebrew/bin"; export PATH; exec "$@"', 'pr-picker', ...argv]

// The searches can name teams and private repos, so they stay in the local store, out of this public repo.
async function savedSearches($: EngineInterface): Promise<Search[]> {
  return ((await $.store.get(SEARCHES)) as Search[] | undefined) ?? []
}

async function fetchList($: EngineInterface, list: { key: string; name: string; query: string }): Promise<PrList> {
  try {
    const q = `${list.query}${/\bsort:/.test(list.query) ? '' : ' sort:updated-desc'}`
    const { stdout, stderr } = await $.process.run(
      withPath(['gh', 'api', 'graphql', '-i', '-f', `q=${q}`, '-f', `query=${QUERY}`]),
    )
    return parseResponse(list, stdout, stderr)
  } catch (err) {
    return { ...list, total: 0, prs: [], blocked: 0, ssoUrl: null, error: message(err) }
  }
}

// A list can be added while an older refresh runs, so only the newest one writes its result.
let newest = 0

async function refresh($: EngineInterface) {
  const run = ++newest
  await update($, view, v => ({ ...v, isLoading: true }))
  const saved = (await savedSearches($)).map(s => ({ key: `saved:${s.name}`, ...s }))
  const lists = await Promise.all([...BUILT_IN, ...saved].map(l => fetchList($, l)))
  if (run === newest) await update($, view, v => ({ ...v, isLoading: false, lists }))
}

async function open($: EngineInterface) {
  await $.ui.open({ id: PANE, title: 'Pull requests' })
  void refresh($)
}

async function add($: EngineInterface, args: string): Promise<string> {
  const request = parseAdd(args)
  if (!request) return USAGE
  let search: Search | null
  if (request.kind === 'query') search = request.search
  else {
    const page = await $.process.run(['curl', '-fsSL', '--max-time', '20', request.url])
    search = parseView(page.stdout, request.repo)
    if (!search) {
      return `The search could not be read from that page. Copy it from the filter box of the view, then type:\n/prs add <name> repo:${request.repo} <search>`
    }
  }
  const { name, query } = search
  await $.store.set(SEARCHES, [...(await savedSearches($)).filter(s => s.name !== name), search])
  await update($, view, v => ({ ...v, active: `saved:${name}` }))
  await open($)
  return `Added "${name}": ${query}`
}

async function remove($: EngineInterface, name: string): Promise<string> {
  const saved = await savedSearches($)
  if (!saved.some(s => s.name === name)) {
    return saved.length ? `No list has that name. Your lists: ${saved.map(s => s.name).join(', ')}` : 'You have no saved lists.'
  }
  await $.store.set(SEARCHES, saved.filter(s => s.name !== name))
  const key = `saved:${name}`
  await update($, view, v => ({ ...v, active: v.active === key ? START.active : v.active, lists: v.lists.filter(l => l.key !== key) }))
  return `Removed "${name}".`
}

const OURS = /^\/(code-review low|approve-pr) https:\S+\s*$/

// The command waits in the prompt box for Enter: an approval must be the person's own turn.
async function prepare($: EngineInterface, command: string) {
  const draft = (await $.prompt.read()).text
  if (draft.trim() && !OURS.test(draft)) {
    $.ui.toast('The prompt box has text in it. Send or clear it first.')
    return
  }
  const { isFilled } = await $.prompt.fill({ text: command })
  if (!isFilled) $.ui.toast(`The prompt box is not free. Type: ${command}`)
}

async function openDiff($: EngineInterface, pr: Pr) {
  const { CLAUDE_PLUGIN_ROOT } = await $.process.hookEnv()
  let out = ''
  let err = ''
  let isOpen = false
  try {
    const child = $.process.spawn({ argv: withPath(['bash', `${CLAUDE_PLUGIN_ROOT}/scripts/revdiff-pr.sh`, pr.url]) })
    let step = await child.next()
    while (!step.done) {
      if (step.value.stream === 'stderr') err += step.value.text
      else out += step.value.text
      if (!isOpen && out.includes('\n')) {
        isOpen = true
        $.ui.toast(`#${pr.number} is open in tmux window ${out.split('\n')[0]}`, { timeoutMs: 8000 })
      }
      step = await child.next()
    }
    if (step.value.code !== 0) throw new Error(err.trim() || 'the diff did not open')
  } catch (e) {
    $.ui.toast(`#${pr.number}: ${message(e)}`, { timeoutMs: 8000 })
    return
  }
  const notes = out.slice(out.indexOf('\n') + 1).trim()
  if (!notes) return
  const { isFilled } = await $.prompt.fill({ text: `My review notes on ${pr.url}:\n\n${notes}\n`, mode: 'append' })
  $.ui.toast(isFilled ? `Your notes on #${pr.number} are in the prompt box.` : `Your notes on #${pr.number} are in revdiff's history.`)
}

async function openNit($: EngineInterface, pr: Pr) {
  try {
    const { exitCode, stderr } = await $.process.run(['open', pr.url.replace(/^https:/, 'nit:')])
    if (exitCode === 0) return
    $.ui.toast(`Nit did not open. Install it with "brew install sidwebworks/tap/nit", then run "nit" one time. ${stderr.trim()}`, { timeoutMs: 8000 })
  } catch (e) {
    $.ui.toast(`#${pr.number}: ${message(e)}`, { timeoutMs: 8000 })
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const started = await next(e)
    await $.command.register({ name: 'prs', description: 'List the PRs to review', argumentHint: '[add <view link> | add <name> <search> | remove <name>]' })
    return started
  })

  on('command.run', { command: 'prs' }, async ($, e) => {
    const [, verb = '', rest = ''] = e.args.trim().match(/^(\S*)\s*([\s\S]*)$/) ?? []
    if (verb === 'add') return { text: await add($, rest) }
    if (verb === 'remove') return { text: await remove($, rest.trim().replace(/^"(.*)"$/, '$1')) }
    if (verb) return { text: USAGE }
    await open($)
    return { text: 'Pull requests pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Button, Link, Text } = $.ui.resolve(e)
    const v = await read($, view)
    const list = v.lists.find(l => l.key === v.active) ?? v.lists[0]

    // A search limited to a blocked repo comes back empty with no error, so the warning is for every list.
    const noAccess = list?.blocked ? list : v.lists.find(l => l.blocked > 0)

    const row = (pr: Pr) => (
      <Box flexDirection="column">
        <Text wrap="truncate-end">
          <Text weight="semibold">#{pr.number}</Text> {pr.title}
        </Text>
        <Text dimColor size="caption" wrap="truncate-end">
          {[pr.repo, `${pr.author}${pr.isBot ? ' (bot)' : ''}`, `+${pr.additions} −${pr.deletions}`, pr.checks && `checks ${pr.checks}`].filter(Boolean).join(' · ')}
        </Text>
        <Box gap={1} alignItems="center">
          <Button key={`look:${pr.url}`} label="Look" onPress={() => prepare($, `/code-review low ${pr.url}`)} />
          <Button key={`diff:${pr.url}`} label="Diff" onPress={() => void openDiff($, pr)} />
          {/* A Link takes only https: in the desktop app. */}
          <Button key={`nit:${pr.url}`} label="Nit" onPress={() => void openNit($, pr)} />
          <Button key={`approve:${pr.url}`} label="Approve" onPress={() => prepare($, `/approve-pr ${pr.url}`)} />
          <Link href={`${pr.url}/files`} label="Open" />
        </Box>
      </Box>
    )

    const groups = group(list?.prs ?? [])
    const toggle = (key: string) =>
      update($, view, s => ({ ...s, openGroups: s.openGroups.includes(key) ? s.openGroups.filter(k => k !== key) : [...s.openGroups, key] }))

    return (
      <Box flexDirection="column" gap={1} paddingX={1}>
        <Box gap={1} flexWrap="wrap" alignItems="center">
          {v.lists.map(l => (
            <Button
              key={`list:${l.key}`}
              label={`${l.name} ${l.error ? '!' : l.total}`}
              variant={l.key === list?.key ? 'primary' : 'secondary'}
              onPress={() => update($, view, s => ({ ...s, active: l.key }))}
            />
          ))}
          <Button key="refresh" label={v.isLoading ? 'Loading…' : 'Refresh'} dimColor onPress={() => void refresh($)} />
        </Box>
        {list?.error && <Text color="error">{list.error}</Text>}
        {noAccess && (
          <Box flexDirection="column">
            <Text color="warning">
              {list?.blocked
                ? `${list.blocked} PRs are hidden: gh has no SSO access to their organization.`
                : 'PRs can be missing here: gh has no SSO access to one of your organizations.'}
            </Text>
            {noAccess.ssoUrl && <Link href={noAccess.ssoUrl} label="Give gh access" />}
          </Box>
        )}
        {groups.todo.map(row)}
        {list && !list.error && !noAccess && groups.todo.length === 0 && <Text dimColor>Nothing to review here.</Text>}
        {groups.rest.map(g => (
          <Box flexDirection="column" gap={1}>
            <Button
              key={`group:${g.key}`}
              label={`${v.openGroups.includes(g.key) ? '▼' : '▶'} ${g.name} (${g.prs.length})`}
              plain
              onPress={() => toggle(g.key)}
            />
            {v.openGroups.includes(g.key) && g.prs.map(row)}
          </Box>
        ))}
        {list && list.total > list.prs.length + list.blocked && (
          <Link
            href={`https://github.com/pulls?q=${encodeURIComponent(list.query)}`}
            label={`The first ${list.prs.length + list.blocked} of ${list.total}. See all on GitHub`}
          />
        )}
      </Box>
    )
  })
}
