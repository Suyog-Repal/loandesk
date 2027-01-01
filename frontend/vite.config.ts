import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

/** Tailwind's dev server only looks again when a file it already knows changes, so a new component would appear without its styles. */
const stylesForNewFiles: Plugin = {
  name: 'styles-for-new-files',
  apply: 'serve',
  configureServer(server) {
    server.watcher.on('add', file => {
      if (!/[\\/]src[\\/].+\.tsx?$/.test(file)) return
      server.moduleGraph.getModulesByFile(server.config.root + '/src/styles.css')?.forEach(module => void server.reloadModule(module))
    })
  },
}

export default defineConfig({
  plugins: [react(), tailwind(), stylesForNewFiles],
  server: { strictPort: true, proxy: { '/api': 'http://127.0.0.1:8000' } },
  // Most tests load the whole app, which can take over Vitest's default 5 seconds on a busy computer.
  test: { environment: 'jsdom', testTimeout: 20_000 },
})
