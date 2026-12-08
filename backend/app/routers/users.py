"""مدیریت کاربران توسط منیجر: تعریف کاربر و **مدیر سامانه جدید**، ویرایش، غیرفعال‌سازی و حذف —
حذف کاربر دارای داده «حذف نرم» است: حساب از فهرست‌ها و ورود خارج می‌شود ولی همه رکوردهای
ثبت‌شده او (درخواست‌ها، اقدام‌ها، پیام‌ها، امتیازها) با نام خودش حفظ می‌مانند و قابل بازگشت است."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..auth import hash_password, require_sections
from ..database import get_db
from ..models import (
    Attachment,
    Message,
    MessageAttachment,
    MIDDLE_SECTION_KEYS,
    Role,
    Section,
    StageLog,
    StageScore,
    StageUnit,
    User,
    WorkRequest,
    parse_stage_key,
)
from ..schemas import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])

VALID_ROLES = ("user", "manager")

# کلیدهای دسترسی مجاز — شش بخش ثابت چرخه کار + کلید واحدهای سفارشی تعریف‌شده
ALLOWED_SECTION_KEYS = {Section.initial.value, *MIDDLE_SECTION_KEYS, Section.final.value}


def _validate_section_keys(db: Session, keys) -> list[str]:
    """اعتبارسنجی کلیدهای دسترسی کاربر — بخش ثابت معتبر یا واحد سفارشی موجود، بدون تکرار"""
    out: list[str] = []
    for raw in keys or []:
        key = (raw or "").strip()
        sec, uid = parse_stage_key(key)
        if sec is not None:
            if key not in ALLOWED_SECTION_KEYS:
                raise HTTPException(status_code=400, detail=f"کلید دسترسی «{key}» معتبر نیست")
        elif uid is not None:
            if db.get(StageUnit, uid) is None:
                raise HTTPException(status_code=400, detail=f"واحد سفارشی «{key}» یافت نشد — شاید حذف شده باشد")
        else:
            raise HTTPException(status_code=400, detail=f"کلید دسترسی «{key}» معتبر نیست")
        if key not in out:
            out.append(key)
    return out


def _get_user(db: Session, uid: int) -> User:
    target = db.get(User, uid)
    if not target:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    return target


def _active_managers(db: Session) -> int:
    return db.query(User).filter(User.role == Role.manager, User.is_active.is_(True)).count()


def _has_any_data(db: Session, target: User) -> bool:
    """آیا کاربر اثری در داده‌های سامانه دارد؟ چنین کاربری به‌جای حذف کامل، حذف نرم می‌شود"""
    return (
        db.query(WorkRequest).filter(WorkRequest.created_by == target.id).first() is not None
        or db.query(StageLog).filter(StageLog.actor_id == target.id).first() is not None
        or db.query(Message).filter(Message.sender_id == target.id).first() is not None
        or db.query(MessageAttachment).filter(MessageAttachment.uploaded_by == target.id).first() is not None
        or db.query(Attachment).filter(Attachment.uploaded_by == target.id).first() is not None
        or db.query(StageScore).filter(StageScore.rated_by == target.id).first() is not None
    )


def _data_counts(db: Session, target: User) -> dict:
    """آمار رکوردهای ثبت‌شده کاربر — در پاسخ حذف نرم نمایش داده می‌شود"""
    return {
        "requests": db.query(WorkRequest).filter(WorkRequest.created_by == target.id).count(),
        "logs": db.query(StageLog).filter(StageLog.actor_id == target.id).count(),
        "messages": db.query(Message).filter(Message.sender_id == target.id).count(),
        "scores": db.query(StageScore).filter(StageScore.rated_by == target.id).count(),
    }


@router.get("", response_model=list[UserOut])
def list_users(user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """فهرست کاربران فعال حاضر (بدون حذف‌شده‌ها) همراه با نقش و بخش‌های مجاز — فقط منیجر"""
    return db.query(User).filter(User.is_deleted.is_(False)).order_by(User.id).all()


@router.get("/deleted", response_model=list[UserOut])
def list_deleted_users(user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """فهرست کاربران حذف‌شده (حذف نرم) — رکوردهای آن‌ها با نامشان در سامانه حفظ شده؛ فقط منیجر"""
    return db.query(User).filter(User.is_deleted.is_(True)).order_by(User.id).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """تعریف کاربر جدید — با role=manager یک مدیر سامانه با دسترسی به همه بخش‌ها و امکانات ساخته می‌شود؛ فقط منیجر"""
    if body.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="نقش فقط می‌تواند user یا manager باشد")
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(
            status_code=400,
            detail="این نام کاربری قبلاً ثبت شده است (نام کاربری کاربران حذف‌شده هم برای حفظ یکپارچگی تاریخچه آزاد نمی‌شود)",
        )
    is_manager = body.role == "manager"
    target = User(
        username=body.username,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        role=Role.manager if is_manager else Role.user,
        is_active=True,
        sections=[] if is_manager else _validate_section_keys(db, body.sections),  # مدیر به همه بخش‌ها دسترسی دارد
        phone=body.phone or None,
        email=body.email or None,
    )
    db.add(target)
    db.commit()
    db.refresh(target)
    return target


@router.put("/{uid}", response_model=UserOut)
def update_user(
    uid: int,
    body: UserUpdate,
    user: User = Depends(require_sections()),
    db: Session = Depends(get_db),
):
    """ویرایش نام/رمز/تماس/بخش‌ها، تغییر نقش (user ↔ manager) و فعال/غیرفعال کردن — فقط منیجر؛
    نقش و وضعیت حساب خودتان تغییر نمی‌کند و همیشه حداقل یک مدیر فعال باید باقی بماند"""
    target = _get_user(db, uid)
    # کاربر حذف‌شده فقط با اندپوینت بازیابی فعال می‌شود
    if target.is_deleted and body.is_active is True:
        raise HTTPException(status_code=400, detail="این کاربر حذف شده است؛ از اندپوینت بازیابی (restore) استفاده کنید")
    # تغییر نقش — نقش خودتان قابل تغییر نیست (قفل شدن آخرین مدیر)
    if body.role is not None and body.role != target.role.value:
        if body.role not in VALID_ROLES:
            raise HTTPException(status_code=400, detail="نقش فقط می‌تواند user یا manager باشد")
        if target.id == user.id:
            raise HTTPException(status_code=400, detail="نمی‌توانید نقش حساب خودتان را تغییر دهید")
        if target.role == Role.manager and body.role == "user" and _active_managers(db) <= 1:
            raise HTTPException(status_code=400, detail="حداقل یک مدیر فعال باید در سامانه باقی بماند")
        target.role = Role.manager if body.role == "manager" else Role.user
    # غیرفعال‌سازی — داده‌های کاربر دست‌نخورده می‌ماند
    if body.is_active is False:
        if target.id == user.id:
            raise HTTPException(status_code=400, detail="نمی‌توانید حساب خودتان را غیرفعال کنید")
        if target.role == Role.manager and _active_managers(db) <= 1:
            raise HTTPException(status_code=400, detail="حداقل یک مدیر فعال باید در سامانه باقی بماند")
    if body.full_name is not None:
        target.full_name = body.full_name.strip()
    if body.phone is not None:
        target.phone = body.phone.strip() or None
    if body.email is not None:
        target.email = body.email.strip() or None
    if body.password is not None:
        target.password_hash = hash_password(body.password)
    if body.sections is not None:
        target.sections = _validate_section_keys(db, body.sections)
    if body.is_active is not None:
        target.is_active = body.is_active
    db.commit()
    db.refresh(target)
    return target


@router.delete("/{uid}")
def delete_user(uid: int, user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """حذف کاربر — کاربرِ بدون داده به‌طور کامل حذف می‌شود (204)؛ کاربر دارای داده «حذف نرم» می‌شود:
    حساب از فهرست کاربران، گیرندگان پیام و ورود خارج می‌شود ولی همه رکوردهای ثبت‌شده او با نام
    خودش در سامانه حفظ می‌مانند و با اندپوینت بازیابی قابل بازگشت است"""
    target = _get_user(db, uid)
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="نمی‌توانید حساب خودتان را حذف کنید")
    if target.role == Role.manager and _active_managers(db) <= 1:
        raise HTTPException(status_code=400, detail="حداقل یک مدیر فعال باید در سامانه باقی بماند")
    if not _has_any_data(db, target):
        db.delete(target)
        db.commit()
        return Response(status_code=204)
    # حذف نرم — رکوردهای کاربر با نام او حفظ می‌شوند
    preserved = _data_counts(db, target)
    target.is_deleted = True
    target.is_active = False
    db.commit()
    return {"soft_deleted": True, "username": target.username, "preserved": preserved}


@router.post("/{uid}/restore", response_model=UserOut)
def restore_user(uid: int, user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """بازگرداندن کاربر حذف‌شده (حذف نرم) به حالت فعال — فقط منیجر"""
    target = _get_user(db, uid)
    if not target.is_deleted:
        raise HTTPException(status_code=400, detail="این کاربر حذف نشده است")
    target.is_deleted = False
    target.is_active = True
    db.commit()
    db.refresh(target)
    return target
