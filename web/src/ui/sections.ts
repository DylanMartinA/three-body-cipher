export type Section = {
  element: HTMLElement
  toggle: HTMLButtonElement
  summary: HTMLElement
  body: HTMLElement
}

// one section is open at a time, starting with first; the others collapse to a one-line summary
export function createSections<Key extends string>(
  container: HTMLElement,
  names: Record<Key, string>,
  first: NoInfer<Key>,
): Record<Key, Section> {
  const sections = {} as Record<Key, Section>
  for (const [key, name] of Object.entries(names) as [Key, string][]) {
    sections[key] = createSection(name)
  }
  for (const section of Object.values<Section>(sections)) {
    section.toggle.addEventListener('click', () => openSection(sections, section))
    container.append(section.element)
  }
  openSection(sections, sections[first])
  return sections
}

export function openSection(sections: Record<string, Section>, open: Section): void {
  for (const section of Object.values(sections)) {
    const isOpen = section === open
    section.toggle.setAttribute('aria-expanded', String(isOpen))
    section.body.hidden = !isOpen
    section.summary.hidden = isOpen
  }
}

export function showSummary(section: Section, text: string): void {
  section.summary.textContent = text
}

function createSection(name: string): Section {
  const element = document.createElement('section')
  const toggle = document.createElement('button')
  toggle.type = 'button'
  toggle.className = 'section-toggle'
  const label = document.createElement('span')
  label.className = 'section-name'
  label.textContent = name
  const summary = document.createElement('span')
  summary.className = 'section-summary'
  toggle.append(label, summary)
  const body = document.createElement('div')
  body.className = 'section-body'
  body.id = `section-${name.toLowerCase()}`
  toggle.setAttribute('aria-controls', body.id)
  element.append(toggle, body)
  return { element, toggle, summary, body }
}
