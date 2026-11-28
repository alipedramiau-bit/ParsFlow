"""احراز هویت JWT و کنترل دسترسی بخش‌ها"""
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .config import ACCESS_TOKEN_EXPIRE_MINUTES, ALGORITHM, SECRET_KEY
from .database import get_db
from .models import Role, Section, User

pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def create_access_token(username: str) -> str:
    payload = {
        "sub": username,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    cred_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="توکن نامعتبر است؛ دوباره وارد شوید",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str | None = payload.get("sub")
        if not username:
            raise cred_error
    except jwt.PyJWTError:
        raise cred_error
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise cred_error
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="حساب شما غیرفعال شده است؛ با منیجر سامانه تماس بگیرید",
        )
    return user


def require_sections(*sections: Section):
    """وابستگی کنترل دسترسی: منیجر همیشه مجاز است؛ کاربر عادی باید به حداقل یکی
    از بخش‌های خواسته‌شده دسترسی داشته باشد (دسترسی‌ها را منیجر تعیین می‌کند)"""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role == Role.manager or user.has_section(*sections):
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="شما به این بخش دسترسی ندارید",
        )

    return checker
