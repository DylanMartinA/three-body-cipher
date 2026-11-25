import { zoomKey } from './gestures'

const STEPS = [
  'Press Play and watch the bright, keyed orbit pull away from the faint public one.',
  'Change Spread to see how far the key moves it.',
  'In Message, encrypt some text, then decrypt it with the demo key and with the wrong key.',
]

// what the static page is and what to try, open when the page loads
export function fillGuide(body: HTMLElement): void {
  const intro = document.createElement('p')
  intro.className = 'guide-intro'
  intro.textContent =
    'Three bodies orbit under gravity. A secret key moves their starting positions by tiny ' +
    "amounts, and the moved orbit's motion becomes the stream of bytes that encrypts your message."
  const steps = document.createElement('ol')
  steps.className = 'guide-steps'
  for (const text of STEPS) {
    const step = document.createElement('li')
    step.textContent = text
    steps.append(step)
  }
  const view = document.createElement('p')
  view.className = 'guide-view'
  view.textContent =
    `View: drag to rotate · ${zoomKey()} + scroll, or pinch, to zoom · right‑drag to pan · ` +
    'Reset view to return. On a phone, use two fingers.'
  body.append(intro, steps, view)
}
