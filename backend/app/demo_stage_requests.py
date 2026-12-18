"""درخواست‌های نمایشی فعال برای نمایش هر مرحله از ماتریس پروژه.

این seed افزایشی و idempotent است: فقط نمونه‌های غایب را اضافه می‌کند و
هیچ درخواست یا تنظیمی را که کاربر قبلاً تغییر داده، بازنویسی نمی‌کند.
"""
from datetime import timedelta

from sqlalchemy.orm import Session

from .demo_data import _log, _user
from .models import Priority, StageGroup, StageLog, StageNote, Status, WorkRequest, utcnow
from .project_stage_groups import PROJECT_STAGE_NAMES


def seed_demo_project_stage_requests(db: Session) -> int:
    """برای هر یک از ۹ واحد گروه «حساس» یک درخواست فعال و مستقل می‌سازد."""
    requester = _user(db, "requester")
    manager = _user(db, "manager")
    group = db.query(StageGroup).filter(StageGroup.name == "حساس").first()
    if not requester or not manager or not group:
        return 0

    units_by_key = {
        unit.key: unit
        for unit in db.query(__import__(
            ".models", fromlist=["StageUnit"]
        ).StageUnit).all()
    }
    ordered_units = [units_by_key.get(key) for key in group.sections]
    if (
        len(ordered_units) != len(PROJECT_STAGE_NAMES)
        or any(unit is None for unit in ordered_units)
        or [unit.name for unit in ordered_units] != PROJECT_STAGE_NAMES
    ):
        return 0

    created = 0
    base_time = utcnow() - timedelta(days=3)
    for position, unit in enumerate(ordered_units):
        title = f"دموی ارائه پارس‌فلو — مرحله {position + 1:02d} — {unit.name}"
        if db.query(WorkRequest).filter(WorkRequest.title == title).first():
            continue

        started_at = base_time + timedelta(minutes=position)
        req = WorkRequest(
            title=title,
            org_name="سازمان نمونه برای ارائه پارس‌فلو",
            description=(
                f"درخواست نمایشی برای مشاهده مرحله «{unit.name}» از ماتریس پروژه گروه حساس. "
                "این رکورد صرفاً داده آزمایشی است و برای نمایش صف، جزئیات و تاریخچه گردش کار ساخته شده است."
            ),
            priority=Priority.high,
            status=Status.initial,
            created_by=requester.id,
            stage_group_id=group.id,
            created_at=started_at,
            updated_at=started_at,
        )
        db.add(req)
        db.flush()
        _log(
            db, req, "create", Status.initial, requester,
            "ثبت درخواست آزمایشی برای نمایش گردش کار ماتریس پروژه",
            at=started_at,
        )

        first_unit = ordered_units[0]
        cursor_time = started_at + timedelta(hours=1)
        req.status = Status.custom_stage
        req.stage_unit_id = first_unit.id
        _log(
            db, req, "submit", Status.custom_stage, requester,
            "ارسال درخواست به گروه حساس و شروع گردش کار ماتریس",
            at=cursor_time, from_status=Status.initial, to_unit_id=first_unit.id,
        )

        for step in range(position):
            current_unit = ordered_units[step]
            next_unit = ordered_units[step + 1]
            cursor_time += timedelta(hours=2)
            db.add(
                StageNote(
                    request_id=req.id,
                    stage_unit_id=current_unit.id,
                    body=f"گزارش نمایشی: مرحله «{current_unit.name}» بررسی و تکمیل شد؛ درخواست آماده ارجاع است.",
                    author_id=manager.id,
                    created_at=cursor_time,
                    updated_at=cursor_time,
                )
            )
            req.stage_unit_id = next_unit.id
            _log(
                db, req, "unit", Status.custom_stage, manager,
                f"تکمیل مرحله «{current_unit.name}» و ارجاع به «{next_unit.name}»",
                at=cursor_time,
                from_status=Status.custom_stage,
                from_unit_id=current_unit.id,
                to_unit_id=next_unit.id,
            )

        req.status = Status.custom_stage
        req.stage_unit_id = unit.id
        req.updated_at = cursor_time
        created += 1

    return created
