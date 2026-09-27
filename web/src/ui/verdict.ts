import type { Verdict } from '../api/types'

// bodies are counted from 1 on screen
export function verdictText({ reason, body_index, time }: Verdict): string {
  const when = time === null ? 'during the warm-up' : `at t = ${time.toFixed(1)}`
  switch (reason) {
    case null:
      return 'Usable'
    case 'unbound':
      return 'Unbound, so the bodies fly apart'
    case 'stall':
      return `The integrator stalls ${when}`
    case 'drift':
      return `Energy drifts ${when}`
    case 'escape':
      return `Body ${body_index! + 1} escapes ${when}`
    case 'leaving':
      return `Body ${body_index! + 1} leaves ${when}`
  }
}
