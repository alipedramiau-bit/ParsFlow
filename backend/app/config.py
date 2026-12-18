"""پیکربندی سراسری سامانه WPARSA"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # پوشه backend/

# نسخه جاری سامانه — در /api/health و متادیتای نسخه پشتیبان ثبت می‌شود
APP_VERSION = "1.17.0"

# پوشه نسخه‌های پشتیبان (پشتیبان خودکار پیش از بازیابی هم همین‌جا ذخیره می‌شود)
BACKUP_DIR = Path(os.getenv("WPARSA_BACKUPS", str(BASE_DIR / "backups")))
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

# پوشه پشتیبان‌های خودکار روزانه (ساعت ۱۶ تهران) — کنار ریشه پروژه تا دید راحت باشد
AUTO_BACKUP_DIR = Path(os.getenv("WPARSA_AUTOBACKUP", str(BASE_DIR.parent / "auto_backup")))
AUTO_BACKUP_DIR.mkdir(parents=True, exist_ok=True)

# ساعت اجرای پشتیبان روزانه به وقت تهران + تعداد نسخه‌های روزانه که نگه داشته می‌شود
DAILY_BACKUP_HOUR = int(os.getenv("WPARSA_BACKUP_HOUR", "16"))
KEEP_DAILY = int(os.getenv("WPARSA_KEEP_DAILY", "30"))

# سرور زمان مرجع (SNTP، پورت ۱۲۳) — زمان‌بند پشتیبان روزانه اختلاف ساعت سیستم را با آن تصحیح می‌کند
NTP_SERVER = os.getenv("WPARSA_NTP", "ntp.time.ir")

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
