export type BarHandlers = { onResetView: () => void }

export function createBar(container: HTMLElement, handlers: BarHandlers): void {
  const resetView = document.createElement('button')
  resetView.type = 'button'
  resetView.textContent = 'Reset view'
  resetView.addEventListener('click', handlers.onResetView)
  container.append(resetView)
}
