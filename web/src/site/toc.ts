// the contents list beside the writeup marks the section being read: the last one whose heading
// has passed a line a third of the way down the window
export function followSections(toc: HTMLElement): void {
  const links = [...toc.querySelectorAll('a')]
  const headings = links.map((link) => document.getElementById(link.hash.slice(1))!)
  let frame = 0
  function update(): void {
    frame = 0
    const tops = headings.map((heading) => heading.getBoundingClientRect().top)
    const current = currentSection(tops, window.innerHeight / 3)
    for (const [index, link] of links.entries()) {
      if (index === current) link.setAttribute('aria-current', 'location')
      else link.removeAttribute('aria-current')
    }
  }
  window.addEventListener('scroll', () => {
    if (frame === 0) frame = requestAnimationFrame(update)
  })
  update()
}

// the tops are in page order; -1 while every heading is still below the line
export function currentSection(headingTops: number[], line: number): number {
  return headingTops.filter((top) => top <= line).length - 1
}
