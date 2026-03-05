import type { Derivation, Key } from './api/types'

export type KeyChoices = {
  derive: (key: Key) => Promise<Derivation>
  show: (derivation: Derivation) => void
  report: (text: string, failed: boolean) => void
}

// a slow derivation can finish after a newer choice, so only the latest choice is shown or reported
export function keyChooser({ derive, show, report }: KeyChoices): (key: Key) => Promise<void> {
  let latest = 0
  async function choose(key: Key): Promise<void> {
    const choice = ++latest
    report(`Deriving ${describe(key)}`, false)
    try {
      const derivation = await derive(key)
      if (choice !== latest) return
      show(derivation)
      report(`Showing ${describe(key)}`, false)
    } catch (error) {
      if (choice === latest) report((error as Error).message, true)
    }
  }
  return choose
}

// hex keys only ever come from the random key button
function describe(key: Key): string {
  return 'seed' in key ? 'a random key' : `${key.demo_seed} with ${key.demo_nonce}`
}
