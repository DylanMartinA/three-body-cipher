import { describe, expect, it, vi } from 'vitest'
import { createQueue, enqueue } from '../queue'

type Pending = { resolve: (answer: string) => void; reject: (error: Error) => void }

// a send whose answers come back only when the test says
function heldSend() {
  const pending = new Map<string, Pending>()
  const send = vi.fn(
    (request: string) =>
      new Promise<string>((resolve, reject) => pending.set(request, { resolve, reject })),
  )
  return { send, pending }
}

describe('queue', () => {
  it('sends one request at a time, then only the last of those that waited', async () => {
    const { send, pending } = heldSend()
    const onAnswer = vi.fn()
    const queue = createQueue(send, onAnswer)
    enqueue(queue, 'first')
    enqueue(queue, 'second')
    enqueue(queue, 'third')
    expect(send.mock.calls).toEqual([['first']])
    pending.get('first')!.resolve('first answer')
    await vi.waitFor(() => expect(send.mock.calls).toEqual([['first'], ['third']]))
    pending.get('third')!.resolve('third answer')
    await vi.waitFor(() => expect(onAnswer).toHaveBeenCalled())
    expect(onAnswer.mock.calls).toEqual([['third', 'third answer']])
  })

  it('never shows the answer for a request since replaced, even a failure', async () => {
    const { send, pending } = heldSend()
    const onAnswer = vi.fn()
    const queue = createQueue(send, onAnswer)
    enqueue(queue, 'first')
    enqueue(queue, 'second')
    pending.get('first')!.reject(new Error('Could not reach the server'))
    await vi.waitFor(() => expect(send).toHaveBeenCalledTimes(2))
    expect(onAnswer).not.toHaveBeenCalled()
  })

  it('hands on a failure as an error and is free again after it', async () => {
    const { send, pending } = heldSend()
    const onAnswer = vi.fn()
    const queue = createQueue(send, onAnswer)
    enqueue(queue, 'first')
    pending.get('first')!.reject(new Error('Bodies 1 and 2 start within 1e-05 of each other'))
    await vi.waitFor(() => expect(onAnswer).toHaveBeenCalled())
    const [request, answer] = onAnswer.mock.calls[0]
    expect(request).toBe('first')
    expect(answer).toEqual(new Error('Bodies 1 and 2 start within 1e-05 of each other'))
    enqueue(queue, 'second')
    expect(send).toHaveBeenLastCalledWith('second')
  })
})
