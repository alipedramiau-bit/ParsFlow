"""اسکیماهای ورودی/خروجی API (Pydantic v2)"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .models import Priority, Role, Status


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: Role


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    size: int
    created_at: datetime


class LogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: Optional[Status] = None
    to_status: Status
    action: str
    note: str
    created_at: datetime
    actor: Optional[UserOut] = None


class AttachmentBrief(BaseModel):
    """خلاصه ضمیمه برای فهرست درخواست‌ها (بدون جزئیات)"""

    id: int


class RequestBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    org_name: str
    priority: Priority
    status: Status
    progress_pct: float
    estimated_cost: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    creator: UserOut


class RequestOut(RequestBrief):
    description: str
    equipment_note: Optional[str] = None
    technical_note: Optional[str] = None
    finance_note: Optional[str] = None
    office_note: Optional[str] = None
    attachments: list[AttachmentOut] = []
    logs: list[LogOut] = []


# ---------- ورودی اقدامات هر مرحله ----------


class SubmitIn(BaseModel):
    note: str = ""


class WarehouseIn(BaseModel):
    approve: bool = True
    equipment_note: str = Field("", max_length=2000)


class TechnicalIn(BaseModel):
    approve: bool = True
    note: str = Field("", max_length=2000)


class FinanceIn(BaseModel):
    approve: bool = True
    estimated_cost: int = Field(..., ge=0, description="برآورد هزینه به ریال")
    note: str = Field("", max_length=2000)


class ProgressIn(BaseModel):
    progress_pct: float = Field(..., ge=0, le=100)
    note: str = Field("", max_length=2000)


class OfficeIn(BaseModel):
    approve: bool = True
    final_progress_pct: float = Field(..., ge=0, le=100)
    note: str = Field("", max_length=2000)


class RejectIn(BaseModel):
    note: str = Field(..., min_length=1, max_length=2000)
