import type { EngineInterface, McpToolName, On, ToolCallArgs, ToolCallResult } from 'claude-code'

// Every jr reply also notifies the user in Slack and jr's inbox. When Claude asked the question,
// Claude reads the answer, so those replies are marked read in jr to spare the user a second copy.
// The user's own threads are never touched: a thread counts only after Claude starts it
// or sends to it, and only the messages from then on that are Claude's or answer Claude.

// The jr connector's server id differs per account, so its tools are matched by name.
const JR_TOOL = /^(mcp__.+?)__(createThread|sendMessage|getThread|listThreadMessages)$/
const KEY = 'jrMarkAsRead:'
// A reply can come days later (the next sync), but the store is capped, so old entries go.
const KEEP_MS = 14 * 24 * 60 * 60 * 1000

type Message = { seq?: unknown; messageId?: unknown; role?: unknown }
// `from`: the newest seq before Claude's first message; `read`: the last reply marked read.
type Orchestrated = { server: McpToolName; from: number | null; sent: string[]; read: number; at: number }

function parse(r: { text?: string; result?: unknown }): Record<string, unknown> | null {
  try {
    const v = JSON.parse(r.text ?? '')
    if (v && typeof v === 'object') return v as Record<string, unknown>
  } catch {}
  const sc = (r.result as { structuredContent?: unknown } | undefined)?.structuredContent
  return sc && typeof sc === 'object' ? (sc as Record<string, unknown>) : null
}

// A cursor is `<base64url JSON>.<signature>` holding the seq it points after. It is jr's own
// format, so a cursor that does not decode falls back to the seq of Claude's message once seen.
function cursorSeq(cursor: unknown): number | null {
  if (typeof cursor !== 'string') return null
  try {
    const b64 = (cursor.split('.')[0] ?? '').replace(/-/g, '+').replace(/_/g, '/')
    const body = JSON.parse(atob(b64.padEnd(Math.ceil(b64.length / 4) * 4, '='))) as { seq?: unknown }
    return typeof body.seq === 'number' ? body.seq : null
  } catch {
    return null
  }
}

async function prune($: EngineInterface, now: number) {
  for (const key of await $.store.keys()) {
    if (!key.startsWith(KEY)) continue
    const v = (await $.store.get(key)) as Orchestrated | undefined
    if (!v || now - v.at > KEEP_MS) await $.store.delete(key)
  }
}

async function remember($: EngineInterface, server: McpToolName, threadId: string, out: Record<string, unknown>) {
  const now = Date.now()
  const key = KEY + threadId
  const was = (await $.store.get(key)) as Orchestrated | undefined
  const from = cursorSeq(out.cursor)
  await $.store.set(key, {
    server,
    // A later send keeps the earlier start, so replies to the first message still count.
    from: was?.from ?? from,
    sent: [...new Set([...(was?.sent ?? []), ...(typeof out.messageId === 'string' ? [out.messageId] : [])])],
    read: was?.read ?? -1,
    at: now,
  } satisfies Orchestrated)
  await prune($, now)
}

const numbered = (messages: unknown) =>
  (Array.isArray(messages) ? (messages as Message[]) : [])
    .filter((m): m is Message & { seq: number } => typeof m?.seq === 'number')
    .sort((a, b) => a.seq - b.seq)

// The jr server's id is only known at runtime, so its tool names are not in the typed tool list.
const callJr = ($: EngineInterface, server: McpToolName, name: string, input: object) =>
  $.tool.call({ tool: `${server}__${name}`, ...input } as unknown as ToolCallArgs)

async function markRead($: EngineInterface, server: McpToolName, name: string, threadId: string, out: Record<string, unknown>) {
  const key = KEY + threadId
  const v = (await $.store.get(key)) as Orchestrated | undefined
  if (!v || v.server !== server) return
  const newest = numbered([...(Array.isArray(out.messages) ? out.messages : []), out.lastReply]).at(-1)?.seq
  if (newest === undefined || newest <= v.read) return

  // A reply does not name the message it answers, so its place in the thread has to tell. getThread
  // can return the last reply alone, which could answer the user, so the messages before it are read.
  let page: Record<string, unknown> | null = out
  if (name === 'getThread') {
    const r = await callJr($, server, 'listThreadMessages', { threadId, limit: 50 })
    page = r.deny || r.isError ? null : parse(r)
  }
  const messages = numbered(page?.messages)
  const isClaudes = (m: Message) => typeof m.messageId === 'string' && v.sent.includes(m.messageId)
  const first = messages.find(isClaudes)
  const from = v.from ?? (first ? first.seq - 1 : null)
  if (!page || from === null) return
  const start = Math.max(from, v.read)
  // With a gap after `start`, a message from the user could be in it.
  if (page.nextCursor && !(messages[0] && messages[0].seq <= start + 1)) return

  let upTo = v.read
  // A turn that was running when Claude sent can still answer someone else first.
  let answersClaude = v.read > from
  let handedBack = false
  for (const m of messages) {
    if (m.seq <= start) continue
    if (m.seq > newest) break
    if (isClaudes(m)) answersClaude = true
    else if (m.role === 'assistant' && answersClaude) upTo = m.seq
    else {
      // A message Claude did not cause (the user typing in Slack, a reply to them) hands the
      // thread back: it and everything after it stay unread for the user.
      handedBack = true
      break
    }
  }
  if (upTo > v.read) {
    const r = await callJr($, server, 'markThreadRead', { threadId, lastReadSeq: upTo }).catch(() => null)
    if (r && !r.deny && !r.isError) v.read = upTo
  }
  if (handedBack) await $.store.delete(key)
  else await $.store.set(key, { ...v, from, at: Date.now() } satisfies Orchestrated)
}

// `server` is the tool name less its last part, so the mark goes to the same jr connector.
async function note($: EngineInterface, tool: string, input: { threadId?: unknown }, r: ToolCallResult) {
  const [, server, name] = tool.match(JR_TOOL) ?? []
  const out = parse(r)
  const threadId = typeof input.threadId === 'string' ? input.threadId : out?.threadId
  // jr answers each of these with a cursor (a list, with nextCursor); another server's
  // tool of the same name does not.
  const isJr = typeof out?.cursor === 'string' || (name === 'listThreadMessages' && Array.isArray(out?.messages))
  if (!server || !out || !isJr || typeof threadId !== 'string') return
  if (name === 'createThread' || name === 'sendMessage') await remember($, server as McpToolName, threadId, out)
  else await markRead($, server as McpToolName, name!, threadId, out)
}

export function registerJrMarkAsRead(on: On) {
  on('tool.call', { tool: JR_TOOL }, async ($, e, next) => {
    const r = await next(e)
    if (r.deny || r.isError) return r
    // Read state is a convenience; the model gets its answer whatever happens here.
    await note($, e.tool, e as { threadId?: unknown }, r).catch(err =>
      $.ui.log(`jr-mark-as-read: read state not updated: ${String((err as Error).message ?? err)}`),
    )
    return r
  })
}
