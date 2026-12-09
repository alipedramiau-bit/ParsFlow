"""زمان‌بند پشتیبان روزانه — هر روز ساعت ۱۶ به وقت تهران (Asia/Tehran).

مرجع زمان: سرور SNTP ntp.time.ir (پورت ۱۲۳ UDP) — پیش از هر محاسبه «اکنون»، اختلاف
ساعت سیستم با سرور NTP گرفته می‌شود و لحظه اجرای بعدی با زمان درست محاسبه می‌شود؛ اگر
سرور NTP در دسترس نبود، ساعت سیستم ملاک است و پشتیبان متوقف نمی‌شود — دسترس‌ناپذیری
NTP هیچ‌وقت نباید مانع پشتیبان‌گیری شود.

حلقه پس‌زمینه از lifespan سرور اجرا می‌شود؛ اجرای دستی/کرون با
`python3 scripts/db_backup.py daily` هم همان پشتیبان را می‌گیرد."""
import asyncio
import socket
import struct
import time as time_mod
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .backup import run_daily_backup
from .config import DAILY_BACKUP_HOUR, NTP_SERVER

TEHRAN = ZoneInfo("Asia/Tehran")
NTP_DELTA = 2208988800  # ثانیه بین ۱۹۰۰ و ۱۹۷۰ — مبنای زمان NTP


def ntp_offset(server: str = NTP_SERVER, timeout: float = 2.5) -> float | None:
    """اختلاف ساعت سیستم با سرور NTP به ثانیه (فرمول ساده SNTP) — در دسترس نبودن None"""
    packet = b"\x1b" + 47 * b"\0"  # LI=0, VN=3, Mode=3 (client)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        t0 = time_mod.time()
        sock.sendto(packet, (server, 123))
        data, _ = sock.recvfrom(48)
        t3 = time_mod.time()
        if len(data) < 48:
            return None
        secs = struct.unpack("!I", data[40:44])[0] - NTP_DELTA  # transmit timestamp
        frac = struct.unpack("!I", data[44:48])[0] / 2**32
        server_now = secs + frac
        return ((server_now - t0) + (server_now - t3)) / 2
    except OSError:
        return None
    finally:
        sock.close()


def seconds_until_next_run(hour: int, tz: ZoneInfo = TEHRAN, ntp_server: str = NTP_SERVER) -> float:
    """چند ثانیه تا اجرای بعدی (ساعت hour به وقت منطقه tz)؟ — با تصحیح NTP"""
    offset = ntp_offset(ntp_server)
    if offset is not None and abs(offset) > 1:
        print(f"ساعت مرجع {ntp_server}: اختلاف ساعت سیستم {offset:+.1f} ثانیه — زمان‌بندی با زمان درست محاسبه می‌شود")
    elif offset is None:
        print(f"سرور زمان {ntp_server} در دسترس نیست — ساعت سیستم ملاک زمان‌بندی است")
    base = time_mod.time() + (offset or 0.0)
    local = datetime.fromtimestamp(base, tz)
    target = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= local:
        target += timedelta(days=1)
    delay = (target - local).total_seconds()
    print(f"پشتیبان روزانه بعدی ساعت {hour} تهران — {int(delay)} ثانیه دیگر ({target.strftime('%Y-%m-%d %H:%M')})")
    return delay


async def daily_backup_loop() -> None:
    """حلقه پس‌زمینه سرور — هر شبانه‌روز یک پشتیبان در ساعت DAILY_BACKUP_HOUR تهران"""
    while True:
        delay = await asyncio.to_thread(seconds_until_next_run, DAILY_BACKUP_HOUR)
        await asyncio.sleep(delay + 1)
        try:
            path = await asyncio.to_thread(run_daily_backup)
            if path:
                print(f"✅ پشتیبان خودکار روزانه گرفته شد: {path.name} ({path.stat().st_size // 1024} کیلوبایت)")
            else:
                print("پشتیبان روزانه: دیتابیس یافت نشد (اولین اجرا؟) — فردا تلاش می‌شود")
        except Exception as e:
            print(f"خطا در پشتیبان روزانه (فردا دوباره تلاش می‌شود): {e}")


def run_once_manual() -> Path | None:
    """اجرای دستی همان پشتیبان روزانه — برای cron جایگزین و تست"""
    return run_daily_backup()
