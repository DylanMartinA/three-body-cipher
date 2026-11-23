import { Marked } from 'marked'

// content/writeup.md as the article under the static site's app, rendered when the site is built
const writeup = new Marked({
  renderer: {
    // each heading links to itself
    heading({ tokens, depth, text }) {
      const id = slug(text)
      return `<h${depth} id="${id}"><a href="#${id}">${this.parser.parseInline(tokens)}</a></h${depth}>\n`
    },
    // notes to whoever edits the markdown stay out of the page
    html({ text }) {
      return text.trimStart().startsWith('<!--') ? '' : text
    },
  },
})

export function renderWriteup(markdown: string): string {
  return `<article class="writeup">\n${writeup.parse(markdown, { async: false })}</article>`
}

export function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}
