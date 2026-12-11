import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  // Deliberately read frontend/.env only. Root platform credentials stay server-side.
  const env = loadEnv(mode, process.cwd(), '')
  const target = env.API_PROXY_TARGET || 'http://127.0.0.1:8000'
  return {
    plugins: [react(), tailwindcss()],
    server: { port: 5173, strictPort: true, proxy: { '/api': target, '/health': target } },
    preview: { port: 4173, strictPort: true, proxy: { '/api': target, '/health': target } },
    build: { chunkSizeWarningLimit: 700 },
  }
})
