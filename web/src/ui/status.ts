export function createStatus(container: HTMLElement): HTMLElement {
  const line = document.createElement('p')
  line.className = 'status'
  line.setAttribute('role', 'status')
  container.append(line)
  return line
}

export function showStatus(line: HTMLElement, text: string, failed: boolean): void {
  line.textContent = text
  line.classList.toggle('failed', failed)
}
