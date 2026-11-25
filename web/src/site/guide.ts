import { button } from '../ui/copyable'
import { zoomKey } from './gestures'

const STEPS = [
  'Watch the bright, keyed orbit pull away from the faint public one. Pause and the time ' +
    'slider let you stop and scrub.',
  'Change Spread to see how far the key moves it.',
  'In Message, encrypt some text, then decrypt it with the demo key and with the wrong key.',
]

// what the static page is and what to try, in a card that How to use brings back once closed. Both
// go before the panel, which a phone shows them above
export function createGuide(panel: HTMLElement): HTMLElement {
  const name = document.createElement('span')
  name.id = 'guide-name'
  name.className = 'section-name'
  name.textContent = 'Guide'
  const close = button('Close')
  const head = document.createElement('div')
  head.className = 'guide-head'
  head.append(name, close)
  const intro = document.createElement('p')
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
  const card = document.createElement('section')
  card.className = 'guide'
  card.setAttribute('aria-labelledby', name.id)
  card.append(head, intro, steps, view)

  const reopen = button('How to use')
  reopen.className = 'guide-open'
  // open on every load except between the phone layout and 1200px, where the card and the panel
  // would leave the orbit little room
  card.hidden = matchMedia('(800px <= width < 1200px)').matches
  reopen.hidden = !card.hidden
  close.addEventListener('click', () => {
    card.hidden = true
    reopen.hidden = false
    reopen.focus()
  })
  reopen.addEventListener('click', () => {
    reopen.hidden = true
    card.hidden = false
    close.focus()
  })
  panel.before(card, reopen)
  return card
}
