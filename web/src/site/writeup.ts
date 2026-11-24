import { Marked, type Tokens } from 'marked'

// content/writeup.md as the article under the static site's app, rendered when the site is built
const writeup = new Marked({
  renderer: {
    // each heading links to itself
    heading({ tokens, depth, text }) {
      const id = slug(text)
      return `<h${depth} id="${id}"><a href="#${id}">${this.parser.parseInline(tokens)}</a></h${depth}>\n`
    },
    // a paragraph that is only an image is a figure, captioned by the image's title
    paragraph({ tokens }) {
      const [image] = tokens
      if (tokens.length !== 1 || image.type !== 'image') return false
      const { href, text, title } = image as Tokens.Image
      const caption = title === null ? '' : `<figcaption>${escaped(title)}</figcaption>`
      return `<figure><img src="${href}" alt="${escaped(text)}">${caption}</figure>\n`
    },
    // notes to whoever edits the markdown stay out of the page
    html({ text }) {
      return text.trimStart().startsWith('<!--') ? '' : text
    },
  },
})

const TITLE = 'Encrypting with three bodies'
// the header's links: a short name for each of the writeup's main sections, by its heading
export const SECTIONS: [string, string][] = [
  ['Chaos', 'Watching chaos'],
  ['Keystream', 'From motion to bytes'],
  ['Keys', 'Keys'],
  ['Public keys', 'Can orbits do public-key encryption?'],
  ['Evaluation', 'What the evaluation found'],
  ['Limitations', 'Limitations'],
]

export function renderHeader(): string {
  const links = SECTIONS.map(([name, heading]) => `<a href="#${slug(heading)}">${name}</a>`)
  return (
    `<header class="site-header">\n<h1>${TITLE}</h1>\n` +
    `<nav aria-label="Sections">${links.join('')}</nav>\n</header>`
  )
}

// the article, with a contents list of its sections beside it
export function renderWriteup(markdown: string): string {
  const sections = writeup
    .lexer(markdown)
    .filter((token): token is Tokens.Heading => token.type === 'heading' && token.depth === 2)
    .map(
      ({ text }) => `<a href="#${slug(text)}">${writeup.parseInline(text, { async: false })}</a>`,
    )
  return (
    `<div class="reading">\n<nav class="toc" aria-label="Contents">${sections.join('')}</nav>\n` +
    `<article class="writeup">\n${writeup.parse(markdown, { async: false })}</article>\n</div>`
  )
}

export function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
}

function escaped(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;')
}
