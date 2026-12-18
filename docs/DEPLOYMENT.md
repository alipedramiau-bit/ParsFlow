# راهنمای استقرار (Deployment)

پارس‌فلو دو حالت اجرا دارد: **توسعه** با دو فرآیند و **تولید (تک‌سرویسی)** با یک فرآیند. پورت مرجع بک‌اند **`8004`** و پورت سرور توسعه فرانت‌اند **`5004`** است.

## پیش‌نیازها

| نیاز | نسخه | برای |
|---|---|---|
| Python | ۳٫۱۲+ | بک‌اند |
| Node.js | ۱۸+ | بیلد فرانت‌اند (فقط برای تولید؛ روی سرور می‌توان Node را بعد از بیلد حذف کرد) |

## حالت توسعه (دو فرآیند)

```bash
# ترمینال ۱ — بک‌اند روی 8004 (کافی است main.py اجرا شود)
cd backend
pip install -r requirements.txt
python main.py                   # یا برای ری‌استارت خودکار: uvicorn app.main:app --reload --port 8004

# ترمینال ۲ — فرانت‌اند روی 5004 (هات‌ریلود)
cd frontend
npm install
npm run dev     # روی 0.0.0.0:5004 گوش می‌دهد — درخواست‌های /api به 8004 پروکسی می‌شوند
```

پروکسی در `frontend/vite.config.js` تعریف شده است؛ اگر پورت بک‌اند را عوض کردید، `target` همان‌جا را به‌روز کنید. سرور توسعه روی `0.0.0.0:5004` گوش می‌دهد تا از طریق NAT با IP عمومی قابل دسترسی باشد (فقط پورت 5004 را روی فایروال/روتر به این سرور منتقل کنید). برای دسترسی با دامنه به‌جای IP، `server.allowedHosts` را در همان فایل تنظیم کنید.

> هشدار امنیتی: سرور توسعه Vite برای ارائه به اینترنت عمومی طراحی نشده است؛ برای استفاده واقعی چندکاربره، حالت تولید تک‌سرویسی (بخش بعدی) را روی پورت 8004 از طریق NAT منتشر کنید و پورت 5004 فقط برای توسعه و نمایش درونی باز بماند.

## حالت تولید (تک‌سرویسی — یک فرآیند، یک پورت)

اگر پوشه `frontend/dist` وجود داشته باشد، همان سرور FastAPI آن را روی `/` سرو می‌کند و کل برنامه با **یک فرآیند روی پورت `8004`** بالا می‌آید:

```bash
cd frontend && npm run build        # خروجی: frontend/dist
cd ../backend
python main.py                      # معادل: uvicorn app.main:app --host 0.0.0.0 --port 8004
```

سپس همه‌چیز از `http://localhost:8004` سرو می‌شود: صفحه ورود (React)، مسیرهای `/api/*` و Swagger در `/docs`. در اولین اجرا، دیتابیس SQLite، کاربران نمونه (منیجر: `manager / WparsA` + حساب‌های هر بخش) و **۸ درخواست نمونه** — یک رکورد در هر وضعیت چرخه کار — ساخته می‌شوند؛ در استقرار واقعی بخش seeding را حذف کنید (ببینید `SECURITY.md`).

> **نکته ارتقا از نسخه ۱٫۰ به ۱٫۱ (شکننده):** ساختار دیتابیس تغییر کرده است (بخش‌ها و سیستم منیجر جایگزین نقش‌های ثابت شد). فایل `backend/wparsa.db` قدیمی را حذف کنید تا در اجرای بعدی با ساختار جدید ساخته شود — داده‌های نسخه قبل قابل انتقال خودکار نیستند. اگر فراموش کنید، سرور در اجرای اول با پیام فارسی روشن توقف می‌شود و همان دستور را پیشنهاد می‌دهد (از نسخه ۱٫۱٫۱).

> نکته: بیلد تازه فرانت‌اند فقط زمانی لازم است که کد `frontend/src` تغییر کرده باشد؛ تغییرات پایتون با ری‌استارت فرآیند اعمال می‌شوند.

## متغیرهای محیطی

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `WPARSA_SECRET` | `wparsa-dev-secret-change-in-production` | کلید امضای JWT — **در تولید حتماً مقدار تصادفی قوی** |
| `WPARSA_DB` | `sqlite:///backend/wparsa.db` | رشته اتصال SQLAlchemy (مثلاً PostgreSQL) |
| `WPARSA_UPLOADS` | `backend/uploads` | مسیر ذخیره ضمیمه‌ها (باید ماندگار و بکاپ‌خور باشد) |
| `WPARSA_TOKEN_MINUTES` | `720` | مدت اعتبار توکن ورود (دقیقه) |

## نمونه سرویس systemd

فایل `/etc/systemd/system/wparsa.service` (مسیرها را با مسیر واقعی سرور خود عوض کنید):

```ini
[Unit]
Description=WPARSA - Samane Modiriyat Charkhe Kar
After=network.target

[Service]
User=wparsa
WorkingDirectory=/opt/wparsa/backend
Environment=WPARSA_SECRET=<secret-ghavi-64-char>
Environment=WPARSA_UPLOADS=/var/lib/wparsa/uploads
ExecStart=/opt/wparsa/backend/.venv/bin/python main.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now wparsa
```

## نمونه Nginx (ترمینیشن HTTPS + بازگشت به 8004)

```nginx
server {
    listen 443 ssl http2;
    server_name wparsa.example.com;          # دامنه خودتان

    ssl_certificate     /etc/letsencrypt/live/wparsa.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/wparsa.example.com/privkey.pem;

    # برای آپلود ضمیمه تا ۲۰ مگابایت + کمی حاشیه
    client_max_body_size 25m;

    location / {
        proxy_pass http://127.0.0.1:8004;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

server {
    listen 80;
    server_name wparsa.example.com;
    return 301 https://$host$request_uri;
}
```

سرویس مستقل روی پورت `8004` در دسترس باقی می‌ماند؛ `python main.py` روی همه اینترفیس‌ها (`0.0.0.0`) گوش می‌دهد. اگر می‌خواهید فقط از طریق Nginx دسترسی باشد، به‌جای لانچر اجرا کنید: `uvicorn app.main:app --host 127.0.0.1 --port 8004`.

## چک‌لیست استقرار واقعی

- [ ] `WPARSA_SECRET` تصادفی و قوی تنظیم شده (ببینید `SECURITY.md`)
- [ ] رمز حساب منیجر (`manager`) و رمز `123456` همه حساب‌های نمونه عوض شده یا حساب‌ها حذف شده‌اند (`DEMO_USERS` در `backend/app/main.py`) و فراخوانی داده نمونه (`demo_data.py`) حذف شده است
- [ ] `WPARSA_DB` به PostgreSQL اشاره می‌کند یا بکاپ خودکار برای فایل SQLite تعریف شده
- [ ] `WPARSA_UPLOADS` روی مسیر ماندگار (نه داخل پوشه کد) و مشمول بکاپ است
- [ ] `allow_origins` در `backend/app/main.py` به دامنه واقعی محدود شده (اگر فرانت روی مبدأ دیگری است)
- [ ] HTTPS با گواهی معتبر فعال است
- [ ] `GET /api/health` روی `8004` پاسخ `{"status": "ok"}` می‌دهد
- [ ] ورود با حساب مدیر تست شده و رمز پیش‌فرض قبول نمی‌شود
- [ ] آپلود فایل ۲۰ مگابایتی و رد فایل بزرگ‌تر (`400`) تست شده

## به‌روزرسانی نسخه

```bash
cd /opt/wparsa                      # مسیر نمونه
bash scripts/install_hooks.sh       # یک‌بار: نصب هوک pre-push — هر push پیش از ارسال پشتیبان می‌گیرد
git pull
cd frontend && npm ci && npm run build
sudo systemctl restart wparsa
```

### گارانتی حفظ داده‌ها در ارتقا

- دیتابیس `backend/wparsa.db` و پوشه `backend/backups/` هر دو gitignored هستند — `git pull` هرگز روی داده‌ها نمی‌نویسد و داده‌های شما بین نسخه‌ها سر جایشان می‌مانند.
- هنگام هر ری‌استارت سرور (لحظه اجرای نسخه جدید)، پیش از هر مهاجرت اسکیما پشتیبان خودکار `pre-startup` در `backend/backups/` گرفته می‌شود؛ اگر مهاجرت وسط راه خراب شود، وضعیت پیش از آن محفوظ است.
- مهاجرت‌های اسکیما افزاینده و حفظ‌داده‌اند — ستون‌ها و جدول‌های جدید نسخه بعدی ساخته می‌شوند و داده قدیمی کامل انتقال می‌یابد.
- ابزار دستی: `python3 scripts/db_backup.py backup | list | stats | restore <name>` — بازیابی پیش از جایگزینی از وضعیت فعلی پشتیبان می‌گیرد؛ پس از بازیابی سرور را ری‌استارت کنید. پشتیبان کامل شامل ضمیمه‌ها (ZIP) هم از پنل ادمین قابل دانلود است.

### پشتیبان روزانه ساعت ۱۶ و ساعت مرجع ntp.time.ir

زمان‌بند درون‌برنامه‌ای سرور (بدون تنظیم اضافه) هر روز **ساعت ۱۶ به وقت تهران** از دیتابیس پشتیبان می‌گیرد و در پوشه `auto_backup/` کنار پروژه ذخیره می‌کند (۳۰ نسخه آخر نگه داشته می‌شود). مرجع زمان زمان‌بند سرور SNTP **ntp.time.ir** است: پیش از هر محاسبه اختلاف ساعت سیستم با آن گرفته و لحظه اجرا با زمان درست محاسبه می‌شود؛ اگر NTP در دسترس نبود، ساعت سیستم ملاک می‌ماند و پشتیبان متوقف نمی‌شود.

برای همگام‌سازی خودِ ساعت سرور با ntp.time.ir (پیشنهادی — یک‌بار):

```bash
# systemd-timesyncd
sudo timedatectl set-ntp true
sudo sed -i 's/^#\?NTP=.*/NTP=ntp.time.ir/' /etc/systemd/timesyncd.conf
sudo systemctl restart systemd-timesyncd

# یا chrony
echo 'server ntp.time.ir iburst' | sudo tee -a /etc/chrony/chrony.conf
sudo systemctl restart chrony
```

تنظیمات محیطی اختیاری: `WPARSA_BACKUP_HOUR` (پیش‌فرض ۱۶)، `WPARSA_AUTOBACKUP` (پیش‌فرض `<پروژه>/auto_backup`)، `WPARSA_NTP` (پیش‌فرض ntp.time.ir)، `WPARSA_KEEP_DAILY` (پیش‌فرض ۳۰). اجرای دستی/کرون جایگزین: `python3 scripts/db_backup.py daily`.

تغییر ساختار دیتابیس در نسخه‌های آینده در `CHANGELOG.md` اعلام می‌شود. برای ارتقا از ۱٫۰ به ۱٫۱ حتماً «نکته ارتقا» در بخش حالت تولید را ببینید (ساخت مجدد دیتابیس لازم است).

## عیب‌یابی سریع

| نشانه | چک کنید |
|---|---|
| صفحه ورود بالا می‌آید ولی ورود خطا می‌دهد | بک‌اند روی `8004` اجراست؟ `curl http://localhost:8004/api/health` |
| در حالت dev خطای CORS یا 404 روی `/api` | پروکسی `frontend/vite.config.js` به همان پورت بک‌اند اشاره می‌کند؟ |
| تغییرات UI دیده نمی‌شود در حالت تولید | `npm run build` بعد از آخرین تغییر اجرا شده؟ فایل‌های `dist` تازه‌اند؟ |
| خطای حجم فایل در آپلود | محدودیت سرور پروکسی (`client_max_body_size` در Nginx) بالاتر از ۲۰ مگابایت |
| ورود می‌شود ولی توکن قبول نمی‌شود | `WPARSA_SECRET` بین ری‌استارت‌ها ثابت است؟ (تغییر کلید همه توکن‌ها را باطل می‌کند) |
| `npm install` خطای incompatible engines می‌دهد | Node.js 18 یا بالاتر نصب کنید (`frontend/.nvmrc` — با `nvm use`) |
