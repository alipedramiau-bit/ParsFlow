# AGENTS.md — راهنمای عامل‌های هوش مصنوعی برای مخزن وپارسا

این فایل قرارداد کار عامل‌های کدنویس (Copilot، Claude، Cursor، Codex و…) در مخزن **وپارسا** است. پیش از هر تغییر، این سند و مستندات مرتبط را بخوانید؛ هدف این است که هر عامل، کدی بنویسد که با ساختار و قواعد موجود پروژه یکی باشد.

## شناسنامه پروژه

| مورد | مقدار |
|---|---|
| کارکرد | سامانه مدیریت چرخه کار پروژه‌های زیرساختی (ثبت درخواست ← انبار ← فنی ← مالی ← اجرا ← دفتر شرکت) |
| بک‌اند | Python 3.12+ · FastAPI · SQLAlchemy 2 · SQLite · JWT (HS256) |
| فرانت‌اند | **Node.js 18+** · Vite 6 · React 18 · بدون کتابخانه UI/مسیریابی خارجی |
| پورت بک‌اند | **8003** |
| پورت فرانت‌اند (dev) | **5003 روی `0.0.0.0`** (دسترسی از طریق NAT با IP عمومی) — پروکسی `/api` به 8003 در `frontend/vite.config.js` |
| زبان رابط و مستندات | فارسی (RTL) |

## اجرا و تست

### بک‌اند — کافی است main.py اجرا شود

```bash
cd backend
pip install -r requirements.txt     # فقط بار اول (ترجیحاً داخل venv)
python main.py                      # اجرای مستقیم — همان uvicorn روی 0.0.0.0:8003
```

- `backend/main.py` فقط **لانچر** است و `app/main.py` را با uvicorn روی پورت 8003 بالا می‌آورد.
- گزینه‌های معادل: `python -m app.main` (از پوشه backend) یا `uvicorn app.main:app --reload --port 8003` برای ری‌استارت خودکار در توسعه.
- بسته `app` از import نسبی استفاده می‌کند؛ بنابراین همیشه **از داخل پوشه backend** اجرا کنید، نه از داخل `app/`.
- سلام سرویس: `curl http://localhost:8003/api/health` باید `{"status": "ok", "app": "wparsa"}` بدهد.
- Swagger: `http://localhost:8003/docs`

### فرانت‌اند — Node 18

```bash
cd frontend
nvm use                # .nvmrc نسخه 18 را اعمال می‌کند
npm install            # فقط بار اول
npm run dev            # http://localhost:5003
npm run build          # خروجی frontend/dist — در صورت وجود، FastAPI همان را روی 8003 سرو می‌کند
```

### حساب‌ها و داده‌های نمونه

در اولین اجرا ساخته می‌شوند (`DEMO_USERS` در `backend/app/main.py`): مدیر **`WparsA / WparsA`** و شش حساب عملیاتی (`requester`، `warehouse`، `technical`، `finance`، `executor`، `office`) با رمز `123456`. همزمان ۹ **درخواست نمونه** از `backend/app/demo_data.py` ساخته می‌شود — یک رکورد برای هر وضعیت چرخه کار با تاریخچه کامل، هزینه به ریال، درصد پیشرفت و ضمیمه نمونه — تا صف هر نقش و کل چرخه از نگاه مدیر بدون ثبت دستی قابل مشاهده باشد. دیتابیس `backend/wparsa.db` خودکار ساخته می‌شود؛ برای seed مجدد فقط فایل را حذف کنید (seeding فقط با جدول درخواست‌های خالی رخ می‌دهد و داده موجود را بازنویسی نمی‌کند).

## نقشه فایل‌ها

| فایل | مسئولیت |
|---|---|
| `backend/main.py` | لانچر اجرای مستقیم (پورت 8003) |
| `backend/app/main.py` | نقطه ورود FastAPI، `DEMO_USERS`، CORS، mount سرو فرانت بیلدشده |
| `backend/app/config.py` | متغیرهای محیطی: `WPARSA_SECRET`، `WPARSA_DB`، `WPARSA_UPLOADS`، `WPARSA_TOKEN_MINUTES` |
| `backend/app/models.py` | مدل‌ها و Enumها: `Role` (۷ نقش)، `Status` (۹ وضعیت)، `Priority` (۴ سطح) + جداول User، WorkRequest، Attachment، StageLog |
| `backend/app/demo_data.py` | داده‌های نمونه: ۹ درخواست (یک برای هر وضعیت) با StageLog، هزینه، پیشرفت و ضمیمه |
| `backend/app/schemas.py` | ورودی/خروجی Pydantic v2 و قیدها (طول‌ها، هزینه ≥ ۰، درصد ۰–۱۰۰) |
| `backend/app/auth.py` | JWT، هش `pbkdf2_sha256`، وابستگی `require_roles` |
| `backend/app/routers/requests.py` | ثبت درخواست، ضمیمه‌ها و **همه گذارهای چرخه کار** (نگاه به `docs/WORKFLOW.md`) |
| `backend/app/routers/attachments.py` | دانلود امن ضمیمه با چک دسترسی |
| `frontend/src/labels.js` | **تمام** برچسب‌های فارسی وضعیت/نقش/اولویت |
| `frontend/src/api.js` | کلاینت fetch با هدر Authorization و دانلود فایل |
| `frontend/src/components/` | LoginPage، Dashboard، RequestForm، RequestDetail |

## قراردادهای طلایی کد

1. **کنترل دسترسی فقط سمت سرور.** هر اندپوینت عملیاتی با `require_roles(...)` یا چک مالکیت محافظت می‌شود؛ فرانت‌اند فقط نمایش است و هرگز مبنای مجوز نیست.
2. **هر گذار چرخه کار** باید: چک وضعیت فعلی (در غیر این صورت `400` با پیام فارسی) + ثبت `StageLog` با `from_status` داشته باشد. نام اقدام‌ها (`create`، `submit`، `approve`، `reject`، `warehouse`، `technical`، `finance`، `progress`، `final_submit`، `office`، `office_return`) را تغییر ندهید.
3. **با رشته خام نقش/وضعیت کار نکنید** — همیشه از `Role`، `Status`، `Priority` در `models.py` استفاده کنید.
4. **رد و بازگشت:** رد فقط از `pending_approval` (صاحب درخواست) و با `approve:false` در مراحل انبار/فنی/مالی رخ می‌دهد؛ دفتر شرکت هرگز رد نمی‌کند، به `executing` برمی‌گرداند.
5. **داده‌ها:** `estimated_cost` صحیح و به **ریال**؛ `progress_pct` اعشاری ۰–۱۰۰؛ در تایید دفتر شرکت، درصد نهایی جایگزین درصد مجری می‌شود.
6. **ضمیمه‌ها:** سقف ۲۰ مگابایت، پاکسازی پسوند (≤۱۰ کاراکتر)، ذخیره با نام `uuid4` در `uploads/request_{id}/` — این‌ها قرارداد امنیتی‌اند؛ بدون به‌روزرسانی `SECURITY.md` و `docs/API.md` تغییرشان ندهید.
7. **متن فارسی UI فقط در `labels.js`**؛ docstring و کامنت پایتون هم فارسی می‌ماند.
8. **هیچ راز و اعتبارنامه‌ای در کد یا کامیت نباشد.** کلید JWT از `WPARSA_SECRET` می‌آید و مقدار پیش‌فرض فقط برای توسعه است.
9. وابستگی‌های فرانت‌اند را بدون دلیل قوی اضافه نکنید؛ استک فعلی عمداً مینیمال است (فقط react و react-dom) و پایه Node.js 18 است (`engines` در `package.json`).

## مستندسازی همگام (اجباری)

هر تغییر رفتار باید در همان PR مستند شود — این مخزن مستنداتش را از کد تولید نمی‌کند، پس کد و سند با هم می‌روند:

| تغییر | به‌روزرسانی |
|---|---|
| اندپوینت، بدنه ورودی، کد خطا، قید Pydantic | `docs/API.md` |
| وضعیت جدید یا گذار جدید در چرخه کار | `docs/WORKFLOW.md` + جدول گذارها |
| هر چیز امنیتی (پیکربندی، محدودیت فایل، احراز هویت) | `SECURITY.md` |
| تغییر قابل مشاهده برای کاربر | `CHANGELOG.md` (با شماره نسخه) |
| پورت، متغیر محیطی، روش اجرا | `README.md` و `docs/DEPLOYMENT.md` |

## چک‌لیست پیش از کامیت

- [ ] `npm run build` در فرانت‌اند بدون خطا
- [ ] بک‌اند با `python main.py` بالا می‌آید و `/api/health` پاسخ می‌دهد
- [ ] چرخه کامل با حساب‌های نمونه دستی تست شده: ثبت ← تایید ← انبار ← فنی ← مالی ← اجرا ← اتمام ← دفتر (هم مسیر تایید، هم مسیر رد و هم بازگشت برای رفع نقص)
- [ ] کنترل دسترسی: هر نقش فقط صف خودش را می‌بیند؛ مدیر همه را
- [ ] مستندات مرتبط همگام شده‌اند
- [ ] `git status` فاقد `wparsa.db`، محتوای `uploads/`، `.venv` و `node_modules` است (همه gitignored هستند)
