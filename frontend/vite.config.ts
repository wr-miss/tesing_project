import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  optimizeDeps: {
    include: ['react', 'react-dom', 'antd', '@ant-design/icons', 'dayjs', 'axios'],
  },
  server: {
    host: '0.0.0.0',
    // 5173 常被 Cursor 内置浏览器占用并缓存旧包；固定 5174，以终端 Local 为准
    port: 5174,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
