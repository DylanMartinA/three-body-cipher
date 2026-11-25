import { afterEach, describe, expect, it, vi } from 'vitest'
import { createGuide } from '../guide'

afterEach(() => {
  vi.unstubAllGlobals()
})

function guideOn(platform: string): string {
  vi.stubGlobal('navigator', { platform })
  const card = createGuide(document.createElement('aside'))
  return card.querySelector('.guide-view')!.textContent
}

function button(text: string): HTMLButtonElement {
  return [...document.querySelectorAll('button')].find(
    (element) => element.textContent === text,
  ) as HTMLButtonElement
}

describe('createGuide', () => {
  it('names the zoom key the way the zoom hint does', () => {
    expect(guideOn('MacIntel')).toContain('⌘ + scroll, or pinch, to zoom')
    expect(guideOn('Win32')).toContain('Ctrl + scroll, or pinch, to zoom')
  })

  it('goes before the panel, open, and How to use brings it back once closed', () => {
    document.body.innerHTML = '<aside id="panel"></aside>'
    const panel = document.getElementById('panel')!
    const card = createGuide(panel)
    expect(card.nextElementSibling!.nextElementSibling).toBe(panel)
    expect(card.hidden).toBe(false)
    expect(button('How to use').hidden).toBe(true)
    button('Close').click()
    expect(card.hidden).toBe(true)
    expect(button('How to use').hidden).toBe(false)
    expect(document.activeElement).toBe(button('How to use'))
    button('How to use').click()
    expect(card.hidden).toBe(false)
    expect(button('How to use').hidden).toBe(true)
    expect(document.activeElement).toBe(button('Close'))
  })
})
