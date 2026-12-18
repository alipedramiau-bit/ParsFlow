"""اسکیماهای ورودی/خروجی API (Pydantic v2)"""
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .models import Priority, Role, Section, Status


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: Role
    is_active: bool
    sections: list[str] = []  # دسترسی مستقیم — کلید بخش ثابت یا واحد سفارشی («unit:{id}»)
    groups: list[int] = []    # گروه‌های کاری تعیین‌شده — دسترسی مراحل از تعریف گروه می‌آید
    effective_sections: list[str] = []  # دسترسی مؤثر (مستقیم + مراحل گروه‌های کاری) — در روتر از access.py محاسبه می‌شود
    phone: Optional[str] = None
    email: Optional[str] = None


class UserCreate(BaseModel):
    """تعریف کاربر جدید توسط منیجر — با role=manager مدیر سامانه با دسترسی کامل ساخته می‌شود"""

    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_]+$")
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: str = Field("user", max_length=20)  # user | manager — اعتبارسنجی در روتر
    sections: list[str] = []  # کلید بخش‌ها/واحدها — اعتبارسنجی در روتر
    groups: list[int] = []    # شناسه گروه‌های کاری — اعتبارسنجی در روتر
    phone: Optional[str] = Field(None, max_length=20, pattern=r"^\+?[0-9\- ]{0,20}$")
    email: Optional[str] = Field(None, max_length=120, pattern=r"^(|[^@\s]+@[^@\s]+\.[^@\s]+)$")


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    password: Optional[str] = Field(None, min_length=6, max_length=128)
    role: Optional[str] = Field(None, max_length=20)  # user | manager — اعتبارسنجی در روتر
    sections: Optional[list[str]] = None  # کلید بخش‌ها/واحدها — اعتبارسنجی در روتر
    groups: Optional[list[int]] = None    # شناسه گروه‌های کاری — اعتبارسنجی در روتر
    is_active: Optional[bool] = None
    phone: Optional[str] = Field(None, max_length=20, pattern=r"^\+?[0-9\- ]{0,20}$")
    email: Optional[str] = Field(None, max_length=120, pattern=r"^(|[^@\s]+@[^@\s]+\.[^@\s]+)$")


class ChangePasswordIn(BaseModel):
    """تغییر رمز توسط خود کاربر — رمز فعلی برای تأیید هویت الزامی است؛
    رمز جدید ۶ تا ۱۲۸ نویسه و نباید با رمز فعلی یکسان باشد"""

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=6, max_length=128)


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
    from_unit_id: Optional[int] = None  # واحد سفارشی مبدأ گذار — بخش ثابت یا بدون واحد None است
    to_unit_id: Optional[int] = None    # واحد سفارشی مقصد گذار — بخش ثابت یا بدون واحد None است
    action: str
    note: str
    created_at: datetime
    actor: Optional[UserOut] = None


class AttachmentBrief(BaseModel):
    """خلاصه ضمیمه برای فهرست درخواست‌ها (بدون جزئیات)"""

    id: int


class BranchOut(BaseModel):
    """شاخه موازی چرخه کار — پس از انشعاب درختی هر مقصد یک شاخه مستقل است؛
    stage_key کلید مرحله فعلی شاخه (بخش ثابت یا «unit:{id}») و سه پرچم وضعیت آن"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    stage_key: str
    is_active: bool
    is_done: bool
    is_rejected: bool
    created_at: datetime


class RequestBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: Optional[int] = None  # شماره ۶ رقمی یکتای درخواست (از ۱۰۰۰۰۰) — رکوردهای بسیار قدیمی ممکن است null باشند
    title: str
    org_name: str
    priority: Priority
    status: Status
    stage_unit_id: Optional[int] = None  # واحد سفارشی جاری — وقتی درخواست در مرحله یک واحد سفارشی است
    created_at: datetime
    updated_at: datetime
    creator: Optional[UserOut] = None  # اگر ثبت‌کننده از نسخه‌های قدیمی حذف شده باشد null است — «کاربر حذف‌شده»
    # مهلت زمانی مرحله جاری برای نمایش تایمر معکوس در فهرست‌ها و باکس بخش‌ها — None یعنی تعیین نشده
    current_deadline: Optional["DeadlineOut"] = None


class DeletedOut(BaseModel):
    """ردیف سطل درخواست‌های حذف‌شده — فقط منیجر؛ با بازیابی به چرخه کار برمی‌گردد"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: Optional[int] = None
    title: str
    org_name: str
    status: Status
    created_at: datetime
    deleted_at: datetime
    deleted_by: Optional[UserOut] = None


class RequestOut(RequestBrief):
    description: str
    sales_note: Optional[str] = None
    warehouse_note: Optional[str] = None
    technical_note: Optional[str] = None
    finance_note: Optional[str] = None
    final_note: Optional[str] = None
    attachments: list[AttachmentOut] = []
    logs: list[LogOut] = []
    # وضعیت کاری مرحله جاری (در حال انجام / در حالت بررسی / متوقف) + توضیح آن — تا پیش از اولین ثبت خالی است
    stage_state: Optional[str] = None
    stage_state_note: Optional[str] = None
    stage_state_at: Optional[datetime] = None
    stage_state_by: Optional[UserOut] = None
    # گروه مراحل این درخواست + زمان اجرا و تکمیل هر مرحله بر حسب دقیقه (کلید = کلید وضعیت؛ مرحله جاری در حال شمارش)
    stage_group_id: Optional[int] = None
    stage_group_name: str = "گروه اصلی"
    stage_group_sections: list[str] = []
    # ساختار درختی گروه مراحل — فهرست {key, parent} به‌ترتیب DFS؛ parent کلید مرحله والد
    # (None = ریشه، مستقیم بعد از درخواست اولیه)؛ فرزندانِ فاقد فرزند به تائید نهایی ختم می‌شوند
    stage_group_tree: list["GroupItemOut"] = []
    stage_durations: dict[str, float] = {}
    # شاخه‌های موازی چرخه کار — در جریان تک‌مسیره یک شاخه فعال؛ پس از انشعاب چند شاخه
    branches: list[BranchOut] = []
    # نظر کاربر درباره بخش ارجاع‌شده — برای هر مرحله حداکثر یک نظر (ثبت دوباره = ویرایش، لغو = حذف)
    stage_opinions: list["StageOpinionOut"] = []
    # گزارش/یادداشت اقدام واحدهای سفارشی — معادل ستون‌های گزارش بخش‌های ثابت
    stage_notes: list["StageNoteOut"] = []


# ---------- نظر کاربر درباره بخش ارجاع‌شده ----------


class OpinionSet(BaseModel):
    """ثبت/ویرایش نظر کاربر درباره مرحله جاری — متن الزامی؛ stage اختیاری برای انتخاب
    مرحله مبنای نظر در جریان چندشاخه‌ای (پیش‌فرض: مرحله جاری آینه‌شده در status)"""

    text: str = Field(..., min_length=1, max_length=2000)
    stage: Optional[str] = Field(None, min_length=1, max_length=40)


class StageOpinionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage: Optional[Section] = None          # بخش ثابت نظر — برای واحد سفارشی None است
    stage_unit_id: Optional[int] = None      # واحد سفارشی نظر
    stage_key: Optional[str] = None          # کلید مرحله نظر («sales» یا «unit:{id}»)
    body: str
    created_at: datetime
    updated_at: datetime
    author: Optional[UserOut] = None


# ---------- گزارش واحدهای سفارشی ----------


class StageNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage_unit_id: int
    body: str
    created_at: datetime
    updated_at: datetime
    author: Optional[UserOut] = None


# ---------- واحدهای سفارشی مراحل (تعریف توسط ادمین) ----------


class StageUnitIn(BaseModel):
    """تعریف/ویرایش واحد سفارشی — نام یکتا بین واحدها"""

    name: str = Field(..., min_length=2, max_length=60)


class StageUnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    key: str  # کلید واحد در کل سامانه — «unit:{id}»
    created_at: datetime
    creator: Optional[UserOut] = None


# ---------- گروه‌های مراحل (تعریف توسط ادمین) ----------


class GroupItemIn(BaseModel):
    """یک گره از درخت مراحل گروه — parent کلید مرحله والد است یا None برای ریشه
    (مستقیم بعد از درخواست اولیه)؛ ترتیب فهرست، ترتیب فرزندان هر والد را تعیین می‌کند"""

    key: str = Field(..., min_length=1, max_length=40)
    parent: Optional[str] = None


class GroupItemOut(BaseModel):
    """گره درخت مراحل گروه در خروجی API — parent کلید والد یا None برای ریشه؛
    level شماره سطح گره در درخت (ریشه = سطح ۱، فرزند مستقیم = سطح ۲ و…)"""

    key: str
    parent: Optional[str] = None
    level: int = 1


# ورودی کپی گروه مراحل — نام جدید اختیاری؛ خالی/حذف‌شده = «{نام اصلی} (کپی)»
class GroupCopyIn(BaseModel):
    name: Optional[str] = None


class StageGroupIn(BaseModel):
    """تعریف/ویرایش گروه مراحل — یا ``sections`` (جریان خطی؛ هر مرحله فرزند مرحله قبل) یا
    ``tree`` (ساختار درختی: فهرست {key, parent} به‌ترتیب؛ والد باید پیش از فرزند در فهرست آمده باشد).
    کلید هر مرحله رشته‌ای است: مقدار بخش ثابت یا «unit:{id}» برای واحد سفارشی؛ درخواست اولیه و
    تائید نهایی همیشه ابتدا و انتهای جریان‌اند. ویرایش «گروه اصلی» فقط مراحل را تغییر می‌دهد
    و نام آن ثابت می‌ماند (روتر اعمال می‌کند)"""

    name: str = Field(..., min_length=2, max_length=120)
    sections: Optional[list[str]] = Field(None, min_length=1, max_length=12)
    tree: Optional[list[GroupItemIn]] = Field(None, min_length=1, max_length=12)


class StageGroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_default: bool
    sections: list[str] = []  # کلید بخش‌ها به‌ترتیب DFS (جریان خطی = ترتیب زنجیره)
    tree: list[GroupItemOut] = []  # ساختار درختی گروه — parent کلید والد یا None برای ریشه
    created_at: datetime


# ---------- وضعیت کاری مرحله جاری (توسط کاربران همان بخش) ----------


class StageStateSet(BaseModel):
    """ثبت شرایط کاری مرحله جاری: در حال انجام / در حالت بررسی / متوقف + یک توضیح دلیل؛
    stage اختیاری: کلید مرحله مبنای ثبت — در جریان تک‌شاخه‌ای مرحله جاری و در جریان
    چندشاخه‌ای اگر داده نشود مرحله جاریِ آینه‌شده در status ملاک است"""

    state: Literal["in_progress", "under_review", "stopped"]
    note: str = Field("", max_length=1000)
    stage: Optional[str] = Field(None, min_length=1, max_length=40)


# ---------- ورودی اقدامات هر بخش ----------
# to_stage: انتخاب آزاد مرحله مقصد توسط کاربرِ همان مرحله — None یعنی مرحله بعدی پیش‌فرض.
# مقدار کلید رشته‌ای مرحله است (بخش ثابت یا «unit:{id}» برای واحد سفارشی)؛ مقصد می‌تواند چند
# مرحله جلوتر (پرش) یا هر مرحله قبل‌تر (بازگشت) باشد؛ فقط همان مرحله فعلی مجاز نیست.
# to_stages: ارسال همزمان و مجزا به دو یا چند فرزندِ مرحله فعلی در ساختار درختی گروه —
# هر مقصد یک شاخه موازی مستقل می‌سازد (نسخه ۱٫۱۷)؛ تک‌عضوی هم مثل انتخاب همان فرزند عمل می‌کند.


class SubmitIn(BaseModel):
    """ارسال درخواست اولیه — پیش‌فرض: ریشه‌های درخت گروه (اولین مرحله جریان)"""

    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None
    to_stages: Optional[list[str]] = None


class SalesIn(BaseModel):
    approve: bool = True
    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None
    to_stages: Optional[list[str]] = None


class WarehouseIn(BaseModel):
    approve: bool = True
    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None
    to_stages: Optional[list[str]] = None


class TechnicalIn(BaseModel):
    approve: bool = True
    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None
    to_stages: Optional[list[str]] = None


class FinanceIn(BaseModel):
    """تایید مالی — گزینه «برآورد هزینه» در نسخه ۱٫۱۲ حذف شد؛ فقط توضیح اختیاری و مقصد"""

    approve: bool = True
    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None
    to_stages: Optional[list[str]] = None


class FinalIn(BaseModel):
    """تائید نهایی — بدون to_stage درخواست تکمیل می‌شود؛ با to_stage به مرحله انتخابی بازمی‌گردد"""

    approve: bool = True
    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None


class UnitActionIn(BaseModel):
    """اقدام روی مرحله یک واحد سفارشی — تایید با مقصد (پیش‌فرض مرحله بعد جریان) یا رد"""

    approve: bool = True
    note: str = Field("", max_length=2000)
    to_stage: Optional[str] = None
    to_stages: Optional[list[str]] = None


class RejectIn(BaseModel):
    """رد درخواست توسط کارشناس ثبت (انصراف از درخواست اولیه)"""
    note: str = Field(..., min_length=1, max_length=2000)


# ---------- پیام‌رسانی داخلی ----------


class MessageAttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    size: int
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject: str
    body: str
    is_read: bool
    read_at: Optional[datetime] = None
    created_at: datetime
    sender: Optional[UserOut] = None     # فرستنده حذف‌شده (نسخه‌های قدیمی) → null
    recipient: Optional[UserOut] = None  # گیرنده حذف‌شده (نسخه‌های قدیمی) → null
    attachments: list[MessageAttachmentOut] = []


class UnreadOut(BaseModel):
    count: int


# ---------- امتیاز کیفیت مراحل (فقط منیجر) ----------


class ScoreCreate(BaseModel):
    """ثبت/به‌روزرسانی امتیاز کیفیت کار یک مرحله (۰ تا ۱۰۰) — stage کلید رشته‌ای مرحله است:
    مقدار بخش ثابت یا «unit:{id}» برای واحد سفارشی"""

    stage: str = Field(..., min_length=1, max_length=40)
    score: int = Field(..., ge=0, le=100)
    note: str = Field("", max_length=1000)


class ScoreOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage: str  # کلید رشته‌ای مرحله («sales» یا «unit:{id}») — در روتر از stage_key پر می‌شود
    score: int
    note: str
    created_at: datetime
    updated_at: datetime
    rater: Optional[UserOut] = None  # امتیازدهنده حذف‌شده (نسخه‌های قدیمی) → null


# ---------- مهلت زمانی مرحله‌ای با تایمر معکوس ----------


class DeadlineSet(BaseModel):
    """تعیین/ویرایش مهلت زمانی یک مرحله بر حسب روز و ساعت — فقط منیجر؛
    stage کلید رشته‌ای مرحله است (بخش ثابت یا «unit:{id}» برای واحد سفارشی) و
    مجموع روز و ساعت باید بیشتر از صفر باشد"""

    stage: str = Field(..., min_length=1, max_length=40)
    days: int = Field(..., ge=0, le=365)
    hours: int = Field(..., ge=0, le=23)
    note: str = Field("", max_length=1000)  # توضیح اختیاری مهلت زمانی


class DeadlineNote(BaseModel):
    """دلیل توقف موقت یا ادامه تایمر — ثبت دلیل الزامی است و در تاریخچه می‌ماند"""

    note: str = Field(..., min_length=3, max_length=1000)


class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    stage: Optional[Section] = None      # بخش ثابت مهلت زمانی — برای واحد سفارشی None است
    stage_unit_id: Optional[int] = None  # واحد سفارشی مهلت زمانی
    stage_key: Optional[str] = None      # کلید مرحله («sales» یا «unit:{id}»)
    duration_minutes: int
    deadline_at: Optional[datetime] = None  # تایمر مراحل آینده تا ورود درخواست به آن مرحله شروع نشده
    is_started: bool
    start_at: Optional[datetime] = None
    is_paused: bool
    paused_at: Optional[datetime] = None
    paused_minutes: float
    remaining_seconds: Optional[int] = None  # هنگام توقف منجمد؛ تایمر شروع‌نشده None
    timer_status: str  # running | paused | expired | pending
    setter: Optional[UserOut] = None  # تعیین‌کننده مهلت زمانی (رابطه setter مدل) — حذف‌شده → null
    updated_at: datetime

# ---------- آلارم‌ها — قواعد منیجر و باکس آلارم کاربران ----------


class AlarmRuleIn(BaseModel):
    """تعریف قاعده آلارم توسط منیجر — اگر توقف کار بیش از (روز + ساعت) طول بکشد آلارم داده می‌شود؛
    scope: all = همه کاربران | related = کاربران مرتبط با آلارم (بخش متوقف‌شده + منیجرها)؛
    interval_hours + interval_minutes: بازه نمایش دوباره مودال آلارم روی صفحه کاربر در طول نشست —
    صفر هر دو یعنی مودال فقط در لحظه ورود نمایش داده شود"""

    title: str = Field(..., min_length=2, max_length=150)
    days: int = Field(..., ge=0, le=365)
    hours: int = Field(..., ge=0, le=23)
    scope: Literal["all", "related"]
    message_template: str = Field("", max_length=2000)
    interval_hours: int = Field(0, ge=0, le=23)
    interval_minutes: int = Field(0, ge=0, le=59)
    is_active: bool = True


class AlarmRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    threshold_minutes: int
    scope: str
    message_template: str
    modal_interval_minutes: int  # بازه نمایش دوباره مودال بر حسب دقیقه — ۰ = فقط لحظه ورود
    is_active: bool
    created_at: datetime
    updated_at: datetime
    creator: Optional[UserOut] = None


class AlarmSnoozeIn(BaseModel):
    """توقف موقت نمایش آلارم توسط کاربر صاحب آلارم — پس از پایان مدت، آلارم دوباره فعال می‌شود"""

    minutes: int = Field(60, ge=5, le=1440)


class AlarmOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: Optional[int] = None
    request_id: Optional[int] = None
    stage: Optional[Section] = None      # بخش ثابت مرتبط — برای واحد سفارشی None است
    stage_unit_id: Optional[int] = None  # واحد سفارشی مرتبط
    stage_key: Optional[str] = None      # کلید مرحله مرتبط
    title: str
    message: str
    snoozed_until: Optional[datetime] = None
    created_at: datetime
    request_title: Optional[str] = None  # برای متن مرتبط و لینک به درخواست
    request_code: Optional[int] = None
    modal_interval_minutes: Optional[int] = None  # بازه نمایش دوباره مودال طبق قاعده مولد — None/۰ = فقط لحظه ورود

# حل ارجاع فوروارد — RequestBrief به DeadlineOut (تعریف‌شده در پایین فایل) و RequestOut به
# StageOpinionOut (تعریف‌شده بلافاصله بعد از آن) ارجاع می‌دهند
RequestBrief.model_rebuild()
RequestOut.model_rebuild()
