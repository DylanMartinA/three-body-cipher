// the server finishes every run it starts, so one request of a kind at a time; requests made
// meanwhile wait, and only the last of them is sent
export type Queue<Request, Answer> = {
  send: (request: Request) => Promise<Answer>
  // only the last request's answer arrives, so one for a request since replaced is never shown
  onAnswer: (request: Request, answer: Answer | Error) => void
  busy: boolean
  waiting: Request | null
}

export function createQueue<Request, Answer>(
  send: (request: Request) => Promise<Answer>,
  onAnswer: (request: Request, answer: Answer | Error) => void,
): Queue<Request, Answer> {
  return { send, onAnswer, busy: false, waiting: null }
}

export function enqueue<Request, Answer>(queue: Queue<Request, Answer>, request: Request): void {
  if (queue.busy) queue.waiting = request
  else void sendNow(queue, request)
}

async function sendNow<Request, Answer>(
  queue: Queue<Request, Answer>,
  request: Request,
): Promise<void> {
  queue.busy = true
  let answer: Answer | Error
  try {
    answer = await queue.send(request)
  } catch (error) {
    answer = error as Error
  }
  queue.busy = false
  if (queue.waiting !== null) {
    const next = queue.waiting
    queue.waiting = null
    void sendNow(queue, next)
    return
  }
  queue.onAnswer(request, answer)
}
