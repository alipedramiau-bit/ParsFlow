"""موتور آلارم پارس‌فلو — قواعد منیجر را بر توقف‌های کار اجرا می‌کند.

هر توقف کار (توقف موقت تایمر مهلت زمانی یک مرحله) با قواعد فعال مقایسه می‌شود؛
اگر مدت توقف از آستانه قاعده بیشتر باشد، آلارم با متن مناسب و مرتبط در باکس آلارم
گیرنده‌ها (همه کاربران یا کاربران مرتبط با آلارم — همان بخش + منیجرها) ساخته می‌شود.
ضدتکرار با dedupe_key: هر توقف حداکثر یک آلارم برای هر گیرنده — فرقی نمی‌کند صندوق
چند بار پرس‌وجو شود یا توقف هنگام ادامه هم دوباره بررسی شود.

فراخوانی‌ها:
- GET /api/alarms و GET /api/alarms/count: توقف‌های در جریان بررسی می‌شوند (ارزیابی تنبل)
- POST /requests/{rid}/deadlines/{stage}/resume: پیش از ادامه تایمر، توقف تازه تمام‌شده بررسی می‌شود
"""
from sqlalchemy.orm import Session, selectinload

from .access import effective_stage_keys, group_stage_map
from .models import Alarm, AlarmRule, Role, Section, StageDeadline, StageUnit, User, WorkRequest, naive_utcnow, parse_stage_key

SECTION_FA = {
    Section.initial: "درخواست اولیه",
    Section.sales: "فروش",
    Section.warehouse: "انبار",
    Section.technical: "فنی",
    Section.finance: "مالی",
    Section.final: "تائید نهایی",
}

SCOPE_LABELS = {"all": "همه کاربران", "related": "کاربران مرتبط"}

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_digits(text: str) -> str:
    """تبدیل ارقام لاتین متن آلارم به فارسی — هماهنگ با بقیه رابط کاربری"""
    return str(text).translate(_FA_DIGITS)


def duration_text(minutes: float) -> str:
    """متن فارسی مدت (مثل ۹۰ دقیقه / ۲ ساعت و ۳۰ دقیقه / ۱ روز و ۲ ساعت) — برای متن آلارم"""
    total = int(round(minutes))
    if total < 60:
        return fa_digits(f"{total} دقیقه")
    hours = total // 60
    rest = total % 60
    if hours < 24:
        return fa_digits(f"{hours} ساعت" + (f" و {rest} دقیقه" if rest else ""))
    days = hours // 24
    hours %= 24
    text = f"{days} روز"
    if hours:
        text += f" و {hours} ساعت"
    return fa_digits(text)


def _stage_fa(db: Session, key: str) -> str:
    """برچسب فارسی کلید مرحله — برچسب بخش ثابت یا نام واحد سفارشی"""
    sec, uid = parse_stage_key(key)
    if sec is not None:
        return SECTION_FA.get(sec, key)
    if uid is not None:
        unit = db.get(StageUnit, uid)
        return unit.name if unit is not None else "واحد سفارشی"
    return key


def _recipients_for(db: Session, rule: AlarmRule, stage_key: str) -> list[User]:
    """گیرنده‌های آلارم بر اساس دامنه قاعده — همه کاربران فعال یا کاربران مرتبط
    (بخش/واحد متوقف‌شده + منیجرها)"""
    base = db.query(User).filter(User.is_active.is_(True), User.is_deleted.is_(False))
    if rule.scope == "all":
        return base.all()
    users = base.filter(User.role == Role.manager).all()
    gmap = group_stage_map(db)
    for u in base.filter(User.role == Role.user).all():
        if stage_key in effective_stage_keys(u, gmap):  # دسترسی مؤثر: مستقیم یا از راه گروه کاری
            users.append(u)
    seen, out = set(), []
    for u in users:
        if u.id not in seen:
            seen.add(u.id)
            out.append(u)
    return out


def _build_alarm_text(db: Session, rule: AlarmRule, req: WorkRequest | None, stage_key: str, elapsed: float) -> tuple[str, str]:
    """عنوان و متن آلارم — متن خودکار مرتبط با توقف، یا قالب دلخواه منیجر با متغیرها"""
    stage_fa = _stage_fa(db, stage_key)
    threshold_fa = duration_text(rule.threshold_minutes)
    pause_fa = duration_text(elapsed)
    req_title = req.title if req else "درخواست حذف‌شده"
    req_code = req.code if req else None
    code_fa = f"{req_code:,}".replace(",", "٬") if req_code else "—"
    title = f"⏰ توقف طولانی کار — {stage_fa}"
    if rule.message_template.strip():
        body = rule.message_template.strip()
        for token, value in {
            "{stage_fa}": stage_fa,
            "{request_title}": req_title,
            "{request_code}": str(req_code or ""),
            "{pause_duration}": pause_fa,
            "{threshold}": threshold_fa,
        }.items():
            body = body.replace(token, value)
        return title, fa_digits(body)
    body = (
        f"توقف کار مرحله «{stage_fa}» در درخواست «{req_title}» (کد {code_fa}) به {pause_fa} رسید — "
        f"بیش از آستانه تعیین‌شده در قاعده «{rule.title}» ({threshold_fa}). لطفاً بررسی و رسیدگی کنید."
    )
    return title, fa_digits(body)


def evaluate_pause_alarms(db: Session) -> int:
    """بررسی همه توقف‌های در جریان در برابر قواعد فعال و ساخت آلارم‌های جدید — خروجی: تعداد ساخته‌شده"""
    rules = db.query(AlarmRule).filter(AlarmRule.is_active.is_(True)).all()
    if not rules:
        return 0
    now = naive_utcnow()
    paused = (
        db.query(StageDeadline)
        .options(selectinload(StageDeadline.request))
        .filter(StageDeadline.is_paused.is_(True))
        .all()
    )
    created = 0
    for dl in paused:
        if not dl.paused_at:
            continue
        elapsed = (now - dl.paused_at).total_seconds() / 60
        stage_key = dl.stage_key
        if stage_key is None:
            continue
        for rule in rules:
            if elapsed < rule.threshold_minutes:
                continue
            created += _fire_pause_alarm(db, rule, dl, elapsed, stage_key)
    if created:
        db.commit()
    return created


def _fire_pause_alarm(db: Session, rule: AlarmRule, dl: StageDeadline, elapsed: float, stage_key: str) -> int:
    """ساخت آلارم‌های فان‌اوت‌شده یک توقف برای گیرنده‌ها — ضدتکرار با dedupe_key"""
    sec, uid = parse_stage_key(stage_key)
    key = f"pause:{rule.id}:{dl.request_id}:{stage_key}:{dl.paused_at.isoformat(timespec='seconds') if dl.paused_at else 'na'}"
    recipients = _recipients_for(db, rule, stage_key)
    if not recipients:
        return 0
    existing = {
        uid_
        for (uid_,) in db.query(Alarm.user_id).filter(Alarm.dedupe_key == key, Alarm.user_id.in_([u.id for u in recipients])).all()
    }
    title, body = _build_alarm_text(db, rule, dl.request, stage_key, elapsed)
    n = 0
    for u in recipients:
        if u.id in existing:
            continue
        db.add(
            Alarm(
                user_id=u.id,
                rule_id=rule.id,
                request_id=dl.request_id,
                stage=sec,
                stage_unit_id=uid,
                title=title[:200],
                message=body,
                dedupe_key=key,
            )
        )
        n += 1
    return n
