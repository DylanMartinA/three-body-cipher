export type Section = {
  element: HTMLElement
  toggle: HTMLButtonElement
  summary: HTMLElement
  body: HTMLElement
}

export type Sections = { system: Section; keys: Section; message: Section }

// one section is open at a time; the others collapse to a one-line summary
export function createSections(container: HTMLElement): Sections {
  const sections = {
    system: createSection('System'),
    keys: createSection('Keys'),
    message: createSection('Message'),
  }
  const all = Object.values(sections)
  for (const section of all) {
    section.toggle.addEventListener('click', () => openSection(sections, section))
    container.append(section.element)
  }
  openSection(sections, sections.system)
  return sections
}

export function openSection(sections: Sections, open: Section): void {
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
