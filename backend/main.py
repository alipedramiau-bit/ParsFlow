"""اجرای مستقیم بک‌اند وپارسا — از داخل پوشه backend دستور `python main.py` را اجرا کنید.

این فایل فقط لانچر است و معادل اجرای زیر است:
    uvicorn app.main:app --host 0.0.0.0 --port 8003

- پورت: 8003  |  داکیومنت تعاملی: http://localhost:8003/docs
- در اولین اجرا دیتابیس SQLite و کاربران نمونه ساخته می‌شوند (مدیر: WparsA / WparsA)
- اگر frontend/dist بیلد شده باشد، همین فرآیند فرانت‌اند را هم روی 8003 سرو می‌کند
"""
import uvicorn

from app.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8003)
