"""گروه‌های اولیه چرخه کار بر پایه ماتریس رده‌بندی پروژه‌ها."""
from sqlalchemy.orm import Session

from .models import StageGroup, StageGroupItem, StageUnit


PROJECT_GROUP_NAMES = (
    "حیاتی",
    "حساس",
    "مهم",
    "قابل حفاظت",
    "فاقد رده حفاظتی",
    "پروژه‌های تیپ",
)

PROJECT_STAGE_NAMES = (
    "پیش طراحی",
    "تایید اسناد طراحی",
    "امتیاز فنی",
    "طرح تفصیلی",
    "تحویل اقلام",
    "مرجع تایید تغییرات پروژه",
    "نظارت بر پروژه",
    "تحویل موقت",
    "تحویل دائم",
)


def seed_project_stage_groups(db: Session) -> tuple[int, int]:
    """گروه‌ها و واحدهای ماتریس را فقط در صورت نبودن ایجاد می‌کند؛ تنظیمات موجود حفظ می‌شوند."""
    units_by_name = {
        unit.name: unit
        for unit in db.query(StageUnit).filter(StageUnit.name.in_(PROJECT_STAGE_NAMES)).all()
    }
    created_units = 0
    for name in PROJECT_STAGE_NAMES:
        if name not in units_by_name:
            unit = StageUnit(name=name)
            db.add(unit)
            units_by_name[name] = unit
            created_units += 1
    db.flush()

    groups_by_name = {
        group.name: group
        for group in db.query(StageGroup).filter(StageGroup.name.in_(PROJECT_GROUP_NAMES)).all()
    }
    created_groups = 0
    for name in PROJECT_GROUP_NAMES:
        if name in groups_by_name:
            continue
        group = StageGroup(name=name, is_default=False)
        db.add(group)
        db.flush()
        for position, unit_name in enumerate(PROJECT_STAGE_NAMES):
            db.add(
                StageGroupItem(
                    group_id=group.id,
                    stage_key=units_by_name[unit_name].key,
                    position=position,
                )
            )
        created_groups += 1
    return created_units, created_groups
