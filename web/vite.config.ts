import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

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

// the static site's own entry, which reads the prepared data instead of calling the api
function staticSite(): Plugin {
  return {
    name: 'static-site',
    transformIndexHtml: {
      order: 'pre',
      handler: (html) => html.replace('/src/main.ts', '/src/site/main.ts'),
    },
  }
}
