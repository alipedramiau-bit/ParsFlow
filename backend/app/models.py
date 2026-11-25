"""مدل‌های دیتابیس: کاربران، درخواست‌های چرخه کار، ضمیمه‌ها و تاریخچه مراحل"""
import enum
from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    admin = "admin"              # مدیر سیستم
    requester = "requester"      # درخواست‌کننده / کارفرما
    warehouse = "warehouse"      # انبار
    technical = "technical"      # واحد فنی
    finance = "finance"          # واحد مالی
    executor = "executor"        # افراد مجری
    office = "office"            # دفتر شرکت


class Status(str, enum.Enum):
    draft = "draft"                      # درخواست اولیه (ممکن است ناقص باشد)
    pending_approval = "pending_approval"  # در انتظار تایید درخواست‌کننده
    warehouse = "warehouse"              # مرحله ۱: انبار — تامین تجهیزات
    technical = "technical"              # مرحله ۲: واحد فنی — نظارت و تایید
    finance = "finance"                  # مرحله ۳: واحد مالی — برآورد هزینه
    executing = "executing"              # مرحله ۴: در دست اجرا توسط مجریان
    office_review = "office_review"      # مرحله ۵: سنجش دفتر شرکت و تحویل نهایی
    completed = "completed"              # تحویل نهایی شد
    rejected = "rejected"                # رد شده (در یکی از مراحل)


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
    role: Mapped[Role] = mapped_column(SAEnum(Role))


class WorkRequest(Base):
    __tablename__ = "work_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    org_name: Mapped[str] = mapped_column(String(200))  # سازمان درخواست‌دهنده
    description: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[Priority] = mapped_column(SAEnum(Priority), default=Priority.normal)
    status: Mapped[Status] = mapped_column(SAEnum(Status), default=Status.draft)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_cost: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # ریال
    equipment_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # توضیح انبار
    technical_note: Mapped[str | None] = mapped_column(Text, nullable=True)  # نظر واحد فنی
    finance_note: Mapped[str | None] = mapped_column(Text, nullable=True)    # توضیح واحد مالی
    office_note: Mapped[str | None] = mapped_column(Text, nullable=True)     # نظر دفتر شرکت
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    creator: Mapped["User"] = relationship(foreign_keys=[created_by])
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
    """تاریخچه حرکت درخواست بین مراحل چرخه کار"""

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
