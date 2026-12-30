import { expect, test } from 'claude-code/testing'

import { group, parseAdd, parseResponse, parseView } from '../hooks/github'

const LIST = { key: 'me', name: 'For me', query: 'q' }
const node = (number: number, over: object = {}) => ({
  number,
  title: `PR ${number}`,
  url: `https://github.com/o/r/pull/${number}`,
  isDraft: false,
  additions: 1,
  deletions: 2,
  reviewDecision: null,
  headRefOid: 'head',
  repository: { nameWithOwner: 'o/r' },
  author: { __typename: 'User', login: 'someone' },
  viewerLatestReview: null,
  commits: { nodes: [{ commit: { statusCheckRollup: { state: 'SUCCESS' } } }] },
  ...over,
})
const answer = (body: object, headers = '') => `HTTP/2.0 200 OK\r\nX-Other: 1\r\n${headers}\r\n${JSON.stringify(body)}`

test('PRs of an organization without SSO access are counted, and the rest still show', () => {
  const list = parseResponse(
    LIST,
    answer(
      {
        data: { search: { issueCount: 2, nodes: [null, node(1)] } },
        errors: [{ message: 'Resource protected by organization SAML enforcement.', extensions: { saml_failure: true } }],
      },
      'X-Github-Sso: required; url=https://github.com/orgs/o/sso?authorization_request=abc\r\n',
    ),
    'gh: Resource protected by organization SAML enforcement.',
  )
  expect(list).toMatchObject({ total: 2, blocked: 1, error: null, ssoUrl: 'https://github.com/orgs/o/sso?authorization_request=abc' })
  expect(list.prs.map(pr => [pr.number, pr.checks])).toEqual([[1, 'pass']])
})

test('a failed call shows what gh said', () => {
  expect(parseResponse(LIST, '', 'To get started with GitHub CLI, run: gh auth login\nmore').error).toBe('To get started with GitHub CLI, run: gh auth login')
  expect(parseResponse(LIST, answer({ errors: [{ message: 'Bad search' }] }), '').error).toBe('Bad search')
})

test('a review counts only when it is on the latest commit', () => {
  const review = (state: string, oid: string) => ({ viewerLatestReview: { state, commit: { oid } } })
  const nodes = [
    node(1),
    node(2, review('COMMENTED', 'head')),
    node(3, review('COMMENTED', 'old')),
    node(4, review('PENDING', 'head')),
    node(5, { isDraft: true }),
    node(6, { reviewDecision: 'APPROVED' }),
  ]
  const { todo, rest } = group(parseResponse(LIST, answer({ data: { search: { issueCount: 6, nodes } } }), '').prs)
  expect(todo.map(pr => pr.number)).toEqual([1, 3, 4])
  expect(rest.map(g => [g.key, g.prs.map(pr => pr.number)])).toEqual([
    ['drafts', [5]],
    ['approved', [6]],
    ['reviewed', [2]],
  ])
})

test('add takes a view link, or a name and a search', () => {
  const url = 'https://github.com/o/r/issues/views/MDQ6Vmlldz=='
  expect(parseAdd(url)).toEqual({ kind: 'view', url, repo: 'o/r' })
  expect(parseAdd('mine is:pr author:@me')).toEqual({ kind: 'query', search: { name: 'mine', query: 'is:pr author:@me' } })
  expect(parseAdd('"Two words" label:x')).toEqual({ kind: 'query', search: { name: 'Two words', query: 'is:pr label:x' } })
  for (const bad of ['', 'name', 'https://example.com/o/r/issues/views/1', 'https://github.com/o/r/pulls is:pr']) expect(parseAdd(bad)).toBe(null)
})

test('a view page gives its name, and its search limited to the repo', () => {
  const page = (view: object) => `<script>{"layouts":{"savedView":${JSON.stringify(view)},"x":1}}</script>`
  expect(parseView(page({ id: '1', name: 'Conventions', query: 'is:pr is:open label:"a b"' }), 'o/r')).toEqual({
    name: 'Conventions',
    query: 'repo:o/r is:pr is:open label:"a b"',
  })
  expect(parseView('<html>Sign in</html>', 'o/r')).toBe(null)
  expect(parseView(page({ name: 'No search' }), 'o/r')).toBe(null)
})
