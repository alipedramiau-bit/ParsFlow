"""روتر اصلی چرخه کار: ثبت درخواست و عبور از بخش‌ها — کاربرِ هر مرحله مقصد را انتخاب می‌کند
(پیش‌فرض: مرحله بعدی؛ با to_stage می‌توان چند مرحله جلو پرید یا به مرحله قبل بازگشت)"""
import uuid
from datetime import timedelta
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from ..alarm_engine import evaluate_pause_alarms
from ..auth import get_current_user, require_sections
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import Attachment, Priority, Role, Section, StageDeadline, StageGroup, StageLog, StageOpinion, StageScore, Status, User, WorkRequest, naive_utcnow, utcnow
from ..schemas import (
    AttachmentOut,
    DeadlineNote,
    DeadlineOut,
    DeadlineSet,
    DeletedOut,
    FinanceIn,
    FinalIn,
    OpinionSet,
    RejectIn,
    RequestBrief,
    RequestOut,
    SalesIn,
    ScoreCreate,
    ScoreOut,
    StageStateSet,
    SubmitIn,
    TechnicalIn,
    WarehouseIn,
)

router = APIRouter(prefix="/api/requests", tags=["requests"])

MAX_FILE_SIZE = 20 * 1024 * 1024  # ۲۰ مگابایت

# برچسب وضعیت‌های کاری مرحله جاری — توسط کاربران همان بخش ثبت می‌شود
STAGE_STATE_LABELS = {
    "in_progress": "کار در حال انجام",
    "under_review": "کار در حالت بررسی",
    "stopped": "کار متوقف است",
}

# هر بخش عملیاتی روی درخواست‌های با کدام وضعیت اقدام می‌کند
# (بخش initial درخواست‌های خودش را می‌بیند و بخش final روی وضعیت final_approval اقدام می‌کند)
SECTION_TO_STATUS = {
    Section.sales: Status.sales,
    Section.warehouse: Status.warehouse,
    Section.technical: Status.technical,
    Section.finance: Status.finance,
    Section.final: Status.final_approval,
}

# مقصدهای مجاز چرخه کار: هر شش بخش (کلید = مقدار فیلد to_stage در API)
CYCLE_TARGETS = {Section.initial: Status.initial, **SECTION_TO_STATUS}

# نگاشت وضعیت درخواست به بخش چرخه کار — برای یافتن مهلت زمانی مرحله جاری و شروع خودکار تایمرها
STATUS_TO_SECTION = {
    Status.initial: Section.initial,
    Status.sales: Section.sales,
    Status.warehouse: Section.warehouse,
    Status.technical: Section.technical,
    Status.finance: Section.finance,
    Status.final_approval: Section.final,
}

# برچسب فارسی بخش‌ها برای متن لاگ‌های مهلت زمانی
SECTION_FA = {
    Section.initial: "درخواست اولیه",
    Section.sales: "فروش",
    Section.warehouse: "انبار",
    Section.technical: "فنی",
    Section.finance: "مالی",
    Section.final: "تائید نهایی",
}

# ترتیب گروه اصلی پیش‌فرض — جریان درخواست‌های بدون گروه اختصاصی (همان چرخه کار همیشه‌شکل)
DEFAULT_FLOW_SECTIONS = [Section.sales, Section.warehouse, Section.technical, Section.finance]


def _flow_sections(req: WorkRequest) -> list[Section]:
    """بخش‌های میانی جریان این درخواست به‌ترتیب — از گروه مراحل انتخابی در ثبت"""
    return req.group_sections


def _allowed_targets(req: WorkRequest) -> set[Status]:
    """مقصدهای مجاز جابه‌جایی برای این درخواست — ابتدا و انتهای جریان (درخواست اولیه/تائید نهایی)
    به‌همراه بخش‌های گروه مراحل خودش؛ پرش و بازگشت فقط داخل همین جریان"""
    sections = set(req.group_sections) | {Section.initial, Section.final}
    return {CYCLE_TARGETS[s] for s in sections}


def _default_next_status(req: WorkRequest, current: Section) -> Status:
    """مقصد پیش‌فرضِ تایید مرحله جاری — مرحله بعدی در گروه مراحل؛ اگر آخرین مرحله گروه باشد تائید نهایی"""
    flow = req.group_sections
    if current in flow:
        idx = flow.index(current)
        if idx + 1 < len(flow):
            return CYCLE_TARGETS[flow[idx + 1]]
    return Status.final_approval


def _resolve_target(to_stage: Section | None, current: Section, default: Status, allowed: set[Status] | None = None) -> Status:
    """تبدیل انتخاب مقصد کاربر به وضعیت — None یعنی مرحله پیش‌فرض (بعدی در گروه مراحل).

    کاربرِ هر مرحله می‌تواند درخواست را چند مرحله جلو ببرد (پرش) یا به مرحله قبل‌تر
    بازگرداند؛ تنها مقصد نامعتبر، همان مرحله فعلی است (اقدام بدون جابه‌جایی) و
    مقصد باید در گروه مراحلِ همان درخواست باشد.
    """
    if to_stage is None:
        return default
    if to_stage == current:
        raise HTTPException(
            status_code=400,
            detail="مرحله مقصد نمی‌تواند همان مرحله فعلی باشد",
        )
    target = CYCLE_TARGETS[to_stage]
    if allowed is not None and target not in allowed:
        raise HTTPException(
            status_code=400,
            detail="این مرحله در گروه مراحل این درخواست نیست — مقصد باید یکی از مراحل گروه انتخابی باشد",
        )
    return target


def _get_request(db: Session, rid: int, allow_deleted: bool = False) -> WorkRequest:
    req = db.get(WorkRequest, rid)
    if not req:
        raise HTTPException(status_code=404, detail="درخواست یافت نشد")
    if not allow_deleted and req.deleted_at is not None:
        raise HTTPException(status_code=404, detail="این درخواست حذف شده است")
    return req


def _is_owner(user: User, req: WorkRequest) -> bool:
    return req.created_by == user.id


def _has_stage_access(user: User, req: WorkRequest) -> bool:
    """آیا کاربر به‌واسطه بخش‌هایش اجازه دیدن/اقدام روی وضعیت فعلی این درخواست را دارد؟"""
    return any(
        req.status == st and user.has_section(sec)
        for sec, st in SECTION_TO_STATUS.items()
    )


def _ensure_can_view(user: User, req: WorkRequest) -> None:
    if user.role == Role.manager or _is_owner(user, req) or _has_stage_access(user, req):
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
    _start_stage_deadlines(db, req.id, to_status)


def _start_stage_deadlines(db: Session, request_id: int, to_status: Status) -> None:
    """شروع خودکار تایمر مهلت زمانیِ مرحله‌ای که درخواست تازه به آن رسیده است —
    مهلت زمانی‌های پیش‌تعریف‌شده برای مراحل آینده (is_started=False) با ورود درخواست به آن مرحله
    از همین لحظه شروع به شمارش می‌کنند؛ تایمرهای شروع‌شده دست‌نخورده می‌مانند"""
    section = STATUS_TO_SECTION.get(to_status)
    if section is None:
        return
    pending = (
        db.query(StageDeadline)
        .filter(
            StageDeadline.request_id == request_id,
            StageDeadline.stage == section,
            StageDeadline.is_started.is_(False),
        )
        .first()
    )
    if pending is None:
        return
    now = naive_utcnow()
    pending.is_started = True
    pending.start_at = now
    pending.deadline_at = now + timedelta(minutes=pending.duration_minutes)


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
    stage_group_id: int | None = Form(None),
    files: List[UploadFile] = File(default=[]),
    user: User = Depends(require_sections(Section.initial)),
    db: Session = Depends(get_db),
):
    """ثبت درخواست اولیه چرخه کار (بخش ۱: درخواست اولیه) با قابلیت ضمیمه فایل —
    stage_group_id اختیاری: انتخاب گروه مراحل جریان درخواست؛ اگر داده نشود، گروه پیش‌فرض سیستم
    («گروه اصلی» — قابل ویرایش توسط ادمین) به درخواست نسبت داده می‌شود"""
    if priority not in Priority._value2member_map_:
        raise HTTPException(status_code=400, detail="اولویت نامعتبر است")
    if stage_group_id is not None and db.get(StageGroup, stage_group_id) is None:
        raise HTTPException(status_code=400, detail="گروه مراحل انتخابی یافت نشد")
    if stage_group_id is None:
        # بدون انتخاب گروه، گروه پیش‌فرض سیستم (گروه اصلیِ ویرایش‌پذیر) ملاک جریان است —
        # درخواست‌های قدیمی‌تر (پیش از نسبت‌دادن خودکار) همچنان روی ترتیب تاریخی گروه اصلی می‌روند
        default_grp = db.query(StageGroup).filter(StageGroup.is_default.is_(True)).first()
        if default_grp is not None:
            stage_group_id = default_grp.id
    req = WorkRequest(
        title=title.strip(),
        org_name=org_name.strip(),
        description=description.strip(),
        priority=Priority(priority),
        status=Status.initial,
        stage_group_id=stage_group_id,
        created_by=user.id,
    )
    db.add(req)
    db.flush()  # تا شناسه درخواست برای شماره‌گذاری ۶ رقمی مشخص شود
    req.code = 100000 + req.id - 1  # نخستین درخواست ۱۰۰۰۰۰، بعدی‌ها پشت سر هم
    db.commit()
    db.refresh(req)
    _save_files(db, req, files, user)
    _log(db, req, "create", Status.initial, user, note="ثبت درخواست اولیه", from_status=None)
    db.commit()
    db.refresh(req)
    return req


@router.get("", response_model=list[RequestBrief])
def list_requests(
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """فهرست درخواست‌ها: منیجر همه، دیگران درخواست‌های خود + صف بخش‌هایی که به آن‌ها دسترسی دارند؛
    درخواست‌های حذف‌شده از همه فهرست‌ها کنار گذاشته می‌شوند (فقط در سطل منیجر)"""
    query = db.query(WorkRequest).options(selectinload(WorkRequest.deadlines)).filter(WorkRequest.deleted_at.is_(None)).order_by(WorkRequest.updated_at.desc())
    if user.role != Role.manager:
        conditions = [WorkRequest.created_by == user.id]
        for section, st in SECTION_TO_STATUS.items():
            if user.has_section(section):
                conditions.append(WorkRequest.status == st)
        query = query.filter(or_(*conditions))
    if status:
        if status not in Status._value2member_map_:
            raise HTTPException(status_code=400, detail="وضعیت نامعتبر است")
        query = query.filter(WorkRequest.status == Status(status))
    return query.all()


@router.get("/deleted", response_model=list[DeletedOut])
def deleted_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """سطل درخواست‌های حذف‌شده — فقط منیجر؛ با «بازیابی» درخواست به چرخه کار برمی‌گردد"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="سطل درخواست‌های حذف‌شده فقط برای منیجر است")
    return (
        db.query(WorkRequest)
        .options(selectinload(WorkRequest.deleted_by))
        .filter(WorkRequest.deleted_at.isnot(None))
        .order_by(WorkRequest.deleted_at.desc())
        .all()
    )


@router.get("/{rid}", response_model=RequestOut)
def get_request(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    _ensure_can_view(user, req)
    return req


@router.delete("/{rid}")
def delete_request(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف نرم درخواست — فقط منیجر؛ درخواست به سطل «درخواست‌های حذف‌شده» می‌رود و قابل بازیابی است"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="حذف درخواست فقط توسط منیجر امکان‌پذیر است")
    req = _get_request(db, rid, allow_deleted=True)
    if req.deleted_at is not None:
        raise HTTPException(status_code=400, detail="این درخواست قبلاً حذف شده است")
    req.deleted_at = utcnow()
    req.deleted_by_id = user.id
    db.commit()
    return {"ok": True, "message": "درخواست حذف شد — در بخش «درخواست‌های حذف‌شده» قابل بازیابی است"}


@router.post("/{rid}/restore", response_model=RequestOut)
def restore_request(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """بازیابی درخواست حذف‌شده از سطل — فقط منیجر"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="بازیابی درخواست فقط توسط منیجر امکان‌پذیر است")
    req = _get_request(db, rid, allow_deleted=True)
    if req.deleted_at is None:
        raise HTTPException(status_code=400, detail="این درخواست حذف نشده است")
    req.deleted_at = None
    req.deleted_by_id = None
    db.commit()
    db.refresh(req)
    return req


@router.post("/{rid}/attachments", response_model=list[AttachmentOut])
def upload_attachments(
    rid: int,
    files: List[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """افزودن ضمیمه به درخواست (کارشناس ثبت یا منیجر، تا وقتی چرخه جاری است)"""
    req = _get_request(db, rid)
    if user.role != Role.manager and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط کارشناس ثبت می‌تواند ضمیمه اضافه کند")
    if req.status in (Status.completed, Status.rejected):
        raise HTTPException(status_code=400, detail="چرخه کار این درخواست پایان یافته است")
    _save_files(db, req, files, user)
    db.commit()
    return req.attachments


# ---------- بخش ۱: درخواست اولیه ----------


@router.post("/{rid}/submit", response_model=RequestOut)
def submit_request(rid: int, body: SubmitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ارسال درخواست اولیه توسط کارشناس ثبت — مقصد پیش‌فرض فروش، یا بخش دیگری با to_stage"""
    req = _get_request(db, rid)
    if user.role != Role.manager and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط کارشناس ثبت می‌تواند درخواست را ارسال کند")
    if req.status != Status.initial:
        raise HTTPException(status_code=400, detail="این درخواست در وضعیت درخواست اولیه نیست")
    old = req.status
    target = _resolve_target(body.to_stage, Section.initial, CYCLE_TARGETS[_flow_sections(req)[0]], _allowed_targets(req))
    req.status = target
    _log(db, req, "submit", target, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


@router.post("/{rid}/reject", response_model=RequestOut)
def reject_request(rid: int, body: RejectIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """انصراف/رد درخواست توسط کارشناس ثبت — فقط در وضعیت درخواست اولیه"""
    req = _get_request(db, rid)
    if user.role != Role.manager and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط کارشناس ثبت می‌تواند رد کند")
    if req.status != Status.initial:
        raise HTTPException(status_code=400, detail="رد فقط در وضعیت درخواست اولیه ممکن است")
    old = req.status
    req.status = Status.rejected
    _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۲: دپارتمان فروش ----------


@router.post("/{rid}/sales", response_model=RequestOut)
def sales_action(rid: int, body: SalesIn, user: User = Depends(require_sections(Section.sales)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if req.status != Status.sales:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان فروش نیست")
    old = req.status
    if body.approve:
        req.sales_note = body.note.strip() or None
        req.status = _resolve_target(body.to_stage, Section.sales, _default_next_status(req, Section.sales), _allowed_targets(req))
        _log(db, req, "sales", req.status, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۳: دپارتمان انبار ----------


@router.post("/{rid}/warehouse", response_model=RequestOut)
def warehouse_action(rid: int, body: WarehouseIn, user: User = Depends(require_sections(Section.warehouse)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if req.status != Status.warehouse:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان انبار نیست")
    old = req.status
    if body.approve:
        req.warehouse_note = body.note.strip() or None
        req.status = _resolve_target(body.to_stage, Section.warehouse, _default_next_status(req, Section.warehouse), _allowed_targets(req))
        _log(db, req, "warehouse", req.status, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۴: دپارتمان فنی ----------


@router.post("/{rid}/technical", response_model=RequestOut)
def technical_action(rid: int, body: TechnicalIn, user: User = Depends(require_sections(Section.technical)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    if req.status != Status.technical:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان فنی نیست")
    old = req.status
    if body.approve:
        req.technical_note = body.note.strip() or None
        req.status = _resolve_target(body.to_stage, Section.technical, _default_next_status(req, Section.technical), _allowed_targets(req))
        _log(db, req, "technical", req.status, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۵: دپارتمان مالی ----------


@router.post("/{rid}/finance", response_model=RequestOut)
def finance_action(rid: int, body: FinanceIn, user: User = Depends(require_sections(Section.finance)), db: Session = Depends(get_db)):
    """تایید مالی — در صورت تایید، درخواست به مرحله مقصد (پیش‌فرض تائید نهایی) می‌رود؛
    گزینه «برآورد هزینه» از نسخه ۱٫۱۲ حذف شده است"""
    req = _get_request(db, rid)
    if req.status != Status.finance:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان مالی نیست")
    old = req.status
    req.finance_note = body.note.strip() or None
    if body.approve:
        req.status = _resolve_target(body.to_stage, Section.finance, _default_next_status(req, Section.finance), _allowed_targets(req))
        _log(db, req, "finance", req.status, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۶: تائید نهایی ----------


@router.post("/{rid}/final", response_model=RequestOut)
def final_action(rid: int, body: FinalIn, user: User = Depends(require_sections(Section.final)), db: Session = Depends(get_db)):
    """تائید نهایی چرخه کار — در صورت تایید، درخواست تکمیل‌شده می‌شود"""
    req = _get_request(db, rid)
    if req.status != Status.final_approval:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله تائید نهایی نیست")
    old = req.status
    req.final_note = body.note.strip() or None
    if body.approve:
        # بدون to_stage درخواست تکمیل می‌شود؛ با to_stage به مرحله انتخابی جریان بازمی‌گردد
        req.status = _resolve_target(body.to_stage, Section.final, Status.completed, _allowed_targets(req))
        _log(db, req, "final", req.status, user, body.note, from_status=old)
    else:
        req.status = Status.rejected
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old)
    db.commit()
    db.refresh(req)
    return req


# ---------- امتیاز کیفیت مراحل (فقط منیجر — از ۱۰۰) ----------


def _require_manager(user: User) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="امتیازدهی کیفیت فقط توسط منیجر امکان‌پذیر است")


def _scoreable_stages(req: WorkRequest) -> set[Section]:
    """مرحله‌هایی که در این درخواست روی آن‌ها کار شده — از تاریخچه جابه‌جایی‌ها (مبدأ و مقصد هر مرحله)."""
    status_to_section = {st: sec for sec, st in CYCLE_TARGETS.items()}
    stages = set()
    for lg in req.logs:
        for st in (lg.from_status, lg.to_status):
            if st in status_to_section:
                stages.add(status_to_section[st])
    return stages


@router.get("/{rid}/scores", response_model=list[ScoreOut])
def list_scores(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """امتیازهای کیفیت ثبت‌شده برای مراحل این درخواست — فقط منیجر"""
    _require_manager(user)
    req = _get_request(db, rid)
    return db.query(StageScore).filter(StageScore.request_id == req.id).order_by(StageScore.id).all()


@router.post("/{rid}/scores", response_model=ScoreOut, status_code=201)
def rate_stage(rid: int, body: ScoreCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ثبت یا به‌روزرسانی امتیاز کیفیت یک مرحله (۰ تا ۱۰۰) — فقط منیجر؛
    مرحله باید در تاریخچه درخواست کار شده باشد و امتیاز قبلی همان مرحله جایگزین می‌شود"""
    _require_manager(user)
    req = _get_request(db, rid)
    if body.stage not in _scoreable_stages(req):
        raise HTTPException(status_code=400, detail="این مرحله هنوز در این درخواست کار نشده است")
    existing = db.query(StageScore).filter(StageScore.request_id == req.id, StageScore.stage == body.stage).first()
    if existing:
        existing.score = body.score
        existing.note = body.note.strip()
        existing.rated_by = user.id
        existing.updated_at = utcnow()
        target = existing
    else:
        target = StageScore(request_id=req.id, stage=body.stage, score=body.score, note=body.note.strip(), rated_by=user.id)
        db.add(target)
    db.commit()
    db.refresh(target)
    return target


# ---------- وضعیت کاری مرحله جاری (کاربران همان بخش) ----------


@router.post("/{rid}/stage-state", response_model=RequestOut)
def set_stage_state(rid: int, body: StageStateSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ثبت شرایط کاری مرحله جاری توسط کاربران همان بخش (یا منیجر):
    در حال انجام / در حالت بررسی / متوقف + یک توضیح دلخواه برای دلیل — ثبت در تاریخچه هم انجام می‌شود"""
    req = _get_request(db, rid)
    current_section = {st: sec for sec, st in CYCLE_TARGETS.items()}.get(req.status)
    if current_section is None:
        raise HTTPException(status_code=400, detail="برای درخواست‌های تکمیل‌شده یا ردشده وضعیت مرحله ثبت نمی‌شود")
    if user.role != Role.manager and current_section not in (user.sections or []):
        raise HTTPException(status_code=403, detail="ثبت وضعیت مرحله فقط توسط کاربران همان بخش امکان‌پذیر است")
    req.stage_state = body.state
    req.stage_state_note = body.note.strip()
    req.stage_state_at = utcnow()
    req.stage_state_by_id = user.id
    note = STAGE_STATE_LABELS[body.state]
    if body.note.strip():
        note += f" — {body.note.strip()}"
    db.add(StageLog(request_id=req.id, action="stage_state", to_status=req.status, actor_id=user.id, note=note))
    db.commit()
    db.refresh(req)
    return req


# ---------- نظر کاربر درباره بخش ارجاع‌شده ----------


def _opinion_stage_section(req: WorkRequest) -> Section | None:
    """بخش مرحله جاری درخواست — نظر کاربر درباره همین ارجاع ثبت می‌شود؛
    برای درخواست‌های تکمیل‌شده/ردشده None"""
    return {st: sec for sec, st in CYCLE_TARGETS.items()}.get(req.status)


def _can_write_opinion(user: User, req: WorkRequest, section: Section) -> bool:
    """ثبت نظر: منیجر یا کاربرِ همان بخش ارجاع‌شده"""
    return user.role == Role.manager or section in (user.sections or [])


@router.post("/{rid}/opinion", response_model=RequestOut)
def set_opinion(rid: int, body: OpinionSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ثبت/ویرایش «نظر کاربر» درباره بخش ارجاع‌شده — کاربران همان بخش (یا منیجر)؛
    ثبت دوباره نظر همان مرحله، نظر قبلی را به‌روزرسانی می‌کند و در تاریخچه ثبت می‌شود"""
    req = _get_request(db, rid)
    section = _opinion_stage_section(req)
    if section is None:
        raise HTTPException(status_code=400, detail="برای درخواست‌های تکمیل‌شده یا ردشده نظر ثبت نمی‌شود")
    if not _can_write_opinion(user, req, section):
        raise HTTPException(status_code=403, detail="ثبت نظر فقط توسط کاربران همین بخش امکان‌پذیر است")
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="متن نظر نمی‌تواند خالی باشد")
    existing = db.query(StageOpinion).filter(StageOpinion.request_id == req.id, StageOpinion.stage == section).first()
    if existing:
        existing.body = text
        existing.author_id = user.id
        existing.updated_at = utcnow()
        action = "opinion_updated"
        note = f"ویرایش «نظر کاربر» مرحله «{SECTION_FA[section]}»"
    else:
        db.add(StageOpinion(request_id=req.id, stage=section, body=text, author_id=user.id))
        action = "opinion_set"
        note = f"ثبت «نظر کاربر» درباره مرحله ارجاع‌شده «{SECTION_FA[section]}»"
    db.add(StageLog(request_id=req.id, action=action, to_status=req.status, actor_id=user.id, note=f"{note}: {text}"))
    db.commit()
    db.refresh(req)
    return req


@router.delete("/{rid}/opinion", response_model=RequestOut)
def cancel_opinion(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """لغو نظر کاربر مرحله جاری — فقط نویسنده نظر یا منیجر؛ حذف در تاریخچه ثبت می‌شود"""
    req = _get_request(db, rid)
    section = _opinion_stage_section(req)
    if section is None:
        raise HTTPException(status_code=400, detail="برای درخواست‌های تکمیل‌شده یا ردشده نظر ثبت نمی‌شود")
    existing = db.query(StageOpinion).filter(StageOpinion.request_id == req.id, StageOpinion.stage == section).first()
    if existing is None:
        raise HTTPException(status_code=404, detail="برای این مرحله نظری ثبت نشده است")
    if user.role != Role.manager and existing.author_id != user.id:
        raise HTTPException(status_code=403, detail="لغو نظر فقط توسط نویسنده نظر یا منیجر امکان‌پذیر است")
    db.delete(existing)
    db.add(
        StageLog(
            request_id=req.id,
            action="opinion_removed",
            to_status=req.status,
            actor_id=user.id,
            note=f"لغو «نظر کاربر» مرحله «{SECTION_FA[section]}»",
        )
    )
    db.commit()
    db.refresh(req)
    return req


# ---------- مهلت زمانی مرحله‌ای با تایمر معکوس ----------
# منیجر برای هر مرحله مدت (روز + ساعت) تعیین می‌کند؛ تایمر مراحل آینده با ورود درخواست به آن
# مرحله خودکار شروع می‌شود و تایمر مرحله جاری بلافاصله. کاربران همان بخش (یا منیجر) می‌توانند
# تایمر را با ثبت دلیل موقتاً متوقف و دوباره ادامه دهند — مدت توقف به پایان مهلت زمانی اضافه می‌شود.


def _duration_text(days: int, hours: int) -> str:
    parts = []
    if days:
        parts.append(f"{days} روز")
    if hours:
        parts.append(f"{hours} ساعت")
    return " و ".join(parts)


def _get_deadline(db: Session, rid: int, stage: Section) -> StageDeadline:
    dl = db.query(StageDeadline).filter(StageDeadline.request_id == rid, StageDeadline.stage == stage).first()
    if dl is None:
        raise HTTPException(status_code=404, detail="برای این مرحله مهلت زمانی تعیین نشده است")
    return dl


def _require_stage_access(user: User, stage: Section) -> None:
    """توقف/ادامه تایمر: منیجر یا کاربرِ همان بخش چرخه کار"""
    if user.role != Role.manager and not user.has_section(stage):
        raise HTTPException(status_code=403, detail="توقف و ادامه تایمر فقط توسط کاربران همان بخش یا منیجر امکان‌پذیر است")


@router.get("/{rid}/deadlines", response_model=list[DeadlineOut])
def list_deadlines(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """همه مهلت زمانی‌های تعیین‌شده برای مراحل این درخواست با وضعیت لحظه‌ای تایمرها"""
    req = _get_request(db, rid)
    _ensure_can_view(user, req)
    return db.query(StageDeadline).filter(StageDeadline.request_id == req.id).order_by(StageDeadline.id).all()


@router.post("/{rid}/deadlines", response_model=DeadlineOut, status_code=201)
def set_deadline(rid: int, body: DeadlineSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعیین/ویرایش مهلت زمانی یک مرحله بر حسب روز و ساعت — فقط منیجر؛
    برای مرحله جاری تایمر بلافاصله شروع می‌شود و برای مراحل آینده با ورود درخواست به آن مرحله"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="تعیین مهلت زمانی فقط توسط منیجر امکان‌پذیر است")
    req = _get_request(db, rid)
    if body.stage not in ({Section.initial, Section.final} | set(req.group_sections)):
        raise HTTPException(status_code=400, detail="این مرحله در گروه مراحل این درخواست نیست — مهلت زمانی فقط برای مراحل جریان همین درخواست تعیین می‌شود")
    total = body.days * 1440 + body.hours * 60
    if total <= 0:
        raise HTTPException(status_code=400, detail="مدت مهلت زمانی باید بیشتر از صفر باشد (روز یا ساعت را وارد کنید)")
    now = naive_utcnow()
    # مرحله جاری یا گذشته: شمارش از الان؛ مرحله آینده: با ورود درخواست به آن مرحله شروع می‌شود
    stage_status = CYCLE_TARGETS[body.stage]
    started = req.status == stage_status or any(l.to_status == stage_status for l in req.logs)
    existing = db.query(StageDeadline).filter(StageDeadline.request_id == req.id, StageDeadline.stage == body.stage).first()
    if existing:
        dl = existing
        dl.duration_minutes = total
        dl.set_by = user.id
        dl.updated_at = now
    else:
        dl = StageDeadline(request_id=req.id, stage=body.stage, duration_minutes=total, set_by=user.id)
        db.add(dl)
    dl.is_started = started
    dl.start_at = now if started else None
    dl.deadline_at = now + timedelta(minutes=total) if started else None
    dl.is_paused = False
    dl.paused_at = None
    dl.paused_minutes = 0.0
    prefix = "ویرایش مهلت زمانی" if existing else "تعیین مهلت زمانی"
    note = f"{prefix} «{_duration_text(body.days, body.hours)}» برای مرحله «{SECTION_FA[body.stage]}»"
    if not started:
        note += " — با ورود درخواست به این مرحله شروع می‌شود"
    if body.note.strip():
        note += f" — {body.note.strip()}"
    db.add(StageLog(request_id=req.id, action="deadline_set", to_status=stage_status, actor_id=user.id, note=note))
    db.commit()
    db.refresh(dl)
    return dl


@router.post("/{rid}/deadlines/{stage}/pause", response_model=DeadlineOut)
def pause_deadline(rid: int, stage: Section, body: DeadlineNote, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """توقف موقت تایمر مهلت زمانی توسط کاربران همان بخش (یا منیجر) — ثبت دلیل الزامی است؛
    شمارش منجمد می‌شود و هنگام ادامه، مدت توقف به انتهای مهلت زمانی اضافه می‌شود"""
    req = _get_request(db, rid)
    _require_stage_access(user, stage)
    dl = _get_deadline(db, req.id, stage)
    if not dl.is_started:
        raise HTTPException(status_code=400, detail="این تایمر هنوز شروع نشده است")
    if dl.is_paused:
        raise HTTPException(status_code=400, detail="این تایمر از قبل متوقف است")
    dl.is_paused = True
    dl.paused_at = naive_utcnow()
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_paused",
            to_status=CYCLE_TARGETS[stage],
            actor_id=user.id,
            note=f"توقف موقت تایمر مرحله «{SECTION_FA[stage]}» — دلیل: {body.note.strip()}",
        )
    )
    db.commit()
    db.refresh(dl)
    return dl


@router.post("/{rid}/deadlines/{stage}/resume", response_model=DeadlineOut)
def resume_deadline(rid: int, stage: Section, body: DeadlineNote, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ادامه تایمر متوقف‌شده توسط کاربران همان بخش (یا منیجر) — ثبت دلیل الزامی است؛
    مدت توقف به لحظه هدف مهلت زمانی اضافه می‌شود و شمارش از سر می‌گیرد"""
    req = _get_request(db, rid)
    _require_stage_access(user, stage)
    dl = _get_deadline(db, req.id, stage)
    if not dl.is_started:
        raise HTTPException(status_code=400, detail="این تایمر هنوز شروع نشده است")
    if not dl.is_paused:
        raise HTTPException(status_code=400, detail="این تایمر متوقف نیست")
    now = naive_utcnow()
    elapsed = (now - dl.paused_at).total_seconds() / 60 if dl.paused_at else 0.0
    evaluate_pause_alarms(db)  # توقف تازه تمام‌شده هنوز در حالت توقف است — موتور آلارم اگر از آستانه گذشته باشد آلارم می‌دهد
    dl.deadline_at = dl.deadline_at + timedelta(minutes=elapsed)
    dl.paused_minutes = round((dl.paused_minutes or 0.0) + elapsed, 2)
    dl.is_paused = False
    dl.paused_at = None
    dl.updated_at = now
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_resumed",
            to_status=CYCLE_TARGETS[stage],
            actor_id=user.id,
            note=f"ادامه تایمر مرحله «{SECTION_FA[stage]}» پس از {round(elapsed)} دقیقه توقف — دلیل: {body.note.strip()}",
        )
    )
    db.commit()
    db.refresh(dl)
    return dl


@router.delete("/{rid}/deadlines/{stage}", status_code=200)
def remove_deadline(rid: int, stage: Section, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف مهلت زمانی یک مرحله — فقط منیجر"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="حذف مهلت زمانی فقط توسط منیجر امکان‌پذیر است")
    req = _get_request(db, rid)
    dl = _get_deadline(db, req.id, stage)
    db.delete(dl)
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_removed",
            to_status=CYCLE_TARGETS[stage],
            actor_id=user.id,
            note=f"حذف مهلت زمانی مرحله «{SECTION_FA[stage]}»",
        )
    )
    db.commit()
    return {"ok": True, "message": "مهلت زمانی این مرحله حذف شد"}
