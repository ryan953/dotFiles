import { expect, mock, test } from 'claude-code/testing'

const JR = 'mcp__00000000-0000-4000-8000-000000000000'
const jrCursor = (id: string, seq: number) => `${btoa(JSON.stringify({ conversationId: id, seq, version: 1 })).replace(/=+$/, '')}.sig`

function jr(on: any, conversations: Record<string, any[]>) {
  const marks: any[] = []
  mock.store(on, {})
  on('tool.call', (_: unknown, e: any) => {
    const id = e.conversationId ?? 'local:web:new'
    const list = (conversations[id] ??= [])
    const tail = list.at(-1)?.seq ?? -1
    const answer = (v: object) => ({ result: {}, text: JSON.stringify(v) })
    switch (e.tool.split('__').pop()) {
      case 'createConversation':
      case 'sendMessage': {
        const messageId = `api-msg:${list.length}`
        list.push({ seq: tail + 1, messageId, role: 'user', author: 'Ryan' })
        return answer({ conversationId: id, messageId, pendingMessages: [{ messageId }], cursor: jrCursor(id, tail) })
      }
      case 'getConversation':
        return answer({ conversation: { conversationId: id }, messages: list, cursor: jrCursor(id, tail + 2) })
      case 'listConversationMessages':
        return answer({ messages: list })
      case 'markConversationRead':
        marks.push(e)
        return answer({ lastReadSeq: e.lastReadSeq })
    }
    return { result: {}, text: 'unknown tool', isError: true }
  })
  return marks
}

const reply = (seq: number, to: string) => ({ seq, messageId: `turn_${to.replace(/:/g, '_')}:assistant:1`, role: 'assistant' })

test('a jr conversation Claude started is marked read up to the newest reply it read', async ($, on) => {
  const conversations: Record<string, any[]> = {}
  const marks = jr(on, conversations)
  await $.tool.call({ tool: `${JR}__createConversation`, message: 'Is anything left?' })
  conversations['local:web:new']!.push(reply(11, 'api-msg:0'))

  await $.tool.call({ tool: `${JR}__getConversation`, conversationId: 'local:web:new' })
  expect(marks).toEqual([expect.objectContaining({ tool: `${JR}__markConversationRead`, conversationId: 'local:web:new', lastReadSeq: 11 })])

  // Nothing new since: no second call.
  await $.tool.call({ tool: `${JR}__listConversationMessages`, conversationId: 'local:web:new' })
  expect(marks.length).toBe(1)
})

test('a jr conversation the user chats in is never marked read', async ($, on) => {
  const slack = 'slack:D00000000:1700000001.000001'
  const conversations: Record<string, any[]> = {
    [slack]: [{ seq: 4, messageId: 'slack:1700000001.000001', role: 'user' }, reply(9, 'slack:1700000001.000001')],
  }
  const marks = jr(on, conversations)
  await $.tool.call({ tool: `${JR}__getConversation`, conversationId: slack })
  await $.tool.call({ tool: `${JR}__listConversationMessages`, conversationId: slack })
  expect(marks).toEqual([])
})

test('a jr conversation goes back to the user at the first message Claude did not cause', async ($, on) => {
  const slack = 'slack:D00000000:1700000002.000002'
  const conversations: Record<string, any[]> = { [slack]: [{ seq: 2, messageId: 'slack:old', role: 'user' }, reply(5, 'slack:old')] }
  const marks = jr(on, conversations)
  await $.tool.call({ tool: `${JR}__sendMessage`, conversationId: slack, message: 'Is anything left?' })
  // Claude's question (6), jr's answer (8), then the user types in Slack (9) and jr answers them (12).
  conversations[slack]!.push(reply(8, 'api-msg:2'), { seq: 9, messageId: 'slack:new', role: 'user' }, reply(12, 'slack:new'))

  await $.tool.call({ tool: `${JR}__getConversation`, conversationId: slack })
  expect(marks.map(m => m.lastReadSeq)).toEqual([8])

  conversations[slack]!.push(reply(14, 'slack:new'))
  await $.tool.call({ tool: `${JR}__getConversation`, conversationId: slack })
  expect(marks.length).toBe(1)
})
