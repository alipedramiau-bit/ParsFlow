"""نقطه ورود سامانه WPARSA — بک‌اند FastAPI"""
import asyncio
import enum
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import JSON, inspect, text
from sqlalchemy.orm import selectinload
from sqlalchemy.schema import CreateColumn

from . import config
from .auth import hash_password
from .backup import auto_backup
from .scheduler import daily_backup_loop
from .database import Base, SessionLocal, engine
from .demo_data import (
    seed_demo_alarm_rule,
    seed_demo_messages,
    seed_demo_project_requests,
    seed_demo_requests,
)
from .demo_stage_requests import seed_demo_project_stage_requests
from .demo_tree_workflow import seed_demo_tree_workflow
from .models import (
    AlarmRule,
    Message,
    RequestBranch,
    Role,
    Section,
    StageGroup,
    StageGroupItem,
    Status,
    User,
    WorkRequest,
)
from .project_stage_groups import seed_project_stage_groups
from .routers import admin, alarms, attachments, auth_router, messages, reports, requests, stage_groups, stage_units, users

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
    """تشخیص دیتابیس خیلی قدیمی (نسخه ۱٫۰ — قبل از بخش‌ها و سیستم منیجر) و توقف با پیام روشن —
    از نسخه ۱٫۶٫۲ همه ستون‌های بعد از ۱٫۱ (is_active، phone، email، is_deleted و...) خودکار اضافه می‌شوند"""
    insp = inspect(engine)
    if insp.has_table("users"):
        cols = {c["name"] for c in insp.get_columns("users")}
        if cols and ("role" not in cols or "sections" not in cols):
            raise RuntimeError(
                "\n" + "=" * 70 +
                "\n❌ دیتابیس شما از نسخه قدیمی ۱٫۰ پارس‌فلو است و با نسخه‌های بعدی ناسازگار است."
                "\n   ساختار جدول‌ها در نسخه ۱٫۱ تغییر کرده (بخش‌ها + سیستم منیجر)."
                "\n✅ راه‌حل: فایل دیتابیس قدیمی را حذف و سرور را دوباره اجرا کنید تا با ساختار جدید ساخته شود:"
                "\n       rm backend/wparsa.db        (از ریشه پروژه)"
                "\n   یا اگر از پوشه backend اجرا می‌کنید:"
                "\n       rm wparsa.db"
                "\n⚠️  داده‌های نسخه ۱٫۰ قابل انتقال خودکار نیستند؛ اگر داده واقعی دارید قبل از حذف بکاپ بگیرید."
                "\n" + "=" * 70
            )


def _column_default_literal(col) -> str | None:
    """مقدار پیش‌فرض امن برای ADD COLUMN در SQLite — None یعنی بدون پیش‌فرض"""
    d = col.default
    if d is not None and getattr(d, "is_scalar", False):
        v = d.arg
        if isinstance(v, bool):
            return "1" if v else "0"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, enum.Enum):
            return "'" + str(v.value).replace("'", "''") + "'"
        if isinstance(v, str):
            return "'" + v.replace("'", "''") + "'"
        return None
    if isinstance(col.type, JSON):  # ستون JSON (مثل sections) — آرایه خالی تا داده‌های قدیمی سالم بمانند
        return "'[]'"
    return None


def _migrate_additive() -> None:
    """مهاجرت افزودنی عمومی (نسخه ۱٫۶٫۲): هر ستونِ مدل که در جدول‌های موجود دیتابیس نیست
    به‌صورت خودکار اضافه می‌شود — ارتقای بی‌دردسر دیتابیس‌های هر نسخه قدیمی‌تر بدون از دست رفتن داده."""
    insp = inspect(engine)
    added = 0
    with engine.begin() as conn:
        for tname, table in Base.metadata.tables.items():
            if not insp.has_table(tname):
                continue
            cols = {c["name"] for c in insp.get_columns(tname)}
            for col in table.columns:
                if col.name in cols:
                    continue
                ddl = str(CreateColumn(col).compile(dialect=engine.dialect))
                # SQLite: ستون NOT NULL باید DEFAULT داشته باشد؛ وگرنه nullable می‌شود تا داده‌های قدیمی حفظ شوند
                if "NOT NULL" in ddl and "DEFAULT" not in ddl:
                    literal = _column_default_literal(col)
                    if literal is not None:
                        ddl = ddl.replace("NOT NULL", f"NOT NULL DEFAULT {literal}", 1)
                    else:
                        ddl = ddl.replace("NOT NULL", "", 1)
                conn.execute(text(f"ALTER TABLE {tname} ADD COLUMN {ddl}"))
                print(f"ستون {tname}.{col.name} اضافه شد (مهاجرت خودکار)")
                added += 1
    if added:
        print(f"مهاجرت افزودنی کامل شد — {added} ستون به جدول‌های موجود اضافه شد")


def _rebuild_group_items() -> None:
    """مهاجرت نسخه ۱٫۱۳: جدول stage_group_items نسخه‌های قبل از واحدهای سفارشی، ستون section
    از نوع Enum NOT NULL با قید uq_group_section داشت — کلید مرحله حالا رشته‌ای است (stage_key:
    مقدار بخش ثابت یا «unit:{id}» برای واحد سفارشی). بازسازی جدول با حفظ کامل داده‌های گروه‌ها."""
    insp = inspect(engine)
    if not insp.has_table("stage_group_items"):
        return
    cols = {c["name"] for c in insp.get_columns("stage_group_items")}
    if "section" not in cols:
        return  # ساختار جدید (کلید رشته‌ای) است — کاری لازم نیست
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE stage_group_items_new ("
            "id INTEGER NOT NULL PRIMARY KEY, "
            "group_id INTEGER NOT NULL REFERENCES stage_groups (id), "
            "stage_key VARCHAR(40) NOT NULL, "
            "position INTEGER NOT NULL, "
            "CONSTRAINT uq_group_stage_key UNIQUE (group_id, stage_key))"
        ))
        conn.execute(text(
            "INSERT INTO stage_group_items_new (id, group_id, stage_key, position) "
            "SELECT id, group_id, section, position FROM stage_group_items"
        ))
        conn.execute(text("DROP TABLE stage_group_items"))
        conn.execute(text("ALTER TABLE stage_group_items_new RENAME TO stage_group_items"))
    print("جدول stage_group_items به ساختار کلید رشته‌ای مراحل ارتقا یافت (مهاجرت خودکار — داده‌ها حفظ شد)")


def _rebuild_stage_tables() -> None:
    """مهاجرت نسخه ۱٫۱۳ (ادامه): جدول‌های stage_deadlines/stage_opinions/stage_scores ستون stage
    NOT NULL داشتند — برای پشتیبانی از واحدهای سفارشی باید nullable شود و ستون stage_unit_id
    بگیرد. بازسازی هر جدول قدیمی با حفظ کامل رکوردها (stage_unit_id رکوردهای قدیمی NULL می‌ماند)."""
    from sqlalchemy.schema import CreateTable

    from .models import StageDeadline, StageOpinion, StageScore  # import محلی برای پرهیز از چرخه import

    insp = inspect(engine)
    for table in (StageDeadline.__table__, StageOpinion.__table__, StageScore.__table__):
        tname = table.name
        if not insp.has_table(tname):
            continue
        cols = {c["name"] for c in insp.get_columns(tname)}
        if "stage_unit_id" in cols:
            continue  # ستون واحد از قبل هست — جدول نسخه‌های قبلیِ همین مهاجرت است
        legacy_cols = [c.name for c in table.columns if c.name != "stage_unit_id"]
        ddl = str(CreateTable(table).compile(dialect=engine.dialect))
        new_name = f"{tname}_new"
        ddl = ddl.replace(f'"{tname}"', f'"{new_name}"', 1).replace(f"{tname}", new_name, 1)
        col_list = ", ".join(legacy_cols)
        with engine.begin() as conn:
            conn.execute(text(ddl))
            conn.execute(text(f"INSERT INTO {new_name} ({col_list}) SELECT {col_list} FROM {tname}"))
            conn.execute(text(f"DROP TABLE {tname}"))
            conn.execute(text(f"ALTER TABLE {new_name} RENAME TO {tname}"))
        print(f"جدول {tname} برای پشتیبانی واحدهای سفارشی بازسازی شد (مهاجرت خودکار — داده‌ها حفظ شد)")


# چک اسکیما در زمان import — پیش از شروع uvicorn تا پیام خطا بدون traceback نمایش داده شود
_ensure_schema_is_current()


def _backfill_request_codes() -> None:
    """شماره‌گذاری ۶ رقمی درخواست‌های قدیمی فاقد کد (فرمول ثابت: ۱۰۰۰۰۰ + id - ۱)
    — در استارتاپ و بلافاصله پس از بازیابی پشتیبانِ نسخه قدیمی اجرا می‌شود"""
    db = SessionLocal()
    try:
        missing = db.query(WorkRequest).filter(WorkRequest.code.is_(None)).all()
        for r in missing:
            r.code = 100000 + r.id - 1
        if missing:
            db.commit()
            print(f"{len(missing)} درخواست قدیمی شماره‌گذاری شد (از ۱۰۰۰۰۰)")
    finally:
        db.close()


def _backfill_group_tree() -> None:
    """مهاجرت نسخه ۱٫۱۷ — درختی شدن گروه‌های مراحل: گروه‌های خطی قدیمی که همه مراحل‌شان
    بدون والد است به‌صورت زنجیره‌ای پیوند داده می‌شود (والد هر مرحله، مرحلهٔ قبل خودش)
    تا رفتار جریان خطی پیشین بدون تغییر بماند؛ گروه‌های تک‌مرحله‌ای و درختی کاری نداریم"""
    db = SessionLocal()
    try:
        changed = 0
        for grp in db.query(StageGroup).all():
            items = sorted(grp.items, key=lambda it: it.position)
            if len(items) <= 1 or grp.has_custom_tree or any(it.parent_id is not None for it in items):
                continue
            for prev, cur in zip(items, items[1:]):
                cur.parent_id = prev.id
            changed += 1
        if changed:
            db.commit()
            print(f"{changed} گروه مراحل خطی به ساختار درختی زنجیره‌ای مهاجرت یافت (رفتار پیشین حفظ شد)")
    finally:
        db.close()


def _backfill_request_branches() -> None:
    """مهاجرت نسخه ۱٫۱۷ — شاخه‌های موازی چرخه کار: برای هر درخواستِ در جریان که ردیف
    شاخه ندارد، یک شاخه فعال روی مرحله جاری‌اش ساخته می‌شود تا منطق یکسانِ شاخه‌محور
    (صف‌ها، اقدام بخش‌ها و انشعاب درختی) روی داده‌های قدیمی هم درست کار کند"""
    db = SessionLocal()
    try:
        skipped = (Status.completed, Status.rejected, Status.initial, Status.final_approval)
        requests = (
            db.query(WorkRequest)
            .options(selectinload(WorkRequest.branches))
            .filter(WorkRequest.deleted_at.is_(None), WorkRequest.status.notin_(skipped))
            .all()
        )
        created = 0
        for req in requests:
            if req.branches or req.current_stage_key is None:
                continue
            db.add(RequestBranch(request_id=req.id, stage_key=req.current_stage_key))
            created += 1
        if created:
            db.commit()
            print(f"{created} درخواست در جریان، شاخه فعال گرفت (مهاجرت خودکار نسخه ۱٫۱۷)")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # پشتیبان خودکار پیش از هر استارتاپ و مهاجرت اسکیما — ارتقای نسخه هرگز داده از دست نمی‌دهد؛
    # اگر مهاجرت وسط راه خراب شود، وضعیت پیش از مهاجرت در backups/pre-startup-*.db محفوظ است
    bak = auto_backup("pre-startup")
    if bak:
        print(f"پشتیبان خودکار پیش از استارتاپ/مهاجرت: {bak.name}")
    Base.metadata.create_all(bind=engine)
    # بازسازی جدول‌های قدیمی باید پیش از مهاجرت افزاینده انجام شود تا ستون‌های جدید (مثل
    # stage_unit_id خالی) به جدول‌های قدیمی اضافه نشوند و بازسازی با داده کامل اجرا شود
    _rebuild_group_items()
    _rebuild_stage_tables()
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
        _backfill_request_codes()
        if db.query(Message).count() == 0:
            count = seed_demo_messages(db)
            db.commit()
            print(f"{count} پیام نمونه ساخته شد — گفت‌وگوی نمونه بین کاربران برای شروع")
        if db.query(AlarmRule).count() == 0:
            count = seed_demo_alarm_rule(db)
            db.commit()
            print(f"{count} قاعده آلارم نمونه ساخته شد — «توقف طولانی کار»: بیش از ۱ ساعت، گیرنده: کاربران مرتبط")
        if db.query(StageGroup).count() == 0:
            grp = StageGroup(name="گروه اصلی", is_default=True, created_by=None)
            db.add(grp)
            db.flush()
            for pos, sec in enumerate((Section.sales, Section.warehouse, Section.technical, Section.finance)):
                db.add(StageGroupItem(group_id=grp.id, stage_key=sec.value, position=pos))
            db.commit()
            print("گروه اصلی مراحل ساخته شد — فروش → انبار → فنی → مالی (گروه پیش‌فرض سیستم؛ مراحلش توسط ادمین قابل ویرایش است)")
        created_units, created_groups = seed_project_stage_groups(db)
        if created_units or created_groups:
            db.commit()
            print(
                f"گروه‌های ماتریس پروژه ساخته شدند — {created_groups} گروه و "
                f"{created_units} واحد جدید"
            )
        project_requests = seed_demo_project_requests(db)
        if project_requests:
            db.commit()
            print(f"{project_requests} درخواست آزمایشی ماتریس با چرخه کامل ساخته شد")
        active_stage_requests = seed_demo_project_stage_requests(db)
        if active_stage_requests:
            db.commit()
            _backfill_request_codes()
            print(f"{active_stage_requests} درخواست نمایشی فعال برای مراحل ماتریس ساخته شد")
        tree_requests = seed_demo_tree_workflow(db)
        if tree_requests:
            db.commit()
            _backfill_request_codes()
            print(f"{tree_requests} درخواست نمونه چرخه درختی (جریان موازی) ساخته شد — گروه «فرآیند نمونه درختی پارس‌فلو»")
        # مهاجرت درختی نسخه ۱٫۱۷ بعد از همه seedها — گروه‌های خطی قدیمی/نمونه زنجیره می‌شوند
        # و هر درخواست در جریانِ فاقد شاخه، یک شاخه فعال روی مرحله جاری می‌گیرد
        _backfill_group_tree()
        _backfill_request_branches()
    finally:
        db.close()
    # زمان‌بند پشتیبان روزانه — هر روز ساعت ۱۶ تهران با مرجع زمان ntp.time.ir، در پوشه auto_backup
    scheduler_task = asyncio.create_task(daily_backup_loop())
    yield
    # توقف سرور — لغو تمیز زمان‌بند
    scheduler_task.cancel()
    try:
        await scheduler_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="ParsFlow | سامانه مدیریت چرخه کار پروژه‌های زیرساختی",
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
app.include_router(stage_units.router)
app.include_router(stage_groups.router)
app.include_router(attachments.router)
app.include_router(reports.router)
app.include_router(messages.router)
app.include_router(alarms.router)
app.include_router(admin.router)


@app.get("/api/health")
def health():
    """سلامت سرور + نسخه جاری — برای نمایش در رابط کاربری و سازگاری نسخه پشتیبان"""
    return {"status": "ok", "app": "wparsa", "version": config.APP_VERSION}


# اگر فرانت‌اند بیلد شده باشد، همان بک‌اند سرو می‌کند (استقرار تک‌سرویسی)
# مسیرهای عمقی SPA (مثل /requests/9) هم بعد از refresh به index.html برمی‌گردند — بدون خطای 404
if config.FRONTEND_DIST.exists():
    from fastapi.responses import FileResponse

    _dist = config.FRONTEND_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        candidate = (_dist / full_path).resolve()
        # فایل استاتیک واقعی داخل dist (assetهای هش‌دار) مستقیم سرو می‌شود؛ بقیه به SPA می‌روند
        if full_path and candidate.is_file() and str(candidate).startswith(str(_dist) + "/"):
            return FileResponse(candidate)
        return FileResponse(_dist / "index.html")

# اجرای مستقیم: python -m app.main (از پوشه backend) — پورت مرجع ۸۰۰۳
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8004)
