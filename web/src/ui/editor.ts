import type { BodyValues } from '../api/types'
import { significant } from './format'

type Field = keyof BodyValues

const FIELDS: Field[] = ['mass', 'x', 'y', 'z', 'vx', 'vy', 'vz']
// a pixel of drag moves a value this far
const SCRUB_STEP = 1e-3
// a press that moves less than this is a click, which starts typing instead
const DRAG_THRESHOLD = 3

export type Editor = {
  // full precision; the fields only show it rounded
  system: BodyValues[]
  fields: HTMLInputElement[][]
}

// settled is false while a drag or typing is still going on
export type OnEdit = (system: BodyValues[], settled: boolean) => void

// without onEdit the values only show, since the static site has no simulation to send edits to
export function createEditor(
  container: HTMLElement,
  bodies: number,
  onEdit: OnEdit | null,
): Editor {
  const grid = document.createElement('div')
  grid.className = 'editor'
  grid.append(document.createElement('span'))
  for (let body = 0; body < bodies; body += 1) {
    const heading = document.createElement('span')
    heading.className = `editor-body body-${body + 1}`
    heading.textContent = String(body + 1)
    grid.append(heading)
  }
  const editor: Editor = { system: [], fields: [] }
  for (let body = 0; body < bodies; body += 1) editor.fields.push([])
  for (const field of FIELDS) {
    const label = document.createElement('span')
    label.className = 'editor-field'
    label.textContent = field
    grid.append(label)
    for (let body = 0; body < bodies; body += 1) {
      const input =
        onEdit === null ? valueField(body, field) : numberField(editor, body, field, onEdit)
      editor.fields[body].push(input)
      grid.append(input)
    }
  }
  container.append(grid)
  return editor
}

export function showSystem(editor: Editor, system: BodyValues[]): void {
  editor.system = system.map((body) => ({ ...body }))
  editor.fields.forEach((inputs, body) =>
    inputs.forEach((input, index) => {
      input.value = significant(editor.system[body][FIELDS[index]])
      input.removeAttribute('aria-invalid')
    }),
  )
}

// a number typed in, or blank, or a mass that isn't positive, is left out until it is fixed
function parseField(text: string, field: Field): number | null {
  if (text.trim() === '') return null
  const value = Number(text)
  if (!Number.isFinite(value)) return null
  if (field === 'mass' && value <= 0) return null
  return value
}

function valueField(body: number, field: Field): HTMLInputElement {
  const input = document.createElement('input')
  input.type = 'text'
  input.readOnly = true
  input.className = `body-${body + 1}`
  input.setAttribute('aria-label', `Body ${body + 1} ${field}`)
  return input
}

function numberField(editor: Editor, body: number, field: Field, onEdit: OnEdit): HTMLInputElement {
  const input = valueField(body, field)
  input.readOnly = false
  input.inputMode = 'decimal'
  input.autocomplete = 'off'
  input.spellcheck = false

  const value = () => editor.system[body][field]
  function set(next: number, settled: boolean): void {
    editor.system[body] = { ...editor.system[body], [field]: next }
    onEdit(
      editor.system.map((values) => ({ ...values })),
      settled,
    )
  }

  let press: { x: number; start: number; dragging: boolean } | null = null
  input.addEventListener('pointerdown', (event) => {
    if (document.activeElement === input || event.button !== 0) return
    // held off so a drag doesn't select text; a plain click focuses on release
    event.preventDefault()
    input.setPointerCapture(event.pointerId)
    press = { x: event.clientX, start: value(), dragging: false }
  })
  input.addEventListener('pointermove', (event) => {
    if (!press) return
    const moved = event.clientX - press.x
    if (!press.dragging && Math.abs(moved) < DRAG_THRESHOLD) return
    press.dragging = true
    let next = press.start + moved * SCRUB_STEP
    if (field === 'mass') next = Math.max(next, SCRUB_STEP)
    input.value = significant(next)
    set(next, false)
  })
  input.addEventListener('pointerup', () => {
    if (!press) return
    const dragged = press.dragging
    press = null
    if (dragged) set(value(), true)
    else input.focus()
  })
  input.addEventListener('pointercancel', () => {
    if (press?.dragging) set(value(), true)
    press = null
  })

  // typing starts from the full value, so nothing is lost to the rounding on show
  let typed = false
  input.addEventListener('focus', () => {
    typed = false
    input.value = String(value())
    input.select()
  })
  input.addEventListener('input', () => {
    const parsed = parseField(input.value, field)
    if (parsed === null) {
      input.setAttribute('aria-invalid', 'true')
      return
    }
    input.removeAttribute('aria-invalid')
    typed = true
    set(parsed, false)
  })
  input.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') input.blur()
  })
  input.addEventListener('blur', () => {
    input.value = significant(value())
    input.removeAttribute('aria-invalid')
    if (typed) set(value(), true)
  })
  return input
}
