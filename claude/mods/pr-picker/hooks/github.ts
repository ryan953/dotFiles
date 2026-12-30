import type { Pr, PrList, Search } from '../types'

const PAGE = 50
export const QUERY = `query($q: String!) {
  search(query: $q, type: ISSUE_ADVANCED, first: ${PAGE}) {
    issueCount
    nodes { ... on PullRequest {
      number title url isDraft additions deletions reviewDecision headRefOid
      repository { nameWithOwner }
      author { __typename login }
      viewerLatestReview { state commit { oid } }
      commits(last: 1) { nodes { commit { statusCheckRollup { state } } } }
    } }
  }
}`

export const BUILT_IN: { key: string; name: string; query: string }[] = [
  { key: 'me', name: 'For me', query: '(user-review-requested:@me OR assignee:@me) is:pr is:open archived:false' },
  { key: 'teams', name: 'My teams', query: 'review-requested:@me -user-review-requested:@me is:pr is:open archived:false' },
]

type Node = {
  number: number
  title: string
  url: string
  isDraft: boolean
  additions: number
  deletions: number
  reviewDecision: string | null
  headRefOid: string
  repository: { nameWithOwner: string }
  author: { __typename: string; login: string } | null
  viewerLatestReview: { state: string; commit: { oid: string } | null } | null
  commits: { nodes: { commit: { statusCheckRollup: { state: string } | null } }[] }
}
type Body = {
  data?: { search: { issueCount: number; nodes: (Node | null)[] } | null } | null
  errors?: { message: string; extensions?: { saml_failure?: boolean } }[]
}

const CHECKS: Record<string, Pr['checks']> = { SUCCESS: 'pass', FAILURE: 'fail', ERROR: 'fail', PENDING: 'pending', EXPECTED: 'pending' }

function toPr(n: Node): Pr {
  const mine = n.viewerLatestReview
  return {
    number: n.number,
    title: n.title,
    url: n.url,
    repo: n.repository.nameWithOwner,
    author: n.author?.login ?? 'ghost',
    isBot: n.author?.__typename === 'Bot',
    isDraft: n.isDraft,
    isApproved: n.reviewDecision === 'APPROVED',
    isReviewed: mine != null && mine.state !== 'PENDING' && mine.commit?.oid === n.headRefOid,
    additions: n.additions,
    deletions: n.deletions,
    checks: CHECKS[n.commits.nodes[0]?.commit.statusCheckRollup?.state ?? ''] ?? null,
  }
}

// `gh api -i` prints the headers, a blank line, then the body. It exits 1 when some of the PRs
// are blocked, and still prints the others, so the exit code does not decide anything here.
export function parseResponse(list: { key: string; name: string; query: string }, stdout: string, stderr: string): PrList {
  const empty = { ...list, total: 0, prs: [], blocked: 0, ssoUrl: null, error: null }
  const [, headers = '', text = ''] = stdout.match(/^([\s\S]*?)\r?\n\r?\n([\s\S]*)$/) ?? []
  let body: Body
  try {
    body = JSON.parse(text) as Body
  } catch {
    return { ...empty, error: stderr.trim().split('\n')[0] || 'gh gave no answer' }
  }
  const errors = body.errors ?? []
  const search = body.data?.search
  if (!search) return { ...empty, error: errors[0]?.message ?? 'GitHub gave no results' }
  return {
    ...empty,
    total: search.issueCount,
    prs: search.nodes.filter((n): n is Node => typeof n?.number === 'number').map(toPr),
    blocked: errors.filter(e => e.extensions?.saml_failure).length,
    ssoUrl: headers.match(/^x-github-sso:.*url=(https:\/\/github\.com\/\S+)/im)?.[1] ?? null,
    error: errors.find(e => !e.extensions?.saml_failure)?.message ?? null,
  }
}

export type Group = { key: string; name: string; prs: Pr[] }

// Each PR is in one group only. The first group is the work; the others start folded.
export function group(prs: Pr[]): { todo: Pr[]; rest: Group[] } {
  const of = (pr: Pr) => (pr.isReviewed ? 'reviewed' : pr.isDraft ? 'drafts' : pr.isApproved ? 'approved' : 'todo')
  const pick = (key: string) => prs.filter(pr => of(pr) === key)
  const rest = [
    { key: 'drafts', name: 'Drafts', prs: pick('drafts') },
    { key: 'approved', name: 'Already approved', prs: pick('approved') },
    { key: 'reviewed', name: 'Reviewed by you', prs: pick('reviewed') },
  ]
  return { todo: pick('todo'), rest: rest.filter(g => g.prs.length > 0) }
}

const VIEW_LINK = /^https:\/\/github\.com\/([\w.-]+\/[\w.-]+)\/issues\/views\/[\w=-]+\/?$/

export type AddRequest = { kind: 'view'; url: string; repo: string } | { kind: 'query'; search: Search } | null

const onlyPrs = (query: string) => (/(^|[\s(])(is|type):pr\b/.test(query) ? query : `is:pr ${query}`)

// `<view link>`, `<name> <query>` or `"<long name>" <query>`
export function parseAdd(args: string): AddRequest {
  const text = args.trim()
  const repo = text.match(VIEW_LINK)?.[1]
  if (repo) return { kind: 'view', url: text, repo }
  const m = text.match(/^(?:"([^"]+)"|([^\s"]+))\s+(\S[\s\S]*)$/)
  const name = m?.[1] ?? m?.[2]
  if (!name || !m?.[3] || name.startsWith('https://')) return null
  return { kind: 'query', search: { name, query: onlyPrs(m[3]) } }
}

// GitHub has no API for saved views. The page of a view in a public repo holds it as JSON.
export function parseView(html: string, repo: string): Search | null {
  const json = html.match(/"savedView":(\{[^{}]*\})/)?.[1]
  if (!json) return null
  try {
    const v = JSON.parse(json) as { name?: unknown; query?: unknown }
    if (typeof v.name !== 'string' || typeof v.query !== 'string' || !v.name || !v.query) return null
    // On the page, the repo is implied by where the view lives.
    return { name: v.name, query: `repo:${repo} ${onlyPrs(v.query)}` }
  } catch {
    return null
  }
}
