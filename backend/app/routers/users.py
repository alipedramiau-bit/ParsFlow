"""مدیریت کاربران توسط منیجر: تعریف کاربر و **مدیر سامانه جدید**، ویرایش، غیرفعال‌سازی و حذف —
غیرفعال‌سازی هیچ داده‌ای حذف نمی‌کند و حذف فیزیکی فقط برای کاربرِ بدون هیچ داده ثبت‌شده مجاز است."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import hash_password, require_sections
from ..database import get_db
from ..models import Attachment, Message, MessageAttachment, Role, StageLog, StageScore, User, WorkRequest
from ..schemas import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])

VALID_ROLES = ("user", "manager")


def _get_user(db: Session, uid: int) -> User:
    target = db.get(User, uid)
    if not target:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    return target


def _active_managers(db: Session) -> int:
    return db.query(User).filter(User.role == Role.manager, User.is_active.is_(True)).count()


def _has_any_data(db: Session, target: User) -> bool:
    """آیا کاربر اثری در داده‌های سامانه دارد؟ چنین کاربری حذف نمی‌شود تا درخواست‌ها،
    اقدام‌ها، پیام‌ها و امتیازهای او در تاریخچه با نام خودش حفظ بمانند"""
    return (
        db.query(WorkRequest).filter(WorkRequest.created_by == target.id).first() is not None
        or db.query(StageLog).filter(StageLog.actor_id == target.id).first() is not None
        or db.query(Message).filter(Message.sender_id == target.id).first() is not None
        or db.query(MessageAttachment).filter(MessageAttachment.uploaded_by == target.id).first() is not None
        or db.query(Attachment).filter(Attachment.uploaded_by == target.id).first() is not None
        or db.query(StageScore).filter(StageScore.rated_by == target.id).first() is not None
    )


@router.get("", response_model=list[UserOut])
def list_users(user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """فهرست همه کاربران همراه با نقش و بخش‌های مجاز — فقط منیجر"""
    return db.query(User).order_by(User.id).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """تعریف کاربر جدید — با role=manager یک مدیر سامانه با دسترسی به همه بخش‌ها و امکانات ساخته می‌شود؛ فقط منیجر"""
    if body.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="نقش فقط می‌تواند user یا manager باشد")
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="این نام کاربری قبلاً ثبت شده است")
    is_manager = body.role == "manager"
    target = User(
        username=body.username,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        role=Role.manager if is_manager else Role.user,
        is_active=True,
        sections=[] if is_manager else [s.value for s in body.sections],  # مدیر به همه بخش‌ها دسترسی دارد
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
        target.sections = [s.value for s in body.sections]
    if body.is_active is not None:
        target.is_active = body.is_active
    db.commit()
    db.refresh(target)
    return target


@router.delete("/{uid}", status_code=204)
def delete_user(uid: int, user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """حذف کاربر — فقط برای کاربرِ بدون هیچ داده ثبت‌شده؛ کاربر دارای داده باید غیرفعال شود تا
    درخواست‌ها، اقدام‌ها، پیام‌ها و امتیازهایش با نام خودش در سامانه حفظ بمانند"""
    target = _get_user(db, uid)
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="نمی‌توانید حساب خودتان را حذف کنید")
    if target.role == Role.manager and _active_managers(db) <= 1:
        raise HTTPException(status_code=400, detail="حداقل یک مدیر فعال باید در سامانه باقی بماند")
    if _has_any_data(db, target):
        raise HTTPException(
            status_code=400,
            detail="این کاربر داده ثبت‌شده در سامانه دارد؛ برای حفظ اطلاعات، به‌جای حذف، حساب را غیرفعال کنید",
        )
    db.delete(target)
    db.commit()
