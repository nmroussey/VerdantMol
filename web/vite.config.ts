import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The API runs separately (see start.sh); the dev server forwards /api to it.
const apiTarget = process.env.VERDANTMOL_API ?? 'http://127.0.0.1:8100'
const port = Number(process.env.VERDANTMOL_WEB_PORT ?? 5273)

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port,
    strictPort: true,
    proxy: { '/api': { target: apiTarget, changeOrigin: true } },
  },
})
