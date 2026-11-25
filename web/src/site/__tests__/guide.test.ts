import { afterEach, describe, expect, it, vi } from 'vitest'
import { fillGuide } from '../guide'

afterEach(() => {
  vi.unstubAllGlobals()
})

function guideOn(platform: string): string {
  vi.stubGlobal('navigator', { platform })
  const body = document.createElement('div')
  fillGuide(body)
  return body.querySelector('.guide-view')!.textContent
}

describe('fillGuide', () => {
  it('names the zoom key the way the zoom hint does', () => {
    expect(guideOn('MacIntel')).toContain('⌘ + scroll, or pinch, to zoom')
    expect(guideOn('Win32')).toContain('Ctrl + scroll, or pinch, to zoom')
  })
})
