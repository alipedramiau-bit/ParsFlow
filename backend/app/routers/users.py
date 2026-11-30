"""مدیریت کاربران توسط منیجر: تعریف کاربر و تعیین دسترسی به یک یا چند بخش"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import hash_password, require_sections
from ..database import get_db
from ..models import Role, User
from ..schemas import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api/users", tags=["users"])


def _get_user(db: Session, uid: int) -> User:
    target = db.get(User, uid)
    if not target:
        raise HTTPException(status_code=404, detail="کاربر یافت نشد")
    return target


@router.get("", response_model=list[UserOut])
def list_users(user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """فهرست همه کاربران همراه با بخش‌های مجاز — فقط منیجر"""
    return db.query(User).order_by(User.id).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, user: User = Depends(require_sections()), db: Session = Depends(get_db)):
    """تعریف کاربر جدید با تعیین دسترسی به یک یا چند بخش — فقط منیجر"""
    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=400, detail="این نام کاربری قبلاً ثبت شده است")
    target = User(
        username=body.username,
        password_hash=hash_password(body.password),
        full_name=body.full_name.strip(),
        role=Role.user,
        is_active=True,
        sections=[s.value for s in body.sections],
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
    """ویرایش نام، رمز، شماره موبایل/ایمیل، بخش‌های مجاز و فعال/غیرفعال کردن کاربر — فقط منیجر"""
    target = _get_user(db, uid)
    if target.role == Role.manager and body.is_active is False:
        raise HTTPException(status_code=400, detail="حساب منیجر قابل غیرفعال‌سازی نیست")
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
    """حذف کاربر — فقط منیجر؛ حساب منیجر قابل حذف نیست"""
    target = _get_user(db, uid)
    if target.role == Role.manager:
        raise HTTPException(status_code=400, detail="حساب منیجر قابل حذف نیست")
    db.delete(target)
    db.commit()
