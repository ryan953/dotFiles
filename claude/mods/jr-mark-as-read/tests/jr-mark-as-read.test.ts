import { expect, mock, test } from 'claude-code/testing'

const JR = 'mcp__00000000-0000-4000-8000-000000000000'
const jrCursor = (id: string, seq: number) => `${btoa(JSON.stringify({ threadId: id, seq, version: 1 })).replace(/=+$/, '')}.sig`

function jr(on: any, threads: Record<string, any[]>) {
  const marks: any[] = []
  const lists: any[] = []
  mock.store(on, {})
  on('tool.call', (_: unknown, e: any) => {
    const id = e.threadId ?? 'local:web:new'
    const list = (threads[id] ??= [])
    const tail = list.at(-1)?.seq ?? -1
    const answer = (v: object) => ({ result: {}, text: JSON.stringify(v) })
    switch (e.tool.split('__').pop()) {
      case 'createThread':
      case 'sendMessage': {
        const messageId = `api-msg:${list.length}`
        list.push({ seq: tail + 1, messageId, role: 'user', author: 'Ryan' })
        // Everyone's unread messages are pending, not only the one just sent.
        return answer({ threadId: id, messageId, pendingMessages: [{ messageId: 'slack:queued' }, { messageId }], cursor: jrCursor(id, tail) })
      }
      case 'getThread':
        return answer({ thread: { threadId: id }, lastReply: list.findLast(m => m.role === 'assistant'), pendingMessages: [], cursor: jrCursor(id, tail + 2) })
      case 'listThreadMessages':
        lists.push(e)
        return answer({ messages: list.slice(-(e.limit ?? 10)), ...(list.length > (e.limit ?? 10) ? { nextCursor: jrCursor(id, 0) } : {}) })
      case 'markThreadRead':
        marks.push(e)
        return answer({ lastReadSeq: e.lastReadSeq })
    }
    return { result: {}, text: 'unknown tool', isError: true }
  })
  return Object.assign(marks, { lists })
}

// The id starts with the turn's own id, which says nothing about the message it answers.
const reply = (seq: number) => ({ seq, messageId: `00000000-0000-4000-8000-${String(seq).padStart(12, '0')}:assistant:${seq - 1}`, role: 'assistant' })
const typed = (seq: number, messageId = `slack:${seq}`) => ({ seq, messageId, role: 'user' })

test('a jr thread Claude started is marked read up to the newest reply it read', async ($, on) => {
  const threads: Record<string, any[]> = {}
  const marks = jr(on, threads)
  await $.tool.call({ tool: `${JR}__createThread`, message: 'Is anything left?' })
  threads['local:web:new']!.push(reply(11))

  await $.tool.call({ tool: `${JR}__getThread`, threadId: 'local:web:new' })
  // The mod's own listThreadMessages call does not start the mod again.
  expect(marks.lists.length).toBe(1)
  expect([...marks]).toEqual([expect.objectContaining({ tool: `${JR}__markThreadRead`, threadId: 'local:web:new', lastReadSeq: 11 })])

  // Nothing new since: no second call.
  await $.tool.call({ tool: `${JR}__listThreadMessages`, threadId: 'local:web:new' })
  expect(marks.length).toBe(1)
})

test('a jr thread the user chats in is never marked read', async ($, on) => {
  const slack = 'slack:D00000000:1700000001.000001'
  const threads: Record<string, any[]> = {
    [slack]: [typed(4), reply(9)],
  }
  const marks = jr(on, threads)
  await $.tool.call({ tool: `${JR}__getThread`, threadId: slack })
  await $.tool.call({ tool: `${JR}__listThreadMessages`, threadId: slack })
  expect(marks.length).toBe(0)
})

test('a jr thread goes back to the user at the first message Claude did not cause', async ($, on) => {
  const slack = 'slack:D00000000:1700000002.000002'
  const threads: Record<string, any[]> = { [slack]: [typed(2), reply(5)] }
  const marks = jr(on, threads)
  await $.tool.call({ tool: `${JR}__sendMessage`, threadId: slack, message: 'Is anything left?' })
  // Claude's question (6), jr's answer (8), then the user types in Slack (9) and jr answers them (12).
  threads[slack]!.push(reply(8), typed(9), reply(12))

  await $.tool.call({ tool: `${JR}__getThread`, threadId: slack })
  expect(marks.map(m => m.lastReadSeq)).toEqual([8])

  threads[slack]!.push(reply(14))
  await $.tool.call({ tool: `${JR}__getThread`, threadId: slack })
  expect(marks.length).toBe(1)
})

test('a reply to the user that lands after Claude sent stays unread', async ($, on) => {
  const id = 'slack:D00000000:1700000003.000003'
  const threads: Record<string, any[]> = { [id]: [typed(2)] }
  const marks = jr(on, threads)
  await $.tool.call({ tool: `${JR}__sendMessage`, threadId: id, message: 'Is anything left?' })
  // The turn that was running answers the user (4) before jr reads Claude's message (5).
  threads[id] = [typed(2), reply(4), typed(5, 'api-msg:1'), reply(9)]
  await $.tool.call({ tool: `${JR}__getThread`, threadId: id })
  expect(marks.length).toBe(0)
})

test('a message the user had queued when Claude sent is not taken for Claude\'s', async ($, on) => {
  const id = 'local:web:new'
  const threads: Record<string, any[]> = {}
  const marks = jr(on, threads)
  await $.tool.call({ tool: `${JR}__createThread`, message: 'Is anything left?' })
  threads[id]!.push(reply(3), typed(4, 'slack:queued'), reply(8))
  await $.tool.call({ tool: `${JR}__getThread`, threadId: id })
  expect(marks.map(m => m.lastReadSeq)).toEqual([3])
})

test('nothing is marked read when older messages were left out', async ($, on) => {
  const id = 'local:web:new'
  const threads: Record<string, any[]> = {}
  const marks = jr(on, threads)
  await $.tool.call({ tool: `${JR}__createThread`, message: 'Is anything left?' })
  threads[id]!.push(typed(1), ...Array.from({ length: 60 }, (_, i) => reply(i + 2)))
  await $.tool.call({ tool: `${JR}__getThread`, threadId: id })
  expect(marks.length).toBe(0)
})
