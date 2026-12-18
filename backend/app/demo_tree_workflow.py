"""داده‌های نمونه چرخه درختی (نسخه ۱٫۱۷): گروه مراحل درختی با جریان‌های موازی به‌همراه
سه درخواست آزمایشی — آماده ارسال (برای تست انشعاب از فرم)، در جریان موازی (دو شاخه فعال)
و تکمیل‌شده (تاریخچه کامل شاخه‌ها) — تا قابلیت «ارسال مجزا به هر دو فرزند» از ابتدا قابل
آزمایش باشد. ایجاد افزایشی است: گروه و درخواست‌های موجود با همان نام/عنوان بازنویسی نمی‌شوند.

ساختار درخت گروه:
    درخواست اولیه (ابتدای جریان)
    ├── فروش — ریشه، شاخه تجاری
    │   ├── فنی — برگ (فرزند ۱ فروش)
    │   └── مالی — برگ (فرزند ۲ فروش)  ← گره دوفرزندی برای تست ارسال مجزا
    └── انبار — ریشه، شاخه تأمین (برگ)
    برگ‌های درخت به‌طور خودکار به «تائید نهایی» ختم می‌شوند.
"""
from datetime import timedelta

from sqlalchemy.orm import Session

from .demo_data import _ago, _log, _user
from .models import (
    Priority,
    RequestBranch,
    StageGroup,
    StageGroupItem,
    Status,
    WorkRequest,
    utcnow,
)

# نام گروه و عنوان‌های ثابت درخواست‌ها — مبنای شناسایی برای idempotent بودن seed
DEMO_TREE_GROUP_NAME = "فرآیند نمونه درختی پارس‌فلو"
READY_TITLE = "نمونه آزمایشی درخت پارس‌فلو — آماده ارسال"
PARALLEL_TITLE = "نمونه آزمایشی درخت پارس‌فلو — در جریان موازی"
DONE_TITLE = "نمونه آزمایشی درخت پارس‌فلو — تکمیل‌شده"

# کلیدهای مورد انتظار درخت — اگر ادمین ساختار گروه را تغییر داده باشد، درخواست‌های آزمایشی ساخته نمی‌شوند
EXPECTED_KEYS = {"sales", "warehouse", "technical", "finance"}


def _ensure_tree_group(db: Session) -> StageGroup | None:
    """گروه درختی نمونه را در صورت نبودن می‌سازد و برمی‌گرداند — گروه موجود دست‌نخورده می‌ماند"""
    group = db.query(StageGroup).filter(StageGroup.name == DEMO_TREE_GROUP_NAME).first()
    if group is not None:
        return group
    group = StageGroup(name=DEMO_TREE_GROUP_NAME, is_default=False, has_custom_tree=True, created_by=None)
    db.add(group)
    db.flush()
    # درخت: ریشه‌های sales و warehouse؛ فرزندان sales: technical و finance (گره دوفرزندی)
    items: dict[str, StageGroupItem] = {}
    for position, (key, parent) in enumerate(
        (("sales", None), ("warehouse", None), ("technical", "sales"), ("finance", "sales"))
    ):
        it = StageGroupItem(group_id=group.id, stage_key=key, position=position)
        db.add(it)
        db.flush()
        items[key] = it
    for key, parent in (("sales", None), ("warehouse", None), ("technical", "sales"), ("finance", "sales")):
        if parent is not None:
            items[key].parent_id = items[parent].id
    return group


def _new_request(db, requester, title, org, desc, priority, group, at) -> WorkRequest:
    req = WorkRequest(
        title=title,
        org_name=org,
        description=desc,
        priority=Priority(priority),
        status=Status.initial,
        created_by=requester.id,
        stage_group_id=group.id,
        created_at=at,
        updated_at=at,
    )
    db.add(req)
    db.flush()
    return req


def _branch(db, req, key, actor, at, is_active=True, is_done=False) -> RequestBranch:
    """ردیف شاخه برای درخواست‌های نمونه — منطق همان مدل RequestBranch چرخه واقعی؛
    شیء ساخته‌شده برمی‌گردد تا پرچم‌های بعدی (done/inactive) مستقیم روی آن ست شود"""
    br = RequestBranch(request_id=req.id, stage_key=key, is_active=is_active, is_done=is_done, is_rejected=False, created_by=actor.id, created_at=at)
    db.add(br)
    db.flush()
    return br


def seed_demo_tree_workflow(db: Session) -> int:
    """گروه درختی نمونه و سه درخواست آزمایشی را در صورت نبودن می‌سازد؛ خروجی: تعداد رکوردهای ساخته‌شده"""
    requester = _user(db, "requester")
    manager = _user(db, "manager")
    sales = _user(db, "sales")
    warehouse = _user(db, "warehouse")
    technical = _user(db, "technical")
    finance = _user(db, "finance")
    approver = _user(db, "approver")
    if not all([requester, manager, sales, warehouse, technical, finance, approver]):
        return 0

    group = _ensure_tree_group(db)
    keys = set(group.sections)
    if keys != EXPECTED_KEYS:
        return 0  # ساختار گروه توسط ادمین تغییر کرده — نمونه‌ها بازنویسی نمی‌شوند

    created = 0

    # ---------- ۱) آماده ارسال: کارشناس ثبت می‌تواند خودش با تیک دو ریشه، انشعاب را تست کند ----------
    if db.query(WorkRequest).filter(WorkRequest.title == READY_TITLE).first() is None:
        t0 = _ago(days=0, hours=5)
        r = _new_request(
            db, requester, READY_TITLE, "شرکت مخابرات استان",
            "درخواست آزمایشی جریان درختی — هنوز ارسال نشده است. هنگام ارسال، دو ریشه «فروش» و «انبار» به‌صورت "
            "چک‌باکس نمایش داده می‌شود؛ با تیک هر دو، درخواست همزمان و مجزا به دو شاخه موازی می‌رود.",
            "high", group, t0,
        )
        _log(db, r, "create", Status.initial, requester, "ثبت درخواست آزمایشی جریان درختی", at=t0)
        created += 1

    # ---------- ۲) در جریان موازی: با ارسال مجزا به فروش و انبار، دو شاخه فعال دارد ----------
    if db.query(WorkRequest).filter(WorkRequest.title == PARALLEL_TITLE).first() is None:
        t0 = _ago(days=1)
        r = _new_request(
            db, requester, PARALLEL_TITLE, "شهرداری منطقه ۵",
            "درخواست آزمایشی جریان درختی که با «ارسال مجزا» به دو ریشه فروش و انبار منشعب شده است؛ "
            "هر شاخه مستقل در صف بخش خودش دیده می‌شود و تایید/رد شاخه‌ها جداگانه ثبت می‌شود.",
            "urgent", group, t0,
        )
        db.flush()
        _log(db, r, "create", Status.initial, requester, "ثبت درخواست آزمایشی جریان درختی", at=t0)
        t1 = _ago(days=0, hours=20)
        r.status = Status.sales  # آینه وضعیت روی نخستین مقصد
        r.updated_at = t1
        _log(db, r, "submit", Status.sales, requester,
             "ارسال مجزا و همزمان به دو ریشه درخت — شاخه ۱ از ۲ (فروش)",
             at=t1, from_status=Status.initial)
        _log(db, r, "submit", Status.warehouse, requester,
             "ارسال مجزا و همزمان به دو ریشه درخت — شاخه ۲ از ۲ (انبار)",
             at=t1, from_status=Status.initial)
        _branch(db, r, "sales", requester, t1)
        _branch(db, r, "warehouse", requester, t1)
        created += 1

    # ---------- ۳) تکمیل‌شده: تاریخچه کامل — انشعاب دو مرحله‌ای، تکمیل سه برگ و تائید نهایی ----------
    if db.query(WorkRequest).filter(WorkRequest.title == DONE_TITLE).first() is None:
        t0 = _ago(days=6)
        r = _new_request(
            db, requester, DONE_TITLE, "دانشگاه",
            "درخواست آزمایشی جریان درختی با چرخه کامل: انشعاب اولیه به فروش و انبار، انشعاب دوم فروش به فنی و مالی، "
            "تکمیل مستقل سه شاخه و رسیدن به تائید نهایی — برای مشاهده زمان اجرای هر شاخه در گزارش‌ها و نوار مراحل درختی.",
            "normal", group, t0,
        )
        _log(db, r, "create", Status.initial, requester, "ثبت درخواست آزمایشی جریان درختی", at=t0)

        # انشعاب اولیه: submit با ارسال مجزا به فروش و انبار
        t1 = t0 + timedelta(hours=2)
        r.status = Status.sales
        r.updated_at = t1
        _log(db, r, "submit", Status.sales, requester,
             "ارسال مجزا و همزمان به دو ریشه درخت — شاخه ۱ از ۲ (فروش)", at=t1, from_status=Status.initial)
        _log(db, r, "submit", Status.warehouse, requester,
             "ارسال مجزا و همزمان به دو ریشه درخت — شاخه ۲ از ۲ (انبار)", at=t1, from_status=Status.initial)
        sales_br = _branch(db, r, "sales", requester, t1)
        warehouse_br = _branch(db, r, "warehouse", requester, t1)

        # انشعاب دوم: فروش با تیک هر دو فرزند، درخواست را به فنی و مالی می‌فرستد
        t2 = _ago(days=5)
        r.sales_note = "تایید فروش؛ با ارسال مجزا، همزمان به دپارتمان فنی و دپارتمان مالی ارجاع شد."
        r.updated_at = t2
        _log(db, r, "sales", Status.technical, sales,
             "ارسال مجزا و همزمان به دو فرزند گره فروش — شاخه ۱ از ۲ (فنی)", at=t2, from_status=Status.sales)
        _log(db, r, "sales", Status.finance, sales,
             "ارسال مجزا و همزمان به دو فرزند گره فروش — شاخه ۲ از ۲ (مالی)", at=t2, from_status=Status.sales)
        sales_br.is_active = False  # شاخه فروش منشعب شد — بسته می‌شود
        technical_br = _branch(db, r, "technical", sales, t2)
        finance_br = _branch(db, r, "finance", sales, t2)
        r.status = Status.technical  # آینه روی نخستین مقصد انشعاب دوم

        # تکمیل برگ «انبار» — چرخه در شاخه‌های دیگر ادامه دارد
        t3 = _ago(days=4)
        r.warehouse_note = "تجهیزات سایت از موجودی انبار تأمین و تحویل شد."
        r.updated_at = t3
        _log(db, r, "warehouse", Status.final_approval, warehouse,
             f"{r.warehouse_note} — تکمیل این شاخه؛ چرخه همچنان در شاخه «فنی» در جریان است",
             at=t3, from_status=Status.warehouse)
        warehouse_br.is_active = False
        warehouse_br.is_done = True

        # تکمیل برگ «فنی» — چرخه روی شاخه مالی ادامه می‌یابد
        t4 = _ago(days=3)
        r.technical_note = "بررسی فنی سایت و طرح نصب تایید شد."
        r.updated_at = t4
        _log(db, r, "technical", Status.final_approval, technical,
             f"{r.technical_note} — تکمیل این شاخه؛ چرخه همچنان در شاخه «مالی» در جریان است",
             at=t4, from_status=Status.technical)
        technical_br.is_active = False
        technical_br.is_done = True
        r.status = Status.finance

        # تکمیل برگ «مالی» — آخرین شاخه فعال؛ درخواست به تائید نهایی می‌رود
        t5 = _ago(days=2)
        r.finance_note = "برآورد هزینه پس از استعلام تایید شد."
        r.updated_at = t5
        _log(db, r, "finance", Status.final_approval, finance,
             f"{r.finance_note} — تکمیل آخرین شاخه فعال؛ درخواست در انتظار تائید نهایی است",
             at=t5, from_status=Status.finance)
        finance_br.is_active = False
        finance_br.is_done = True
        r.status = Status.final_approval
        r.stage_unit_id = None

        # تائید نهایی — پایان مشترک همه شاخه‌ها
        t6 = _ago(days=1)
        r.final_note = "تائید نهایی جریان درختی؛ هر سه شاخه (فنی، مالی، انبار) با موفقیت تکمیل شد."
        r.status = Status.completed
        r.updated_at = t6
        _log(db, r, "final", Status.completed, approver, r.final_note, at=t6, from_status=Status.final_approval)
        created += 1

    return created
