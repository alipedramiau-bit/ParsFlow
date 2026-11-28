"""نقطه ورود سامانه WPARSA — بک‌اند FastAPI"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config
from .auth import hash_password
from .database import Base, SessionLocal, engine
from .demo_data import seed_demo_requests
from .models import Role, Section, User, WorkRequest
from .routers import attachments, auth_router, requests, users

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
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
    version="1.1.0",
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
