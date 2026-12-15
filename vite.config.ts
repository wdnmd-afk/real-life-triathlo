import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { gameApi } from './server/api'

export default defineConfig({
  root: 'client',
  server: {
    host: '127.0.0.1',
    port: 5173,
    cors: false,
    fs: { allow: ['client', 'shared', 'node_modules'].map(path => resolve(path)) },
  },
  plugins: [vue(), {
    name: 'local-game',
    configureServer(server) {
      const api = gameApi(resolve('.data'))
      server.middlewares.use('/api/game', api.handle)
      server.httpServer?.once('close', api.close)
    },
  }],
})
