"""پشتیبان‌گیری خودکار دیتابیس — گارانتی «هیچ داده‌ای در ارتقای نسخه از بین نمی‌رود».

نقاط پشتیبان‌گیری:
  ۱) استارتاپ سرور، پیش از هر مهاجرت اسکیما (pre-startup) — فراخوانی از lifespan در main.py
  ۲) پیش از هر push گیت (pre-push) — هوک scripts/git-pre-push + اسکریپت scripts/db_backup.py
  ۳) پیش از بازیابی هر پشتیبانی (pre-restore) — هم در روتر ادمین و هم در CLI
  ۴) روزانه ساعت ۱۶ به وقت تهران (daily) — در پوشه auto_backup کنار پروژه؛ زمان‌بند در
     scheduler.py با مرجع زمان ntp.time.ir

اسنپ‌شات با API داخلی SQLite گرفته می‌شود تا حتی هنگام اتصال‌های باز سازگار باشد؛
هرس خودکار نسخه‌های قدیمی هر برچسب جداگانه انجام می‌شود تا پوشه‌های پشتیبان بی‌نهایت بزرگ نشوند."""
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import AUTO_BACKUP_DIR, BACKUP_DIR, DATABASE_URL, KEEP_DAILY

REQUIRED_TABLES = {"users", "work_requests"}


def _db_path() -> Path | None:
    """مسیر فایل دیتابیس SQLite — در غیر این حالت None"""
    if not DATABASE_URL.startswith("sqlite"):
        return None
    return Path(DATABASE_URL.removeprefix("sqlite:///"))


def snapshot_db(dest: Path) -> None:
    """اسنپ‌شات سازگار از دیتابیس با API داخلی SQLite — حتی هنگام اتصال‌های باز سرور"""
    src = sqlite3.connect(str(_db_path()))
    dst = sqlite3.connect(str(dest))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()


def _unique_dest(base_dir: Path, prefix: str, ts: str) -> Path:
    """اگر دو پشتیبان در یک ثانیه افتاد، پسوند عددی اضافه می‌شود"""
    for suffix in ("", "-1", "-2", "-3"):
        cand = base_dir / (f"{prefix}-{ts}.db" if not suffix else f"{prefix}-{ts}{suffix}.db")
        if not cand.exists():
            return cand
    raise RuntimeError("ساخت نام یکتا برای پشتیبان ممکن نشد")


def _prune(base_dir: Path, prefix: str, keep: int) -> None:
    """هرس نسخه‌های قدیمی یک برچسب — جدیدترین keep عدد می‌ماند (نام‌ها مرتب‌زمانی هستند)"""
    if keep <= 0:
        return
    for old in sorted(base_dir.glob(f"{prefix}-*.db"))[:-keep]:
        old.unlink(missing_ok=True)


def auto_backup(prefix: str, keep: int = 10, dest_dir: Path = BACKUP_DIR) -> Path | None:
    """پشتیبان خودکار با برچسب داده‌شده در پوشه داده‌شده — بدون دیتابیس موجود None
    پیش از نوشتن، وجود پوشه مقصد تضمین می‌شود: اگر فولدر پاک شده باشد (حتی حین کار
    سرور، پیش از بک‌آپ روزانه ۱۶:۰۰) خودکار دوباره ساخته می‌شود — نه خطا، نه از دست رفتن بک‌آپ"""
    db = _db_path()
    if db is None or not db.exists():
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = _unique_dest(dest_dir, prefix, ts)
    snapshot_db(dest)
    _prune(dest_dir, prefix, keep)
    return dest


def run_daily_backup() -> Path | None:
    """پشتیبان خودکار روزانه (زمان‌بند ساعت ۱۶ تهران) در پوشه auto_backup — ۳۰ نسخه آخر می‌ماند"""
    dest = auto_backup("daily", keep=KEEP_DAILY, dest_dir=AUTO_BACKUP_DIR)
    if dest:
        validate_db_file(dest)
    return dest


def validate_db_file(path: Path) -> None:
    """اعتبارسنجی فایل دیتابیس پشتیبان — سلامت فایل و حضور جدول‌های اصلی سامانه"""
    try:
        conn = sqlite3.connect(str(path))
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
    except sqlite3.DatabaseError as e:
        raise ValueError(f"فایل دیتابیس قابل خواندن نیست: {e}") from e
    if integrity != "ok":
        raise ValueError(f"دیتابیس سالم نیست (integrity_check: {integrity})")
    if not REQUIRED_TABLES.issubset(tables):
        raise ValueError("دیتابیس معتبر نیست — جدول‌های اصلی سامانه ناقص است")


def list_backups(base_dir: Path = BACKUP_DIR) -> list[dict]:
    """فهرست همه پشتیبان‌های .db پوشه داده‌شده (بدون فایل‌های موقت نقطه‌دار) — جدیدترین اول"""
    out = []
    for p in sorted(base_dir.glob("*.db"), reverse=True):
        if p.name.startswith("."):
            continue
        out.append({"name": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime})
    return out


def restore_backup_file(name: str) -> dict:
    """بازیابی یک پشتیبان از پوشه backups — پیش از جایگزینی، از وضعیت فعلی پشتیبان خودکار گرفته می‌شود.

    اگر سرور در حال اجراست باید بلافاصله پس از بازیابی ری‌استارت شود تا اتصال‌های Pool فایل
    جدید را باز کنند (در روتر ادمین همین جایگزینی با engine.dispose انجام می‌شود)."""
    if name.startswith(".") or "/" in name or "\\" in name or not name.endswith(".db"):
        raise ValueError("نام پشتیبان معتبر نیست")
    src = BACKUP_DIR / name
    if not src.is_file():
        raise ValueError(f"پشتیبان «{name}» در پوشه backups یافت نشد")
    validate_db_file(src)
    db = _db_path()
    if db is None:
        raise ValueError("بازیابی فقط برای دیتابیس SQLite پشتیبانی می‌شود")
    if not db.exists():
        raise ValueError("دیتابیس فعلی یافت نشد")

    # پشتیبان خودکار از وضعیت فعلی پیش از جایگزینی — برگشت از اشتباه ممکن بماند
    pre = auto_backup("pre-restore")

    tmp = BACKUP_DIR / ".restore-cli.db"
    shutil.copyfile(src, tmp)
    validate_db_file(tmp)
    os.replace(tmp, db)
    return {"restored_from": name, "pre_restore_backup": pre.name if pre else None}
