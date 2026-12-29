import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  const target = env.VITE_DEV_PROXY_TARGET || (env.VITE_BACKEND === 'fastapi'
    ? 'http://127.0.0.1:8000'
    : 'http://localhost:5000')

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        '/api': { target, changeOrigin: true },
        '/restaurants': { target, changeOrigin: true },      // FastAPI menus
        '/socket.io': { target, changeOrigin: true, ws: true }, // Node live updates
        '/ws': { target, changeOrigin: true, ws: true }      // FastAPI live updates
      }
    }
  }
})
