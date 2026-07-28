import { fileURLToPath, URL } from 'node:url'

import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

const DEFAULT_FRONTEND_PORT = 5200
const DEFAULT_BACKEND_ORIGIN = 'http://127.0.0.1:8200'

function parsePort(value: string | undefined, fallback: number): number {
  if (!value) return fallback
  const port = Number(value)
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error(`Invalid port: ${value}`)
  }
  return port
}

export function createViteConfig(mode: string) {
  const env = loadEnv(mode, process.cwd(), 'KBMAIL_')

  return {
    plugins: [
      vue(),
      tailwindcss(),
    ],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url))
      },
    },
    server: {
      host: '127.0.0.1',
      port: parsePort(env.KBMAIL_FRONTEND_PORT, DEFAULT_FRONTEND_PORT),
      strictPort: true,
      proxy: {
        // /api/v1 (web) 与 /api/dev/v1 (developer API) 都由后端提供
        '/api': {
          target: env.KBMAIL_BACKEND_ORIGIN || DEFAULT_BACKEND_ORIGIN,
          changeOrigin: true,
        },
      },
    },
  }
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => createViteConfig(mode))
