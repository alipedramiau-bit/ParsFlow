"""مدل‌های دیتابیس: کاربران، درخواست‌های چرخه کار، ضمیمه‌ها و تاریخچه مراحل"""
import enum
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


def naive_utcnow():
    """زمان UTC بدون timezone — ستون‌های DateTime دیتابیس naive ذخیره می‌شوند و
    تفریق با مقادیر خوانده‌شده از دیتابیس (مثل محاسبه تایمر مهلت زمانی) باید با زمان naive باشد"""
    return utcnow().replace(tzinfo=None)


class Role(str, enum.Enum):
    manager = "manager"  # منیجر — مدیریت کاربران و دسترسی‌ها + مشاهده همه‌چیز
    user = "user"        # کاربر عادی — دسترسی بر اساس بخش‌های تعیین‌شده توسط منیجر


class Section(str, enum.Enum):
    """بخش‌های چرخه کار — هم مرحله کار هستند و هم دامنه دسترسی کاربران"""

    initial = "initial"      # ۱. درخواست اولیه
    sales = "sales"          # ۲. دپارتمان فروش
    warehouse = "warehouse"  # ۳. دپارتمان انبار
    technical = "technical"  # ۴. دپارتمان فنی
    finance = "finance"      # ۵. دپارتمان مالی
    final = "final"          # ۶. تائید نهایی


# کلیدهای بخش‌های میانی مجاز در گروه‌های مراحل — درخواست اولیه و تائید نهایی خودکار ابتدا و انتهای جریان‌اند
MIDDLE_SECTION_KEYS = (Section.sales.value, Section.warehouse.value, Section.technical.value, Section.finance.value)


# پیشوند کلید واحدهای سفارشی مراحل — کلید هر واحد «unit:{id}» است و در همه‌جا
# (گروه‌ها، دسترسی کاربران، مهلت زمانی، نظر، امتیاز، آلارم و مقصد گذارها) همان کلید ملاک است
UNIT_KEY_PREFIX = "unit:"


def unit_key(unit_id: int | None) -> str | None:
    """کلید رشته‌ای یک واحد سفارشی از شناسه آن — None ورودی، None خروجی"""
    return f"{UNIT_KEY_PREFIX}{unit_id}" if unit_id is not None else None


def parse_stage_key(key: str) -> tuple[Section | None, int | None]:
    """تجزیه کلید مرحله به (بخش ثابت، شناسه واحد سفارشی) — دقیقا یکی از دو مقدار مقدار می‌گیرد؛
    کلید ناشناخته (None, None) برمی‌گرداند"""
    if not isinstance(key, str):
        return None, None
    if key.startswith(UNIT_KEY_PREFIX):
        rest = key[len(UNIT_KEY_PREFIX):]
        if rest.isdigit():
            return None, int(rest)
        return None, None
    try:
        return Section(key), None
    except ValueError:
        return None, None


class Status(str, enum.Enum):
    initial = "initial"                  # ۱. درخواست اولیه — در دست کارشناس ثبت
    sales = "sales"                      # ۲. در دپارتمان فروش
    warehouse = "warehouse"              # ۳. در دپارتمان انبار
    technical = "technical"              # ۴. در دپارتمان فنی
    finance = "finance"                  # ۵. در دپارتمان مالی
    final_approval = "final_approval"    # ۶. در انتظار تائید نهایی
    custom_stage = "custom_stage"        # ۷. در یک واحد سفارشی (واحدِ تعریف‌شده توسط ادمین — کارگاه، خرید و…) — واحد دقیق در stage_unit_id
    completed = "completed"              # تائید نهایی شد — چرخه کامل شد
    rejected = "rejected"                # رد شده (در یکی از بخش‌ها)


class Priority(str, enum.Enum):
    low = "low"
    normal = "normal"
    high = "high"
    urgent = "urgent"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[Role] = mapped_column(SAEnum(Role), default=Role.user)
    is_active: Mapped[bool] = mapped_column(default=True)
    is_deleted: Mapped[bool] = mapped_column(default=False)  # حذف نرم — حساب حذف ولی رکوردهای کاربر حفظ می‌شوند
    sections: Mapped[list[str]] = mapped_column(JSON, default=list)  # دسترسی مستقیم به کلیدهای مرحله (بخش ثابت یا «unit:{id}»)
    groups: Mapped[list[int]] = mapped_column(JSON, default=list)  # گروه‌های کاری تعیین‌شده — دسترسی به مراحل هر گروه از خود گروه می‌آید (نسخه ۱٫۱۴)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)   # شماره موبایل
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)  # ایمیل

    def has_section(self, *sections: Section) -> bool:
        """آیا کاربر به حداقل یکی از بخش‌های داده‌شده دسترسی دارد؟"""
        return any(s.value in (self.sections or []) for s in sections)

    def has_stage(self, key: str) -> bool:
        """دسترسی مستقیم به کلید مرحله — بدون احتساب گروه‌های کاری؛
        دسترسی مؤثر (مستقیم + مراحل گروه‌های کاری) با access.user_has_stage بررسی می‌شود"""
        return key in (self.sections or [])


class WorkRequest(Base):
    __tablename__ = "work_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    org_name: Mapped[str] = mapped_column(String(200))  # سازمان درخواست‌دهنده
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[Priority] = mapped_column(SAEnum(Priority), default=Priority.normal)
    status: Mapped[Status] = mapped_column(SAEnum(Status), default=Status.initial)
    # منسوخ (نسخه ۱٫۱۲): گزینه «برآورد هزینه» از برنامه حذف شد — ستون فقط برای حفظ
    # داده ثبت‌شده نسخه‌های قبلی می‌ماند و دیگر ثبت/نمایش نمی‌شود
    estimated_cost: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sales_note: Mapped[str | None] = mapped_column(Text, nullable=True)      # توضیح دپارتمان فروش
    warehouse_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # توضیح دپارتمان انبار
    technical_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # نظر دپارتمان فنی
    finance_note: Mapped[str | None] = mapped_column(Text, nullable=True)    # توضیح دپارتمان مالی
    final_note: Mapped[str | None] = mapped_column(Text, nullable=True)      # نظر تائید نهایی
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    # شماره ۶ رقمی یکتا از ۱۰۰۰۰۰ — پس از flush با فرمول ۱۰۰۰۰۰ + id - 1 مقدار می‌گیرد
    code: Mapped[int | None] = mapped_column(default=None)

    # وضعیت کاری مرحله جاری — توسط کاربران همان بخش (یا منیجر) به‌روزرسانی می‌شود
    stage_state: Mapped[str | None] = mapped_column(String(20), nullable=True)  # in_progress / under_review / stopped
    stage_state_note: Mapped[str | None] = mapped_column(Text, nullable=True)   # یک توضیح برای دلیل وضعیت
    stage_state_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    stage_state_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    # حذف نرم — درخواست حذف‌شده در «سطل درخواست‌های حذف‌شده» منیجر قابل بازیابی است
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    # گروه مراحل این درخواست — None یعنی گروه اصلی پیش‌فرض (فروش → انبار → فنی → مالی)
    stage_group_id: Mapped[int | None] = mapped_column(ForeignKey("stage_groups.id"), nullable=True)
    # واحد سفارشی جاری — وقتی درخواست در مرحله یکی از واحدهای سفارشی است (status == custom_stage) پر می‌شود
    stage_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
    stage_state_by: Mapped["User"] = relationship(foreign_keys=[stage_state_by_id])
    deleted_by: Mapped["User"] = relationship(foreign_keys=[deleted_by_id])
    stage_group: Mapped["StageGroup | None"] = relationship()
    stage_unit: Mapped["StageUnit | None"] = relationship()
    deadlines: Mapped[list["StageDeadline"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )
    logs: Mapped[list["StageLog"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="StageLog.id"
    )
    opinions: Mapped[list["StageOpinion"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="StageOpinion.id"
    )
    stage_notes: Mapped[list["StageNote"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="StageNote.id"
    )
    branches: Mapped[list["RequestBranch"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="RequestBranch.id"
    )

    @property
    def active_branch_keys(self) -> list[str]:
        """کلید مراحل فعال درخواست — مراحل سرشاخه‌های در جریان؛ در جریان تک‌مسیره همان
        یک کلید (برابر مرحله جاری) است و پس از انشعاب درختی چند کلید موازی می‌شود.
        برای درخواست‌های تکمیل‌شده یا ردشده فهرست خالی است"""
        return [b.stage_key for b in self.branches if b.is_active]

    @property
    def stage_opinions(self) -> list["StageOpinion"]:
        """نظرهای کاربران این درخواست — نام فیلد خروجی API (هم‌نام با اسکیما)"""
        return self.opinions

    @property
    def current_deadline(self) -> "StageDeadline | None":
        """مهلت زمانی مرحله جاری درخواست — برای نمایش تایمر معکوس در فهرست‌ها و باکس بخش‌ها؛
        برای درخواست‌های تکمیل‌شده/ردشده None است"""
        key = self.current_stage_key
        if key is None:
            return None
        return next((d for d in self.deadlines if d.stage_key == key), None)

    # ترتیب بخش‌های میانی جریانِ گروه اصلی — همان چرخه کار نسخه‌های قبل از گروه‌ها
    DEFAULT_FLOW_KEYS = ("sales", "warehouse", "technical", "finance")

    @property
    def current_stage_key(self) -> str | None:
        """کلید مرحله جاری درخواست به زبان کلیدهای جریان — «initial»، کلید بخش ثابت
        («sales» و…)، «final» برای تائید نهایی یا «unit:{id}» برای واحد سفارشی؛
        برای درخواست‌های تکمیل‌شده یا ردشده None"""
        if self.status == Status.custom_stage:
            return unit_key(self.stage_unit_id)
        sec = self._STATUS_SECTION.get(self.status)
        return sec.value if sec is not None else None

    @property
    def group_keys(self) -> list[str]:
        """کلیدهای میانی جریان این درخواست به‌ترتیب DFS (والد پیش از فرزندان) — از گروه
        مراحل انتخابی؛ کلید هر مرحله مقدار بخش ثابت («sales» و…) یا «unit:{id}» برای
        واحد سفارشی است؛ درخواست‌های قدیمی (بدون گروه) روی ترتیب گروه اصلی می‌روند"""
        if self.stage_group is not None and self.stage_group.items:
            return list(self.stage_group.sections)
        return list(self.DEFAULT_FLOW_KEYS)

    @property
    def stage_group_name(self) -> str:
        """نام گروه مراحل درخواست — برای نمایش در جزئیات"""
        return self.stage_group.name if self.stage_group is not None else "گروه اصلی"

    @property
    def stage_group_sections(self) -> list[str]:
        """کلید بخش‌های میانی جریان این درخواست به‌ترتیب DFS — خروجی API برای نوار مراحل و دراپ‌داون مقصد"""
        return self.group_keys

    @property
    def stage_group_tree(self) -> list[dict]:
        """ساختار درختی گروه مراحل این درخواست به‌ترتیب DFS — هر آیتم {key, parent, level};
        parent کلید مرحله والد یا None برای ریشه (مستقیم بعد از «درخواست اولیه») و level
        شماره سطح گره (ریشه = ۱)؛ برگ‌های درخت به‌طور خودکار به «تائید نهایی» ختم می‌شوند.
        گروه‌های خطی زنجیره‌ای دیده می‌شوند"""
        items = sorted(self.stage_group.items, key=lambda it: it.position) if (self.stage_group is not None and self.stage_group.items) else []
        out: list[dict] = []
        if not items:
            prev: str | None = None
            for i, k in enumerate(self.group_keys):
                out.append({"key": k, "parent": prev, "level": i + 1})
                prev = k
            return out

        def emit(it: "StageGroupItem", parent_key: str | None, level: int) -> None:
            out.append({"key": it.stage_key, "parent": parent_key, "level": level})
            for ch in sorted((c for c in items if c.parent_id == it.id), key=lambda c: c.position):
                emit(ch, it.stage_key, level + 1)

        for it in items:
            if it.parent_id is None:
                emit(it, None, 1)
        emitted = {o["key"] for o in out}
        for it in items:  # گره‌های یتیم (والد ناموجود — نباید رخ دهد) مثل ریشه نمایش داده می‌شوند
            if it.stage_key not in emitted:
                out.append({"key": it.stage_key, "parent": None, "level": 1})
        return out

    # اقدام‌هایی که جابه‌جایی بین مراحل‌اند — مبنای محاسبه زمان اجرا (لاگ‌های تایمر/وضعیت مرحله جابه‌جایی نیستند)؛
    # «unit» اقدام گذار در واحدهای سفارشی است
    _TRANSITION_ACTIONS = ("create", "submit", "sales", "warehouse", "technical", "finance", "final", "reject", "unit")
    _STATUS_SECTION = {
        Status.initial: Section.initial,
        Status.sales: Section.sales,
        Status.warehouse: Section.warehouse,
        Status.technical: Section.technical,
        Status.finance: Section.finance,
        Status.final_approval: Section.final,
    }

    @property
    def stage_durations(self) -> dict[str, float]:
        """زمان اجرا و تکمیل هر مرحله بر حسب دقیقه — جمع بازه‌های ورود→خروج از تاریخچه جابه‌جایی‌ها
        منهای مدت توقف‌های تایمر همان مرحله (زمان واقعی کار)؛ مرحله جاری از ورود تا اکنون در حال شمارش است.
        کلید = مقدار وضعیت برای بخش‌های ثابت (initial/sales/…/final_approval) و «unit:{id}» برای واحدهای
        سفارشی — در نوار مراحل زیر همان مرحله نمایش داده می‌شود."""
        entry: dict[str, datetime] = {}
        spent: dict[str, float] = {}
        for lg in self.logs:  # به‌ترتیب شناسه = ترتیب زمانی ثبت
            if lg.action not in self._TRANSITION_ACTIONS:
                continue
            from_key = lg.from_stage_key
            if from_key is not None and from_key in entry:
                elapsed = (lg.created_at - entry.pop(from_key)).total_seconds() / 60
                spent[from_key] = spent.get(from_key, 0.0) + max(elapsed, 0.0)
            to_key = lg.to_stage_key
            if to_key is not None and to_key not in entry:
                entry[to_key] = lg.created_at
        now = naive_utcnow()
        for key, started_at in entry.items():  # مراحل بدون خروج — جاری یا نقطه اتصال جریان
            spent[key] = spent.get(key, 0.0) + max((now - started_at).total_seconds() / 60, 0.0)
        for dl in self.deadlines:  # زمان واقعی کار = زمان سپری‌شده منهای توقف‌های تایمر همان مرحله
            key = dl.stage_key
            if key in spent and dl.paused_minutes:
                spent[key] = max(spent[key] - (dl.paused_minutes or 0.0), 0.0)
        return {k: round(m, 1) for k, m in spent.items()}


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="attachments")
    uploader: Mapped["User"] = relationship(foreign_keys=[uploaded_by])


class StageLog(Base):
    """تاریخچه حرکت درخواست بین بخش‌های چرخه کار"""

    __tablename__ = "stage_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    from_status: Mapped[Status | None] = mapped_column(SAEnum(Status), nullable=True)
    to_status: Mapped[Status] = mapped_column(SAEnum(Status))
    # واحد سفارشی مبدأ/مقصد — وقتی مبدأ یا مقصد گذار یک واحد سفارشی است (status == custom_stage) پر می‌شود
    from_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)
    to_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="logs")
    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])

    @property
    def to_stage_key(self) -> str | None:
        """کلید مرحله مقصد لاگ برای محاسبه زمان اجرا — مقدار وضعیت برای بخش‌های ثابت
        (initial/sales/…/final_approval) و «unit:{id}» برای واحد سفارشی"""
        if self.to_status == Status.custom_stage:
            return unit_key(self.to_unit_id)
        return self.to_status.value if self.to_status in WorkRequest._STATUS_SECTION else None

    @property
    def from_stage_key(self) -> str | None:
        """کلید مرحله مبدأ لاگ — همان قاعده کلید مقصد"""
        if self.from_status is None:
            return None
        if self.from_status == Status.custom_stage:
            return unit_key(self.from_unit_id)
        return self.from_status.value if self.from_status in WorkRequest._STATUS_SECTION else None


class RequestBranch(Base):
    """شاخه موازی چرخه کار یک درخواست (نسخه ۱٫۱۷ — جریان درختی).

    وقتی گره فعلی درخت چند فرزند دارد، کاربرِ همان مرحله می‌تواند درخواست را به‌طور
    همزمان و مجزا به دو یا چند فرزند بفرستد — برای هر مقصد یک شاخه فعال ساخته می‌شود
    که مستقل پیش می‌رود: کاربران همان بخش آن را در صف می‌بینند، برایش تایمر/نظر/وضعیت
    کاری ثبت می‌کنند و با اقدام بخشِ خودش تایید یا ردش می‌کنند.

    is_active شاخه در جریان است | is_done شاخه به پایان خط خودش (برگ درخت) رسیده
    و منتظر بقیه شاخه‌هاست | is_rejected شاخه در همان بخش رد شده. وقتی همه شاخه‌ها
    یا done یا rejected شوند، درخواست به تائید نهایی می‌رود (اگر شاخه done داشته باشد)
    یا ردشده تمام می‌شود (اگر همه رد شده باشند).
    ستون status خود درخواست همیشه آخرین شاخه اقدام‌شده را آینه می‌کند تا فهرست‌ها و
    گزارش‌های فعلی بدون تغییر کار کنند."""

    __tablename__ = "request_branches"

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"), index=True)
    stage_key: Mapped[str] = mapped_column(String(40))  # کلید مرحله فعلی این شاخه — بخش ثابت یا «unit:{id}»
    is_active: Mapped[bool] = mapped_column(default=True)   # در جریان
    is_done: Mapped[bool] = mapped_column(default=False)    # به پایان خط خودش رسید (برگ درخت)
    is_rejected: Mapped[bool] = mapped_column(default=False)  # در همین شاخه رد شد
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="branches")
    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])


class StageOpinion(Base):
    """نظر کاربر درباره بخش ارجاع‌شده — کاربران همان بخش (یا منیجر) برای مرحله جاری درخواست
    یک نظر با عنوان «نظر کاربر» ثبت می‌کنند و نویسنده (یا منیجر) می‌تواند آن را لغو کند.

    برای هر (درخواست، مرحله) یک رکورد: ثبت دوباره نظر همان مرحله رکورد قبلی را به‌روزرسانی می‌کند
    و «لغو نظر» رکورد را حذف می‌کند؛ نظر مراحل قبلی پس از جابه‌جایی درخواست به‌عنوان تاریخچه می‌ماند."""

    __tablename__ = "stage_opinions"
    __table_args__ = (UniqueConstraint("request_id", "stage", name="uq_opinion_request_stage"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    stage: Mapped[Section | None] = mapped_column(SAEnum(Section), nullable=True)  # مرحله ارجاع‌شده ثابت — برای واحد سفارشی None است
    stage_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)  # واحد سفارشیِ نظر
    body: Mapped[str] = mapped_column(Text)                  # متن نظر کاربر
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="opinions")
    author: Mapped["User"] = relationship(foreign_keys=[author_id])

    @property
    def stage_key(self) -> str | None:
        """کلید مرحله این نظر — بخش ثابت یا «unit:{id}»"""
        if self.stage is not None:
            return self.stage.value
        return unit_key(self.stage_unit_id)


class Message(Base):
    """پیام داخلی بین کاربران — باکس پیام هر کاربر (دریافتی‌ها و ارسالی‌ها)"""
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    subject: Mapped[str] = mapped_column(String(150), default="")
    body: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(default=False)  # فقط برای گیرنده معنا دارد
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    sender: Mapped["User"] = relationship(foreign_keys=[sender_id])
    recipient: Mapped["User"] = relationship(foreign_keys=[recipient_id])
    attachments: Mapped[list["MessageAttachment"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class MessageAttachment(Base):
    """فایل ضمیمه پیام — جدا از ضمیمه درخواست‌ها؛ دسترسی فقط فرستنده و گیرنده پیام"""

    __tablename__ = "message_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"))
    original_name: Mapped[str] = mapped_column(String(255))
    stored_name: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    message: Mapped["Message"] = relationship(back_populates="attachments")


class StageScore(Base):
    """امتیاز کیفیت کار هر مرحله از ۱۰۰ — فقط منیجر ثبت می‌کند؛ برای هر (درخواست، مرحله) یک رکورد
    که با امتیازدهی دوباره به‌روزرسانی می‌شود (آخرین امتیاز معتبر است) و در گزارش تحلیل امتیازها جمع می‌شود."""

    __tablename__ = "stage_scores"
    __table_args__ = (UniqueConstraint("request_id", "stage", name="uq_score_request_stage"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    stage: Mapped[Section | None] = mapped_column(SAEnum(Section), nullable=True)  # مرحله ثابت — برای واحد سفارشی None است
    stage_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)  # واحد سفارشیِ امتیاز
    score: Mapped[int]  # ۰ تا ۱۰۰
    note: Mapped[str] = mapped_column(Text, default="")  # توضیح اختیاری منیجر
    rated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    request: Mapped["WorkRequest"] = relationship()
    rater: Mapped["User"] = relationship()

    @property
    def stage_key(self) -> str | None:
        """کلید مرحله این امتیاز — بخش ثابت یا «unit:{id}»"""
        if self.stage is not None:
            return self.stage.value
        return unit_key(self.stage_unit_id)


class StageDeadline(Base):
    """مهلت زمانی زمانی هر مرحله از هر درخواست — منیجر بر حسب روز و ساعت تعیین می‌کند.

    تایمر معکوس از لحظه شروع (ورود درخواست به آن مرحله، یا لحظه تعیین اگر مرحله جاری باشد)
    تا deadline_at می‌شمارد؛ کاربران همان بخش می‌توانند تایمر را موقتاً متوقف کنند (با ثبت دلیل)
    و دوباره ادامه دهند — مدت هر توقف به انتهای مهلت زمانی اضافه می‌شود تا زمان واقعی کار سنجیده شود.
    برای هر (درخواست، مرحله) یک رکورد؛ تعیین دوباره همان مرحله رکورد قبلی را جایگزین می‌کند."""

    __tablename__ = "stage_deadlines"
    __table_args__ = (UniqueConstraint("request_id", "stage", name="uq_deadline_request_stage"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    stage: Mapped[Section | None] = mapped_column(SAEnum(Section), nullable=True)  # مرحله ثابت — برای واحد سفارشی None است
    stage_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)  # واحد سفارشیِ مهلت زمانی
    duration_minutes: Mapped[int]          # مدت تعیین‌شده بر حسب دقیقه (روز×۱۴۴۰ + ساعت×۶۰)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # لحظه هدف — با هر توقف جلو می‌رود
    is_started: Mapped[bool] = mapped_column(default=False)  # تایمر مراحل آینده تا ورود درخواست به آن مرحله شروع نمی‌شود
    start_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)   # لحظه شروع شمارش
    is_paused: Mapped[bool] = mapped_column(default=False)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # لحظه آخرین توقف — مرجع زمان منجمدشده
    paused_minutes: Mapped[float] = mapped_column(Float, default=0.0)            # جمع مدت توقف‌ها بر حسب دقیقه
    set_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="deadlines")
    setter: Mapped["User"] = relationship(foreign_keys=[set_by])

    @property
    def stage_key(self) -> str | None:
        """کلید مرحله این مهلت زمانی — بخش ثابت یا «unit:{id}»"""
        if self.stage is not None:
            return self.stage.value
        return unit_key(self.stage_unit_id)

    @property
    def remaining_seconds(self) -> int | None:
        """ثانیه‌های باقی‌مانده تا مهلت زمانی — هنگام توقف منجمد است؛ برای تایمر شروع‌نشده None"""
        if not self.is_started or self.deadline_at is None:
            return None
        now = naive_utcnow()
        ref = self.paused_at if self.is_paused and self.paused_at else now
        return int((self.deadline_at - ref).total_seconds())

    @property
    def timer_status(self) -> str:
        """running: در حال شمارش | paused: متوقف | expired: منقضی | pending: هنوز شروع نشده"""
        if not self.is_started:
            return "pending"
        if self.is_paused:
            return "paused"
        return "expired" if (self.remaining_seconds or 0) <= 0 else "running"


class StageGroup(Base):
    """گروه مراحل — ادمین بخش‌های میانی چرخه کار را به‌صورت یک گروه نام‌دار و مرتب تعریف می‌کند
    و درخواست روی جریان گروه خودش پیش می‌رود (درخواست اولیه و تائید نهایی همیشه ابتدا و انتهای جریان‌اند).

    «گروه اصلی» گروه پیش‌فرض سیستم است — ادمین می‌تواند مراحلش را افزودن/کم‌کردن و جابه‌جا کند
    ولی حذف کل گروه ممکن نیست و نامش ثابت می‌ماند؛ با تغییر گروهِ انتخابی، مراحل همان گروه
    در فرم ثبت و نوار مراحل دیده می‌شوند."""

    __tablename__ = "stage_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    is_default: Mapped[bool] = mapped_column(default=False)  # گروه اصلی — محافظت‌شده
    # پرچم تعریف صریحِ درخت (نسخه ۱٫۱۷) — گروه‌هایی که ادمین با ورودی tree ساخته/ویرایش کرده
    # است؛ مهاجرت زنجیره‌ای استارتاپ فقط گروه‌های قدیمیِ فاقد این پرچم را لمس می‌کند تا
    # ساختار ستاره‌ای عمدی (همه مراحل ریشه) با هر ری‌استارت به زنجیره تبدیل نشود
    has_custom_tree: Mapped[bool] = mapped_column(default=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    items: Mapped[list["StageGroupItem"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="StageGroupItem.position"
    )

    @property
    def tree(self) -> list[dict]:
        """ساختار درختی گروه به‌ترتیب DFS — هر آیتم {key, parent, level}؛ parent کلید مرحله والد
        یا None برای ریشه (مستقیم بعد از درخواست اولیه)؛ level شماره سطح گره در درخت است
        (ریشه = سطح ۱، فرزند مستقیم = سطح ۲ و…)؛ گره یتیم مثل ریشه دیده می‌شود"""
        items = sorted(self.items, key=lambda it: it.position)
        by_id = {it.id: it for it in items}
        out: list[dict] = []

        def emit(it: StageGroupItem, parent_key: str | None, level: int) -> None:
            out.append({"key": it.stage_key, "parent": parent_key, "level": level})
            for ch in sorted((c for c in items if c.parent_id == it.id), key=lambda c: c.position):
                emit(ch, it.stage_key, level + 1)

        for it in items:
            if it.parent_id is None or it.parent_id not in by_id:
                emit(it, None, 1)
        return out

    @property
    def sections(self) -> list[str]:
        """کلید مراحل گروه به‌ترتیب DFS (والد پیش از فرزندانش) — خروجی API؛ مقدار بخش ثابت
        یا «unit:{id}» برای واحد سفارشی؛ گره‌های یتیم هم در انتها مثل ریشه می‌آیند"""
        items = sorted(self.items, key=lambda it: it.position)
        out: list[str] = []

        def emit(it: StageGroupItem) -> None:
            out.append(it.stage_key)
            for ch in sorted((c for c in items if c.parent_id == it.id), key=lambda c: c.position):
                emit(ch)

        for it in items:
            if it.parent_id is None:
                emit(it)
        for it in items:  # گره یتیم (والد ناموجود) — در خروجی نمی‌باید رخ دهد ولی محفوظ می‌ماند
            if it.stage_key not in out:
                out.append(it.stage_key)
        return out


class StageGroupItem(Base):
    """یک مرحله از یک گروه مراحل — stage_key کلید مرحله است:
    مقدار بخش ثابت («sales» و…) یا «unit:{id}» برای واحد سفارشی تعریف‌شده توسط ادمین.

    از نسخه ۱٫۱۷ گروه می‌تواند درختی باشد: parent_id والدِ این مرحله را نشان می‌دهد
    (شناسه ردیف مرحله والد از همان گروه)؛ None یعنی مرحله ریشه است و مستقیم بعد از
    «درخواست اولیه» می‌نشیند. فرزندان هر والد با position به‌ترتیب می‌آیند؛ آخرین
    برگِ هر خط جریان به‌طور خودکار به «تائید نهایی» ختم می‌شود. گروه‌های خطی قدیمی
    زنجیره‌ای مهاجرت داده می‌شوند (والد هر مرحله، مرحله قبلی آن است)."""

    __tablename__ = "stage_group_items"
    __table_args__ = (UniqueConstraint("group_id", "stage_key", name="uq_group_stage_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("stage_groups.id"))
    stage_key: Mapped[str] = mapped_column(String(40))
    position: Mapped[int]
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("stage_group_items.id"), nullable=True)  # والد درختی — None یعنی ریشه

    group: Mapped["StageGroup"] = relationship(back_populates="items")
    parent: Mapped["StageGroupItem | None"] = relationship(remote_side=[id])


class StageUnit(Base):
    """واحد سفارشی مراحل — ادمین واحدهای سازمانی دلخواه (کارگاه، خرید، کنترل کیفیت و…) را
    علاوه بر بخش‌های ثابت سیستم تعریف می‌کند و در جریان هر گروه مراحل می‌گنجاند.

    کلید هر واحد «unit:{id}» است و در همه‌جا (دسترسی کاربران، مهلت زمانی، نظر، امتیاز، آلارم و
    مقصد گذارها) با همین کلید شناخته می‌شود. حذف واحد فقط وقتی ممکن است که در هیچ گروه مراحلی
    استفاده نشده باشد تا درخواست‌های در جریان بی‌مرحله نمانند؛ نام واحد قابل ویرایش است و
    درخواست‌هایی که در آن هستند یا از آن گذشته‌اند با نام جدید دیده می‌شوند."""

    __tablename__ = "stage_units"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])

    @property
    def key(self) -> str:
        """کلید رشته‌ای این واحد در کل سامانه"""
        return unit_key(self.id)


class StageNote(Base):
    """گزارش/یادداشت اقدام یک واحد سفارشی روی درخواست — معادل ستون‌های sales_note و… برای
    بخش‌های ثابت؛ برای هر (درخواست، کلید واحد) یک رکورد که با اقدام دوباره به‌روزرسانی می‌شود.
    درخواست‌های قدیمی و بخش‌های ثابت همچنان یادداشت‌شان در ستون‌های خود WorkRequest است."""

    __tablename__ = "stage_notes"
    __table_args__ = (UniqueConstraint("request_id", "stage_unit_id", name="uq_note_request_unit"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    stage_unit_id: Mapped[int] = mapped_column(ForeignKey("stage_units.id"))
    body: Mapped[str] = mapped_column(Text, default="")
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="stage_notes")
    unit: Mapped["StageUnit"] = relationship()
    author: Mapped["User"] = relationship(foreign_keys=[author_id])


class AlarmRule(Base):
    """قاعده آلارم — توسط منیجر (ادمین سامانه) تعریف می‌شود.

    معنا: اگر توقف کار یک مرحله (توقف موقت تایمر مهلت زمانی) بیش از threshold_minutes
    طول بکشد، آلارم با متن مناسب در باکس آلارم گیرنده‌ها داده می‌شود.
    scope تعیین می‌کند آلارم به همه کاربران برود (all) یا فقط کاربران مرتبط با آلارم —
    یعنی کاربران همان بخشِ متوقف‌شده به‌همراه منیجرها (related).
    message_template اختیاری است؛ متغیرهای {stage_fa} {request_title} {request_code}
    {pause_duration} {threshold} در آن جای‌گذاری می‌شوند.
    modal_interval_minutes بازه نمایش دوباره مودال آلارم روی صفحه کاربر بر حسب دقیقه است —
    ۰ یعنی مودال فقط در لحظه ورود کاربر نمایش داده شود (رفتار پیش‌فرض)."""

    __tablename__ = "alarm_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    threshold_minutes: Mapped[int]  # آستانه توقف بر حسب دقیقه (روز×۱۴۴۰ + ساعت×۶۰) — از فرم منیجر
    scope: Mapped[str] = mapped_column(String(10), default="related")  # all | related
    message_template: Mapped[str] = mapped_column(Text, default="")  # متن دلخواه — خالی یعنی متن خودکار
    is_active: Mapped[bool] = mapped_column(default=True)
    modal_interval_minutes: Mapped[int] = mapped_column(default=0)  # بازه نمایش دوباره مودال (ساعت×۶۰ + دقیقه) — ۰ = فقط لحظه ورود
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])


class Alarm(Base):
    """نمونه آلارم در باکس آلارم هر کاربر — هنگام فعال شدن قاعده به تک‌تک گیرنده‌ها فان‌اوت می‌شود.

    هر کاربر فقط آلارم‌های خودش را می‌بیند و می‌تواند توقف موقت (snoozed_until) یا حذف کند؛
    dedupe_key از (قاعده، درخواست، مرحله، لحظه توقف) ساخته می‌شود تا هر توقف حداکثر یک
    آلارم برای هر گیرنده بسازد — حتی با پرس‌وجوی مکرر صندوق."""

    __tablename__ = "alarms"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_alarm_user_dedupe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)  # گیرنده آلارم
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("alarm_rules.id"), nullable=True)  # قاعده مولد
    request_id: Mapped[int | None] = mapped_column(ForeignKey("work_requests.id"), nullable=True)  # درخواست مرتبط
    stage: Mapped[Section | None] = mapped_column(SAEnum(Section), nullable=True)  # مرحله ثابت مرتبط — برای واحد سفارشی None است
    stage_unit_id: Mapped[int | None] = mapped_column(ForeignKey("stage_units.id"), nullable=True)  # واحد سفارشی مرتبط
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text, default="")
    dedupe_key: Mapped[str] = mapped_column(String(150))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # توقف موقت نمایش
    # حذف نرم آلارم توسط کاربر — رکورد نگه داشته می‌شود تا موتور آلارم همان توقف در جریان را
    # دوباره نسازد (ضدتکرار روی dedupe_key همه رکوردها از جمله حذف‌شده‌ها اعمال می‌شود)
    is_deleted: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    user: Mapped["User"] = relationship(foreign_keys=[user_id])
    rule: Mapped["AlarmRule | None"] = relationship(foreign_keys=[rule_id])
    request: Mapped["WorkRequest | None"] = relationship(foreign_keys=[request_id])
