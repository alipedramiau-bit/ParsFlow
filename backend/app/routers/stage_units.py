"""واحدهای سفارشی مراحل — ادمین علاوه بر بخش‌های ثابت سیستم، واحدهای سازمانی دلخواه
(کارگاه، خرید، کنترل کیفیت و…) را تعریف می‌کند و در جریان هر گروه مراحل می‌گنجاند.

کلید هر واحد «unit:{id}» است؛ دسترسی کاربران به هر واحد مثل بخش‌های ثابت از مدیریت کاربران
توسط منیجر تعیین می‌شود (فهرست sections کاربر می‌تواند کلید واحد را هم داشته باشد).
حذف واحد فقط وقتی ممکن است که در هیچ گروه مراحلی استفاده نشده باشد — درخواست‌های در جریان
نباید بی‌مرحله بمانند. نام واحد قابل ویرایش است و سابقه درخواست‌ها با نام جدید دیده می‌شود."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Role, StageGroupItem, StageUnit, User
from ..schemas import StageUnitIn, StageUnitOut

router = APIRouter(prefix="/api/stage-units", tags=["stage-units"])


def _require_manager(user: User) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="مدیریت واحدهای سفارشی فقط توسط ادمین سامانه (منیجر) امکان‌پذیر است")


def _out(unit: StageUnit) -> StageUnitOut:
    return StageUnitOut(
        id=unit.id,
        name=unit.name,
        key=unit.key,
        created_at=unit.created_at,
        creator=unit.creator,
    )


def _get_unit(db: Session, unit_id: int) -> StageUnit:
    unit = db.get(StageUnit, unit_id)
    if unit is None:
        raise HTTPException(status_code=404, detail="واحد سفارشی یافت نشد")
    return unit


def _clean_name(raw: str) -> str:
    name = (raw or "").strip()
    if not (2 <= len(name) <= 60):
        raise HTTPException(status_code=400, detail="نام واحد باید ۲ تا ۶۰ نویسه باشد")
    return name


@router.get("", response_model=list[StageUnitOut])
def list_units(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """فهرست واحدهای سفارشی — برای همه کاربران؛ نوار مراحل، فرم ثبت و دسترسی‌ها به نام واحدها نیاز دارند"""
    units = db.query(StageUnit).order_by(StageUnit.id).all()
    return [_out(u) for u in units]


@router.post("", response_model=StageUnitOut, status_code=201)
def create_unit(body: StageUnitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعریف واحد سفارشی جدید توسط ادمین — نام یکتا بین واحدها"""
    _require_manager(user)
    name = _clean_name(body.name)
    if db.query(StageUnit).filter(StageUnit.name == name).first():
        raise HTTPException(status_code=400, detail="واحدی با این نام از قبل وجود دارد — نام دیگری انتخاب کنید")
    unit = StageUnit(name=name, created_by=user.id)
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return _out(unit)


@router.patch("/{unit_id}", response_model=StageUnitOut)
def rename_unit(unit_id: int, body: StageUnitIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """ویرایش نام واحد سفارشی توسط ادمین — تاریخچه درخواست‌ها با نام جدید نمایش داده می‌شود"""
    _require_manager(user)
    unit = _get_unit(db, unit_id)
    name = _clean_name(body.name)
    duplicate = db.query(StageUnit).filter(StageUnit.name == name, StageUnit.id != unit.id).first()
    if duplicate:
        raise HTTPException(status_code=400, detail="واحدی با این نام از قبل وجود دارد — نام دیگری انتخاب کنید")
    unit.name = name
    db.commit()
    db.refresh(unit)
    return _out(unit)


@router.delete("/{unit_id}", status_code=200)
def delete_unit(unit_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف واحد سفارشی توسط ادمین — واحد در حال استفاده در گروه‌های مراحل حذف نمی‌شود؛
    ابتدا باید از همه گروه‌ها کم شود (ویرایش مراحل گروه) و بعد حذف گردد"""
    _require_manager(user)
    unit = _get_unit(db, unit_id)
    usage = db.query(StageGroupItem).filter(StageGroupItem.stage_key == unit.key).count()
    if usage:
        raise HTTPException(
            status_code=400,
            detail=f"این واحد در {usage} جای گروه‌های مراحل در حال استفاده است و حذف نمی‌شود — ابتدا از مراحل گروه‌ها کمش کنید",
        )
    db.delete(unit)
    db.commit()
    return {"ok": True, "message": "واحد سفارشی حذف شد"}
