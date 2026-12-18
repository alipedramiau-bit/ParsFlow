"""اجرای مستقیم بک‌اند پارس‌فلو — از داخل پوشه backend دستور `python main.py` را اجرا کنید.

این فایل فقط لانچر است و معادل اجرای زیر است:
    uvicorn app.main:app --host 0.0.0.0 --port 8004

- پورت: 8004  |  داکیومنت تعاملی: http://localhost:8004/docs
- در اولین اجرا دیتابیس SQLite، کاربران نمونه (منیجر: manager / WparsA) و داده نمونه ساخته می‌شوند
- اگر frontend/dist بیلد شده باشد، همین فرآیند فرانت‌اند را هم روی 8004 سرو می‌کند
"""
import sys

import uvicorn

try:
    from app.main import app
except RuntimeError as err:
    # مثلاً دیتابیس قدیمی نسخه ۱٫۰ — پیام فارسی روشن بدون traceback
    print(err)
    sys.exit(1)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8004)
