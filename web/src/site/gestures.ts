import { TOUCH } from 'three'
import type { OrbitControls } from 'three/addons/controls/OrbitControls.js'

const HINT_MS = 1500

// the page scrolls over the scene: a plain wheel passes by, and ctrl or cmd with the wheel zooms, as
// does a trackpad pinch, which browsers send as a wheel with ctrlKey. One finger scrolls the page
// and two rotate and zoom. Each way in gets a hint the first time
export function scrollPastScene(
  scene: HTMLElement,
  canvas: HTMLCanvasElement,
  controls: OrbitControls,
): void {
  const hint = document.createElement('p')
  hint.className = 'scene-hint'
  hint.setAttribute('aria-hidden', 'true')
  scene.append(hint)
  const given = new Set<string>()
  function once(text: string): void {
    if (given.has(text)) return
    given.add(text)
    hint.textContent = text
    hint.classList.add('shown')
    setTimeout(() => hint.classList.remove('shown'), HINT_MS)
  }

  // caught on the way down, so OrbitControls on the canvas never sees it
  scene.addEventListener(
    'wheel',
    (event) => {
      if (event.target !== canvas || event.ctrlKey || event.metaKey) return
      event.stopPropagation()
      once(`Use ${zoomKey()} + scroll to zoom`)
    },
    { capture: true },
  )
  controls.touches = { ONE: null, TWO: TOUCH.DOLLY_ROTATE }
  // OrbitControls turns every touch gesture off; vertical swipes go back to the page
  canvas.style.touchAction = 'pan-y'
  canvas.addEventListener('pointerdown', (event) => {
    if (event.pointerType === 'touch') once('Use two fingers to rotate and zoom')
  })
}

export function zoomKey(): string {
  return navigator.platform.startsWith('Mac') ? '⌘' : 'Ctrl'
}
