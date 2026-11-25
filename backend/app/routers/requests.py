"""روتر اصلی چرخه کار: ثبت درخواست، ضمیمه‌ها و گذر از مراحل انبار → فنی → مالی → اجرا → دفتر"""
import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..auth import get_current_user, require_roles
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import Attachment, Priority, Role, StageLog, Status, User, WorkRequest
from ..schemas import (
    AttachmentOut,
    FinanceIn,
    OfficeIn,
    ProgressIn,
    RejectIn,
    RequestBrief,
    RequestOut,
    SubmitIn,
    TechnicalIn,
    WarehouseIn,
)

router = APIRouter(prefix="/api/requests", tags=["requests"])

MAX_FILE_SIZE = 20 * 1024 * 1024  # ۲۰ مگابایت

# هر نقش عملیاتی در کدام وضعیت اقدام می‌کند
STAGE_ROLE_TO_STATUS = {
    Role.warehouse: Status.warehouse,
    Role.technical: Status.technical,
    Role.finance: Status.finance,
    Role.executor: Status.executing,
    Role.office: Status.office_review,
}


def _get_request(db: Session, rid: int) -> WorkRequest:
    req = db.get(WorkRequest, rid)
    if not req:
        raise HTTPException(status_code=404, detail="درخواست یافت نشد")
    return req


def _is_owner(user: User, req: WorkRequest) -> bool:
    return req.created_by == user.id


def _ensure_can_view(user: User, req: WorkRequest) -> None:
    if user.role == Role.admin or _is_owner(user, req):
        return
    stage_status = STAGE_ROLE_TO_STATUS.get(user.role)
    if stage_status is not None and req.status == stage_status:
        return
    raise HTTPException(status_code=403, detail="اجازه مشاهده این درخواست را ندارید")


def _log(
    db: Session,
    req: WorkRequest,
    action: str,
    to_status: Status,
    actor: User,
    note: str = "",
    from_status: Status | None = None,
) -> None:
    db.add(
        StageLog(
            request_id=req.id,
            action=action,
            to_status=to_status,
            from_status=from_status,
            actor_id=actor.id,
            note=note or "",
        )
    )


def _save_files(db: Session, req: WorkRequest, files: List[UploadFile], user: User) -> None:
    folder = UPLOAD_DIR / f"request_{req.id}"
    folder.mkdir(parents=True, exist_ok=True)
    for f in files:
        if not f.filename:
            continue
        if f.size and f.size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=400,
                detail=f"حجم فایل «{f.filename}» بیش از ۲۰ مگابایت است",
            )
        ext = "".join(c for c in Path(f.filename).suffix.lower() if c.isalnum() or c == ".")[:10]
        stored = f"{uuid.uuid4().hex}{ext}"
        content = f.file.read()
        (folder / stored).write_bytes(content)
        db.add(
            Attachment(
                request_id=req.id,
                original_name=f.filename[-255:],
                stored_name=stored,
                size=len(content),
                uploaded_by=user.id,
            )
        )


# ---------- ثبت و مشاهده ----------


@router.post("", response_model=RequestBrief, status_code=201)
def create_request(
    title: str = Form(..., min_length=3, max_length=200),
    org_name: str = Form(..., min_length=2, max_length=200),
    description: str = Form("", max_length=5000),
    priority: str = Form("normal"),
    files: List[UploadFile] = File(default=[]),
    user: User = Depends(require_roles(Role.requester)),
    db: Session = Depends(get_db),
):
    """ثبت درخواست اولیه چرخه کار (ممکن است ناقص باشد) با قابلیت ضمیمه فایل"""
    if priority not in Priority._value2member_map_:
        raise HTTPException(status_code=400, detail="اولویت نامعتبر است")
    req = WorkRequest(
        title=title.strip(),
        org_name=org_name.strip(),
        description=description.strip(),
        priority=Priority(priority),
        status=Status.draft,
        created_by=user.id,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    _save_files(db, req, files, user)
    _log(db, req, "create", Status.draft, user, note="ثبت درخواست اولیه", from_status=None)
    db.commit()
    db.refresh(req)
    return req


@router.get("", response_model=list[RequestBrief])
def list_requests(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """فهرست درخواست‌ها بر اساس نقش: مدیر همه، درخواست‌کننده درخواست‌های خود، واحدهای عملیاتی صف کاری خود"""
    query = db.query(WorkRequest).order_by(WorkRequest.updated_at.desc())
    if user.role == Role.admin:
        pass
    elif user.role == Role.requester:
        query = query.filter(WorkRequest.created_by == user.id)
    elif user.role in STAGE_ROLE_TO_STATUS:
        query = query.filter(WorkRequest.status == STAGE_ROLE_TO_STATUS[user.role])
    else:
        raise HTTPException(status_code=403, detail="نقش نامعتبر است")
    if status:
        if status not in Status._value2member_map_:
            raise HTTPException(status_code=400, detail="وضعیت نامعتبر است")
        query = query.filter(WorkRequest.status == Status(status))
    return query.all()


@router.get("/{rid}", response_model=RequestOut)
def get_request(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    _ensure_can_view(user, req)
    return req


@router.post("/{rid}/attachments", response_model=list[AttachmentOut])
def upload_attachments(
    rid: int,
    files: List[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """افزودن ضمیمه به درخواست (درخواست‌کننده یا مدیر، تا وقتی چرخه جاری است)"""
    req = _get_request(db, rid)
    if user.role != Role.admin and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط درخواست‌کننده می‌تواند ضمیمه اضافه کند")
    if req.status in (Status.completed, Status.rejected):
        raise HTTPException(status_code=400, detail="چرخه کار این درخواست پایان یافته است")
    _save_files(db, req, files, user)
    db.commit()
    return req.attachments


# ---------- شروع چرخه: ثبت و تایید درخواست‌کننده ----------


@router.post("/{rid}/submit", response_model=RequestOut)
def submit_request(rid: int, body: SubmitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if user.role != Role.admin and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط درخواست‌کننده می‌تواند درخواست را ارسال کند")
    if req.status != Status.draft:
        raise HTTPException(status_code=400, detail="این درخواست در وضعیت فعلی قابل ارسال نیست")
    old = req.status
    req.status = Status.pending_approval
    _log(db, req, "submit", Status.pending_approval, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


@router.post("/{rid}/approve", response_model=RequestOut)
def approve_request(rid: int, body: SubmitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تایید نهایی درخواست توسط درخواست‌کننده → شروع چرخه واقعی با ارجاع به انبار"""
    req = _get_request(db, rid)
    if user.role != Role.admin and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط درخواست‌کننده می‌تواند تایید کند")
    if req.status != Status.pending_approval:
        raise HTTPException(status_code=400, detail="درخواست در وضعیت انتظار تایید نیست")
    old = req.status
    req.status = Status.warehouse
    _log(db, req, "approve", Status.warehouse, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


@router.post("/{rid}/reject", response_model=RequestOut)
def reject_request(rid: int, body: RejectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if user.role != Role.admin and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط درخواست‌کننده می‌تواند رد کند")
    if req.status != Status.pending_approval:
        raise HTTPException(status_code=400, detail="درخواست در وضعیت انتظار تایید نیست")
    old = req.status
    req.status = Status.rejected
    _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- مرحله ۱: انبار ----------


@router.post("/{rid}/warehouse", response_model=RequestOut)
def warehouse_action(rid: int, body: WarehouseIn, user: User = Depends(require_roles(Role.warehouse)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if req.status != Status.warehouse:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله انبار نیست")
    old = req.status
    if body.approve:
        req.equipment_note = body.equipment_note.strip() or None
        req.status = Status.technical
        _log(db, req, "warehouse", Status.technical, user, body.equipment_note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.equipment_note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- مرحله ۲: واحد فنی ----------


@router.post("/{rid}/technical", response_model=RequestOut)
def technical_action(rid: int, body: TechnicalIn, user: User = Depends(require_roles(Role.technical)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if req.status != Status.technical:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله واحد فنی نیست")
    old = req.status
    if body.approve:
        req.technical_note = body.note.strip() or None
        req.status = Status.finance
        _log(db, req, "technical", Status.finance, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- مرحله ۳: واحد مالی ----------


@router.post("/{rid}/finance", response_model=RequestOut)
def finance_action(rid: int, body: FinanceIn, user: User = Depends(require_roles(Role.finance)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if req.status != Status.finance:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله واحد مالی نیست")
    old = req.status
    req.estimated_cost = body.estimated_cost
    req.finance_note = body.note.strip() or None
    if body.approve:
        req.status = Status.executing
        _log(db, req, "finance", Status.executing, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- مرحله ۴: افراد مجری ----------


@router.post("/{rid}/progress", response_model=RequestOut)
def update_progress(rid: int, body: ProgressIn, user: User = Depends(require_roles(Role.executor)), db: Session = Depends(get_db)):
    """ثبت درصد پیشرفت کار توسط مجریان"""
    req = _get_request(db, rid)
    if req.status != Status.executing:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله اجرا نیست")
    req.progress_pct = body.progress_pct
    note = f"ثبت درصد پیشرفت: {body.progress_pct:g}٪" + (f" | {body.note.strip()}" if body.note.strip() else "")
    _log(db, req, "progress", Status.executing, user, note, from_status=Status.executing)
    db.commit()
    db.refresh(req)
    return req


@router.post("/{rid}/submit-final", response_model=RequestOut)
def submit_final(rid: int, body: SubmitIn, user: User = Depends(require_roles(Role.executor)), db: Session = Depends(get_db)):
    """اعلام اتمام کار توسط مجریان → ارجاع به دفتر شرکت برای سنجش تحویل نهایی"""
    req = _get_request(db, rid)
    if req.status != Status.executing:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله اجرا نیست")
    old = req.status
    req.status = Status.office_review
    _log(db, req, "final_submit", Status.office_review, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- مرحله ۵: دفتر شرکت ----------


@router.post("/{rid}/office", response_model=RequestOut)
def office_action(rid: int, body: OfficeIn, user: User = Depends(require_roles(Role.office)), db: Session = Depends(get_db)):
    """سنجش درصد پیشرفت و تحویل نهایی توسط دفتر شرکت"""
    req = _get_request(db, rid)
    if req.status != Status.office_review:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله بررسی دفتر شرکت نیست")
    old = req.status
    req.office_note = body.note.strip() or None
    if body.approve:
        req.progress_pct = body.final_progress_pct
        req.status = Status.completed
        _log(db, req, "office", Status.completed, user, body.note, from_status=old)
    else:
        req.status = Status.executing  # بازگشت به مجریان جهت رفع نقص
        _log(db, req, "office_return", Status.executing, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req
