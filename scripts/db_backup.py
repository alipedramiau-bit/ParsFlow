#!/usr/bin/env python3
"""CLI پشتیبان‌گیری/بازیابی دیتابیس WPARSA — برای هوک pre-push گیت و کار دستی.

استفاده:
  python3 scripts/db_backup.py backup        پشتیبان دستی (برچسب manual — پوشه backups/)
  python3 scripts/db_backup.py prepush       پشتیبان پیش از push (هوک گیت — برچسب pre-push)
  python3 scripts/db_backup.py daily         پشتیبان روزانه (برچسب daily — پوشه auto_backup/)
                                             همان کاری که زمان‌بند ساعت ۱۶ سرور می‌کند؛ برای cron جایگزین
  python3 scripts/db_backup.py list          فهرست پشتیبان‌ها با اندازه و تاریخ (هر دو پوشه)
  python3 scripts/db_backup.py stats         شمارش رکوردهای دیتابیس فعلی
  python3 scripts/db_backup.py restore NAME  بازیابی پشتیبان NAME از پوشه backups/
                                             (خودش پیش از بازیابی از وضعیت فعلی پشتیبان می‌گیرد)

نکته: پس از بازیابی، اگر سرور در حال اجراست باید ری‌استارت شود."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.backup import auto_backup, list_backups, restore_backup_file, run_daily_backup, validate_db_file  # noqa: E402
from app.config import AUTO_BACKUP_DIR, BACKUP_DIR, DATABASE_URL  # noqa: E402


def _conn():
    path = Path(DATABASE_URL.removeprefix("sqlite:///"))
    import sqlite3
    return sqlite3.connect(str(path))


def cmd_stats() -> int:
    """شمارش رکوردهای جدول‌های اصلی دیتابیس فعلی — برای مقایسه پیش/پس از بازیابی"""
    try:
        conn = _conn()
    except Exception as e:
        print(f"خطا در اتصال به دیتابیس: {e}")
        return 1
    ok = True
    with conn:
        for table in ("users", "work_requests", "stage_logs", "messages", "stage_scores", "stage_groups", "stage_units"):
            try:
                n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                print(f"  {table}: {n}")
            except Exception:
                ok = False  # جدول در نسخه قدیمی ممکن است وجود نداشته باشد
    conn.close()
    return 0 if ok else 0  # نبود جدول خطای عملیاتی نیست


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("backup", "prepush"):
        bak = auto_backup("pre-push" if cmd == "prepush" else "manual")
        if bak is None:
            print("دیتابیسی برای پشتیبان‌گیری یافت نشد (اولین اجرا؟)")
            return 0
        validate_db_file(bak)
        print(f"پشتیبان گرفته شد: {bak.name} ({bak.stat().st_size // 1024} کیلوبایت)")
        return 0
    if cmd == "daily":
        bak = run_daily_backup()
        if bak is None:
            print("دیتابیسی برای پشتیبان‌گیری یافت نشد (اولین اجرا؟)")
            return 0
        print(f"پشتیبان روزانه: {bak.name} ({bak.stat().st_size // 1024} کیلوبایت — پوشه {AUTO_BACKUP_DIR})")
        return 0
    if cmd == "list":
        from datetime import datetime

        def show(title, base_dir):
            rows = list_backups(base_dir)
            print(title)
            if not rows:
                print("  (خالی)")
                return
            for r in rows:
                when = datetime.fromtimestamp(r["mtime"]).strftime("%Y-%m-%d %H:%M:%S")
                print(f"  {r['name']}  ({r['size'] // 1024} کیلوبایت — {when})")

        show(f"پشتیبان‌های خودکار ایمنی — {BACKUP_DIR}:", BACKUP_DIR)
        print()
        show(f"پشتیبان‌های روزانه ساعت ۱۶ — {AUTO_BACKUP_DIR}:", AUTO_BACKUP_DIR)
        return 0
    if cmd == "stats":
        return cmd_stats()
    if cmd == "restore":
        if len(sys.argv) < 3:
            print("نام پشتیبان را بدهید: python3 scripts/db_backup.py restore <name.db>  (فهرست: list)")
            return 1
        try:
            res = restore_backup_file(sys.argv[2])
        except ValueError as e:
            print(f"خطا: {e}")
            return 1
        print(f"بازیابی از «{res['restored_from']}» انجام شد")
        print(f"پشتیبان خودکار وضعیت قبلی: {res['pre_restore_backup']}")
        print("اگر سرور در حال اجراست، بلافاصله ری‌استارت کنید")
        return 0
    print(__doc__)
    return 0 if cmd in ("", "-h", "--help") else 1


if __name__ == "__main__":
    sys.exit(main())
