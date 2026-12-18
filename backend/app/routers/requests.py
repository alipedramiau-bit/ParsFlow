"""روتر اصلی چرخه کار: ثبت درخواست و عبور از بخش‌ها و واحدهای سفارشی — کاربرِ هر مرحله مقصد را
انتخاب می‌کند (پیش‌فرض: مرحله بعدی؛ با to_stage می‌توان چند مرحله جلو پرید یا به مرحله قبل بازگشت).

از نسخه ۱٫۱۷ گروه مراحل می‌تواند درختی باشد: اگر گره فعلی چند فرزند داشته باشد، کاربر با
``to_stages`` می‌تواند درخواست را به‌طور همزمان و مجزا به دو یا چند فرزند بفرستد — هر مقصد
یک «شاخه» موازی مستقل می‌سازد (مدل RequestBranch) که کاربران همان بخش می‌بینند و مستقل
تایید/رد می‌کنند؛ چرخه وقتی به تائید نهایی می‌رود که همه شاخه‌ها به پایان خط خودشان رسیده باشند.

هر مرحله با کلید رشته‌ای شناخته می‌شود: مقدار بخش ثابت («initial»، «sales»، …، «final») یا
«unit:{id}» برای واحد سفارشی تعریف‌شده توسط ادمین؛ گذار، دسترسی، مهلت زمانی، نظر و امتیاز
همگی روی همین کلیدها کار می‌کنند."""
import uuid
from datetime import timedelta
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, selectinload

from ..access import effective_stage_keys, group_stage_map, user_has_stage
from ..alarm_engine import evaluate_pause_alarms
from ..auth import get_current_user, require_sections
from ..config import UPLOAD_DIR
from ..database import get_db
from ..models import (
    Attachment,
    Priority,
    RequestBranch,
    Role,
    Section,
    StageDeadline,
    StageGroup,
    StageLog,
    StageNote,
    StageOpinion,
    StageScore,
    StageUnit,
    Status,
    User,
    WorkRequest,
    naive_utcnow,
    parse_stage_key,
    unit_key,
    utcnow,
)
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
    UnitActionIn,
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

# هر بخش عملیاتی ثابت روی درخواست‌های با کدام وضعیت اقدام می‌کند
# (بخش initial درخواست‌های خودش را می‌بیند و بخش final روی وضعیت final_approval اقدام می‌کند)
SECTION_TO_STATUS = {
    Section.sales: Status.sales,
    Section.warehouse: Status.warehouse,
    Section.technical: Status.technical,
    Section.finance: Status.finance,
    Section.final: Status.final_approval,
}

# نگاشت وضعیت درخواست به بخش ثابت چرخه کار — برای شروع خودکار تایمرها و یافتن مهلت زمانی مرحله جاری
STATUS_TO_SECTION = {
    Status.initial: Section.initial,
    Status.sales: Section.sales,
    Status.warehouse: Section.warehouse,
    Status.technical: Section.technical,
    Status.finance: Section.finance,
    Status.final_approval: Section.final,
}

# کلیدهای جریان به وضعیت — کلید هر مرحله: مقدار بخش ثابت یا «unit:{id}» برای واحد سفارشی
FIXED_KEY_TO_STATUS = {
    Section.initial.value: Status.initial,
    Section.sales.value: Status.sales,
    Section.warehouse.value: Status.warehouse,
    Section.technical.value: Status.technical,
    Section.finance.value: Status.finance,
    Section.final.value: Status.final_approval,
}
STATUS_TO_KEY = {st: k for k, st in FIXED_KEY_TO_STATUS.items()}

# برچسب فارسی بخش‌های ثابت برای متن لاگ‌ها
SECTION_FA = {
    Section.initial: "درخواست اولیه",
    Section.sales: "فروش",
    Section.warehouse: "انبار",
    Section.technical: "فنی",
    Section.finance: "مالی",
    Section.final: "تائید نهایی",
}


def _stage_fa(db: Session, key: str) -> str:
    """برچسب فارسی کلید مرحله — برچسب بخش ثابت یا نام واحد سفارشی؛ برای کلید ناشناخته خود کلید"""
    sec, uid = parse_stage_key(key)
    if sec is not None:
        return SECTION_FA.get(sec, key)
    if uid is not None:
        unit = db.get(StageUnit, uid)
        return unit.name if unit is not None else "واحد سفارشی"
    return key


def _status_for_key(key: str) -> tuple[Status | None, int | None]:
    """وضعیت و شناسه واحد متناظر کلید مرحله — کلید ناشناخته (None, None) برمی‌گرداند"""
    sec, uid = parse_stage_key(key)
    if sec is not None:
        st = FIXED_KEY_TO_STATUS.get(key)
        return (st, None) if st is not None else (None, None)
    if uid is not None:
        return Status.custom_stage, uid
    return None, None


def _log_stage_key(lg: StageLog, side: str) -> str | None:
    """کلید مرحله یک سمت لاگ بر مبنای کلیدهای جریان (فاز تائید نهایی «final» است) — برای
    یافتن مهلت زمانی، نظر و امتیاز هر مرحله از تاریخچه"""
    st = getattr(lg, f"{side}_status")
    if st is None:
        return None
    if st == Status.custom_stage:
        return unit_key(getattr(lg, f"{side}_unit_id"))
    return STATUS_TO_KEY.get(st)


def _set_stage(req: WorkRequest, key: str) -> tuple[Status, int | None]:
    """نشاندن درخواست روی مرحله کلید داده‌شده — وضعیت و واحد جاری را هم‌زمان تنظیم می‌کند"""
    st, uid = _status_for_key(key)
    req.status = st
    req.stage_unit_id = uid
    return st, uid


def _allowed_keys(req: WorkRequest) -> set[str]:
    """مقصدهای مجاز جابه‌جایی برای این درخواست — ابتدا و انتهای جریان (درخواست اولیه/تائید نهایی)
    به‌همراه مراحل گروه مراحل خودش؛ پرش و بازگشت فقط داخل همین جریان"""
    return set(req.group_keys) | {Section.initial.value, Section.final.value}


def _children_map(req: WorkRequest) -> dict[str, list[str]]:
    """نقشه درخت گروه مراحل — کلید هر گره → کلیدهای فرزندانش به‌ترتیب؛ ریشه‌ها (مراحل
    بدون والد) زیر کلید «initial» می‌آیند چون بعد از درخواست اولیه می‌نشینند؛ برگ‌های
    درخت در گذارِ تایید به‌طور خودکار به «تائید نهایی» ختم می‌شوند. گروه‌های خطی
    (زنجیره‌ای مهاجرت‌شده) همان جریان قدیمی را می‌دهند و رفتار قبلی حفظ است"""
    items = sorted(req.stage_group.items, key=lambda it: it.position) if (req.stage_group is not None and req.stage_group.items) else []
    if not items:
        mapping: dict[str, list[str]] = {}
        keys = req.group_keys
        mapping["initial"] = [keys[0]] if keys else []
        for a, b in zip(keys, keys[1:]):
            mapping[a] = [b]
        return mapping
    by_id = {it.id: it for it in items}
    mapping = {"initial": []}
    for it in items:
        if it.parent_id is None:
            mapping["initial"].append(it.stage_key)
        else:
            parent = by_id.get(it.parent_id)
            if parent is not None:
                mapping.setdefault(parent.stage_key, []).append(it.stage_key)
    return mapping


# ---------- شاخه‌های موازی (جریان درختی — نسخه ۱٫۱۷) ----------


def _branch_for_stage(db: Session, req: WorkRequest, key: str) -> RequestBranch | None:
    """شاخه فعالِ روی مرحله کلید داده‌شده — اگر داده‌های قدیمی شاخه نداشتند و درخواست
    همین حالا روی آن مرحله است، شاخه به‌صورت خودکار ساخته می‌شود (شبکه ایمنی مهاجرت)"""
    branch = next((b for b in req.branches if b.is_active and b.stage_key == key), None)
    if branch is None and req.current_stage_key == key:
        branch = RequestBranch(request_id=req.id, stage_key=key, created_by=None)
        db.add(branch)
        db.flush()
        req.branches.append(branch)
    return branch


def _resolve_targets(body, req: WorkRequest, current_key: str) -> list[str]:
    """تبدیل ورودی اقدام به فهرست مقصدها — ``to_stages`` (ارسال مجزا به یک یا چند فرزندِ
    مستقیم مرحله فعلی در درخت گروه؛ بیش از یکی = انشعاب موازی) مقدم بر ``to_stage``
    (انتخاب آزاد با پرش جلو یا بازگشت عقب) و هر دو مقدم بر پیش‌فرض (تک‌فرزند؛ برگ درخت
    → تائید نهایی). گره چندفرزندی بدون انتخاب مقصد → ۴۰۰ با پیام فارسی؛ کلید ناشناخته → ۴۲۲"""
    children = _children_map(req).get(current_key, [])
    if body.to_stages:
        targets: list[str] = []
        for raw in body.to_stages:
            key = (raw or "").strip()
            st, _uid = _status_for_key(key)
            if st is None:
                raise HTTPException(status_code=422, detail="مقصد نامعتبر است — کلید مرحله شناخته‌شده نیست")
            if key == current_key:
                raise HTTPException(status_code=400, detail="مرحله مقصد نمی‌تواند همان مرحله فعلی باشد")
            if key not in children:
                raise HTTPException(
                    status_code=400,
                    detail="مقصد ارسال مجزا باید فرزند مستقیم مرحله فعلی در ساختار درختی گروه باشد — برای پرش یا بازگشت از انتخاب تکی استفاده کنید",
                )
            if key not in targets:
                targets.append(key)
        return targets
    if body.to_stage:
        return [_resolve_target(body.to_stage, current_key, None, _allowed_keys(req))]
    if len(children) == 1:
        return [children[0]]
    if len(children) == 0:
        return [Section.final.value]
    raise HTTPException(
        status_code=400,
        detail="این مرحله در ساختار درختی چند مرحله بعدی دارد — یکی یا چند مقصد ارسال را انتخاب کنید (انتخاب چند مقصد = ارسال مجزا و همزمان به هر شاخه)",
    )


def _apply_targets(
    db: Session,
    req: WorkRequest,
    branch: RequestBranch | None,
    action: str,
    targets: list[str],
    actor: User,
    note: str = "",
) -> list[str]:
    """اعمال مقصدهای محاسبه‌شده روی چرخه کار — تک‌مقصد: جابه‌جایی همان شاخه (یا شروع نخستین
    شاخه از درخواست اولیه وقتی branch=None)؛ چندمقصد: انشعاب — شاخه فعلی بسته و برای هر
    مقصد یک شاخه موازی مستقل ساخته می‌شود و وضعیت درخواست روی نخستین مقصد آینه می‌شود.
    مقصد «تائید نهایی» شاخه را تکمیل می‌کند: اگر شاخه فعال دیگری بماند چرخه روی همان
    شاخه ادامه می‌یابد و وگرنه درخواست به تائید نهایی می‌رود. هر مقصد لاگ خودش را دارد
    تا تایمر مهلت زمانی هر مرحله تازه‌وارد جداگانه شروع شود"""
    if len(targets) > 1:
        from_status, from_unit = _status_for_key(branch.stage_key) if branch is not None else (Status.initial, None)
        if branch is not None:
            branch.is_active = False  # شاخه مبدأ منشعب شد — بسته می‌شود (نه done و نه rejected)
        for i, key in enumerate(targets):
            st, uid = _status_for_key(key)
            db.add(RequestBranch(request_id=req.id, stage_key=key, created_by=actor.id))
            suffix = f" — شاخه {i + 1} از {len(targets)} (ارسال مجزا و همزمان)"
            _log(db, req, action, st, actor, f"{note}{suffix}", from_status=from_status, to_unit=uid, from_unit=from_unit)
        st0, uid0 = _status_for_key(targets[0])
        req.status, req.stage_unit_id = st0, uid0
        return targets
    key = targets[0]
    from_status, from_unit = _status_for_key(branch.stage_key) if branch is not None else (Status.initial, None)
    st, uid = _status_for_key(key)
    if key == Section.final.value:
        if branch is not None:
            branch.is_active = False
            branch.is_done = True
        remaining = [b for b in req.branches if b.is_active]
        if branch is not None and remaining:
            rst, runit = _status_for_key(remaining[0].stage_key)
            req.status, req.stage_unit_id = rst, runit
            _log(
                db,
                req,
                action,
                Status.final_approval,
                actor,
                f"{note} — تکمیل این شاخه؛ چرخه همچنان در شاخه «{_stage_fa(db, remaining[0].stage_key)}» در جریان است",
                from_status=from_status,
                to_unit=uid,
                from_unit=from_unit,
            )
        else:
            req.status = Status.final_approval
            req.stage_unit_id = None
            _log(db, req, action, Status.final_approval, actor, note, from_status=from_status, to_unit=uid, from_unit=from_unit)
        return [key]
    if branch is not None:
        branch.stage_key = key
    else:
        db.add(RequestBranch(request_id=req.id, stage_key=key, created_by=actor.id))
    _set_stage(req, key)
    _log(db, req, action, st, actor, note, from_status=from_status, to_unit=uid, from_unit=from_unit)
    return [key]


def _reject_branch(db: Session, req: WorkRequest, branch: RequestBranch, actor: User, note: str) -> None:
    """رد درخواست روی یک شاخه — شاخه بسته و ردشده می‌شود؛ اگر شاخه فعال دیگری بماند چرخه
    روی همان شاخه ادامه می‌یابد، وگرنه با وجود دست‌کم یک شاخه تکمیل‌شده درخواست در انتظار
    تائید نهایی می‌ماند و فقط وقتی هیچ شاخه تکمیل‌شده‌ای نیست کل چرخه ردشده تمام می‌شود"""
    from_status, from_unit = _status_for_key(branch.stage_key)
    branch.is_active = False
    branch.is_rejected = True
    remaining = [b for b in req.branches if b.is_active]
    if remaining:
        rst, runit = _status_for_key(remaining[0].stage_key)
        req.status, req.stage_unit_id = rst, runit
        _log(
            db,
            req,
            "reject",
            Status.rejected,
            actor,
            f"{note} — رد این شاخه؛ چرخه همچنان در شاخه «{_stage_fa(db, remaining[0].stage_key)}» ادامه دارد",
            from_status=from_status,
            from_unit=from_unit,
        )
    elif any(b.is_done for b in req.branches):
        req.status = Status.final_approval
        req.stage_unit_id = None
        _log(
            db,
            req,
            "reject",
            Status.rejected,
            actor,
            f"{note} — آخرین شاخه رد شد؛ چون شاخه دیگری تکمیل شده است، درخواست در انتظار تائید نهایی است",
            from_status=from_status,
            from_unit=from_unit,
        )
    else:
        req.status = Status.rejected
        req.stage_unit_id = None
        _log(db, req, "reject", Status.rejected, actor, note, from_status=from_status, from_unit=from_unit)


def _resolve_target(to_stage: str | None, current: str, default: str | None, allowed: set[str] | None = None) -> str | None:
    """تبدیل انتخاب مقصد کاربر به کلید مرحله — None یعنی مرحله پیش‌فرض (بعدی در گروه مراحل).

    کاربرِ هر مرحله می‌تواند درخواست را چند مرحله جلو ببرد (پرش) یا به مرحله قبل‌تر
    بازگرداند؛ تنها مقصد نامعتبر، همان مرحله فعلی است (اقدام بدون جابه‌جایی) و
    مقصد باید در گروه مراحلِ همان درخواست باشد. کلید ناشناخته → 422.
    """
    if to_stage is None:
        return default
    to_stage = to_stage.strip()
    st, _uid = _status_for_key(to_stage)
    if st is None:
        raise HTTPException(status_code=422, detail="مقصد نامعتبر است — کلید مرحله شناخته‌شده نیست")
    if to_stage == current:
        raise HTTPException(
            status_code=400,
            detail="مرحله مقصد نمی‌تواند همان مرحله فعلی باشد",
        )
    if allowed is not None and to_stage not in allowed:
        raise HTTPException(
            status_code=400,
            detail="این مرحله در گروه مراحل این درخواست نیست — مقصد باید یکی از مراحل گروه انتخابی باشد",
        )
    return to_stage


def _get_request(db: Session, rid: int, allow_deleted: bool = False) -> WorkRequest:
    req = db.get(WorkRequest, rid)
    if not req:
        raise HTTPException(status_code=404, detail="درخواست یافت نشد")
    if not allow_deleted and req.deleted_at is not None:
        raise HTTPException(status_code=404, detail="این درخواست حذف شده است")
    return req


def _is_owner(user: User, req: WorkRequest) -> bool:
    return req.created_by == user.id


def _has_stage_access(db: Session, user: User, req: WorkRequest) -> bool:
    """آیا کاربر به‌واسطه بخش‌ها/واحدهایش یا گروه‌های کاری‌اش اجازه دیدن/اقدام روی وضعیت فعلی
    این درخواست را دارد؟ دسترسی مؤثر = دسترسی مستقیم + مراحل گروه‌های کاری (نسخه ۱٫۱۴)؛
    در جریان درختی هر شاخه فعال هم شمرده می‌شود — کاربرِ هر شاخه، درخواست را می‌بیند (نسخه ۱٫۱۷)"""
    keys = set(req.active_branch_keys)
    cur = req.current_stage_key
    if cur is not None:
        keys.add(cur)
    if not keys:
        return False
    group_map = group_stage_map(db)
    return any(user_has_stage(user, k, group_map) for k in keys)


def _ensure_can_view(db: Session, user: User, req: WorkRequest) -> None:
    if user.role == Role.manager or _is_owner(user, req) or _has_stage_access(db, user, req):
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
    to_unit: int | None = None,
    from_unit: int | None = None,
) -> None:
    db.add(
        StageLog(
            request_id=req.id,
            action=action,
            to_status=to_status,
            from_status=from_status,
            to_unit_id=to_unit,
            from_unit_id=from_unit,
            actor_id=actor.id,
            note=note or "",
        )
    )
    _start_stage_deadlines(db, req.id, to_status, to_unit)


def _start_stage_deadlines(db: Session, request_id: int, to_status: Status, to_unit: int | None = None) -> None:
    """شروع خودکار تایمر مهلت زمانیِ مرحله‌ای که درخواست تازه به آن رسیده است —
    مهلت زمانی‌های پیش‌تعریف‌شده برای مراحل آینده (is_started=False) با ورود درخواست به آن مرحله
    از همین لحظه شروع به شمارش می‌کنند؛ تایمرهای شروع‌شده دست‌نخورده می‌مانند"""
    query = db.query(StageDeadline).filter(
        StageDeadline.request_id == request_id,
        StageDeadline.is_started.is_(False),
    )
    if to_status == Status.custom_stage:
        query = query.filter(StageDeadline.stage.is_(None), StageDeadline.stage_unit_id == to_unit)
    else:
        section = STATUS_TO_SECTION.get(to_status)
        if section is None:
            return
        query = query.filter(StageDeadline.stage == section, StageDeadline.stage_unit_id.is_(None))
    pending = query.first()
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
    در جریان درختی، درخواستِ در هر شاخه فعالِ یک بخش در صف همان بخش هم دیده می‌شود (نسخه ۱٫۱۷)؛
    درخواست‌های حذف‌شده از همه فهرست‌ها کنار گذاشته می‌شوند (فقط در سطل منیجر)"""
    query = db.query(WorkRequest).options(selectinload(WorkRequest.deadlines), selectinload(WorkRequest.branches)).filter(WorkRequest.deleted_at.is_(None)).order_by(WorkRequest.updated_at.desc())
    if user.role != Role.manager:
        conditions = [WorkRequest.created_by == user.id]
        for key in effective_stage_keys(user, group_stage_map(db)):
            st, uid = _status_for_key(key)
            if st is None:
                continue
            if st == Status.custom_stage:
                conditions.append(and_(WorkRequest.status == st, WorkRequest.stage_unit_id == uid))
            else:
                conditions.append(WorkRequest.status == st)
            # شاخه فعال روی همین مرحله — حتی وقتی status آینه‌ای روی شاخه دیگری است (جریان درختی)
            conditions.append(
                WorkRequest.branches.any(and_(RequestBranch.is_active.is_(True), RequestBranch.stage_key == key))
            )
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
    _ensure_can_view(db, user, req)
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
    """ارسال درخواست اولیه توسط کارشناس ثبت — مقصد پیش‌فرض ریشه‌های درخت گروه (مراحل ابتدای
    جریان)؛ با انتخاب چند فرزند (to_stages) درخواست به‌طور همزمان و مجزا به چند شاخه می‌رود
    و با to_stage می‌توان مرحله دیگری از گروه را هم انتخاب کرد"""
    req = _get_request(db, rid)
    if user.role != Role.manager and not _is_owner(user, req):
        raise HTTPException(status_code=403, detail="فقط کارشناس ثبت می‌تواند درخواست را ارسال کند")
    if req.status != Status.initial:
        raise HTTPException(status_code=400, detail="این درخواست در وضعیت درخواست اولیه نیست")
    roots = _children_map(req).get(Section.initial.value, [])
    if not roots:
        raise HTTPException(status_code=400, detail="گروه مراحل این درخواست فاقد مرحله است — ابتدا مراحل گروه را ویرایش کنید")
    targets = _resolve_targets(body, req, Section.initial.value)
    _apply_targets(db, req, None, "submit", targets, user, body.note)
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
    branch = _branch_for_stage(db, req, Section.sales.value)
    if branch is None:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان فروش نیست")
    if body.approve:
        req.sales_note = body.note.strip() or None
        targets = _resolve_targets(body, req, Section.sales.value)
        _apply_targets(db, req, branch, "sales", targets, user, body.note)
    else:
        _reject_branch(db, req, branch, user, body.note)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۳: دپارتمان انبار ----------


@router.post("/{rid}/warehouse", response_model=RequestOut)
def warehouse_action(rid: int, body: WarehouseIn, user: User = Depends(require_sections(Section.warehouse)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    branch = _branch_for_stage(db, req, Section.warehouse.value)
    if branch is None:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان انبار نیست")
    if body.approve:
        req.warehouse_note = body.note.strip() or None
        targets = _resolve_targets(body, req, Section.warehouse.value)
        _apply_targets(db, req, branch, "warehouse", targets, user, body.note)
    else:
        _reject_branch(db, req, branch, user, body.note)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۴: دپارتمان فنی ----------


@router.post("/{rid}/technical", response_model=RequestOut)
def technical_action(rid: int, body: TechnicalIn, user: User = Depends(require_sections(Section.technical)), db: Session = Depends(get_db)):
    req = _get_request(db, rid)
    branch = _branch_for_stage(db, req, Section.technical.value)
    if branch is None:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان فنی نیست")
    if body.approve:
        req.technical_note = body.note.strip() or None
        targets = _resolve_targets(body, req, Section.technical.value)
        _apply_targets(db, req, branch, "technical", targets, user, body.note)
    else:
        _reject_branch(db, req, branch, user, body.note)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۵: دپارتمان مالی ----------


@router.post("/{rid}/finance", response_model=RequestOut)
def finance_action(rid: int, body: FinanceIn, user: User = Depends(require_sections(Section.finance)), db: Session = Depends(get_db)):
    """تایید مالی — در صورت تایید، درخواست به مرحله مقصد (پیش‌فرض: تک‌فرزند گره مالی یا
    تائید نهایی) می‌رود؛ گزینه «برآورد هزینه» از نسخه ۱٫۱۲ حذف شده است"""
    req = _get_request(db, rid)
    branch = _branch_for_stage(db, req, Section.finance.value)
    if branch is None:
        raise HTTPException(status_code=400, detail="این درخواست در بخش دپارتمان مالی نیست")
    req.finance_note = body.note.strip() or None
    if body.approve:
        targets = _resolve_targets(body, req, Section.finance.value)
        _apply_targets(db, req, branch, "finance", targets, user, body.note)
    else:
        _reject_branch(db, req, branch, user, body.note)
    db.commit()
    db.refresh(req)
    return req


# ---------- بخش ۶: تائید نهایی ----------


@router.post("/{rid}/final", response_model=RequestOut)
def final_action(rid: int, body: FinalIn, user: User = Depends(require_sections(Section.final)), db: Session = Depends(get_db)):
    """تائید نهایی چرخه کار — در صورت تایید، درخواست تکمیل‌شده می‌شود (تائید نهایی تنها وقتی
    در دسترس است که همه شاخه‌ها به پایان رسیده باشند)"""
    req = _get_request(db, rid)
    if req.status != Status.final_approval:
        raise HTTPException(status_code=400, detail="این درخواست در مرحله تائید نهایی نیست")
    old = req.status
    old_unit = req.stage_unit_id
    req.final_note = body.note.strip() or None
    if body.approve:
        # بدون to_stage درخواست تکمیل می‌شود؛ با to_stage به مرحله انتخابی جریان بازمی‌گردد
        target_key = _resolve_target(body.to_stage, Section.final.value, None, _allowed_keys(req))
        if target_key is None:
            req.status = Status.completed
            req.stage_unit_id = None
            _log(db, req, "final", Status.completed, user, body.note, from_status=old, from_unit=old_unit)
        else:
            # بازگشت به جریان: شاخه‌های قبلی بسته و یک شاخه فعال تازه روی مقصد ساخته می‌شود
            db.query(RequestBranch).filter(RequestBranch.request_id == req.id).update({"is_active": False})
            target_status, target_unit = _set_stage(req, target_key)
            db.add(RequestBranch(request_id=req.id, stage_key=target_key, created_by=user.id))
            _log(db, req, "final", target_status, user, body.note, from_status=old, to_unit=target_unit, from_unit=old_unit)
    else:
        req.status = Status.rejected
        req.stage_unit_id = None
        _log(db, req, "reject", Status.rejected, user, body.note, from_status=old, from_unit=old_unit)
    db.commit()
    db.refresh(req)
    return req


# ---------- اقدام روی مرحله واحدهای سفارشی ----------


@router.post("/{rid}/unit/{unit_id}", response_model=RequestOut)
def unit_action(rid: int, unit_id: int, body: UnitActionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """اقدام روی مرحله یک واحد سفارشی توسط کاربران همان واحد (یا منیجر) — تایید با ثبت گزارش
    (معادل گزارش بخش‌های ثابت) و انتقال به مقصد، یا رد درخواست؛ در جریان درختی اقدام روی
    شاخهٔ فعال همان واحد انجام می‌شود و انتخاب چند فرزند، انشعاب موازی می‌سازد"""
    req = _get_request(db, rid)
    unit = db.get(StageUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="واحد سفارشی یافت نشد")
    branch = _branch_for_stage(db, req, unit.key)
    if branch is None:
        raise HTTPException(status_code=400, detail=f"این درخواست در مرحله واحد «{unit.name}» نیست")
    if user.role != Role.manager and not user_has_stage(user, unit.key, group_stage_map(db)):
        raise HTTPException(status_code=403, detail="اقدام روی این مرحله فقط توسط کاربران همین واحد یا منیجر امکان‌پذیر است")
    if body.approve:
        note = body.note.strip()
        if note:
            existing = db.query(StageNote).filter(StageNote.request_id == req.id, StageNote.stage_unit_id == unit_id).first()
            if existing:
                existing.body = note
                existing.author_id = user.id
                existing.updated_at = utcnow()
            else:
                db.add(StageNote(request_id=req.id, stage_unit_id=unit_id, body=note, author_id=user.id))
        targets = _resolve_targets(body, req, unit.key)
        _apply_targets(db, req, branch, "unit", targets, user, note)
    else:
        _reject_branch(db, req, branch, user, body.note)
    db.commit()
    db.refresh(req)
    return req


# ---------- امتیاز کیفیت مراحل (فقط منیجر — از ۱۰۰) ----------


def _require_manager(user: User) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="امتیازدهی کیفیت فقط توسط منیجر امکان‌پذیر است")


def _scoreable_keys(req: WorkRequest) -> set[str]:
    """مرحله‌هایی که در این درخواست روی آن‌ها کار شده — کلیدهای جریان از تاریخچه جابه‌جایی‌ها
    (مبدأ و مقصد هر لاگ؛ تائید نهایی با کلید «final»)"""
    keys = set()
    for lg in req.logs:
        for k in (_log_stage_key(lg, "from"), _log_stage_key(lg, "to")):
            if k is not None:
                keys.add(k)
    return keys


def _score_out(db: Session, s: StageScore) -> ScoreOut:
    """خروجی امتیاز با کلید رشته‌ای مرحله (بخش ثابت یا «unit:{id}»)"""
    return ScoreOut(
        id=s.id,
        stage=s.stage_key or "",
        score=s.score,
        note=s.note,
        created_at=s.created_at,
        updated_at=s.updated_at,
        rater=s.rater,
    )


def _get_stage_score(db: Session, rid: int, key: str) -> StageScore | None:
    """رکورد امتیاز یک مرحله از درخواست — جست‌وجو بر مبنای کلید (بخش ثابت یا واحد سفارشی)"""
    sec, uid = parse_stage_key(key)
    query = db.query(StageScore).filter(StageScore.request_id == rid)
    if sec is not None:
        return query.filter(StageScore.stage == sec, StageScore.stage_unit_id.is_(None)).first()
    return query.filter(StageScore.stage.is_(None), StageScore.stage_unit_id == uid).first()


@router.get("/{rid}/scores", response_model=list[ScoreOut])
def list_scores(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """امتیازهای کیفیت ثبت‌شده برای مراحل این درخواست — فقط منیجر"""
    _require_manager(user)
    req = _get_request(db, rid)
    scores = db.query(StageScore).filter(StageScore.request_id == req.id).order_by(StageScore.id).all()
    return [_score_out(db, s) for s in scores]


@router.post("/{rid}/scores", response_model=ScoreOut, status_code=201)
def rate_stage(rid: int, body: ScoreCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ثبت یا به‌روزرسانی امتیاز کیفیت یک مرحله (۰ تا ۱۰۰) — فقط منیجر؛
    مرحله باید در تاریخچه درخواست کار شده باشد و امتیاز قبلی همان مرحله جایگزین می‌شود"""
    _require_manager(user)
    req = _get_request(db, rid)
    key = body.stage.strip()
    if key not in _scoreable_keys(req):
        raise HTTPException(status_code=400, detail="این مرحله هنوز در این درخواست کار نشده است")
    sec, uid = parse_stage_key(key)
    existing = _get_stage_score(db, req.id, key)
    if existing:
        existing.score = body.score
        existing.note = body.note.strip()
        existing.rated_by = user.id
        existing.updated_at = utcnow()
        target = existing
    else:
        target = StageScore(
            request_id=req.id,
            stage=sec,
            stage_unit_id=uid,
            score=body.score,
            note=body.note.strip(),
            rated_by=user.id,
        )
        db.add(target)
    db.commit()
    db.refresh(target)
    return _score_out(db, target)


# ---------- وضعیت کاری مرحله جاری (کاربران همان بخش) ----------


@router.post("/{rid}/stage-state", response_model=RequestOut)
def set_stage_state(rid: int, body: StageStateSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ثبت شرایط کاری مرحله توسط کاربران همان بخش/واحد (یا منیجر):
    در حال انجام / در حالت بررسی / متوقف + یک توضیح برای دلیل — ثبت در تاریخچه هم انجام می‌شود؛
    در جریان چندشاخه‌ای stage اختیاری کلید مرحله مبناست (پیش‌فرض: مرحله جاری آینه‌شده)"""
    req = _get_request(db, rid)
    chosen = (body.stage or "").strip()
    if chosen:
        valid = set(req.active_branch_keys) | {req.current_stage_key}
        if chosen not in valid:
            raise HTTPException(status_code=400, detail="این درخواست روی مرحله انتخابی نیست — مرحله باید یکی از شاخه‌های فعال یا مرحله جاری باشد")
        current_key = chosen
    else:
        current_key = req.current_stage_key
    if current_key is None:
        raise HTTPException(status_code=400, detail="برای درخواست‌های تکمیل‌شده یا ردشده وضعیت مرحله ثبت نمی‌شود")
    if user.role != Role.manager and not user_has_stage(user, current_key, group_stage_map(db)):
        raise HTTPException(status_code=403, detail="ثبت وضعیت مرحله فقط توسط کاربران همان بخش/واحد امکان‌پذیر است")
    req.stage_state = body.state
    req.stage_state_note = body.note.strip()
    req.stage_state_at = utcnow()
    req.stage_state_by_id = user.id
    note = STAGE_STATE_LABELS[body.state]
    if body.note.strip():
        note += f" — {body.note.strip()}"
    if len(req.active_branch_keys) > 1:
        note += f" (شاخه «{_stage_fa(db, current_key)}»)"
    log_status, log_unit = _status_for_key(current_key)
    db.add(
        StageLog(
            request_id=req.id,
            action="stage_state",
            to_status=log_status or req.status,
            to_unit_id=log_unit if log_unit is not None else req.stage_unit_id,
            actor_id=user.id,
            note=note,
        )
    )
    db.commit()
    db.refresh(req)
    return req


# ---------- نظر کاربر درباره بخش ارجاع‌شده ----------


def _opinion_stage_key(req: WorkRequest) -> str | None:
    """کلید مرحله جاری درخواست — نظر کاربر درباره همین ارجاع ثبت می‌شود؛
    برای درخواست‌های تکمیل‌شده/ردشده None"""
    return req.current_stage_key


def _get_opinion(db: Session, rid: int, key: str) -> StageOpinion | None:
    """رکورد نظر یک مرحله از درخواست — جست‌وجو بر مبنای کلید (بخش ثابت یا واحد سفارشی)"""
    sec, uid = parse_stage_key(key)
    query = db.query(StageOpinion).filter(StageOpinion.request_id == rid)
    if sec is not None:
        return query.filter(StageOpinion.stage == sec, StageOpinion.stage_unit_id.is_(None)).first()
    return query.filter(StageOpinion.stage.is_(None), StageOpinion.stage_unit_id == uid).first()


def _can_write_opinion(db: Session, user: User, req: WorkRequest, key: str) -> bool:
    """ثبت نظر: منیجر یا کاربرِ همان بخش/واحد ارجاع‌شده — دسترسی مؤثر (مستقیم + گروه کاری)"""
    return user.role == Role.manager or user_has_stage(user, key, group_stage_map(db))


@router.post("/{rid}/opinion", response_model=RequestOut)
def set_opinion(rid: int, body: OpinionSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ثبت/ویرایش «نظر کاربر» درباره بخش/واحد ارجاع‌شده — کاربران همان مرحله (یا منیجر)؛
    ثبت دوباره نظر همان مرحله، نظر قبلی را به‌روزرسانی می‌کند و در تاریخچه ثبت می‌شود؛
    در جریان چندشاخه‌ای stage اختیاری کلید مرحله مبناست (پیش‌فرض: مرحله جاری آینه‌شده)"""
    req = _get_request(db, rid)
    chosen = (body.stage or "").strip()
    if chosen:
        valid = set(req.active_branch_keys) | {req.current_stage_key}
        if chosen not in valid:
            raise HTTPException(status_code=400, detail="این درخواست روی مرحله انتخابی نیست — مرحله باید یکی از شاخه‌های فعال یا مرحله جاری باشد")
        key = chosen
    else:
        key = _opinion_stage_key(req)
    if key is None:
        raise HTTPException(status_code=400, detail="برای درخواست‌های تکمیل‌شده یا ردشده نظر ثبت نمی‌شود")
    if not _can_write_opinion(db, user, req, key):
        raise HTTPException(status_code=403, detail="ثبت نظر فقط توسط کاربران همین بخش/واحد امکان‌پذیر است")
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="متن نظر نمی‌تواند خالی باشد")
    stage_fa = _stage_fa(db, key)
    existing = _get_opinion(db, req.id, key)
    if existing:
        existing.body = text
        existing.author_id = user.id
        existing.updated_at = utcnow()
        action = "opinion_updated"
        note = f"ویرایش «نظر کاربر» مرحله «{stage_fa}»"
    else:
        sec, uid = parse_stage_key(key)
        db.add(StageOpinion(request_id=req.id, stage=sec, stage_unit_id=uid, body=text, author_id=user.id))
        action = "opinion_set"
        note = f"ثبت «نظر کاربر» درباره مرحله ارجاع‌شده «{stage_fa}»"
    log_status, log_unit = _status_for_key(key)
    db.add(StageLog(request_id=req.id, action=action, to_status=log_status or req.status, to_unit_id=log_unit if log_unit is not None else req.stage_unit_id, actor_id=user.id, note=f"{note}: {text}"))
    db.commit()
    db.refresh(req)
    return req


@router.delete("/{rid}/opinion", response_model=RequestOut)
def cancel_opinion(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """لغو نظر کاربر مرحله جاری — فقط نویسنده نظر یا منیجر؛ حذف در تاریخچه ثبت می‌شود"""
    req = _get_request(db, rid)
    key = _opinion_stage_key(req)
    if key is None:
        raise HTTPException(status_code=400, detail="برای درخواست‌های تکمیل‌شده یا ردشده نظر ثبت نمی‌شود")
    existing = _get_opinion(db, req.id, key)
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
            to_unit_id=req.stage_unit_id,
            actor_id=user.id,
            note=f"لغو «نظر کاربر» مرحله «{_stage_fa(db, key)}»",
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


def _parse_stage_key_param(key: str) -> str:
    """اعتبارسنجی کلید مرحله در مسیر API — کلید ناشناخته خطای ۴۰۰ می‌گیرد"""
    st, _uid = _status_for_key(key)
    if st is None:
        raise HTTPException(status_code=400, detail="مرحله نامعتبر است")
    return key


def _get_deadline(db: Session, rid: int, key: str) -> StageDeadline:
    """رکورد مهلت زمانی یک مرحله از درخواست — جست‌وجو بر مبنای کلید (بخش ثابت یا واحد سفارشی)"""
    sec, uid = parse_stage_key(key)
    query = db.query(StageDeadline).filter(StageDeadline.request_id == rid)
    if sec is not None:
        dl = query.filter(StageDeadline.stage == sec, StageDeadline.stage_unit_id.is_(None)).first()
    else:
        dl = query.filter(StageDeadline.stage.is_(None), StageDeadline.stage_unit_id == uid).first()
    if dl is None:
        raise HTTPException(status_code=404, detail="برای این مرحله مهلت زمانی تعیین نشده است")
    return dl


def _require_stage_access(db: Session, user: User, key: str) -> None:
    """توقف/ادامه تایمر: منیجر یا کاربرِ همان بخش/واحد چرخه کار — دسترسی مؤثر (مستقیم + گروه کاری)"""
    if user.role != Role.manager and not user_has_stage(user, key, group_stage_map(db)):
        raise HTTPException(status_code=403, detail="توقف و ادامه تایمر فقط توسط کاربران همان بخش/واحد یا منیجر امکان‌پذیر است")


@router.get("/{rid}/deadlines", response_model=list[DeadlineOut])
def list_deadlines(rid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """همه مهلت زمانی‌های تعیین‌شده برای مراحل این درخواست با وضعیت لحظه‌ای تایمرها"""
    req = _get_request(db, rid)
    _ensure_can_view(db, user, req)
    return db.query(StageDeadline).filter(StageDeadline.request_id == req.id).order_by(StageDeadline.id).all()


@router.post("/{rid}/deadlines", response_model=DeadlineOut, status_code=201)
def set_deadline(rid: int, body: DeadlineSet, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعیین/ویرایش مهلت زمانی یک مرحله بر حسب روز و ساعت — فقط منیجر؛
    برای مرحله جاری تایمر بلافاصله شروع می‌شود و برای مراحل آینده با ورود درخواست به آن مرحله"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="تعیین مهلت زمانی فقط توسط منیجر امکان‌پذیر است")
    req = _get_request(db, rid)
    key = body.stage.strip()
    sec, uid = parse_stage_key(key)
    if sec is None and uid is None:
        raise HTTPException(status_code=400, detail="مرحله نامعتبر است")
    if key not in ({Section.initial.value, Section.final.value} | set(req.group_keys)):
        raise HTTPException(status_code=400, detail="این مرحله در گروه مراحل این درخواست نیست — مهلت زمانی فقط برای مراحل جریان همین درخواست تعیین می‌شود")
    total = body.days * 1440 + body.hours * 60
    if total <= 0:
        raise HTTPException(status_code=400, detail="مدت مهلت زمانی باید بیشتر از صفر باشد (روز یا ساعت را وارد کنید)")
    now = naive_utcnow()
    # مرحله جاری یا گذشته: شمارش از الان؛ مرحله آینده: با ورود درخواست به آن مرحله شروع می‌شود
    started = req.current_stage_key == key or any(_log_stage_key(lg, "to") == key for lg in req.logs)
    query = db.query(StageDeadline).filter(StageDeadline.request_id == req.id)
    if sec is not None:
        existing = query.filter(StageDeadline.stage == sec, StageDeadline.stage_unit_id.is_(None)).first()
    else:
        existing = query.filter(StageDeadline.stage.is_(None), StageDeadline.stage_unit_id == uid).first()
    if existing:
        dl = existing
        dl.duration_minutes = total
        dl.set_by = user.id
        dl.updated_at = now
    else:
        dl = StageDeadline(request_id=req.id, stage=sec, stage_unit_id=uid, duration_minutes=total, set_by=user.id)
        db.add(dl)
    dl.is_started = started
    dl.start_at = now if started else None
    dl.deadline_at = now + timedelta(minutes=total) if started else None
    dl.is_paused = False
    dl.paused_at = None
    dl.paused_minutes = 0.0
    stage_status, stage_unit = _status_for_key(key)
    prefix = "ویرایش مهلت زمانی" if existing else "تعیین مهلت زمانی"
    note = f"{prefix} «{_duration_text(body.days, body.hours)}» برای مرحله «{_stage_fa(db, key)}»"
    if not started:
        note += " — با ورود درخواست به این مرحله شروع می‌شود"
    if body.note.strip():
        note += f" — {body.note.strip()}"
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_set",
            to_status=stage_status,
            to_unit_id=stage_unit,
            actor_id=user.id,
            note=note,
        )
    )
    db.commit()
    db.refresh(dl)
    return dl


@router.post("/{rid}/deadlines/{stage}/pause", response_model=DeadlineOut)
def pause_deadline(rid: int, stage: str, body: DeadlineNote, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """توقف موقت تایمر مهلت زمانی توسط کاربران همان بخش/واحد (یا منیجر) — ثبت دلیل الزامی است؛
    شمارش منجمد می‌شود و هنگام ادامه، مدت توقف به انتهای مهلت زمانی اضافه می‌شود"""
    req = _get_request(db, rid)
    key = _parse_stage_key_param(stage)
    _require_stage_access(db, user, key)
    dl = _get_deadline(db, req.id, key)
    if not dl.is_started:
        raise HTTPException(status_code=400, detail="این تایمر هنوز شروع نشده است")
    if dl.is_paused:
        raise HTTPException(status_code=400, detail="این تایمر از قبل متوقف است")
    dl.is_paused = True
    dl.paused_at = naive_utcnow()
    stage_status, stage_unit = _status_for_key(key)
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_paused",
            to_status=stage_status,
            to_unit_id=stage_unit,
            actor_id=user.id,
            note=f"توقف موقت تایمر مرحله «{_stage_fa(db, key)}» — دلیل: {body.note.strip()}",
        )
    )
    db.commit()
    db.refresh(dl)
    return dl


@router.post("/{rid}/deadlines/{stage}/resume", response_model=DeadlineOut)
def resume_deadline(rid: int, stage: str, body: DeadlineNote, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ادامه تایمر متوقف‌شده توسط کاربران همان بخش/واحد (یا منیجر) — ثبت دلیل الزامی است؛
    مدت توقف به لحظه هدف مهلت زمانی اضافه می‌شود و شمارش از سر می‌گیرد"""
    req = _get_request(db, rid)
    key = _parse_stage_key_param(stage)
    _require_stage_access(db, user, key)
    dl = _get_deadline(db, req.id, key)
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
    stage_status, stage_unit = _status_for_key(key)
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_resumed",
            to_status=stage_status,
            to_unit_id=stage_unit,
            actor_id=user.id,
            note=f"ادامه تایمر مرحله «{_stage_fa(db, key)}» پس از {round(elapsed)} دقیقه توقف — دلیل: {body.note.strip()}",
        )
    )
    db.commit()
    db.refresh(dl)
    return dl


@router.delete("/{rid}/deadlines/{stage}", status_code=200)
def remove_deadline(rid: int, stage: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف مهلت زمانی یک مرحله — فقط منیجر"""
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="حذف مهلت زمانی فقط توسط منیجر امکان‌پذیر است")
    req = _get_request(db, rid)
    key = _parse_stage_key_param(stage)
    dl = _get_deadline(db, req.id, key)
    db.delete(dl)
    stage_status, stage_unit = _status_for_key(key)
    db.add(
        StageLog(
            request_id=req.id,
            action="deadline_removed",
            to_status=stage_status,
            to_unit_id=stage_unit,
            actor_id=user.id,
            note=f"حذف مهلت زمانی مرحله «{_stage_fa(db, key)}»",
        )
    )
    db.commit()
    return {"ok": True, "message": "مهلت زمانی این مرحله حذف شد"}
