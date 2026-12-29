import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

/**
 * Vite 构建与开发服务器配置
 *
 * 知识点：开发代理（Proxy）
 * - 开发时前端跑在 http://localhost:5173，后端跑在 http://127.0.0.1:8000
 * - 这里把所有 /api 开头的请求转发给后端 8000 端口，好处有两个：
 *   1. 前端代码里永远只写 /api/xxx，不用写死域名和端口
 *   2. 最终打包（npm run build）由 FastAPI 托管前端静态文件时，前后端同源，代码零改动就能直接跑
 */
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/docs': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/openapi.json': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
