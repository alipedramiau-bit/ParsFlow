"""دانلود ضمیمه‌ها با کنترل دسترسی"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import Attachment, Role, User

from .requests import _has_stage_access

router = APIRouter(prefix="/api/attachments", tags=["attachments"])


@router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    att = db.get(Attachment, attachment_id)
    if not att:
        raise HTTPException(status_code=404, detail="ضمیمه یافت نشد")
    req = att.request
    allowed = (
        user.role == Role.manager
        or req.created_by == user.id
        or _has_stage_access(user, req)
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="اجازه دانلود این فایل را ندارید")
    path = UPLOAD_DIR / f"request_{req.id}" / att.stored_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="فایل روی دیسک یافت نشد")
    return FileResponse(path, filename=att.original_name)
