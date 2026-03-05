import type { DemoKeys, HexKey, Key } from '../api/types'

// the sizes src/threebody/seeding.py expects
const SEED_BYTES = 32
const NONCE_BYTES = 16
// the value of the option both dropdowns show while a random key is in use
const RANDOM = ''

// the random seed goes straight to onChoose and is never kept, shown or logged here
export function randomKey(): HexKey {
  return { seed: randomHex(SEED_BYTES), nonce: randomHex(NONCE_BYTES) }
}

export function createKeyPicker(
  container: HTMLElement,
  keys: DemoKeys,
  onChoose: (key: Key) => void,
): void {
  const section = document.createElement('section')
  const heading = document.createElement('h2')
  heading.textContent = 'Key'

  const seed = dropdown(keys.seeds)
  const nonce = dropdown(keys.nonces.map((demoNonce) => demoNonce.name))
  // what each dropdown goes back to when the other leaves a random key
  let demoSeed = seed.value
  let demoNonce = nonce.value
  function chooseDemo(): void {
    demoSeed = seed.value === RANDOM ? demoSeed : seed.value
    demoNonce = nonce.value === RANDOM ? demoNonce : nonce.value
    seed.value = demoSeed
    nonce.value = demoNonce
    onChoose({ demo_seed: demoSeed, demo_nonce: demoNonce })
  }
  seed.addEventListener('change', chooseDemo)
  nonce.addEventListener('change', chooseDemo)

  const random = document.createElement('button')
  random.type = 'button'
  random.textContent = 'Random key'
  random.addEventListener('click', () => {
    seed.value = RANDOM
    nonce.value = RANDOM
    onChoose(randomKey())
  })

  const header = document.createElement('div')
  header.className = 'section-header'
  header.append(heading, random)
  const fields = document.createElement('div')
  fields.className = 'key-fields'
  fields.append(labelled('Seed', seed), labelled('Nonce', nonce))
  section.append(header, fields)
  container.append(section)
}

function dropdown(names: string[]): HTMLSelectElement {
  const select = document.createElement('select')
  const random = option('Random', RANDOM)
  random.hidden = true
  select.append(...names.map((name) => option(name, name)), random)
  return select
}

function option(text: string, value: string): HTMLOptionElement {
  const element = document.createElement('option')
  element.text = text
  element.value = value
  return element
}

function labelled(text: string, select: HTMLSelectElement): HTMLLabelElement {
  const label = document.createElement('label')
  label.append(text, select)
  return label
}

function randomHex(size: number): string {
  const bytes = crypto.getRandomValues(new Uint8Array(size))
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
}
