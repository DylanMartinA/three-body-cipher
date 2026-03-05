import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { HexKey, Key } from '../../api/types'
import { createKeyPicker, randomKey } from '../keyPicker'

const keys = {
  seeds: ['demo seed 2', 'demo seed 3', 'demo seed 5'],
  nonces: [
    { name: 'demo nonce 2', nonce: '310b586b748a6ce4c95f15e8e88d0051' },
    { name: 'demo nonce 3', nonce: '01399fe8a38c985378f4431d3823f9c5' },
  ],
}

let onChoose: ReturnType<typeof vi.fn<(key: Key) => void>>
let seed: HTMLSelectElement
let nonce: HTMLSelectElement
let random: HTMLButtonElement

beforeEach(() => {
  document.body.innerHTML = ''
  onChoose = vi.fn<(key: Key) => void>()
  document.body.append(createKeyPicker(keys, onChoose))
  ;[seed, nonce] = document.querySelectorAll('select')
  random = document.querySelector('button') as HTMLButtonElement
})

function choose(select: HTMLSelectElement, value: string): void {
  select.value = value
  select.dispatchEvent(new Event('change'))
}

function shown(select: HTMLSelectElement): string {
  return select.selectedOptions[0].text
}

describe('createKeyPicker', () => {
  it('lists the demo seeds and nonces by name', () => {
    const visible = (select: HTMLSelectElement) =>
      [...select.options].filter((option) => !option.hidden).map((option) => option.text)
    expect(visible(seed)).toEqual(keys.seeds)
    expect(visible(nonce)).toEqual(['demo nonce 2', 'demo nonce 3'])
  })

  it('selects the first demo key', () => {
    expect([seed.value, nonce.value]).toEqual(['demo seed 2', 'demo nonce 2'])
  })

  it('chooses a demo seed with the selected nonce', () => {
    choose(seed, 'demo seed 3')
    expect(onChoose).toHaveBeenLastCalledWith({
      demo_seed: 'demo seed 3',
      demo_nonce: 'demo nonce 2',
    })
  })

  it('chooses a demo nonce with the selected seed', () => {
    choose(nonce, 'demo nonce 3')
    expect(onChoose).toHaveBeenLastCalledWith({
      demo_seed: 'demo seed 2',
      demo_nonce: 'demo nonce 3',
    })
  })

  it('chooses a fresh random key', () => {
    random.click()
    random.click()
    const [first, second] = onChoose.mock.calls.map((call) => call[0] as HexKey)
    expect(first.seed).toMatch(/^[0-9a-f]{64}$/)
    expect(first.nonce).toMatch(/^[0-9a-f]{32}$/)
    expect(second.seed).not.toBe(first.seed)
  })

  it('shows Random in both dropdowns while a random key is in use', () => {
    random.click()
    expect([shown(seed), shown(nonce)]).toEqual(['Random', 'Random'])
  })

  it('goes back to the last demo nonce when a demo seed follows a random key', () => {
    choose(nonce, 'demo nonce 3')
    random.click()
    choose(seed, 'demo seed 5')
    expect(onChoose).toHaveBeenLastCalledWith({
      demo_seed: 'demo seed 5',
      demo_nonce: 'demo nonce 3',
    })
    expect(shown(nonce)).toBe('demo nonce 3')
  })

  it('keeps the random seed off the page, out of storage and out of the url', () => {
    random.click()
    const { seed: secret } = onChoose.mock.calls[0][0] as HexKey
    expect(document.documentElement.outerHTML).not.toContain(secret)
    expect(seed.value).not.toContain(secret)
    expect(window.location.href).not.toContain(secret)
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })
})

describe('randomKey', () => {
  it('uses the platform random source', () => {
    const getRandomValues = vi.spyOn(crypto, 'getRandomValues')
    randomKey()
    expect(getRandomValues).toHaveBeenCalledTimes(2)
    getRandomValues.mockRestore()
  })
})
