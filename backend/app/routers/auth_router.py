"""روتر ورود، اطلاعات کاربر و تغییر رمز عبور توسط خود کاربر"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from ..access import group_stage_map
from ..auth import create_access_token, get_current_user, hash_password, verify_password
from ..database import get_db
from ..models import Role, User
from ..schemas import ChangePasswordIn, TokenOut, UserOut
from .users import _user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="نام کاربری یا رمز عبور اشتباه است")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="حساب شما غیرفعال شده است؛ با منیجر سامانه تماس بگیرید")
    return TokenOut(
        access_token=create_access_token(user.username),
        user=_user_out(db, user),
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """اطلاعات کاربر واردشده — شامل دسترسی مستقیم، گروه‌های کاری و دسترسی مؤثر"""
    return _user_out(db, user)


@router.post("/change-password", response_model=UserOut)
def change_password(
    body: ChangePasswordIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """تغییر رمز عبور توسط خود کاربر — تأیید رمز فعلی الزامی است؛ رمز جدید ۶ تا ۱۲۸ نویسه
    و نباید با رمز فعلی یکسان باشد. نشست جاری با همان توکن معتبر می‌ماند و توکن‌های صادرشده
    قبلی تا پایان انقضای خودشان معتبرند (سامانه فهرست انکار توکن ندارد)."""
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="رمز عبور فعلی درست نیست")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=400, detail="رمز جدید نباید با رمز فعلی یکسان باشد")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    db.refresh(user)
    return _user_out(db, user)
