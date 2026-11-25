import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { SECTIONS, renderHeader, renderWriteup, slug } from '../writeup'

const WRITEUP = readFileSync(join(import.meta.dirname, '../../../content/writeup.md'), 'utf8')

describe('renderWriteup', () => {
  it('makes every heading a link to itself', () => {
    expect(renderWriteup('## Can orbits do public-key encryption?')).toContain(
      '<h2 id="can-orbits-do-public-key-encryption">' +
        '<a href="#can-orbits-do-public-key-encryption">Can orbits do public-key encryption?</a></h2>',
    )
  })

  it('leaves out comments to whoever edits the markdown', () => {
    const html = renderWriteup('<!--\nDraft note\n-->\n\n# Title\n\nText')
    expect(html).not.toContain('Draft note')
    expect(html).toContain('<p>Text</p>')
  })

  it('wraps the whole writeup in one article', () => {
    expect(renderWriteup('Text')).toContain('<article class="writeup">\n<p>Text</p>\n</article>')
  })

  it('lists the sections beside the article, linked to their headings', () => {
    const html = renderWriteup('## Watching chaos\n\nText\n\n### Detail\n\n## Keys')
    expect(html).toContain(
      '<nav class="toc" aria-label="Contents">' +
        '<a href="#watching-chaos">Watching chaos</a><a href="#keys">Keys</a></nav>',
    )
  })

  it('makes an image on its own a figure, captioned by its title', () => {
    const html = renderWriteup(
      '![Two curves, one "flat"](/figures/a.png "Alice\'s & Bob\'s gaps.")',
    )
    expect(html).toContain(
      '<figure><img src="/figures/a.png" alt="Two curves, one &quot;flat&quot;">' +
        "<figcaption>Alice's &amp; Bob's gaps.</figcaption></figure>",
    )
    expect(html).not.toContain('<p><img')
  })

  it('keeps an image inside running text as an image', () => {
    expect(renderWriteup('See ![a dot](/a.png) here')).toContain('<p>See <img')
  })

  it('passes the superscripts in the prose through', () => {
    expect(renderWriteup('from 10<sup>−8</sup> up')).toContain('<p>from 10<sup>−8</sup> up</p>')
  })
})

describe('slug', () => {
  it('keeps letters and digits, with single hyphens between words', () => {
    expect(slug('2D against 3D: what changed?')).toBe('2d-against-3d-what-changed')
  })
})

describe('renderHeader', () => {
  it('links each main section by a short name to a heading the writeup has', () => {
    const header = renderHeader()
    const ids = [...renderWriteup(WRITEUP).matchAll(/<h2 id="([^"]+)"/g)].map(([, id]) => id)
    for (const [name, heading] of SECTIONS) {
      expect(header).toContain(`<a href="#${slug(heading)}">${name}</a>`)
      expect(ids).toContain(slug(heading))
    }
  })

  it('carries the title, which the writeup leaves out', () => {
    expect(renderHeader()).toContain('<h1>Encrypting with three bodies</h1>')
    expect(renderWriteup(WRITEUP)).not.toContain('<h1')
  })
})
