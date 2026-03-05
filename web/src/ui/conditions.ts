import type { Derivation, Rejection } from '../api/types'

const SIGNIFICANT_FIGURES = 4
// the order src/threebody/seeding.py checks them in
const REASONS: Rejection[] = ['unbound', 'stall', 'drift', 'escape', 'leaving']

export function createConditions(container: HTMLElement): HTMLElement {
  const section = document.createElement('section')
  const heading = document.createElement('h2')
  heading.textContent = 'Initial conditions'
  const content = document.createElement('div')
  section.append(heading, content)
  container.append(section)
  return content
}

export function showConditions(content: HTMLElement, derivation: Derivation): void {
  const table = document.createElement('table')
  table.className = 'conditions'
  table.append(
    headerRow(['', 'mass', 'x', 'y', 'z']),
    ...derivation.bodies.map((body, index) => bodyRow(index, [body.mass, body.x, body.y, body.z])),
    headerRow(['', '', 'vx', 'vy', 'vz']),
    ...derivation.bodies.map((body, index) => bodyRow(index, [null, body.vx, body.vy, body.vz])),
  )
  const rejections = document.createElement('p')
  rejections.textContent = rejectionSummary(derivation.rejections)
  const time = document.createElement('p')
  time.textContent = `Derived in ${derivation.derive_seconds.toPrecision(2)} s`
  content.replaceChildren(table, rejections, time)
}

export function rejectionSummary(rejections: Rejection[]): string {
  if (rejections.length === 0) return 'No candidates rejected'
  const counts = REASONS.flatMap((reason) => {
    const count = rejections.filter((rejected) => rejected === reason).length
    return count > 0 ? [`${count} ${reason}`] : []
  })
  const candidates = rejections.length === 1 ? 'candidate' : 'candidates'
  return `${rejections.length} ${candidates} rejected: ${counts.join(', ')}`
}

function headerRow(labels: string[]): HTMLTableRowElement {
  const row = document.createElement('tr')
  for (const label of labels) {
    const cell = document.createElement('th')
    cell.scope = 'col'
    cell.textContent = label
    row.append(cell)
  }
  return row
}

// a null leaves the cell empty, as mass is in the velocity rows
function bodyRow(index: number, values: (number | null)[]): HTMLTableRowElement {
  const row = document.createElement('tr')
  row.className = `body-${index + 1}`
  const number = document.createElement('th')
  number.scope = 'row'
  number.textContent = String(index + 1)
  row.append(number)
  for (const value of values) {
    const cell = document.createElement('td')
    cell.textContent = value === null ? '' : significant(value)
    row.append(cell)
  }
  return row
}

// toPrecision only turns exponential below 1e-6, and -0.00007009 is too wide for a column
function significant(value: number): string {
  if (value !== 0 && Math.abs(value) < 1e-3) return value.toExponential(SIGNIFICANT_FIGURES - 1)
  return value.toPrecision(SIGNIFICANT_FIGURES)
}
