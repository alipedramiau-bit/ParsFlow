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


class Status(str, enum.Enum):
    initial = "initial"                  # ۱. درخواست اولیه — در دست کارشناس ثبت
    sales = "sales"                      # ۲. در دپارتمان فروش
    warehouse = "warehouse"              # ۳. در دپارتمان انبار
    technical = "technical"              # ۴. در دپارتمان فنی
    finance = "finance"                  # ۵. در دپارتمان مالی
    final_approval = "final_approval"    # ۶. در انتظار تائید نهایی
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
    sections: Mapped[list[str]] = mapped_column(JSON, default=list)  # بخش‌های مجاز کاربر
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)   # شماره موبایل
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)  # ایمیل

    def has_section(self, *sections: Section) -> bool:
        """آیا کاربر به حداقل یکی از بخش‌های داده‌شده دسترسی دارد؟"""
        return any(s.value in (self.sections or []) for s in sections)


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

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
    stage_state_by: Mapped["User"] = relationship(foreign_keys=[stage_state_by_id])
    deleted_by: Mapped["User"] = relationship(foreign_keys=[deleted_by_id])
    stage_group: Mapped["StageGroup | None"] = relationship()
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

    @property
    def stage_opinions(self) -> list["StageOpinion"]:
        """نظرهای کاربران این درخواست — نام فیلد خروجی API (هم‌نام با اسکیما)"""
        return self.opinions

    @property
    def current_deadline(self) -> "StageDeadline | None":
        """مهلت زمانی مرحله جاری درخواست — برای نمایش تایمر معکوس در فهرست‌ها و باکس بخش‌ها؛
        برای درخواست‌های تکمیل‌شده/ردشده None است"""
        stage_of_status = {
            Status.initial: Section.initial,
            Status.sales: Section.sales,
            Status.warehouse: Section.warehouse,
            Status.technical: Section.technical,
            Status.finance: Section.finance,
            Status.final_approval: Section.final,
        }.get(self.status)
        if stage_of_status is None:
            return None
        return next((d for d in self.deadlines if d.stage == stage_of_status), None)

    # ترتیب بخش‌های میانی جریانِ گروه اصلی — همان چرخه کار نسخه‌های قبل از گروه‌ها
    DEFAULT_FLOW = (Section.sales, Section.warehouse, Section.technical, Section.finance)

    @property
    def group_sections(self) -> list[Section]:
        """بخش‌های میانی جریان این درخواست به‌ترتیب — از گروه مراحل انتخابی؛
        درخواست‌های قدیمی (بدون گروه) روی ترتیب گروه اصلی می‌روند"""
        if self.stage_group is not None and self.stage_group.items:
            return [it.section for it in self.stage_group.items]
        return list(self.DEFAULT_FLOW)

    @property
    def stage_group_name(self) -> str:
        """نام گروه مراحل درخواست — برای نمایش در جزئیات"""
        return self.stage_group.name if self.stage_group is not None else "گروه اصلی"

    @property
    def stage_group_sections(self) -> list[str]:
        """کلید بخش‌های میانی جریان این درخواست به‌ترتیب — خروجی API برای نوار مراحل و دراپ‌داون مقصد"""
        return [s.value for s in self.group_sections]

    # اقدام‌هایی که جابه‌جایی بین مراحل‌اند — مبنای محاسبه زمان اجرا (لاگ‌های تایمر/وضعیت مرحله جابه‌جایی نیستند)
    _TRANSITION_ACTIONS = ("create", "submit", "sales", "warehouse", "technical", "finance", "final", "reject")
    _STATUS_SECTION = {
        Status.initial: Section.initial,
        Status.sales: Section.sales,
        Status.warehouse: Section.warehouse,
        Status.technical: Section.technical,
        Status.finance: Section.finance,
        Status.final_approval: Section.final,
    }
    _SECTION_STATUS = {sec: st for st, sec in _STATUS_SECTION.items()}

    @property
    def stage_durations(self) -> dict[str, float]:
        """زمان اجرا و تکمیل هر مرحله بر حسب دقیقه — جمع بازه‌های ورود→خروج از تاریخچه جابه‌جایی‌ها
        منهای مدت توقف‌های تایمر همان مرحله (زمان واقعی کار)؛ مرحله جاری از ورود تا اکنون در حال شمارش است.
        کلید = کلید وضعیت (initial/sales/…/final_approval) — در نوار مراحل زیر همان مرحله نمایش داده می‌شود."""
        entry: dict[Section, datetime] = {}
        spent: dict[Section, float] = {}
        for lg in self.logs:  # به‌ترتیب شناسه = ترتیب زمانی ثبت
            if lg.action not in self._TRANSITION_ACTIONS:
                continue
            from_sec = self._STATUS_SECTION.get(lg.from_status) if lg.from_status else None
            if from_sec is not None and from_sec in entry:
                elapsed = (lg.created_at - entry.pop(from_sec)).total_seconds() / 60
                spent[from_sec] = spent.get(from_sec, 0.0) + max(elapsed, 0.0)
            to_sec = self._STATUS_SECTION.get(lg.to_status) if lg.to_status else None
            if to_sec is not None and to_sec not in entry:
                entry[to_sec] = lg.created_at
        now = naive_utcnow()
        for sec, started_at in entry.items():  # مراحل بدون خروج — جاری یا نقطه اتصال جریان
            spent[sec] = spent.get(sec, 0.0) + max((now - started_at).total_seconds() / 60, 0.0)
        for dl in self.deadlines:  # زمان واقعی کار = زمان سپری‌شده منهای توقف‌های تایمر همان مرحله
            if dl.stage in spent and dl.paused_minutes:
                spent[dl.stage] = max(spent[dl.stage] - (dl.paused_minutes or 0.0), 0.0)
        return {self._SECTION_STATUS[sec].value: round(m, 1) for sec, m in spent.items() if sec in self._SECTION_STATUS}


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
    action: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="logs")
    actor: Mapped["User"] = relationship(foreign_keys=[actor_id])


class StageOpinion(Base):
    """نظر کاربر درباره بخش ارجاع‌شده — کاربران همان بخش (یا منیجر) برای مرحله جاری درخواست
    یک نظر با عنوان «نظر کاربر» ثبت می‌کنند و نویسنده (یا منیجر) می‌تواند آن را لغو کند.

    برای هر (درخواست، مرحله) یک رکورد: ثبت دوباره نظر همان مرحله رکورد قبلی را به‌روزرسانی می‌کند
    و «لغو نظر» رکورد را حذف می‌کند؛ نظر مراحل قبلی پس از جابه‌جایی درخواست به‌عنوان تاریخچه می‌ماند."""

    __tablename__ = "stage_opinions"
    __table_args__ = (UniqueConstraint("request_id", "stage", name="uq_opinion_request_stage"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("work_requests.id"))
    stage: Mapped[Section] = mapped_column(SAEnum(Section))  # مرحله ارجاع‌شده‌ای که نظر درباره آن است
    body: Mapped[str] = mapped_column(Text)                  # متن نظر کاربر
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    request: Mapped["WorkRequest"] = relationship(back_populates="opinions")
    author: Mapped["User"] = relationship(foreign_keys=[author_id])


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
    stage: Mapped[Section] = mapped_column(SAEnum(Section))
    score: Mapped[int]  # ۰ تا ۱۰۰
    note: Mapped[str] = mapped_column(Text, default="")  # توضیح اختیاری منیجر
    rated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    request: Mapped["WorkRequest"] = relationship()
    rater: Mapped["User"] = relationship()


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
    stage: Mapped[Section] = mapped_column(SAEnum(Section))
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
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    items: Mapped[list["StageGroupItem"]] = relationship(
        back_populates="group", cascade="all, delete-orphan", order_by="StageGroupItem.position"
    )

    @property
    def sections(self) -> list[str]:
        """کلید بخش‌های گروه به‌ترتیب — خروجی API"""
        return [it.section.value for it in self.items]


class StageGroupItem(Base):
    """یک مرحله از یک گروه مراحل — position ترتیب آن در جریان (از صفر)"""

    __tablename__ = "stage_group_items"
    __table_args__ = (UniqueConstraint("group_id", "section", name="uq_group_section"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("stage_groups.id"))
    section: Mapped[Section] = mapped_column(SAEnum(Section))
    position: Mapped[int]

    group: Mapped["StageGroup"] = relationship(back_populates="items")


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
    stage: Mapped[Section | None] = mapped_column(SAEnum(Section), nullable=True)  # مرحله مرتبط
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
