"""نقطه ورود سامانه WPARSA — بک‌اند FastAPI"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text

from . import config
from .auth import hash_password
from .database import Base, SessionLocal, engine
from .demo_data import seed_demo_requests
from .models import Role, Section, User, WorkRequest
from .routers import admin, attachments, auth_router, messages, reports, requests, users

# کاربران نمونه (در اولین اجرا ساخته می‌شوند) — رمزها را در استقرار واقعی عوض کنید
# دسترسی هر کاربر با فهرست بخش‌ها تعیین می‌شود؛ منیجر کاربران و دسترسی‌ها را مدیریت می‌کند
DEMO_USERS = [
    ("manager", "WparsA", "مدیر سامانه (منیجر)", Role.manager, []),
    ("requester", "123456", "رضا محمدی — کارشناس درخواست", Role.user, [Section.initial]),
    ("sales", "123456", "نازگل هدایتی — دپارتمان فروش", Role.user, [Section.sales]),
    ("warehouse", "123456", "علی اکبری — دپارتمان انبار", Role.user, [Section.warehouse]),
    ("technical", "123456", "سمیرا کریمی — دپارتمان فنی", Role.user, [Section.technical]),
    ("finance", "123456", "محسن رضایی — دپارتمان مالی", Role.user, [Section.finance]),
    ("approver", "123456", "مریم صادقی — کارشناس تائید نهایی", Role.user, [Section.final]),
    ("multitask", "123456", "سمیه نوری — کاربر چندبخشی (فروش + مالی)", Role.user, [Section.sales, Section.finance]),
]


def _ensure_schema_is_current() -> None:
    """تشخیص دیتابیس قدیمی (نسخه ۱٫۰) و توقف با پیام روشن — create_all جدول موجود را ارتقا نمی‌دهد"""
    insp = inspect(engine)
    if insp.has_table("users"):
        cols = {c["name"] for c in insp.get_columns("users")}
        if cols and "is_active" not in cols:
            raise RuntimeError(
                "\n" + "=" * 70 +
                "\n❌ دیتابیس شما از نسخه قدیمی ۱٫۰ وپارساست و با نسخه ۱٫۱ ناسازگار است."
                "\n   ساختار جدول‌ها در نسخه ۱٫۱ تغییر کرده (بخش‌ها + سیستم منیجر)."
                "\n✅ راه‌حل: فایل دیتابیس قدیمی را حذف و سرور را دوباره اجرا کنید تا با ساختار جدید ساخته شود:"
                "\n       rm backend/wparsa.db        (از ریشه پروژه)"
                "\n   یا اگر از پوشه backend اجرا می‌کنید:"
                "\n       rm wparsa.db"
                "\n⚠️  داده‌های نسخه ۱٫۰ قابل انتقال خودکار نیستند؛ اگر داده واقعی دارید قبل از حذف بکاپ بگیرید."
                "\n" + "=" * 70
            )


def _migrate_additive() -> None:
    """مهاجرت افزودنی برای دیتابیس‌های موجود (نسخه ۱٫۴): افزودن ستون‌های phone/email به users
    جدول‌های جدید (messages، message_attachments) توسط create_all ساخته می‌شوند؛ ستون جدید روی جدول موجود نه."""
    insp = inspect(engine)
    if insp.has_table("users"):
        cols = {c["name"] for c in insp.get_columns("users")}
        if cols:
            with engine.begin() as conn:
                if "phone" not in cols:
                    conn.execute(text("ALTER TABLE users ADD COLUMN phone VARCHAR(20)"))
                    print("ستون phone به جدول users اضافه شد (مهاجرت ۱٫۴)")
                if "email" not in cols:
                    conn.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(120)"))
                    print("ستون email به جدول users اضافه شد (مهاجرت ۱٫۴)")
                if "is_deleted" not in cols:
                    conn.execute(text("ALTER TABLE users ADD COLUMN is_deleted BOOLEAN DEFAULT 0"))
                    print("ستون is_deleted به جدول users اضافه شد (مهاجرت ۱٫۶٫۱ — حذف نرم کاربر)")


# چک اسکیما در زمان import — پیش از شروع uvicorn تا پیام خطا بدون traceback نمایش داده شود
_ensure_schema_is_current()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _migrate_additive()
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            for username, password, full_name, role, sections in DEMO_USERS:
                db.add(
                    User(
                        username=username,
                        password_hash=hash_password(password),
                        full_name=full_name,
                        role=role,
                        sections=list(sections),
                    )
                )
            db.commit()
            print("کاربران نمونه ساخته شدند (منیجر: manager/WparsA — بقیه: 123456)")
        if db.query(WorkRequest).count() == 0:
            count = seed_demo_requests(db)
            db.commit()
            print(f"{count} درخواست نمونه ساخته شد — یک رکورد برای هر مرحله چرخه کار")
    finally:
        db.close()
    yield


app = FastAPI(
    title="WPARSA | سامانه مدیریت چرخه کار پروژه‌های زیرساختی",
    version=config.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(users.router)
app.include_router(requests.router)
app.include_router(attachments.router)
app.include_router(reports.router)
app.include_router(messages.router)
app.include_router(admin.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "wparsa"}


# اگر فرانت‌اند بیلد شده باشد، همان بک‌اند سرو می‌کند (استقرار تک‌سرویسی)
if config.FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIST), html=True), name="frontend")

# اجرای مستقیم: python -m app.main (از پوشه backend) — پورت مرجع ۸۰۰۳
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8003)
