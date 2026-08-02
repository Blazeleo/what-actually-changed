import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Proxies /api/* to the FastAPI backend during `npm run dev`, so the React
// app can just fetch('/api/...') without hardcoding a port or dealing with
// CORS - matches how the built app will be served in front of the same
// backend in a non-dev setup.
const backendPort = process.env.VITE_BACKEND_PORT || 8000;

// PORT is set by the dev-server launcher when it assigns a port other than
// the default (e.g. because 5173 is already taken by another session) -
// without this, vite always binds 5173 regardless of what port the
// launcher told the browser preview to expect.
const port = process.env.PORT ? Number(process.env.PORT) : 5173;

export default defineConfig({
  plugins: [react()],
  server: {
    port,
    strictPort: true,
    proxy: {
      '/api': {
        target: `http://localhost:${backendPort}`,
        changeOrigin: true,
      },
    },
  },
})
