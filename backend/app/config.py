"""پیکربندی سراسری سامانه WPARSA"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # پوشه backend/

# نسخه جاری سامانه — در /api/health و متادیتای نسخه پشتیبان ثبت می‌شود
APP_VERSION = "1.12.0"

# پوشه نسخه‌های پشتیبان (پشتیبان خودکار پیش از بازیابی هم همین‌جا ذخیره می‌شود)
BACKUP_DIR = BASE_DIR / "backups"
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

# کلید امضای JWT — در محیط واقعی از متغیر محیطی تنظیم شود
SECRET_KEY = os.getenv("WPARSA_SECRET", "wparsa-dev-secret-change-in-production")
ALGORITHM = "HS256"
# عمر نشست: هر کاربر پس از ۱۵ دقیقه به‌صورت خودکار بیرون می‌افتد (توکن منقضی می‌شود)
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("WPARSA_TOKEN_MINUTES", "15"))

DATABASE_URL = os.getenv("WPARSA_DB", f"sqlite:///{BASE_DIR / 'wparsa.db'}")

UPLOAD_DIR = Path(os.getenv("WPARSA_UPLOADS", str(BASE_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# در صورت وجود بیلد فرانت‌اند، بک‌اند آن را به‌عنوان سایت ایستا سرو می‌کند
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
