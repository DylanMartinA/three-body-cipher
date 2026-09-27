import type { StartingSystem } from '../api/types'

export type SystemPicker = {
  select: HTMLSelectElement
  // stands for an edited or random system, so picking any listed one again is still a change
  other: HTMLOptionElement
  random: HTMLButtonElement
}

export function createSystemPicker(
  container: HTMLElement,
  systems: StartingSystem[],
  onPick: (system: StartingSystem) => void,
  onRandom: () => void,
): SystemPicker {
  const select = document.createElement('select')
  select.setAttribute('aria-label', 'Starting system')
  for (const [index, system] of systems.entries()) {
    const option = document.createElement('option')
    option.value = String(index)
    option.text = sentence(system.name)
    select.append(option)
  }
  const other = document.createElement('option')
  other.value = ''
  other.hidden = true
  select.append(other)
  select.addEventListener('change', () => {
    if (select.value !== '') onPick(systems[Number(select.value)])
  })

  const random = document.createElement('button')
  random.type = 'button'
  random.textContent = 'Random'
  random.addEventListener('click', onRandom)

  const row = document.createElement('div')
  row.className = 'system-picker'
  row.append(select, random)
  container.prepend(row)
  return { select, other, random }
}

export function showOther(picker: SystemPicker, label: string): void {
  picker.other.text = label
  picker.select.value = ''
}

// the api's names are lowercase
export function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}
