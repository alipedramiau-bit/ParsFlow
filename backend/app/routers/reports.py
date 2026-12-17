"""گزارش‌گیری پارس‌فلو: خلاصه آماری چرخه کار + خروجی CSV — همیشه فقط روی درخواست‌های
در دامنه دسترسی کاربر (منیجر کل سامانه، بقیه ساخته‌های خود + صف بخش‌های مجاز).
تحلیل امتیازهای کیفیت مراحل فقط برای منیجر است (امتیازدهی هم فقط منیجر)."""
import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, selectinload

from ..access import effective_stage_keys, group_stage_map, user_has_stage
from ..auth import get_current_user
from ..database import get_db
from ..models import Priority, Role, Section, StageLog, StageScore, StageUnit, Status, User, WorkRequest, parse_stage_key, unit_key
from .requests import SECTION_TO_STATUS, _log_stage_key

router = APIRouter(prefix="/api/reports", tags=["reports"])

# وضعیت‌های چرخه جاری — برای محاسبه توقف هر مرحله و «کندترین درخواست‌ها»
CYCLE_STATUSES = [
    Status.initial,
    Status.sales,
    Status.warehouse,
    Status.technical,
    Status.finance,
    Status.final_approval,
]

# برچسب فارسی برای خروجی CSV (نمایش درست در اکسل)
STATUS_FA = {
    Status.initial: "درخواست اولیه",
    Status.sales: "دپارتمان فروش",
    Status.warehouse: "دپارتمان انبار",
    Status.technical: "دپارتمان فنی",
    Status.finance: "دپارتمان مالی",
    Status.final_approval: "تائید نهایی",
    Status.custom_stage: "در واحد سفارشی",
    Status.completed: "تائید و تکمیل‌شده",
    Status.rejected: "رد شده",
}
PRIORITY_FA = {
    Priority.low: "کم",
    Priority.normal: "معمولی",
    Priority.high: "زیاد",
    Priority.urgent: "فوری",
}
SECTION_FA = {
    Section.initial: "درخواست اولیه",
    Section.sales: "دپارتمان فروش",
    Section.warehouse: "دپارتمان انبار",
    Section.technical: "دپارتمان فنی",
    Section.finance: "دپارتمان مالی",
    Section.final: "تائید نهایی",
}
SCORE_STAGES = [Section.initial, Section.sales, Section.warehouse, Section.technical, Section.finance, Section.final]


def _unit_names(db: Session) -> dict[int, str]:
    """نقشه نام واحدهای سفارشی — برای برچسب‌گذاری گزارش‌ها"""
    return {u.id: u.name for u in db.query(StageUnit).all()}


def _stage_label(db: Session, key: str, unit_names: dict[int, str] | None = None) -> str:
    """برچسب فارسی کلید مرحله — بخش ثابت یا نام واحد سفارشی"""
    sec, uid = parse_stage_key(key)
    if sec is not None:
        return SECTION_FA.get(sec, key)
    if uid is not None:
        names = unit_names if unit_names is not None else _unit_names(db)
        return names.get(uid, "واحد سفارشی")
    return key


def _request_status_label(db: Session, r: WorkRequest, unit_names: dict[int, str] | None = None) -> str:
    """برچسب وضعیت درخواست — برای واحد سفارشی نام خود واحد نمایش داده می‌شود"""
    if r.status == Status.custom_stage:
        names = unit_names if unit_names is not None else _unit_names(db)
        return f"واحد «{names.get(r.stage_unit_id, 'سفارشی')}»"
    return STATUS_FA[r.status]


def _require_manager(user: User) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="گزارش امتیاز کیفیت فقط برای منیجر است")


def _utcnow_naive() -> datetime:
    """زمان UTC بدون timezone — دیتابیس زمان‌ها را naive ذخیره می‌کند."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _visible_requests(user: User, db: Session) -> list[WorkRequest]:
    """همان دامنه دسترسی فهرست درخواست‌ها: منیجر همه، بقیه ساخته‌های خود + صف بخش‌ها/واحدهای مجاز؛
    درخواست‌های حذف‌شده (سطل منیجر) از گزارش‌ها کنار گذاشته می‌شوند."""
    query = db.query(WorkRequest).options(selectinload(WorkRequest.deadlines)).filter(WorkRequest.deleted_at.is_(None))
    if user.role != Role.manager:
        conds = [WorkRequest.created_by == user.id]
        for key in effective_stage_keys(user, group_stage_map(db)):
            # کلید بخش ثابت یا واحد سفارشی → وضعیت متناظر
            sec, uid = parse_stage_key(key)
            if sec is not None:
                st = {Section.sales: Status.sales, Section.warehouse: Status.warehouse, Section.technical: Status.technical, Section.finance: Status.finance}.get(sec)
                if st is not None:
                    conds.append(WorkRequest.status == st)
            elif uid is not None:
                conds.append(and_(WorkRequest.status == Status.custom_stage, WorkRequest.stage_unit_id == uid))
        query = query.filter(or_(*conds))
    return query.order_by(WorkRequest.id).all()


@router.get("/section")
def section_report(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """گزارش باکس هر مرحله — با یک دکمه در داشبورد: درخواست‌هایی که اکنون در صف بخش/واحد کاربر
    هستند (آمده) و درخواست‌هایی که به باکس آمده و به مرحله بعد ارسال شده‌اند؛ منیجر گزارش همه
    بخش‌های ثابت و همه واحدهای سفارشی را می‌بیند"""
    unit_names = _unit_names(db)
    if user.role == Role.manager:
        keys = [Section.initial.value, Section.sales.value, Section.warehouse.value, Section.technical.value, Section.finance.value, Section.final.value]
        keys += [unit_key(u.id) for u in db.query(StageUnit).order_by(StageUnit.id).all()]
    else:
        # دسترسی مؤثر کاربر (مستقیم + مراحل گروه‌های کاری) — کلید معتبر بخش ثابت یا واحد سفارشی
        keys = [k for k in effective_stage_keys(user, group_stage_map(db)) if (lambda p: p[0] is not None or p[1] is not None)(parse_stage_key(k))]

    def mini(r: WorkRequest) -> dict:
        return {
            "id": r.id,
            "code": r.code,
            "title": r.title,
            "org_name": r.org_name,
            "status": r.status.value,
            "status_label": _request_status_label(db, r, unit_names),
            "priority": r.priority.value,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }

    out = []
    for key in keys:
        sec, uid = parse_stage_key(key)
        base = db.query(WorkRequest).filter(WorkRequest.deleted_at.is_(None))
        if sec is not None:
            st_ = Status.initial if sec == Section.initial else SECTION_TO_STATUS[sec]
            queue = base.filter(WorkRequest.status == st_).order_by(WorkRequest.updated_at.desc()).all()
            sent = (
                base.filter(WorkRequest.status != st_)
                .join(StageLog, StageLog.request_id == WorkRequest.id)
                .filter(StageLog.to_status == st_)
                .distinct()
                .order_by(WorkRequest.updated_at.desc())
                .all()
            )
        else:
            queue = (
                base.filter(WorkRequest.status == Status.custom_stage, WorkRequest.stage_unit_id == uid)
                .order_by(WorkRequest.updated_at.desc())
                .all()
            )
            sent = (
                base.filter(or_(WorkRequest.status != Status.custom_stage, WorkRequest.stage_unit_id != uid))
                .join(StageLog, StageLog.request_id == WorkRequest.id)
                .filter(StageLog.to_status == Status.custom_stage, StageLog.to_unit_id == uid)
                .distinct()
                .order_by(WorkRequest.updated_at.desc())
                .all()
            )
        out.append(
            {
                "section": key,
                "section_label": _stage_label(db, key, unit_names),
                "queue": [mini(r) for r in queue],
                "sent": [mini(r) for r in sent],
            }
        )
    return {"sections": out}


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


def _logs_by_request(user: User, db: Session, reqs: list[WorkRequest]) -> dict[int, list[StageLog]]:
    """تاریخچه همه درخواست‌های قابل مشاهده در یک کوئری — گروه‌بندی بر اساس شناسه."""
    if not reqs:
        return {}
    logs = (
        db.query(StageLog)
        .filter(StageLog.request_id.in_([r.id for r in reqs]))
        .order_by(StageLog.request_id, StageLog.id)
        .all()
    )
    grouped: dict[int, list[StageLog]] = defaultdict(list)
    for lg in logs:
        grouped[lg.request_id].append(lg)
    return grouped


@router.get("/summary")
def reports_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """خلاصه آماری چرخه کار در دامنه دسترسی کاربر — داده کارت‌ها، نمودارها و جدول کندترین‌ها."""
    reqs = _visible_requests(user, db)
    by_status = Counter(r.status for r in reqs)
    by_priority = Counter(r.priority for r in reqs)

    logs_by_req = _logs_by_request(user, db, reqs)
    now = _utcnow_naive()
    cutoff = now - timedelta(days=30)

    dwell: dict[str, list[float]] = defaultdict(list)  # وضعیت → مدت توقف (ثانیه)
    throughput: Counter = Counter()                    # تعداد اقدام ثبت‌شده هر بخش
    cycle_times: list[float] = []                      # مدت کل چرخه (ثبت → تکمیل)
    recent = {"created": 0, "completed": 0, "rejected": 0}  # روند ۳۰ روز اخیر
    stuck: list[dict] = []                             # درخواست‌های فعال با زمان توقف

    for r in reqs:
        group = logs_by_req.get(r.id, [])
        if r.created_at and r.created_at >= cutoff:
            recent["created"] += 1
        if group:
            last = group[-1]
            if r.status in CYCLE_STATUSES or r.status == Status.custom_stage:
                stuck.append(
                    {
                        "id": r.id,
                        "title": r.title,
                        "org_name": r.org_name,
                        "status": r.status.value,
                        "priority": r.priority.value,
                        "days_stuck": round((now - last.created_at).total_seconds() / 86400, 2),
                    }
                )
            if last.to_status == Status.completed:
                cycle_times.append((last.created_at - group[0].created_at).total_seconds())
                if last.created_at >= cutoff:
                    recent["completed"] += 1
        for lg in group:
            throughput[lg.action] += 1
            if lg.to_status == Status.rejected and lg.created_at >= cutoff:
                recent["rejected"] += 1
        # توقف هر مرحله = فاصله ثبت تا جابه‌جایی بعدی (فقط بازه‌های بسته‌شده) — کلید جریان هر لاگ
        for i, lg in enumerate(group[:-1]):
            key = _log_stage_key(lg, "to")
            if key is not None:
                dwell[key].append((group[i + 1].created_at - lg.created_at).total_seconds())

    return {
        "total": len(reqs),
        "by_status": {s.value: by_status.get(s, 0) for s in Status},
        "by_priority": {p.value: by_priority.get(p, 0) for p in Priority},
        "stage_dwell": {
            **{s.value: _avg(dwell[s.value]) for s in CYCLE_STATUSES},
            **{k: _avg(dwell[k]) for k in sorted(set(dwell) - {s.value for s in CYCLE_STATUSES})},
        },
        "throughput": {
            a: throughput.get(a, 0)
            for a in ["create", "submit", "sales", "warehouse", "technical", "finance", "final", "unit", "reject"]
        },
        "avg_cycle_seconds": _avg(cycle_times),
        "recent_30d": recent,
        "slowest": sorted(stuck, key=lambda x: -x["days_stuck"])[:8],
    }


@router.get("/requests.csv")
def export_requests_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """خروجی CSV درخواست‌های قابل مشاهده — با BOM برای نمایش درست فارسی در اکسل."""
    reqs = _visible_requests(user, db)
    logs_by_req = _logs_by_request(user, db, reqs)
    now = _utcnow_naive()
    unit_names = _unit_names(db)

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM — اکسل بدون این کاراکتر، فارسی را خراب نمایش می‌دهد
    writer = csv.writer(buf)
    writer.writerow(
        [
            "شماره",
            "شناسه",
            "عنوان",
            "سازمان",
            "وضعیت",
            "اولویت",
            "تاریخ ثبت",
            "آخرین تغییر",
            "روز از آخرین جابه‌جایی",
        ]
    )
    for r in reqs:
        group = logs_by_req.get(r.id, [])
        stuck_days = round((now - group[-1].created_at).total_seconds() / 86400, 1) if group else 0.0
        writer.writerow(
            [
                r.code if r.code is not None else "",
                r.id,
                r.title,
                r.org_name,
                _request_status_label(db, r, unit_names),
                PRIORITY_FA[r.priority],
                r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
                r.updated_at.strftime("%Y-%m-%d %H:%M") if r.updated_at else "",
                stuck_days,
            ]
        )

    filename = f"wparsa-report-{now:%Y%m%d}.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------- تحلیل امتیازهای کیفیت مراحل (فقط منیجر) ----------

# بازه‌های تحلیل امتیاز از ۱۰۰ — متناسب با مقیاس درصدی
SCORE_BANDS = [
    ("excellent", 90),  # عالی: ۹۰ تا ۱۰۰
    ("good", 75),       # خوب: ۷۵ تا ۸۹
    ("medium", 60),     # متوسط: ۶۰ تا ۷۴
    ("weak", 0),        # ضعیف: کمتر از ۶۰
]


def _band(score: int) -> str:
    for key, floor in SCORE_BANDS:
        if score >= floor:
            return key
    return "weak"


@router.get("/scores")
def score_analysis(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تحلیل امتیازهای کیفیت ثبت‌شده توسط منیجر — میانگین کل، به تفکیک مرحله، توزیع بازه‌ها،
    روند ۶ ماه اخیر و آخرین امتیازها؛ فقط منیجر"""
    _require_manager(user)
    scores = (
        db.query(StageScore)
        .join(WorkRequest, StageScore.request_id == WorkRequest.id)
        .filter(WorkRequest.deleted_at.is_(None))  # امتیاز درخواست‌های حذف‌شده در تحلیل نمی‌آید
        .options(selectinload(StageScore.rater), selectinload(StageScore.request))
        .order_by(StageScore.id)
        .all()
    )
    values = [s.score for s in scores]

    # مراحل امتیازخورده به‌ترتیب — بخش‌های ثابت + واحدهای سفارشی حاضر در داده
    unit_names = _unit_names(db)
    fixed_keys = [s.value for s in SCORE_STAGES]
    extra_keys = sorted({s.stage_key for s in scores if s.stage_key and s.stage_key not in fixed_keys})
    by_stage: dict[str, dict] = {}
    for key in fixed_keys + extra_keys:
        group = [s.score for s in scores if s.stage_key == key]
        by_stage[key] = {
            "label": _stage_label(db, key, unit_names),
            "count": len(group),
            "avg": _avg(group),
            "min": min(group) if group else None,
            "max": max(group) if group else None,
        }

    dist = Counter(_band(v) for v in values)
    distribution = {key: dist.get(key, 0) for key, _ in SCORE_BANDS}

    # روند ۶ ماه اخیر — میانگین و تعداد امتیاز هر ماه
    now = _utcnow_naive()
    first_of_current = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    months_back = first_of_current
    for _ in range(5):
        months_back = (months_back - timedelta(days=1)).replace(day=1)
    monthly: dict[str, list[int]] = defaultdict(list)
    for s in scores:
        if s.created_at and s.created_at >= months_back:
            monthly[s.created_at.strftime("%Y-%m")].append(s.score)
    trend = [
        {"month": m, "avg": _avg(monthly[m]), "count": len(monthly[m])}
        for m in sorted(monthly)
    ]

    recent = [
        {
            "request_id": s.request_id,
            "title": s.request.title,
            "org_name": s.request.org_name,
            "stage": s.stage_key,
            "stage_label": _stage_label(db, s.stage_key, unit_names) if s.stage_key else "—",
            "score": s.score,
            "note": s.note,
            "rater": s.rater.full_name if s.rater else "کاربر حذف‌شده",
            "date": s.updated_at.isoformat() if s.updated_at else None,
        }
        for s in sorted(scores, key=lambda x: -x.id)[:10]
    ]

    return {
        "total_scores": len(scores),
        "avg": _avg(values),
        "min": min(values) if values else None,
        "max": max(values) if values else None,
        "by_stage": by_stage,
        "distribution": distribution,
        "monthly": trend,
        "recent": recent,
    }


@router.get("/scores.csv")
def export_scores_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """خروجی CSV همه امتیازهای کیفیت برای تحلیل در اکسل — فقط منیجر؛ با BOM فارسی"""
    _require_manager(user)
    scores = (
        db.query(StageScore)
        .join(WorkRequest, StageScore.request_id == WorkRequest.id)
        .filter(WorkRequest.deleted_at.is_(None))
        .options(selectinload(StageScore.rater), selectinload(StageScore.request))
        .order_by(StageScore.request_id, StageScore.id)
        .all()
    )
    now = _utcnow_naive()
    unit_names = _unit_names(db)

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM — اکسل بدون این کاراکتر، فارسی را خراب نمایش می‌دهد
    writer = csv.writer(buf)
    writer.writerow(
        [
            "شناسه درخواست",
            "عنوان پروژه",
            "سازمان",
            "مرحله",
            "امتیاز (از ۱۰۰)",
            "توضیح منیجر",
            "امتیازدهنده",
            "تاریخ امتیاز",
        ]
    )
    for s in scores:
        writer.writerow(
            [
                s.request_id,
                s.request.title,
                s.request.org_name,
                _stage_label(db, s.stage_key, unit_names) if s.stage_key else "—",
                s.score,
                s.note,
                s.rater.full_name if s.rater else "کاربر حذف‌شده",
                s.updated_at.strftime("%Y-%m-%d %H:%M") if s.updated_at else "",
            ]
        )

    filename = f"wparsa-scores-{now:%Y%m%d}.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------- خروجی CSV به تفکیک مرحله ----------


@router.get("/stage.csv")
def export_stage_csv(stage: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """خروجی CSV درخواست‌های یک مرحله مشخص (صف همان مرحله) — منیجر همه مراحل و واحدها،
    کاربر فقط مراحل بخش‌ها/واحدهای مجاز خودش؛ درخواست‌های ساخته خود کاربر همیشه داخل دامنه می‌مانند"""
    now = _utcnow_naive()
    unit_names = _unit_names(db)
    sec, uid = parse_stage_key(stage)
    if sec is not None:
        target = {s.value: s for s in list(Status)}.get(stage)
        if target is None:
            raise HTTPException(
                status_code=400,
                detail="مرحله نامعتبر است — مراحل مجاز: initial، sales، warehouse، technical، finance، final_approval، completed، rejected یا کلید واحد سفارشی (unit:{id})",
            )
        if user.role != Role.manager:
            allowed = {st for sec_, st in SECTION_TO_STATUS.items() if user.has_section(sec_)}
            if target in SECTION_TO_STATUS.values() and target not in allowed:
                raise HTTPException(status_code=403, detail="خروجی این مرحله فقط برای بخش مربوط یا منیجر است")
        reqs = [r for r in _visible_requests(user, db) if r.status == target]
    elif uid is not None:
        unit = db.get(StageUnit, uid)
        if unit is None:
            raise HTTPException(status_code=400, detail="واحد سفارشی یافت نشد")
        if user.role != Role.manager and not user_has_stage(user, unit.key, group_stage_map(db)):
            raise HTTPException(status_code=403, detail="خروجی این مرحله فقط برای کاربران همان واحد یا منیجر است")
        reqs = [r for r in _visible_requests(user, db) if r.status == Status.custom_stage and r.stage_unit_id == uid]
        target = Status.custom_stage
        stage = unit.key  # نام فایل بر مبنای کلید واحد
    else:
        raise HTTPException(
            status_code=400,
            detail="مرحله نامعتبر است — مراحل مجاز: initial، sales، warehouse، technical، finance، final_approval، completed، rejected یا کلید واحد سفارشی (unit:{id})",
        )

    logs_by_req = _logs_by_request(user, db, reqs)

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM — اکسل بدون این کاراکتر، فارسی را خراب نمایش می‌دهد
    writer = csv.writer(buf)
    writer.writerow(
        [
            "شناسه",
            "عنوان",
            "سازمان",
            "ثبت‌کننده",
            "اولویت",
            "تاریخ ثبت",
            "روز از آخرین جابه‌جایی",
        ]
    )
    for r in reqs:
        group = logs_by_req.get(r.id, [])
        stuck_days = round((now - group[-1].created_at).total_seconds() / 86400, 1) if group else 0.0
        writer.writerow(
            [
                r.id,
                r.title,
                r.org_name,
                r.creator.full_name if r.creator else "کاربر حذف‌شده",
                PRIORITY_FA[r.priority],
                r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else "",
                stuck_days,
            ]
        )

    filename = f"wparsa-stage-{stage.replace(':', '-')}-{now:%Y%m%d}.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
