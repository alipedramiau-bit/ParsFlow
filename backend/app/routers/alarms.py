"""باکس آلارم پارس‌فلو — قواعد تعریف آلارم (فقط منیجر/ادمین) و صندوق آلارم هر کاربر.

قاعده: منیجر تعیین می‌کند اگر توقف کار مرحله‌ای بیش از آستانه (روز/ساعت) طول کشید آلارم
داده شود و آلارم به همه کاربران برود یا فقط کاربران مرتبط با آلارم.
صندوق: هر کاربر فقط آلارم‌های فعال خودش را می‌بیند (آلارم‌های در حال توقف موقت نمایش
داده نمی‌شوند) و می‌تواند توقف موقت (snooze) یا حذف آلارم‌های مربوط به خود را انجام دهد.
modal_interval_minutes هر قاعده تعیین می‌کند مودال آلارم در طول نشست هر چند دقیقه/ساعت
دوباره روی صفحه کاربر بیاید (۰ = فقط در لحظه ورود).
هر پرس‌وجوی صندوق، موتور آلارم را هم اجرا می‌کند تا توقف‌های در جریان که از آستانه گذشته‌اند
بدون تاخیر آلارم بدهند."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload

from ..alarm_engine import evaluate_pause_alarms
from ..auth import get_current_user
from ..database import get_db
from ..models import Alarm, AlarmRule, Role, User, naive_utcnow
from ..schemas import AlarmOut, AlarmRuleIn, AlarmRuleOut, AlarmSnoozeIn

router = APIRouter(prefix="/api/alarms", tags=["alarms"])


def _require_manager(user: User) -> None:
    if user.role != Role.manager:
        raise HTTPException(status_code=403, detail="تعریف و مدیریت آلارم‌ها فقط توسط ادمین سامانه (منیجر) امکان‌پذیر است")


def _active_alarms(db: Session, user: User) -> list[Alarm]:
    """آلارم‌های فعال کاربر — تازه‌ترین اول؛ آلارم در حال توقف موقت فعلاً نمایش داده نمی‌شود
    و آلارم‌های حذف‌شده (حذف نرم) برای همیشه از باکس می‌روند؛ قاعده مولد هم برای بازه نمایش مودال می‌آید"""
    now = naive_utcnow()
    return (
        db.query(Alarm)
        .options(selectinload(Alarm.request), selectinload(Alarm.rule))
        .filter(
            Alarm.user_id == user.id,
            Alarm.is_deleted.is_(False),
            (Alarm.snoozed_until.is_(None)) | (Alarm.snoozed_until <= now),
        )
        .order_by(Alarm.id.desc())
        .all()
    )


def _out(alarm: Alarm) -> AlarmOut:
    """خروجی با عنوان و کد درخواست مرتبط + بازه نمایش دوباره مودال طبق قاعده مولد —
    قاعده حذف‌شده → None یعنی مودال فقط در لحظه ورود نمایش داده می‌شود"""
    o = AlarmOut.model_validate(alarm)
    if alarm.request:
        o.request_title = alarm.request.title
        o.request_code = alarm.request.code
    if alarm.rule:
        o.modal_interval_minutes = alarm.rule.modal_interval_minutes
    return o


@router.get("", response_model=list[AlarmOut])
def my_alarms(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """باکس آلارم من — اول موتور اجرا می‌شود تا توقف‌های طولانی تازه آلارم بدهند، بعد آلارم‌های فعال من"""
    evaluate_pause_alarms(db)
    return [_out(a) for a in _active_alarms(db, user)]


@router.get("/count")
def alarms_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعداد آلارم‌های فعال من — باج زنگ آلارم در نوار بالا؛ موتور هم برای آلارم‌های تازه اجرا می‌شود"""
    evaluate_pause_alarms(db)
    return {"count": len(_active_alarms(db, user))}


@router.get("/rules", response_model=list[AlarmRuleOut])
def list_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """فهرست قواعد تعریف آلارم — فقط منیجر"""
    _require_manager(user)
    return db.query(AlarmRule).order_by(AlarmRule.id.desc()).all()


@router.post("/rules", response_model=AlarmRuleOut, status_code=201)
def create_rule(body: AlarmRuleIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """تعریف گروه آلارم جدید توسط ادمین — آستانه (روز + ساعت) باید بیشتر از صفر باشد"""
    _require_manager(user)
    threshold = body.days * 1440 + body.hours * 60
    if threshold <= 0:
        raise HTTPException(status_code=400, detail="آستانه آلارم باید بیشتر از صفر باشد — حداقل یک ساعت را وارد کنید")
    rule = AlarmRule(
        title=body.title.strip(),
        threshold_minutes=threshold,
        scope=body.scope,
        message_template=body.message_template.strip(),
        is_active=body.is_active,
        modal_interval_minutes=body.interval_hours * 60 + body.interval_minutes,
        created_by=user.id,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@router.patch("/rules/{rule_id}", response_model=AlarmRuleOut)
def update_rule(
    rule_id: int,
    body: AlarmRuleIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ویرایش قاعده آلارم — عنوان، آستانه، دامنه گیرنده، متن و فعال/غیرفعال"""
    _require_manager(user)
    rule = db.get(AlarmRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="قاعده آلارم یافت نشد")
    threshold = body.days * 1440 + body.hours * 60
    if threshold <= 0:
        raise HTTPException(status_code=400, detail="آستانه آلارم باید بیشتر از صفر باشد — حداقل یک ساعت را وارد کنید")
    rule.title = body.title.strip()
    rule.threshold_minutes = threshold
    rule.scope = body.scope
    rule.message_template = body.message_template.strip()
    rule.is_active = body.is_active
    rule.modal_interval_minutes = body.interval_hours * 60 + body.interval_minutes
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", status_code=200)
def delete_rule(rule_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف قاعده آلارم — آلارم‌های قبلاً تحویل‌شده در باکس کاربران باقی می‌مانند (داده تاریخی)"""
    _require_manager(user)
    rule = db.get(AlarmRule, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="قاعده آلارم یافت نشد")
    db.delete(rule)
    db.commit()
    return {"ok": True, "message": "قاعده آلارم حذف شد — آلارم‌های قبلاً تحویل‌شده باقی می‌مانند"}


@router.post("/{alarm_id}/snooze", response_model=AlarmOut)
def snooze_alarm(
    alarm_id: int,
    body: AlarmSnoozeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """توقف موقت آلارم — فقط صاحب آلارم؛ پس از پایان مدت، آلارم خودکار فعال می‌شود"""
    alarm = db.get(Alarm, alarm_id)
    if not alarm or alarm.user_id != user.id:
        raise HTTPException(status_code=404, detail="آلارم یافت نشد — فقط آلارم‌های خودتان در دسترس هستند")
    alarm.snoozed_until = naive_utcnow().replace(microsecond=0) + timedelta(minutes=body.minutes)
    db.commit()
    db.refresh(alarm)
    return _out(alarm)


@router.delete("/{alarm_id}", status_code=200)
def delete_alarm(alarm_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """حذف آلارم — فقط آلارم‌های مربوط به خود کاربر؛ آلارم کاربران دیگر دست‌نخورده می‌ماند.
    حذف نرم است: رکورد نگه داشته می‌شود تا موتور آلارم برای همان توقف در جریان آلارم دوباره نسازد"""
    alarm = db.get(Alarm, alarm_id)
    if not alarm or alarm.user_id != user.id:
        raise HTTPException(status_code=404, detail="آلارم یافت نشد — فقط آلارم‌های خودتان قابل حذف هستند")
    alarm.is_deleted = True
    alarm.snoozed_until = None
    db.commit()
    return {"ok": True, "message": "آلارم حذف شد"}
