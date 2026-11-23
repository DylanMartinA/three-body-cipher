import { describe, expect, it } from 'vitest'
import { renderWriteup, slug } from '../writeup'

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
    expect(renderWriteup('Text')).toMatch(/^<article class="writeup">\n<p>Text<\/p>\n<\/article>$/)
  })
})

describe('slug', () => {
  it('keeps letters and digits, with single hyphens between words', () => {
    expect(slug('2D against 3D: what changed?')).toBe('2d-against-3d-what-changed')
  })
})
