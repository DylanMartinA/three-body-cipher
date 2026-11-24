import { readFileSync } from 'node:fs'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'
import { renderHeader, renderWriteup } from './src/site/writeup'

export default defineConfig(({ mode }) => ({
  plugins: mode === 'static' ? [staticSite()] : [],
  server: {
    host: '127.0.0.1',
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
  test: {
    environment: 'happy-dom',
  },
}))

// the static site's own entry, which reads the prepared data instead of calling the api, a header
// over the app, and the writeup rendered into the page under it
function staticSite(): Plugin {
  return {
    name: 'static-site',
    transformIndexHtml: {
      order: 'pre',
      handler: (html) => {
        const markdown = readFileSync(new URL('content/writeup.md', import.meta.url), 'utf8')
        return html
          .replace('/src/main.ts', '/src/site/main.ts')
          .replace('<div class="app">', `${renderHeader()}\n    <div class="app">`)
          .replace('</body>', `${renderWriteup(markdown)}\n</body>`)
      },
    },
  }
}
