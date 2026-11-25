import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// در حالت توسعه، درخواست‌های /api به بک‌اند FastAPI روی پورت ۸۰۰۳ پروکسی می‌شوند
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5003,
    proxy: {
      '/api': {
        target: 'http://localhost:8003',
        changeOrigin: true,
      },
    },
  },
})
