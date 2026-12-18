import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// در حالت توسعه، درخواست‌های /api به بک‌اند FastAPI روی پورت ۸۰۰۴ پروکسی می‌شوند
export default defineConfig({
  plugins: [react()],
  server: {
    // گوش‌دادن روی همه اینترفیس‌ها برای دسترسی از طریق NAT با IP عمومی (پورت 5004)
    // اگر بعداً با دامنه (نه IP) دسترسی می‌گیرید، server.allowedHosts را هم تنظیم کنید
    host: '0.0.0.0',
    port: 5004,
    proxy: {
      '/api': {
        target: 'http://localhost:8004',
        changeOrigin: true,
      },
    },
  },
})
