"""دسترسی مؤثر کاربران — کلیدهای مرحله‌ای که کاربر واقعاً به آن‌ها دسترسی دارد.

از نسخه ۱٫۱۴ دسترسی هر کاربر از دو منبع تشکیل می‌شود:
۱) دسترسی مستقیم: فهرست ``sections`` کاربر (کلید بخش ثابت یا «unit:{id}» — برای
   درخواست اولیه، تائید نهایی و حالت‌های خاص)
۲) گروه‌های کاری: فهرست ``groups`` کاربر (شناسه گروه‌های مراحل) — کلیدهای همه
   مراحلِ هر گروه تعیین‌شده، به‌صورت زنده از تعریف گروه می‌آیند؛ یعنی وقتی ادمین
   مراحل یک گروه را ویرایش کند، دسترسی همه کاربرانِ آن گروه بلافاصله به‌روز است.

منیجر (ادمین سامانه) در همه اندپوینت‌ها از مسیر نقش عبور می‌کند و نیازی به
محاسبه دسترسی مؤثر ندارد؛ خروجی effective_sections برای منیجر همیشه خالی است.
"""
from sqlalchemy.orm import Session

from .models import StageGroupItem, User


def group_stage_map(db: Session) -> dict[int, list[str]]:
    """نقشه شناسه گروه مراحل → کلیدهای مراحل آن به‌ترتیب — یک کوئری برای همه کاربران"""
    items = db.query(StageGroupItem).order_by(StageGroupItem.group_id, StageGroupItem.position).all()
    mapping: dict[int, list[str]] = {}
    for it in items:
        mapping.setdefault(it.group_id, []).append(it.stage_key)
    return mapping


def effective_stage_keys(user: User, group_map: dict[int, list[str]]) -> list[str]:
    """کلیدهای مرحله‌ای که کاربر به آن‌ها دسترسی دارد — دسترسی مستقیم + مراحل
    گروه‌های کاری او، بدون تکرار و با حفظ ترتیب (اول مستقیم، بعد گروه‌ها)"""
    keys: list[str] = []
    seen: set[str] = set()
    for key in user.sections or []:
        if key not in seen:
            seen.add(key)
            keys.append(key)
    for gid in user.groups or []:
        for key in group_map.get(int(gid), []):
            if key not in seen:
                seen.add(key)
                keys.append(key)
    return keys


def user_has_stage(user: User, key: str, group_map: dict[int, list[str]]) -> bool:
    """آیا کاربر به این کلید مرحله (مستقیم یا از راه گروه کاری‌اش) دسترسی دارد؟"""
    if key in (user.sections or []):
        return True
    return any(key in group_map.get(int(gid), []) for gid in (user.groups or []))
