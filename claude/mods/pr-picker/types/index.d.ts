export type Pr = {
  number: number
  title: string
  url: string
  repo: string
  author: string
  isBot: boolean
  isDraft: boolean
  isApproved: boolean
  // Your latest submitted review is on the head commit, so there is nothing new to look at.
  isReviewed: boolean
  additions: number
  deletions: number
  checks: 'pass' | 'fail' | 'pending' | null
}

export type PrList = {
  key: string
  name: string
  query: string
  total: number
  prs: Pr[]
  // PRs GitHub found but would not show, because gh has no SSO access to their organization.
  blocked: number
  ssoUrl: string | null
  error: string | null
}

export type Search = { name: string; query: string }

export type View = { isLoading: boolean; active: string; lists: PrList[]; openGroups: string[] }

declare module 'claude-code' {
  interface PluginState {
    'pr-picker': { view: Shaped<View> }
  }
}
