"""گزارش‌گیری وپارسا: خلاصه آماری چرخه کار + خروجی CSV — همیشه فقط روی درخواست‌های
در دامنه دسترسی کاربر (منیجر کل سامانه، بقیه ساخته‌های خود + صف بخش‌های مجاز)."""
import csv
import io
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Priority, Role, StageLog, Status, User, WorkRequest
from .requests import SECTION_TO_STATUS

router = APIRouter(prefix="/api/reports", tags=["reports"])

# شش وضعیت چرخه جاری — برای محاسبه توقف هر مرحله و «کندترین درخواست‌ها»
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
    Status.completed: "تائید و تکمیل‌شده",
    Status.rejected: "رد شده",
}
PRIORITY_FA = {
    Priority.low: "کم",
    Priority.normal: "معمولی",
    Priority.high: "زیاد",
    Priority.urgent: "فوری",
}


def _utcnow_naive() -> datetime:
    """زمان UTC بدون timezone — دیتابیس زمان‌ها را naive ذخیره می‌کند."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _visible_requests(user: User, db: Session) -> list[WorkRequest]:
    """همان دامنه دسترسی فهرست درخواست‌ها: منیجر همه، بقیه ساخته‌های خود + صف بخش‌های مجاز."""
    query = db.query(WorkRequest)
    if user.role != Role.manager:
        conds = [WorkRequest.created_by == user.id]
        for sec, st in SECTION_TO_STATUS.items():
            if user.has_section(sec):
                conds.append(WorkRequest.status == st)
        query = query.filter(or_(*conds))
    return query.order_by(WorkRequest.id).all()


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

    cost_completed = [r.estimated_cost for r in reqs if r.status == Status.completed and r.estimated_cost is not None]
    cost_all = [r.estimated_cost for r in reqs if r.estimated_cost is not None]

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
            if r.status in CYCLE_STATUSES:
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
        # توقف هر مرحله = فاصله ثبت تا جابه‌جایی بعدی (فقط بازه‌های بسته‌شده)
        for i, lg in enumerate(group[:-1]):
            if lg.to_status in CYCLE_STATUSES:
                dwell[lg.to_status.value].append((group[i + 1].created_at - lg.created_at).total_seconds())

    return {
        "total": len(reqs),
        "by_status": {s.value: by_status.get(s, 0) for s in Status},
        "by_priority": {p.value: by_priority.get(p, 0) for p in Priority},
        "stage_dwell": {s.value: _avg(dwell[s.value]) for s in CYCLE_STATUSES},
        "throughput": {
            a: throughput.get(a, 0)
            for a in ["create", "submit", "sales", "warehouse", "technical", "finance", "final", "reject"]
        },
        "avg_cycle_seconds": _avg(cycle_times),
        "cost": {
            "completed_total": sum(cost_completed),
            "completed_avg": _avg(cost_completed) or 0,
            "visible_total": sum(cost_all),
        },
        "recent_30d": recent,
        "slowest": sorted(stuck, key=lambda x: -x["days_stuck"])[:8],
    }


@router.get("/requests.csv")
def export_requests_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """خروجی CSV درخواست‌های قابل مشاهده — با BOM برای نمایش درست فارسی در اکسل."""
    reqs = _visible_requests(user, db)
    logs_by_req = _logs_by_request(user, db, reqs)
    now = _utcnow_naive()

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM — اکسل بدون این کاراکتر، فارسی را خراب نمایش می‌دهد
    writer = csv.writer(buf)
    writer.writerow(
        [
            "شناسه",
            "عنوان",
            "سازمان",
            "وضعیت",
            "اولویت",
            "برآورد هزینه (ریال)",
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
                r.id,
                r.title,
                r.org_name,
                STATUS_FA[r.status],
                PRIORITY_FA[r.priority],
                r.estimated_cost if r.estimated_cost is not None else "",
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
