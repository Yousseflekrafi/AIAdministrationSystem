/// <reference types="vitest/config" />
import path from 'node:path'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

/**
 * Clickjacking protection: only the /embed page may be framed (by any site; the embed
 * session then checks the parent origin against the embed key). Every other page,
 * including the app and the back office, refuses to be framed. Production servers must
 * send the same headers (see docs/EMBEDDING.md).
 */
function frameHeaders(): Plugin {
  const apply = (url: string | undefined, setHeader: (name: string, value: string) => void) => {
    const path = (url ?? '').split('?')[0] ?? ''
    if (path === '/embed' || path.startsWith('/embed/')) {
      setHeader('Content-Security-Policy', 'frame-ancestors *')
    } else if (path !== '/embed.js') {
      setHeader('X-Frame-Options', 'DENY')
      setHeader('Content-Security-Policy', "frame-ancestors 'none'")
    }
  }
  return {
    name: 'aap-frame-headers',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        apply(req.url, (name, value) => res.setHeader(name, value))
        next()
      })
    },
    configurePreviewServer(server) {
      server.middlewares.use((req, res, next) => {
        apply(req.url, (name, value) => res.setHeader(name, value))
        next()
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwindcss(), frameHeaders()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, 'src') },
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    // The API is served same-origin through this proxy, so the refresh-token
    // cookie can stay SameSite=Strict and HttpOnly.
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET ?? 'http://localhost:8000',
        changeOrigin: false,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
