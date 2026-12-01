"""مدل‌های دیتابیس: کاربران، درخواست‌های چرخه کار، ضمیمه‌ها و تاریخچه مراحل"""
import enum
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum as SAEnum,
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
    estimated_cost: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # ریال — در بخش مالی ثبت می‌شود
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

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
    stage_state_by: Mapped["User"] = relationship(foreign_keys=[stage_state_by_id])
    deleted_by: Mapped["User"] = relationship(foreign_keys=[deleted_by_id])
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )
    logs: Mapped[list["StageLog"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="StageLog.id"
    )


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
