// how often the status line counts up while something slow runs
const TICK_MS = 100

export type Status = { line: HTMLElement; ticker: number | undefined }

export function createStatus(container: HTMLElement): Status {
  const line = document.createElement('p')
  line.className = 'status'
  line.setAttribute('role', 'status')
  container.append(line)
  return { line, ticker: undefined }
}

export function showStatus(status: Status, text: string, failed: boolean): void {
  window.clearInterval(status.ticker)
  status.line.textContent = text
  status.line.classList.toggle('failed', failed)
}

// counts the seconds up until the next status
export function showProgress(status: Status, text: string): void {
  const started = performance.now()
  const tick = () => {
    const seconds = (performance.now() - started) / 1000
    status.line.textContent = `${text}, ${seconds.toFixed(1)} s`
  }
  showStatus(status, '', false)
  tick()
  status.ticker = window.setInterval(tick, TICK_MS)
}
