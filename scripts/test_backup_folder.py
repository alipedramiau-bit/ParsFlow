"""تست گارانتی «ساخت پوشه پیش از هر پشتیبان‌گیری» — سناریو: پوشه‌های پشتیبان حین کار حذف می‌شوند.

اجرا از ریشه پروژه:  python3 scripts/test_backup_folder.py
انتظار: هر دو مسیر (auto_backup روزانه و backups پیش‌فرض) پس از حذف، توسط خود بک‌آپ
بازساخته شوند و هر دو پشتیبان با validate_db_file معتبر باشند — بدون هیچ خطایی."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import backup
from app.config import AUTO_BACKUP_DIR, BACKUP_DIR

# مرحله ۱: import ماژول‌ها (مثل استارت سرور) — پوشه‌ها باید ساخته شده باشند
assert AUTO_BACKUP_DIR.exists() and BACKUP_DIR.exists(), "import پوشه‌ها را نساخت"
print("مرحله ۱ — استارت: پوشه‌ها موجودند:", AUTO_BACKUP_DIR, "|", BACKUP_DIR)

# مرحله ۲: حذف هر دو پوشه حین کار (سناریوی خطا: مثلاً پیش از پشتیبان روزانه ۱۶:۰۰)
shutil.rmtree(AUTO_BACKUP_DIR)
shutil.rmtree(BACKUP_DIR)
assert not AUTO_BACKUP_DIR.exists() and not BACKUP_DIR.exists()
print("مرحله ۲ — پوشه‌ها حذف شدند (شبیه‌سازی حذف حین کار)")

# مرحله ۳: پشتیبان روزانه — باید پوشه auto_backup را بازساخته و موفق تمام شود
daily = backup.run_daily_backup()
assert daily and daily.exists(), "پشتیبان روزانه پس از حذف پوشه شکست خورد"
backup.validate_db_file(daily)
print("مرحله ۳ — پشتیبان روزانه موفق با بازسازی پوشه:", daily.parent, "→", daily.name)

# مرحله ۴: پشتیبان با مسیر پیش‌فرض BACKUP_DIR — پوشه از مرحله ۲ هنوز حذف است
manual = backup.auto_backup("manual")
assert manual and manual.exists(), "پشتیبان پیش‌فرض پس از حذف پوشه شکست خورد"
backup.validate_db_file(manual)
print("مرحله ۴ — پشتیبان پیش‌فرض (backups) موفق:", manual.parent, "→", manual.name)

print("همه مراحل OK — گارانتی ساخت پوشه قبل از هر پشتیبان‌گیری برقرار است")
