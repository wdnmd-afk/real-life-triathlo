import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { gameApi } from './server/api'
import { artApi } from './server/artApi'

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
      const art = artApi(resolve('.data/art'), resolve('client/public/models'))
      server.middlewares.use('/api/game', api.handle)
      server.middlewares.use('/api/delivery', api.handleDelivery)
      server.middlewares.use('/api/shop', api.handleShop)
      server.middlewares.use('/api/taxi', api.handleTaxi)
      server.middlewares.use('/api/inbox', api.handleInbox)
      server.middlewares.use('/api/art', art.handle)
      server.httpServer?.once('close', api.close)
      // 监听服务端规则源码变动时自动重启 Vite，避免前端已热更新而后端仍运行旧规则导致 422
      const serverDir = resolve('server')
      server.watcher.add(serverDir)
      server.watcher.on('change', file => {
        if (resolve(file).startsWith(serverDir)) {
          void server.restart()
        }
      })
    },
  }],
})
