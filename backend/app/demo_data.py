"""داده‌های نمونه چرخه کار: در اولین اجرا با دیتابیس خالی، برای هر وضعیت یک درخواست نمونه ساخته می‌شود
تا چرخه کامل کاری (از ثبت اولیه تا تحویل نهایی و رد) در داشبورد همه نقش‌ها قابل مشاهده باشد."""
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from .config import UPLOAD_DIR
from .models import Attachment, Priority, StageLog, Status, User, WorkRequest, utcnow


def _ago(days: int = 0, hours: int = 0):
    """زمان واقع‌نما در گذشته برای ترتیب زمانی تاریخچه"""
    return utcnow() - timedelta(days=days, hours=hours)


def _user(db: Session, username: str) -> User | None:
    return db.query(User).filter(User.username == username).first()


def _log(db, req, action, to_status, actor, note="", at=None, from_status=None):
    db.add(
        StageLog(
            request_id=req.id,
            action=action,
            to_status=to_status,
            from_status=from_status,
            actor_id=actor.id,
            note=note or "",
            created_at=at or utcnow(),
        )
    )


def _attachment(db, req, original_name, text, actor, at):
    """ضمیمه نمونه با محتوای متنی واقعی در uploads/request_{id}/"""
    folder = UPLOAD_DIR / f"request_{req.id}"
    folder.mkdir(parents=True, exist_ok=True)
    ext = "".join(c for c in Path(original_name).suffix.lower() if c.isalnum() or c == ".")[:10]
    stored = f"{uuid.uuid4().hex}{ext}"
    content = text.encode("utf-8")
    (folder / stored).write_bytes(content)
    db.add(
        Attachment(
            request_id=req.id,
            original_name=original_name[-255:],
            stored_name=stored,
            size=len(content),
            uploaded_by=actor.id,
            created_at=at,
        )
    )


def seed_demo_requests(db: Session) -> int:
    """یک درخواست نمونه برای هر وضعیت چرخه کار؛ خروجی: تعداد رکوردهای ساخته‌شده"""
    requester = _user(db, "requester")
    warehouse = _user(db, "warehouse")
    technical = _user(db, "technical")
    finance = _user(db, "finance")
    executor = _user(db, "executor")
    office = _user(db, "office")
    if not all([requester, warehouse, technical, finance, executor, office]):
        return 0

    def new(title, org, desc, priority, created):
        return WorkRequest(
            title=title,
            org_name=org,
            description=desc,
            priority=Priority(priority),
            status=Status.draft,
            progress_pct=0.0,
            created_by=requester.id,
            created_at=created,
            updated_at=created,
        )

    # ---------- ۱) draft: ثبت اولیه (تازه‌ترین درخواست) ----------
    t0 = _ago(days=1)
    r = new(
        "نصب دکل مخابراتی سایت شمال", "شرکت مخابرات استان",
        "نیازمند نصب دکل ۲۰ متری و تجهیزات رادیویی در سایت شمال همراه با مطالعه خاک و اخذ مجوزها.",
        "urgent", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0)

    # ---------- ۲) pending_approval: ارسال‌شده در انتظار تایید درخواست‌کننده ----------
    t0 = _ago(days=2)
    r = new(
        "به‌سازی برق اضطراری سرور مرکزی", "شهرداری منطقه ۵",
        "جایگزینی UPS و سیستم برق اضطراری اتاق سرور مرکزی با باتری‌های جدید.",
        "high", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    t1 = _ago(days=1, hours=18)
    r.status = Status.pending_approval; r.updated_at = t1
    _log(db, r, "submit", Status.pending_approval, requester, "پیش‌نویس نهایی شد؛ جهت تایید ارسال می‌شود", at=t1, from_status=Status.draft)

    # ---------- ۳) warehouse: تاییدشده — در مرحله ۱ انبار ----------
    t0 = _ago(days=3)
    r = new(
        "تأمین تجهیزات اتاق سرور سایت شرقی", "اداره کل آموزش و پرورش",
        "خرید و نصب رک، سوییچ و سرور برای اتاق سرور سایت شرقی.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=2, hours=19), from_status=Status.draft)
    t1 = _ago(days=2)
    r.status = Status.warehouse; r.updated_at = t1
    _log(db, r, "approve", Status.warehouse, requester, "درخواست تایید شد؛ به انبار ارجاع گردید", at=t1, from_status=Status.pending_approval)

    # ---------- ۴) technical: گذر از انبار — در مرحله ۲ واحد فنی ----------
    t0 = _ago(days=4)
    r = new(
        "کابل‌کشی شبکه ساختمان ۳ طبقه", "بانک شعبه مرکزی",
        "کابل‌کشی Cat6 و نصب پچ‌پنل در سه طبقه ساختمان مرکزی.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=3, hours=20), from_status=Status.draft)
    _log(db, r, "approve", Status.warehouse, requester, "تایید و ارجاع به انبار", at=_ago(days=3), from_status=Status.pending_approval)
    t1 = _ago(days=2)
    r.status = Status.technical; r.updated_at = t1
    r.equipment_note = "تأمین تجهیزات کامل شد؛ برای بازدید و نظر فنی ارجاع می‌شود."
    _log(db, r, "warehouse", Status.technical, warehouse, r.equipment_note, at=t1, from_status=Status.warehouse)
    _attachment(db, r, "دیاگرام-شبکه.txt",
                "دیاگرام ساده مسیر کابل‌کشی:\nطبقه ۱: ۲۴ پورت | طبقه ۲: ۳۲ پورت | طبقه ۳: ۱۸ پورت\nترانک اصلی از اتاق سرور طبقه ۱.",
                requester, _ago(days=3, hours=2))

    # ---------- ۵) finance: گذر از فنی — در مرحله ۳ واحد مالی ----------
    t0 = _ago(days=5)
    r = new(
        "سامانه دوربین مداربسته انبار مرکزی", "شرکت پخش فرآورده",
        "نصب ۱۶ دوربین، NVR و اتاق مانیتورینگ برای انبار مرکزی.",
        "high", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=4, hours=21), from_status=Status.draft)
    _log(db, r, "approve", Status.warehouse, requester, "تایید و ارجاع به انبار", at=_ago(days=4), from_status=Status.pending_approval)
    _log(db, r, "warehouse", Status.technical, warehouse, "دوربین و NVR از موجودی انبار تأمین شد.", at=_ago(days=3), from_status=Status.warehouse)
    t1 = _ago(days=2)
    r.status = Status.finance; r.updated_at = t1
    r.equipment_note = "دوربین و NVR از موجودی انبار تأمین شد."
    r.technical_note = "امکان اجرا تأیید شد؛ نقشه دقیق مسیر کابل‌ها مورد نیاز است."
    _log(db, r, "technical", Status.finance, technical, r.technical_note, at=t1, from_status=Status.technical)

    # ---------- ۶) executing: تایید مالی — در مرحله ۴ اجرا با درصد پیشرفت ----------
    t0 = _ago(days=6)
    r = new(
        "نگهداری و به‌روزرسانی شبکه سایت جنوبی", "پتروشیمی",
        "قرارداد نگهداری شبکه و به‌روزرسانی تجهیزات سایت جنوبی.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=5, hours=21), from_status=Status.draft)
    _log(db, r, "approve", Status.warehouse, requester, "تایید و ارجاع به انبار", at=_ago(days=5), from_status=Status.pending_approval)
    _log(db, r, "warehouse", Status.technical, warehouse, "سخت‌افزار جایگزین از انبار تأمین شد.", at=_ago(days=4), from_status=Status.warehouse)
    _log(db, r, "technical", Status.finance, technical, "تأیید شد؛ هماهنگی برای بازه توقف سرویس لازم است.", at=_ago(days=3), from_status=Status.technical)
    _log(db, r, "finance", Status.executing, finance, "برآورد مالی به تأیید رسید.", at=_ago(days=2), from_status=Status.finance)
    t1 = _ago(days=1)
    r.status = Status.executing; r.updated_at = t1
    r.equipment_note = "سخت‌افزار جایگزین از انبار تأمین شد."
    r.technical_note = "تأیید شد؛ هماهنگی برای بازه توقف سرویس لازم است."
    r.finance_note = "برآورد مالی به تأیید رسید."
    r.estimated_cost = 850_000_000
    r.progress_pct = 45.0
    _log(db, r, "progress", Status.executing, executor, "ثبت درصد پیشرفت: 45٪ | نصب رک‌ها انجام شد", at=t1, from_status=Status.executing)

    # ---------- ۷) office_review: اعلام اتمام — در مرحله ۵ دفتر شرکت ----------
    t0 = _ago(days=7)
    r = new(
        "نصب و راه‌اندازی UPS سالن کنترل", "پالایشگاه",
        "تأمین و نصب دو دستگاه UPS ۲۰ کا.و.ا با باتری برای سالن کنترل.",
        "urgent", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=6, hours=20), from_status=Status.draft)
    _log(db, r, "approve", Status.warehouse, requester, "تایید و ارجاع به انبار", at=_ago(days=6), from_status=Status.pending_approval)
    _log(db, r, "warehouse", Status.technical, warehouse, "UPS و باتری‌ها تأمین شد.", at=_ago(days=5), from_status=Status.warehouse)
    _log(db, r, "technical", Status.finance, technical, "تأیید فنی؛ اجرا خارج از ساعت کاری انجام شود.", at=_ago(days=4), from_status=Status.technical)
    _log(db, r, "finance", Status.executing, finance, "برآورد پس از استعلام بازار تأیید شد.", at=_ago(days=3), from_status=Status.finance)
    _log(db, r, "progress", Status.executing, executor, "ثبت درصد پیشرفت: 100٪ | نصب و تست بار کامل انجام شد", at=_ago(days=1, hours=6), from_status=Status.executing)
    t1 = _ago(days=1)
    r.status = Status.office_review; r.updated_at = t1
    r.equipment_note = "UPS و باتری‌ها تأمین شد."
    r.technical_note = "تأیید فنی؛ اجرا خارج از ساعت کاری انجام شود."
    r.finance_note = "برآورد پس از استعلام بازار تأیید شد."
    r.estimated_cost = 1_250_000_000
    r.progress_pct = 100.0
    _log(db, r, "final_submit", Status.office_review, executor, "کار تکمیل شد؛ درخواست تحویل نهایی", at=t1, from_status=Status.executing)

    # ---------- ۸) completed: تحویل نهایی توسط دفتر شرکت ----------
    t0 = _ago(days=9)
    r = new(
        "پیاده‌سازی شبکه برق و داده ساختمان جدید", "دانشگاه",
        "برق اضطراری، کابل‌کشی داده و راه‌اندازی شبکه ساختمان آموزشی جدید.",
        "high", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=8, hours=18), from_status=Status.draft)
    _log(db, r, "approve", Status.warehouse, requester, "تایید و ارجاع به انبار", at=_ago(days=8), from_status=Status.pending_approval)
    _log(db, r, "warehouse", Status.technical, warehouse, "کل تجهیزات پروژه تأمین شد.", at=_ago(days=7), from_status=Status.warehouse)
    _log(db, r, "technical", Status.finance, technical, "تأیید فنی شد؛ نقشه نهایی اجرا پیوست است.", at=_ago(days=6), from_status=Status.technical)
    _log(db, r, "finance", Status.executing, finance, "برآورد نهایی هزینه به تأیید رسید.", at=_ago(days=5), from_status=Status.finance)
    _log(db, r, "progress", Status.executing, executor, "ثبت درصد پیشرفت: 40٪ | کابل‌کشی طبقه اول به پایان رسید", at=_ago(days=4), from_status=Status.executing)
    _log(db, r, "progress", Status.executing, executor, "ثبت درصد پیشرفت: 100٪ | تست و تحویل موقت انجام شد", at=_ago(days=1, hours=8), from_status=Status.executing)
    _log(db, r, "final_submit", Status.office_review, executor, "کار تکمیل شد؛ درخواست تحویل نهایی", at=_ago(days=1), from_status=Status.executing)
    t1 = _ago(hours=8)
    r.status = Status.completed; r.updated_at = t1
    r.equipment_note = "کل تجهیزات پروژه تأمین شد."
    r.technical_note = "تأیید فنی شد؛ نقشه نهایی اجرا پیوست است."
    r.finance_note = "برآورد نهایی هزینه به تأیید رسید."
    r.office_note = "تحویل نهایی انجام شد؛ کیفیت کار مطلوب است."
    r.estimated_cost = 2_100_000_000
    r.progress_pct = 100.0
    _log(db, r, "office", Status.completed, office, r.office_note, at=t1, from_status=Status.office_review)
    _attachment(db, r, "صورتجلسه-تحویل.txt",
                "صورتجلسه تحویل نهایی:\nکابل‌کشی، برق اضطراری و شبکه ساختمان جدید مورد بازرسی قرار گرفت.\nتست‌های نهایی با موفقیت انجام و کار تحویل کارفرما شد.",
                requester, _ago(days=1, hours=2))

    # ---------- ۹) rejected: رد در مرحله انبار با ثبت دلیل ----------
    t0 = _ago(days=8)
    r = new(
        "ساخت اتاق سرور مجازی‌سازی", "شرکت بیمه",
        "طراحی و ساخت اتاق سرور با دو میزبان مجازی‌ساز و استوریج.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.draft, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.pending_approval, requester, "ارسال برای تایید", at=_ago(days=7, hours=20), from_status=Status.draft)
    _log(db, r, "approve", Status.warehouse, requester, "تایید و ارجاع به انبار", at=_ago(days=7), from_status=Status.pending_approval)
    t1 = _ago(days=6)
    r.status = Status.rejected; r.updated_at = t1
    _log(db, r, "reject", Status.rejected, warehouse,
         "موجودی تجهیزات مورد نیاز در انبار موجود نیست؛ پس از تأمین، درخواست مجدداً ارسال شود.",
         at=t1, from_status=Status.warehouse)

    return 9
