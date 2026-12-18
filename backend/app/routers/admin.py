"""مدیریت سامانه — پشتیبان‌گیری و بازیابی کامل دیتابیس + فایل‌های ضمیمه؛ فقط منیجر.

پشتیبان: فایل ZIP شامل wparsa.db (اسنپ‌شات سازگار حتی هنگام اتصال فعال)، همه فایل‌های
پوشه uploads (ضمیمه درخواست‌ها و پیام‌ها) و meta.json با آمار رکوردها.
بازیابی: جایگزینی کامل دیتابیس و ضمیمه‌ها با محتوای فایل پشتیبان — پیش از جایگزینی،
از وضعیت فعلی پشتیبان خودکار در پوشه backups/ گرفته می‌شود تا برگشت اشتباه ممکن باشد."""
import io
import json
import os
import shutil
import sqlite3
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import func

from ..auth import get_current_user
from ..config import APP_VERSION, BACKUP_DIR, DATABASE_URL, UPLOAD_DIR
from ..database import Base, SessionLocal, engine
from ..models import Role, StageLog, StageScore, User, WorkRequest, Message

router = APIRouter(prefix="/api/admin", tags=["admin"])

MAX_RESTORE_SIZE = 300 * 1024 * 1024  # ۳۰۰ مگابایت
REQUIRED_TABLES = {"users", "work_requests"}


def _require_manager(user) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="پشتیبان‌گیری و بازیابی فقط توسط منیجر امکان‌پذیر است")


def _db_path() -> Path:
    if not DATABASE_URL.startswith("sqlite"):
        raise HTTPException(status_code=400, detail="پشتیبان‌گیری/بازیابی فقط برای دیتابیس SQLite پشتیبانی می‌شود")
    return Path(DATABASE_URL.removeprefix("sqlite:///"))


def _snapshot_db(dest: Path) -> None:
    """اسنپ‌شات سازگار از دیتابیس SQLite با API داخلی آن — حتی هنگام اتصال‌های باز"""
    src = sqlite3.connect(str(_db_path()))
    dst = sqlite3.connect(str(dest))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()


def _counts(db) -> dict:
    return {
        "users": db.query(func.count(User.id)).scalar() or 0,
        "requests": db.query(func.count(WorkRequest.id)).scalar() or 0,
        "logs": db.query(func.count(StageLog.id)).scalar() or 0,
        "messages": db.query(func.count(Message.id)).scalar() or 0,
        "scores": db.query(func.count(StageScore.id)).scalar() or 0,
    }


@router.get("/backup")
def download_backup(user=Depends(get_current_user)):
    """دانلود نسخه پشتیبان کامل (ZIP: دیتابیس + ضمیمه‌ها + متادیتا) — فقط منیجر"""
    _require_manager(user)
    _db_path()
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    snap = BACKUP_DIR / f".snapshot-{ts}.db"
    _snapshot_db(snap)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(snap, "wparsa.db")
        snap.unlink()
        db = SessionLocal()
        try:
            meta = {
                "app": "wparsa",
                "version": APP_VERSION,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "counts": _counts(db),
            }
        finally:
            db.close()
        zf.writestr("meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
        for path in sorted(UPLOAD_DIR.rglob("*")):
            if path.is_file():
                zf.write(path, f"uploads/{path.relative_to(UPLOAD_DIR)}")

    data = buf.getvalue()
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="wparsa-backup-{ts}.zip"'},
    )


@router.post("/restore")
async def restore_backup(file: UploadFile = File(...), user=Depends(get_current_user)):
    """بازیابی کامل اطلاعات از فایل پشتیبان — جایگزینی دیتابیس و ضمیمه‌ها؛ فقط منیجر.
    پیش از بازیابی، پشتیبان خودکار وضعیت فعلی در backups/ نگه داشته می‌شود."""
    _require_manager(user)
    _db_path()
    data = await file.read()
    if len(data) > MAX_RESTORE_SIZE:
        raise HTTPException(status_code=400, detail="فایل پشتیبان بیش از ۳۰۰ مگابایت است")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="فایل پشتیبان معتبر نیست (ZIP نامعتبر)")
    if "wparsa.db" not in zf.namelist():
        raise HTTPException(status_code=400, detail="فایل پشتیبان فاقد فایل دیتابیس است")

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    tmp = BACKUP_DIR / f".restore-{ts}.db"
    tmp.write_bytes(zf.read("wparsa.db"))

    # اعتبارسنجی دیتابیس داخل فایل پشتیبان — ساختار و سلامت فایل
    try:
        conn = sqlite3.connect(str(tmp))
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
    except sqlite3.DatabaseError:
        tmp.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="دیتابیس داخل فایل پشتیبان قابل خواندن نیست")
    if integrity != "ok" or not REQUIRED_TABLES.issubset(tables):
        tmp.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="دیتابیس داخل فایل پشتیبان معتبر نیست (جدول‌های سامانه ناقص است)")

    # پشتیبان خودکار از وضعیت فعلی پیش از جایگزینی — برای برگشت از اشتباه
    pre = BACKUP_DIR / f"pre-restore-{ts}.db"
    _snapshot_db(pre)

    # جایگزینی اتمی دیتابیس؛ اتصال‌های Pool بسته و به فایل جدید باز می‌شوند
    engine.dispose()
    os.replace(tmp, _db_path())
    Base.metadata.create_all(bind=engine)  # جدول‌های جدید نسخه‌های بعدی را هم می‌سازد (سازگار رو به جلو)
    # سازگاری دیتابیس بازیابی‌شده از نسخه‌های قدیمی‌تر: ستون‌های مدلِ نسخه جاری به جدول‌های
    # موجود اضافه می‌شود (create_all جدول موجود را تغییر نمی‌دهد) و درخواست‌های فاقد شماره،
    # شماره ۶ رقمی می‌گیرند — وگرنه همه کوئری‌های نسخه جدید با «no such column» می‌شکند
    from ..main import _backfill_group_tree, _backfill_request_branches, _backfill_request_codes, _migrate_additive, _rebuild_group_items, _rebuild_stage_tables

    # بازسازی جدول‌های قدیمی پیش از مهاجرت افزاینده — همان ترتیب استارتاپ سرور
    _rebuild_group_items()
    _rebuild_stage_tables()
    _migrate_additive()
    _backfill_request_codes()
    _backfill_group_tree()
    _backfill_request_branches()

    # جایگزینی ضمیمه‌ها — فقط مسیرهای امن درون پوشه uploads
    for child in UPLOAD_DIR.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    for name in zf.namelist():
        if name.startswith("uploads/") and not name.endswith("/"):
            rel = name[len("uploads/"):]
            if ".." in Path(rel).parts or rel.startswith("/"):
                continue  # مسیر ناامن — نادیده گرفته می‌شود
            dest = UPLOAD_DIR / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(name))

    fresh = SessionLocal()
    try:
        counts = _counts(fresh)
    finally:
        fresh.close()
    return {
        "restored": True,
        "pre_restore_backup": pre.name,
        "counts": counts,
        "message": "بازیابی کامل شد؛ همه کاربران باید دوباره وارد شوند",
    }
