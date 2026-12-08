"""گروه‌های مراحل — ادمین بخش‌های میانی چرخه کار را به‌صورت گروه نام‌دار و مرتب تعریف می‌کند.

گروه تعیین می‌کند درخواست‌هایِ آن گروه از کدام مراحل (و با چه ترتیبی) عبور کنند؛
درخواست اولیه و تائید نهایی همیشه ابتدا و انتهای جریان‌اند و جزو گروه نیستند.
«گروه اصلی» گروه پیش‌فرض سیستم است — مراحلش توسط ادمین قابل افزودن/کم‌کردن است
ولی حذف کل گروه ممکن نیست و نام آن ثابت می‌ماند.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Role, Section, StageGroup, StageGroupItem, User, WorkRequest, utcnow
from ..schemas import StageGroupIn, StageGroupOut

router = APIRouter(prefix="/api/stage-groups", tags=["stage-groups"])

# بخش‌های میانی مجاز در گروه‌ها — درخواست اولیه و تائید نهایی خودکار ابتدا و انتها هستند
MIDDLE_SECTIONS = [Section.sales, Section.warehouse, Section.technical, Section.finance]


def _require_manager(user: User) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="مدیریت گروه‌های مراحل فقط توسط ادمین سامانه (منیجر) امکان‌پذیر است")


def _out(group: StageGroup) -> StageGroupOut:
    return StageGroupOut(
        id=group.id,
        name=group.name,
        is_default=group.is_default,
        sections=[it.section.value for it in group.items],
        created_at=group.created_at,
    )


def _validate_sections(sections) -> list[Section]:
    """اعتبارسنجی بخش‌های گروه — فقط بخش‌های میانی، بدون تکرار، حداقل یک مرحله"""
    if not sections:
        raise HTTPException(status_code=400, detail="حداقل یک مرحله برای گروه مراحل لازم است")
    seen: list[Section] = []
    for s in sections:
        if s not in MIDDLE_SECTIONS:
            raise HTTPException(
                status_code=400,
                detail="درخواست اولیه و تائید نهایی همیشه ابتدا و انتهای جریان‌اند و به گروه اضافه نمی‌شوند — فقط فروش، انبار، فنی و مالی قابل انتخاب هستند",
            )
        if s in seen:
            raise HTTPException(status_code=400, detail="هر مرحله فقط یک بار در گروه می‌آید — ترتیب را با جابه‌جایی اصلاح کنید")
        seen.append(s)
    return seen


def _get_group(db: Session, group_id: int) -> StageGroup:
    grp = db.get(StageGroup, group_id)
    if grp is None:
        raise HTTPException(status_code=404, detail="گروه مراحل یافت نشد")
    return grp


@router.get("", response_model=list[StageGroupOut])
def list_groups(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """فهرست گروه‌های مراحل — برای همه کاربران (فرم ثبت درخواست و نوار مراحل لازم دارد)؛
    گروه پیش‌فرض سیستم اول نمایش داده می‌شود"""
    groups = db.query(StageGroup).order_by(StageGroup.is_default.desc(), StageGroup.id).all()
    return [_out(g) for g in groups]


@router.post("", response_model=StageGroupOut, status_code=201)
def create_group(body: StageGroupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعریف گروه مراحل جدید توسط ادمین — نام یکتا + ترتیب بخش‌های میانی"""
    _require_manager(user)
    name = body.name.strip()
    if db.query(StageGroup).filter(StageGroup.name == name).first():
        raise HTTPException(status_code=400, detail="گروهی با این نام از قبل وجود دارد — نام دیگری انتخاب کنید")
    sections = _validate_sections(body.sections)
    grp = StageGroup(name=name, is_default=False, created_by=user.id)
    db.add(grp)
    db.flush()
    for pos, sec in enumerate(sections):
        db.add(StageGroupItem(group_id=grp.id, section=sec, position=pos))
    db.commit()
    db.refresh(grp)
    return _out(grp)


@router.patch("/{group_id}", response_model=StageGroupOut)
def update_group(group_id: int, body: StageGroupIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ویرایش گروه مراحل توسط ادمین — افزودن/کم‌کردن و جابه‌جایی مراحل جریان؛
    «گروه اصلی» پیش‌فرض هم قابل ویرایش است (فقط مراحلش تغییر می‌کند و نامش ثابت می‌ماند)
    ولی حذف آن همیشه ممنوع است"""
    _require_manager(user)
    grp = _get_group(db, group_id)
    if grp.is_default:
        # گروه اصلی: فقط ترتیب و محتوای مراحل ویرایش می‌شود — نام و وضعیت پیش‌فرض ثابت می‌ماند
        name = grp.name
    else:
        name = body.name.strip()
        duplicate = db.query(StageGroup).filter(StageGroup.name == name, StageGroup.id != grp.id).first()
        if duplicate:
            raise HTTPException(status_code=400, detail="گروهی با این نام از قبل وجود دارد — نام دیگری انتخاب کنید")
    sections = _validate_sections(body.sections)
    db.query(StageGroupItem).filter(StageGroupItem.group_id == grp.id).delete()
    for pos, sec in enumerate(sections):
        db.add(StageGroupItem(group_id=grp.id, section=sec, position=pos))
    db.commit()
    db.refresh(grp)
    return _out(grp)


@router.delete("/{group_id}", status_code=200)
def delete_group(group_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف گروه مراحل توسط ادمین — گروه اصلی قابل حذف نیست و گروه در حال استفاده در درخواست‌ها حذف نمی‌شود"""
    _require_manager(user)
    grp = _get_group(db, group_id)
    if grp.is_default:
        raise HTTPException(status_code=400, detail="«گروه اصلی» پیش‌فرض سیستم قابل حذف نیست")
    in_use = db.query(WorkRequest).filter(WorkRequest.stage_group_id == grp.id).count()
    if in_use:
        raise HTTPException(
            status_code=400,
            detail=f"این گروه در {in_use} درخواست در حال استفاده است و حذف نمی‌شود — می‌توانید مراحلش را ویرایش کنید",
        )
    db.delete(grp)
    db.commit()
    return {"ok": True, "message": "گروه مراحل حذف شد"}
