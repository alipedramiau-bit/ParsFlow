"""داده‌های نمونه چرخه کار: در اولین اجرا با دیتابیس خالی، برای هر وضعیت یک درخواست نمونه ساخته می‌شود
تا چرخه کامل (درخواست اولیه → فروش → انبار → فنی → مالی → تائید نهایی) در داشبورد همه بخش‌ها قابل مشاهده باشد."""
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from .config import UPLOAD_DIR
from .models import AlarmRule, Attachment, Priority, StageLog, Status, User, WorkRequest, utcnow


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
    sales = _user(db, "sales")
    warehouse = _user(db, "warehouse")
    technical = _user(db, "technical")
    finance = _user(db, "finance")
    approver = _user(db, "approver")
    if not all([requester, sales, warehouse, technical, finance, approver]):
        return 0

    def new(title, org, desc, priority, created):
        return WorkRequest(
            title=title,
            org_name=org,
            description=desc,
            priority=Priority(priority),
            status=Status.initial,
            created_by=requester.id,
            created_at=created,
            updated_at=created,
        )

    # ---------- ۱) initial: درخواست اولیه (تازه‌ترین درخواست) ----------
    t0 = _ago(days=1)
    r = new(
        "نصب دکل مخابراتی سایت شمال", "شرکت مخابرات استان",
        "نیازمند نصب دکل ۲۰ متری و تجهیزات رادیویی در سایت شمال همراه با مطالعه خاک و اخذ مجوزها.",
        "urgent", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)

    # ---------- ۲) sales: ارسال‌شده — در دپارتمان فروش ----------
    t0 = _ago(days=2)
    r = new(
        "به‌سازی برق اضطراری سرور مرکزی", "شهرداری منطقه ۵",
        "جایگزینی UPS و سیستم برق اضطراری اتاق سرور مرکزی با باتری‌های جدید.",
        "high", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    t1 = _ago(days=1, hours=18)
    r.status = Status.sales; r.updated_at = t1
    _log(db, r, "submit", Status.sales, requester, "درخواست اولیه تکمیل شد؛ ارسال به دپارتمان فروش", at=t1, from_status=Status.initial)

    # ---------- ۳) warehouse: تایید فروش — در دپارتمان انبار ----------
    t0 = _ago(days=3)
    r = new(
        "تأمین تجهیزات اتاق سرور سایت شرقی", "اداره کل آموزش و پرورش",
        "خرید و نصب رک، سوییچ و سرور برای اتاق سرور سایت شرقی.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.sales, requester, "ارسال به دپارتمان فروش", at=_ago(days=2, hours=19), from_status=Status.initial)
    t1 = _ago(days=2)
    r.status = Status.warehouse; r.updated_at = t1
    r.sales_note = "درخواست با نیازسنجی اولیه تایید شد؛ جهت بررسی موجودی به انبار ارجاع می‌شود."
    _log(db, r, "sales", Status.warehouse, sales, r.sales_note, at=t1, from_status=Status.sales)

    # ---------- ۴) technical: تایید انبار — در دپارتمان فنی ----------
    t0 = _ago(days=4)
    r = new(
        "کابل‌کشی شبکه ساختمان ۳ طبقه", "بانک شعبه مرکزی",
        "کابل‌کشی Cat6 و نصب پچ‌پنل در سه طبقه ساختمان مرکزی.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.sales, requester, "ارسال به دپارتمان فروش", at=_ago(days=3, hours=20), from_status=Status.initial)
    t1 = _ago(days=2)
    r.status = Status.technical; r.updated_at = t1
    r.sales_note = "تایید شد؛ به دپارتمان انبار ارجاع گردید."
    r.warehouse_note = "تأمین تجهیزات کامل شد؛ برای بررسی و نظر فنی ارجاع می‌شود."
    _log(db, r, "sales", Status.warehouse, sales, r.sales_note, at=_ago(days=3), from_status=Status.sales)
    _log(db, r, "warehouse", Status.technical, warehouse, r.warehouse_note, at=t1, from_status=Status.warehouse)
    _attachment(db, r, "دیاگرام-شبکه.txt",
                "دیاگرام ساده مسیر کابل‌کشی:\nطبقه ۱: ۲۴ پورت | طبقه ۲: ۳۲ پورت | طبقه ۳: ۱۸ پورت\nترانک اصلی از اتاق سرور طبقه ۱.",
                requester, _ago(days=3, hours=2))

    # ---------- ۵) finance: تایید فنی — در دپارتمان مالی ----------
    t0 = _ago(days=5)
    r = new(
        "سامانه دوربین مداربسته انبار مرکزی", "شرکت پخش فرآورده",
        "نصب ۱۶ دوربین، NVR و اتاق مانیتورینگ برای انبار مرکزی.",
        "high", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.sales, requester, "ارسال به دپارتمان فروش", at=_ago(days=4, hours=21), from_status=Status.initial)
    t1 = _ago(days=2)
    r.status = Status.finance; r.updated_at = t1
    r.sales_note = "تایید فروش؛ ارجاع به انبار."
    r.warehouse_note = "دوربین و NVR از موجودی انبار تأمین شد."
    r.technical_note = "امکان اجرا تأیید شد؛ نقشه دقیق مسیر کابل‌ها مورد نیاز است."
    _log(db, r, "sales", Status.warehouse, sales, r.sales_note, at=_ago(days=4), from_status=Status.sales)
    _log(db, r, "warehouse", Status.technical, warehouse, r.warehouse_note, at=_ago(days=3), from_status=Status.warehouse)
    _log(db, r, "technical", Status.finance, technical, r.technical_note, at=t1, from_status=Status.technical)

    # ---------- ۶) final_approval: تایید مالی — در انتظار تائید نهایی ----------
    t0 = _ago(days=6)
    r = new(
        "نصب و راه‌اندازی UPS سالن کنترل", "پالایشگاه",
        "تأمین و نصب دو دستگاه UPS ۲۰ کا.و.ا با باتری برای سالن کنترل.",
        "urgent", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.sales, requester, "ارسال به دپارتمان فروش", at=_ago(days=5, hours=20), from_status=Status.initial)
    t1 = _ago(days=2)
    r.status = Status.final_approval; r.updated_at = t1
    r.sales_note = "تایید فروش؛ ارجاع به انبار."
    r.warehouse_note = "UPS و باتری‌ها تأمین شد."
    r.technical_note = "تأیید فنی؛ اجرا خارج از ساعت کاری انجام شود."
    r.finance_note = "برآورد پس از استعلام بازار تأیید شد."
    r.estimated_cost = 1_250_000_000
    _log(db, r, "sales", Status.warehouse, sales, r.sales_note, at=_ago(days=5), from_status=Status.sales)
    _log(db, r, "warehouse", Status.technical, warehouse, r.warehouse_note, at=_ago(days=4), from_status=Status.warehouse)
    _log(db, r, "technical", Status.finance, technical, r.technical_note, at=_ago(days=3), from_status=Status.technical)
    _log(db, r, "finance", Status.final_approval, finance, r.finance_note, at=t1, from_status=Status.finance)

    # ---------- ۷) completed: تائید نهایی — چرخه کامل شد ----------
    t0 = _ago(days=9)
    r = new(
        "پیاده‌سازی شبکه برق و داده ساختمان جدید", "دانشگاه",
        "برق اضطراری، کابل‌کشی داده و راه‌اندازی شبکه ساختمان آموزشی جدید.",
        "high", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.sales, requester, "ارسال به دپارتمان فروش", at=_ago(days=8, hours=18), from_status=Status.initial)
    t1 = _ago(days=1)
    r.status = Status.completed; r.updated_at = t1
    r.sales_note = "تایید فروش؛ ارجاع به انبار."
    r.warehouse_note = "کل تجهیزات پروژه تأمین شد."
    r.technical_note = "تأیید فنی شد؛ نقشه نهایی اجرا پیوست است."
    r.finance_note = "برآورد نهایی هزینه به تأیید رسید."
    r.final_note = "تائید نهایی انجام شد؛ کیفیت کار مطلوب است."
    r.estimated_cost = 2_100_000_000
    _log(db, r, "sales", Status.warehouse, sales, r.sales_note, at=_ago(days=8), from_status=Status.sales)
    _log(db, r, "warehouse", Status.technical, warehouse, r.warehouse_note, at=_ago(days=7), from_status=Status.warehouse)
    _log(db, r, "technical", Status.finance, technical, r.technical_note, at=_ago(days=6), from_status=Status.technical)
    _log(db, r, "finance", Status.final_approval, finance, r.finance_note, at=_ago(days=5), from_status=Status.finance)
    _log(db, r, "final", Status.completed, approver, r.final_note, at=t1, from_status=Status.final_approval)
    _attachment(db, r, "صورتجلسه-تحویل.txt",
                "صورتجلسه تحویل نهایی:\nکابل‌کشی، برق اضطراری و شبکه ساختمان جدید مورد بازرسی قرار گرفت.\nتست‌های نهایی با موفقیت انجام و کار تحویل کارفرما شد.",
                requester, _ago(days=1, hours=2))

    # ---------- ۸) rejected: رد در دپارتمان انبار با ثبت دلیل ----------
    t0 = _ago(days=8)
    r = new(
        "ساخت اتاق سرور مجازی‌سازی", "شرکت بیمه",
        "طراحی و ساخت اتاق سرور با دو میزبان مجازی‌ساز و استوریج.",
        "normal", t0,
    )
    db.add(r); db.flush()
    _log(db, r, "create", Status.initial, requester, "ثبت درخواست اولیه", at=t0, from_status=None)
    _log(db, r, "submit", Status.sales, requester, "ارسال به دپارتمان فروش", at=_ago(days=7, hours=20), from_status=Status.initial)
    t1 = _ago(days=6)
    r.status = Status.rejected; r.updated_at = t1
    r.sales_note = "تایید فروش؛ ارجاع به انبار."
    _log(db, r, "sales", Status.warehouse, sales, r.sales_note, at=_ago(days=7), from_status=Status.sales)
    _log(db, r, "reject", Status.rejected, warehouse,
         "موجودی تجهیزات مورد نیاز در انبار موجود نیست؛ پس از تأمین، درخواست مجدداً ارسال شود.",
         at=t1, from_status=Status.warehouse)

    return 8


def seed_demo_messages(db: Session) -> int:
    """پیام‌های نمونه در اولین اجرا — وقتی جدول پیام‌ها خالی است، گفت‌وگوی واقع‌نما بین کاربران نمونه
    حول درخواست‌های نمونه ساخته می‌شود تا صفحه پیام‌ها و باج اعلان‌ها از ابتدا قابل آزمایش باشند."""
    from .models import Message

    users = {u.username: u for u in db.query(User).all()}
    manager = users.get("manager")
    requester = users.get("requester")
    sales = users.get("sales")
    warehouse = users.get("warehouse")
    technical = users.get("technical")
    finance = users.get("finance")
    if not all([manager, requester, sales, warehouse, technical, finance]):
        return 0

    items = [
        (
            requester, manager, "هماهنگی جلسه بررسی پیشنهاد مخابرات استان",
            "سلام، درخواست «نصب دکل مخابراتی سایت شمال» برای شرکت مخابرات استان ثبت و به فروش ارسال شد. "
            "لطفاً برای بررسی نهایی و تعیین اولویت اجرا، جلسه‌ای در این هفته هماهنگ کنید.",
            _ago(days=2), True, _ago(days=1, hours=18),
        ),
        (
            manager, requester, "پاسخ: هماهنگی جلسه بررسی پیشنهاد مخابرات استان",
            "سلام، وقت بخیر. جلسه بررسی پیشنهادها چهارشنبه ساعت ۱۰ صبح در اتاق جلسات برگزار می‌شود؛ "
            "خلاصه فنی و برآورد اولیه فروش را هم همراه بیاورید.",
            _ago(days=1, hours=18), True, _ago(days=1, hours=12),
        ),
        (
            sales, finance, "درخواست برآورد هزینه سامانه دوربین مداربسته",
            "سلام، مشتری «شرکت پخش فرآورده» منتظر پیش‌فاکتور سامانه دوربین مداربسته انبار مرکزی است. "
            "لطفاً برآورد هزینه تجهیزات و نصب را برای من بفرستید تا به مشتری اعلام کنم.",
            _ago(days=1), True, _ago(hours=20),
        ),
        (
            finance, sales, "پاسخ: درخواست برآورد هزینه سامانه دوربین مداربسته",
            "سلام، برآورد اولیه آماده شد: تجهیزات شامل ۱۶ دوربین، NVR و کابل‌کشی حدود ۸۵۰ میلیون ریال و "
            "نصب و راه‌اندازی حدود ۱۵۰ میلیون ریال است. جزئیات کامل در فایل پیوست جلسه ارائه می‌شود.",
            _ago(hours=20), False, None,
        ),
        (
            warehouse, technical, "هماهنگی بازدید فنی UPS سالن کنترل پالایشگاه",
            "سلام، برای درخواست «نصب و راه‌اندازی UPS سالن کنترل» پالایشگاه، تجهیزات از انبار خارج شد. "
            "لطفاً زمان بازدید و آماده‌سازی سایت را با تیم فنی هماهنگ کنید.",
            _ago(hours=8), False, None,
        ),
        (
            technical, warehouse, "پاسخ: هماهنگی بازدید فنی UPS سالن کنترل پالایشگاه",
            "سلام، تیم فنی فردا ساعت ۸ صبح در سایت حاضر می‌شود؛ لطفاً دسترسی ایمن سالن کنترل و "
            "برق موقت مورد نیاز نصب را از قبل هماهنگ کنید.",
            _ago(hours=3), False, None,
        ),
        (
            requester, manager, "گزارش پیشرفت کابل‌کشی بانک شعبه مرکزی",
            "سلام، کابل‌کشی شبکه ساختمان ۳ طبقه بانک شعبه مرکزی طبق برنامه جلو می‌رود؛ طبقه اول تکمیل شد "
            "و تست نرم‌افزاری سوئیچ‌ها طبقه دوم در جریان است. در صورت نیاز به گزارش دقیق‌تر خبر دهید.",
            _ago(hours=1), False, None,
        ),
    ]
    for sender, recipient, subject, body, at, is_read, read_at in items:
        db.add(
            Message(
                sender_id=sender.id,
                recipient_id=recipient.id,
                subject=subject,
                body=body,
                is_read=is_read,
                read_at=read_at,
                created_at=at,
            )
        )
    return len(items)


def seed_demo_alarm_rule(db: Session) -> int:
    """قاعده آلارم نمونه (اولین گروه آلارم): اگر توقف کار یک مرحله بیش از ۱ ساعت طول کشید،
    آلارم برای کاربران مرتبط (بخش متوقف‌شده + منیجرها) با متن خودکار داده می‌شود — فقط در اولین اجرا"""
    manager = _user(db, "manager")
    if not manager:
        return 0
    db.add(
        AlarmRule(
            title="توقف طولانی کار",
            threshold_minutes=60,  # ۱ ساعت — اولین گروه آلارم
            scope="related",
            message_template="",
            is_active=True,
            created_by=manager.id,
        )
    )
    return 1
