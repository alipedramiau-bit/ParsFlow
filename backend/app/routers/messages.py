"""پیام‌رسانی داخلی وپارسا: باکس پیام هر کاربر — دریافت، ارسال با ضمیمه، خوانده‌شدن و دانلود امن فایل
دسترسی: فرستنده و گیرنده هر پیام؛ منیجر همه پیام‌های سامانه را می‌بیند (نمای مدیریتی) —
باز کردن پیام توسط گیرنده آن را خوانده‌شده ثبت می‌کند؛ باز کردن توسط منیجر وضعیت گیرنده را تغییر نمی‌دهد."""
import uuid
from pathlib import Path
from typing import List

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload

from ..auth import get_current_user
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import Message, MessageAttachment, Role, User, utcnow
from ..schemas import MessageOut, UnreadOut, UserOut
from .requests import MAX_FILE_SIZE

router = APIRouter(prefix="/api/messages", tags=["messages"])


def _load_message(db: Session, message_id: int) -> Message:
    msg = (
        db.query(Message)
        .options(selectinload(Message.sender), selectinload(Message.recipient), selectinload(Message.attachments))
        .filter(Message.id == message_id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=404, detail="پیام یافت نشد")
    return msg


def _require_party(msg: Message, user: User) -> None:
    """فرستنده و گیرنده هر پیام به آن دسترسی دارند؛ منیجر همه پیام‌های سامانه را می‌بیند"""
    if user.role != Role.manager and user.id not in (msg.sender_id, msg.recipient_id):
        raise HTTPException(status_code=403, detail="به این پیام دسترسی ندارید")


def _save_message_files(db: Session, msg: Message, files: List[UploadFile], user: User) -> None:
    """ذخیره ضمیمه‌های پیام در uploads/message_{id}/ — همان قواعد ضمیمه درخواست (سقف ۲۰ مگابایت)"""
    folder = UPLOAD_DIR / f"message_{msg.id}"
    folder.mkdir(parents=True, exist_ok=True)
    for f in files:
        if not f.filename:
            continue
        if f.size and f.size > MAX_FILE_SIZE:
            raise HTTPException(status_code=400, detail=f"حجم فایل «{f.filename}» بیش از ۲۰ مگابایت است")
        ext = "".join(c for c in Path(f.filename).suffix.lower() if c.isalnum() or c == ".")[:10]
        stored = f"{uuid.uuid4().hex}{ext}"
        content = f.file.read()
        (folder / stored).write_bytes(content)
        db.add(
            MessageAttachment(
                message_id=msg.id,
                original_name=f.filename[-255:],
                stored_name=stored,
                size=len(content),
                uploaded_by=user.id,
            )
        )


@router.get("/contacts", response_model=list[UserOut])
def list_contacts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """فهرست کاربران فعال برای انتخاب گیرنده پیام — برای همه کاربران واردشده"""
    return db.query(User).filter(User.is_active.is_(True)).order_by(User.full_name).all()


@router.get("/unread-count", response_model=UnreadOut)
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعداد پیام‌های خوانده‌نشده گیرنده — برای باج منوی پیام‌ها"""
    n = db.query(Message).filter(Message.recipient_id == user.id, Message.is_read.is_(False)).count()
    return UnreadOut(count=n)


@router.get("/inbox", response_model=list[MessageOut])
def inbox(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """صندوق دریافت — پیام‌های دریافتی کاربر، تازه‌ترین اول"""
    return (
        db.query(Message)
        .options(selectinload(Message.sender), selectinload(Message.recipient), selectinload(Message.attachments))
        .filter(Message.recipient_id == user.id)
        .order_by(Message.id.desc())
        .all()
    )


@router.get("/sent", response_model=list[MessageOut])
def sent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """صندوق ارسال — پیام‌های ارسالی کاربر، تازه‌ترین اول"""
    return (
        db.query(Message)
        .options(selectinload(Message.sender), selectinload(Message.recipient), selectinload(Message.attachments))
        .filter(Message.sender_id == user.id)
        .order_by(Message.id.desc())
        .all()
    )


@router.post("", response_model=MessageOut, status_code=201)
def send_message(
    recipient_id: int = Form(...),
    body: str = Form(..., min_length=1, max_length=5000),
    subject: str = Form("", max_length=150),
    files: List[UploadFile] = File(default=[]),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ارسال پیام به یک کاربر با امکان چند فایل ضمیمه"""
    if not body.strip():
        raise HTTPException(status_code=400, detail="متن پیام نمی‌تواند خالی باشد")
    recipient = db.get(User, recipient_id)
    if not recipient or not recipient.is_active:
        raise HTTPException(status_code=404, detail="کاربر گیرنده یافت نشد یا حساب او غیرفعال است")
    if recipient.id == user.id:
        raise HTTPException(status_code=400, detail="ارسال پیام به خودتان امکان‌پذیر نیست")

    msg = Message(sender_id=user.id, recipient_id=recipient.id, subject=subject.strip(), body=body.strip())
    db.add(msg)
    db.commit()
    db.refresh(msg)
    _save_message_files(db, msg, files, user)
    db.commit()
    db.refresh(msg)
    return msg


@router.get("/attachments/{attachment_id}/download")
def download_message_attachment(
    attachment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """دانلود فایل ضمیمه پیام — فقط فرستنده یا گیرنده همان پیام"""
    att = db.get(MessageAttachment, attachment_id)
    if not att:
        raise HTTPException(status_code=404, detail="ضمیمه یافت نشد")
    msg = _load_message(db, att.message_id)
    _require_party(msg, user)
    path = UPLOAD_DIR / f"message_{msg.id}" / att.stored_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="فایل روی دیسک یافت نشد")
    return FileResponse(path, filename=att.original_name)


@router.get("/all", response_model=list[MessageOut])
def all_messages(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """همه پیام‌های سامانه با نام فرستنده و گیرنده — نمای مدیریتی، فقط منیجر"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="دیدن همه پیام‌ها فقط برای منیجر است")
    return (
        db.query(Message)
        .options(selectinload(Message.sender), selectinload(Message.recipient), selectinload(Message.attachments))
        .order_by(Message.id.desc())
        .all()
    )


@router.get("/{message_id}", response_model=MessageOut)
def message_detail(message_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """جزئیات پیام — باز کردن توسط گیرنده، پیام را خوانده‌شده ثبت می‌کند؛
    منیجر می‌تواند هر پیام را ببیند بدون تغییر وضعیت خوانده‌شدن گیرنده"""
    msg = _load_message(db, message_id)
    _require_party(msg, user)
    if user.id == msg.recipient_id and not msg.is_read:
        msg.is_read = True
        msg.read_at = utcnow()
        db.commit()
        db.refresh(msg)
    return msg
