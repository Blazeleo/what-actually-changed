import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Proxies /api/* to the FastAPI backend during `npm run dev`, so the React
// app can just fetch('/api/...') without hardcoding a port or dealing with
// CORS - matches how the built app will be served in front of the same
// backend in a non-dev setup.
const backendPort = process.env.VITE_BACKEND_PORT || 8000;

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: `http://localhost:${backendPort}`,
        changeOrigin: true,
      },
    },
  },
})
