import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { BodyValues } from '../../api/types'
import { type Editor, type OnEdit, createEditor, showSystem } from '../editor'

const FIGURE_EIGHT: BodyValues[] = [
  { mass: 1, x: 0.97000436, y: -0.24308753, z: 0, vx: 0.466203685, vy: 0.43236573, vz: 0 },
  { mass: 1, x: -0.97000436, y: 0.24308753, z: 0, vx: 0.466203685, vy: 0.43236573, vz: 0 },
  { mass: 1, x: 0, y: 0, z: 0, vx: -0.93240737, vy: -0.86473146, vz: 0 },
]
// the fields' order in each body's column
const MASS = 0
const X = 1

let editor: Editor
let onEdit: ReturnType<typeof vi.fn<OnEdit>>

beforeEach(() => {
  document.body.innerHTML = ''
  onEdit = vi.fn<OnEdit>()
  editor = createEditor(document.body, 3, onEdit)
  showSystem(editor, FIGURE_EIGHT)
})

function pointer(input: HTMLInputElement, type: string, clientX: number): void {
  input.dispatchEvent(new PointerEvent(type, { clientX, pointerId: 1, bubbles: true }))
}

function drag(input: HTMLInputElement, pixels: number): void {
  pointer(input, 'pointerdown', 100)
  pointer(input, 'pointermove', 100 + pixels)
}

function type(input: HTMLInputElement, text: string): void {
  input.value = text
  input.dispatchEvent(new Event('input'))
}

describe('showing a system', () => {
  it('rounds the fields to four significant figures and keeps the full values', () => {
    expect(editor.fields[0][X].value).toBe('0.9700')
    expect(editor.fields[1][X + 1].value).toBe('0.2431')
    expect(editor.system).toEqual(FIGURE_EIGHT)
  })

  it('shows the full value while a field has focus, and leaves it alone if nothing is typed', () => {
    const input = editor.fields[0][X]
    input.focus()
    expect(input.value).toBe('0.97000436')
    input.blur()
    expect(input.value).toBe('0.9700')
    expect(onEdit).not.toHaveBeenCalled()
    expect(editor.system).toEqual(FIGURE_EIGHT)
  })
})

describe('scrubbing', () => {
  it('moves the full value a thousandth a pixel while dragging, and settles on release', () => {
    const input = editor.fields[0][X]
    drag(input, 40)
    const dragged = 0.97000436 + 40 * 1e-3
    expect(input.value).toBe('1.010')
    expect(onEdit).toHaveBeenLastCalledWith(
      [{ ...FIGURE_EIGHT[0], x: dragged }, FIGURE_EIGHT[1], FIGURE_EIGHT[2]],
      false,
    )
    pointer(input, 'pointerup', 140)
    expect(onEdit).toHaveBeenLastCalledWith(
      [{ ...FIGURE_EIGHT[0], x: dragged }, FIGURE_EIGHT[1], FIGURE_EIGHT[2]],
      true,
    )
  })

  it('starts each drag from the full value, not the rounded one shown', () => {
    const input = editor.fields[0][X]
    drag(input, 10)
    pointer(input, 'pointerup', 110)
    drag(input, -10)
    // from the 0.9800 shown, this would be 0.97
    expect(editor.system[0].x).toBeCloseTo(0.97000436, 12)
  })

  it('keeps a mass above zero', () => {
    const input = editor.fields[2][MASS]
    drag(input, -5000)
    expect(editor.system[2].mass).toBe(1e-3)
  })

  it('takes a press that barely moves as a click, which starts typing', () => {
    const input = editor.fields[0][X]
    drag(input, 2)
    pointer(input, 'pointerup', 102)
    expect(onEdit).not.toHaveBeenCalled()
    expect(document.activeElement).toBe(input)
    expect(input.value).toBe('0.97000436')
  })

  it('leaves a field that has focus to the text cursor', () => {
    const input = editor.fields[0][X]
    input.focus()
    drag(input, 40)
    expect(onEdit).not.toHaveBeenCalled()
  })
})

describe('typing', () => {
  it('sends each number as it is typed, and settles when the field is left', () => {
    const input = editor.fields[1][X]
    input.focus()
    type(input, '-1.5')
    expect(onEdit).toHaveBeenLastCalledWith(
      [FIGURE_EIGHT[0], { ...FIGURE_EIGHT[1], x: -1.5 }, FIGURE_EIGHT[2]],
      false,
    )
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
    expect(document.activeElement).not.toBe(input)
    expect(onEdit).toHaveBeenLastCalledWith(
      [FIGURE_EIGHT[0], { ...FIGURE_EIGHT[1], x: -1.5 }, FIGURE_EIGHT[2]],
      true,
    )
    expect(input.value).toBe('-1.500')
  })

  it('marks what it cannot use and keeps the last number that worked', () => {
    const mass = editor.fields[0][MASS]
    mass.focus()
    for (const text of ['abc', '', '0', '-2']) {
      type(mass, text)
      expect(mass.getAttribute('aria-invalid')).toBe('true')
    }
    expect(onEdit).not.toHaveBeenCalled()
    mass.blur()
    expect(mass.value).toBe('1.000')
    expect(mass.hasAttribute('aria-invalid')).toBe(false)
  })
})

describe('without onEdit', () => {
  it('only shows the values, which a drag or typing leaves alone', () => {
    document.body.innerHTML = ''
    const shown = createEditor(document.body, 3, null)
    showSystem(shown, FIGURE_EIGHT)
    const x = shown.fields[0][X]
    expect(x.readOnly).toBe(true)
    expect(x.value).toBe('0.9700')
    drag(x, 50)
    expect(x.value).toBe('0.9700')
  })
})
