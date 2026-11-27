import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// در حالت توسعه، درخواست‌های /api به بک‌اند FastAPI روی پورت ۸۰۰۳ پروکسی می‌شوند
export default defineConfig({
  plugins: [react()],
  server: {
    // گوش‌دادن روی همه اینترفیس‌ها برای دسترسی از طریق NAT با IP عمومی (پورت 5003)
    // اگر بعداً با دامنه (نه IP) دسترسی می‌گیرید، server.allowedHosts را هم تنظیم کنید
    host: '0.0.0.0',
    port: 5003,
    proxy: {
      '/api': {
        target: 'http://localhost:8003',
        changeOrigin: true,
      },
    },
  },
})
