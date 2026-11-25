# مرجع کامل API وپارسا

مستندات تعاملی (Swagger UI) پس از اجرای بک‌اند در **`http://localhost:8003/docs`** در دسترس است. این سند همان رفتار را به‌صورت ایستا شرح می‌دهد و از `backend/app/routers/` و `backend/app/schemas.py` استخراج شده است.

- **Base URL:** `http://localhost:8003`
- **قالب:** همه اندپوینت‌ها زیر پیشوند `/api`
- **احراز هویت:** Bearer JWT در هدر `Authorization: Bearer <access_token>`
- **صفحه‌بندی:** وجود ندارد — همیشه کل فهرست مجاز برمی‌گردد (مرتب بر اساس `updated_at` نزولی)
- **زبان خطاها:** `detail` همه خطاها پیام فارسی است

## احراز هویت

### `POST /api/auth/login`

ورود با قالب **OAuth2 Password Form** — یعنی `application/x-www-form-urlencoded`، نه JSON:

```bash
curl -X POST http://localhost:8003/api/auth/login \
  -d "username=WparsA&password=WparsA"
```

پاسخ موفق (`200`):

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "username": "WparsA",
    "full_name": "مدیر سیستم",
    "role": "admin"
  }
}
```

خطاها: `401` نام کاربری یا رمز اشتباه است.

### `GET /api/auth/me`

اطلاعات کاربر جاری (همان `user` پاسخ ورود). خطاها: `401` توکن نامعتبر یا منقضی.

## نقش‌ها (Role)

| مقدار | شرح |
|---|---|
| `admin` | مدیر سیستم — عبور از همه چک‌های نقش و مالکیت |
| `requester` | درخواست‌کننده / کارفرما |
| `warehouse` | انبار |
| `technical` | واحد فنی |
| `finance` | واحد مالی |
| `executor` | افراد مجری |
| `office` | دفتر شرکت |

حساب‌های نمونه در اولین اجرا ساخته می‌شوند: مدیر `WparsA / WparsA` و بقیه با رمز `123456` (بر استقرار واقعی عوض کنید — ببینید `SECURITY.md`).

## جدول کلی اندپوینت‌ها

| متد و مسیر | نقش مجاز | کار |
|---|---|---|
| `POST /api/auth/login` | همه | ورود → JWT |
| `GET /api/auth/me` | همه | کاربر جاری |
| `POST /api/requests` | `requester` | ثبت درخواست (multipart با فایل‌ها) |
| `GET /api/requests` | همه | فهرست بر اساس نقش (+ فیلتر `?status=`) |
| `GET /api/requests/{id}` | مجاز به مشاهده | جزئیات کامل + ضمیمه‌ها + تاریخچه |
| `POST /api/requests/{id}/attachments` | صاحب درخواست یا مدیر | افزودن ضمیمه |
| `POST /api/requests/{id}/submit` | صاحب درخواست یا مدیر | ارسال برای تایید |
| `POST /api/requests/{id}/approve` | صاحب درخواست یا مدیر | تایید شروع چرخه → انبار |
| `POST /api/requests/{id}/reject` | صاحب درخواست یا مدیر | رد درخواست (دلیل الزامی) |
| `POST /api/requests/{id}/warehouse` | `warehouse` | تامین تجهیزات → فنی، یا رد |
| `POST /api/requests/{id}/technical` | `technical` | تایید فنی → مالی، یا رد |
| `POST /api/requests/{id}/finance` | `finance` | برآورد هزینه → اجرا، یا رد |
| `POST /api/requests/{id}/progress` | `executor` | ثبت درصد پیشرفت |
| `POST /api/requests/{id}/submit-final` | `executor` | اعلام اتمام → دفتر شرکت |
| `POST /api/requests/{id}/office` | `office` | تحویل نهایی یا بازگشت برای رفع نقص |
| `GET /api/attachments/{id}/download` | مجاز | دانلود فایل ضمیمه |

جزئیات گذارها و قواعد وضعیت‌ها در `docs/WORKFLOW.md` است.

## کدهای وضعیت HTTP

| کد | معنا در وپارسا |
|---|---|
| `200` / `201` | موفق (`201` فقط ثبت درخواست جدید) |
| `400` | وضعیت چرخه نامناسب برای این اقدام، فیلد نامعتبر، یا فایل بیش از ۲۰ مگابایت |
| `401` | بدون توکن / توکن نامعتبر یا منقضی / رمز اشتباه |
| `403` | نقش مجاز نیست یا اجازه مشاهده/اقدام ندارد |
| `404` | درخواست، ضمیمه یا فایل روی دیسک یافت نشد |
| `422` | ورودی معتبر ساختار Pydantic نیست (قید طول/محدوده نقض شده) |

## مدل‌های داده

### `RequestBrief` (فهرست و پاسخ ثبت)

```json
{
  "id": 1,
  "title": "پیاده‌سازی شبکه و برق اتاق سرور",
  "org_name": "شهرداری منطقه ۵",
  "priority": "high",
  "status": "finance",
  "progress_pct": 0,
  "estimated_cost": 1250000000,
  "created_at": "2026-11-25T08:30:00",
  "updated_at": "2026-11-25T10:12:40",
  "creator": { "id": 2, "username": "requester", "full_name": "رضا محمدی — درخواست‌کننده", "role": "requester" }
}
```

### `RequestOut` (جزئیات — فیلدهای اضافه بر Brief)

| فیلد | نوع | شرح |
|---|---|---|
| `description` | string | توضیحات درخواست |
| `equipment_note` | string \| null | توضیح تامین تجهیزات — انبار |
| `technical_note` | string \| null | نظر واحد فنی |
| `finance_note` | string \| null | توضیح واحد مالی |
| `office_note` | string \| null | نظر دفتر شرکت |
| `attachments` | `AttachmentOut[]` | فهرست ضمیمه‌ها |
| `logs` | `LogOut[]` | تاریخچه کامل به ترتیب زمان |

`AttachmentOut`: `{ id, original_name, size, created_at }` — نام ذخیره‌شده روی دیسک هرگز در پاسخ نمی‌آید.

`LogOut`: `{ id, from_status, to_status, action, note, created_at, actor }` — `actor` همان `UserOut` است.

`estimated_cost` بر حسب **ریال** و از نوع صحیح بزرگ (BigInteger) است.

## ثبت و مشاهده درخواست

### `POST /api/requests` — ثبت درخواست اولیه

فقط نقش `requester`. درخواست `multipart/form-data`:

| فیلد | نوع | قید | الزامی |
|---|---|---|---|
| `title` | string | ۳ تا ۲۰۰ کاراکتر | ✅ |
| `org_name` | string | ۲ تا ۲۰۰ کاراکتر | ✅ |
| `description` | string | حداکثر ۵۰۰۰ کاراکتر | ❌ |
| `priority` | string | `low` / `normal` / `high` / `urgent` | ❌ (پیش‌فرض `normal`) |
| `files` | file (چندتایی) | هر فایل حداکثر ۲۰ مگابایت | ❌ |

نمونه:

```bash
curl -X POST http://localhost:8003/api/requests \
  -H "Authorization: Bearer $TOKEN" \
  -F "title=پیاده‌سازی شبکه و برق اتاق سرور" \
  -F "org_name=شهرداری منطقه ۵" \
  -F "priority=high" \
  -F "files=@boq.xlsx" \
  -F "files=@site-map.pdf"
```

پاسخ `201` با بدنه `RequestBrief`. خطاها: `400` اولویت نامعتبر یا فایل بزرگ‌تر از ۲۰MB؛ `403` نقش غیر از درخواست‌کننده.

### `GET /api/requests?status=...`

فهرست بر اساس نقش: مدیر همه؛ درخواست‌کننده فقط ساخته‌های خود؛ هر واحد عملیاتی فقط درخواست‌های در وضعیت مرحله خودش. فیلتر اختیاری `status` با یکی از مقادیر وضعیت‌ها (جدول در `docs/WORKFLOW.md`)؛ مقدار نامعتبر → `400`.

### `GET /api/requests/{id}`

جزئیات کامل. اجازه مشاهده: مدیر، صاحب درخواست، یا واحد عملیاتیِ در وضعیتِ مرحله خودش — در غیر این صورت `403`؛ شناسه نادرست → `404`.

## اقدامات چرخه کار

همه با متد `POST` و بدنه `application/json` هستند و پاسخشان `RequestOut` کامل است.

| اندپوینت | بدنه JSON | قیدها |
|---|---|---|
| `/{id}/submit` | `{"note": ""}` | فقط از وضعیت `draft` |
| `/{id}/approve` | `{"note": ""}` | فقط از وضعیت `pending_approval` |
| `/{id}/reject` | `{"note": "دلیل رد"}` | یادداشت **الزامی** (۱–۲۰۰۰ کاراکتر) |
| `/{id}/warehouse` | `{"approve": true, "equipment_note": ""}` | فقط از وضعیت `warehouse` |
| `/{id}/technical` | `{"approve": true, "note": ""}` | فقط از وضعیت `technical` |
| `/{id}/finance` | `{"approve": true, "estimated_cost": 1250000000, "note": ""}` | هزینه **الزامی**، عدد صحیح ≥ ۰ (ریال) |
| `/{id}/progress` | `{"progress_pct": 40, "note": ""}` | عدد اعشاری ۰ تا ۱۰۰؛ وضعیت عوض نمی‌شود |
| `/{id}/submit-final` | `{"note": ""}` | فقط از وضعیت `executing` |
| `/{id}/office` | `{"approve": true, "final_progress_pct": 100, "note": ""}` | درصد نهایی الزامی ۰–۱۰۰؛ عدم تایید → بازگشت به `executing` |

همه یادداشت‌ها اختیاری‌اند مگر `reject` و حداکثر ۲۰۰۰ کاراکتر دارند. همه نقش‌های عملیاتی وقتی `approve:false` بفرستند درخواست به `rejected` می‌رود (به‌جز `office` که برمی‌گرداند). گذاشتن `approve:false` در مراحل ۱ تا ۳ همانند «رد با ثبت دلیل» است.

### `POST /api/requests/{id}/attachments`

فقط صاحب درخواست یا مدیر؛ تا وقتی چرخه جاری است (وضعیت `completed` یا `rejected` → `400`). فیلد `files` الزامی است؛ پاسخ `200` با فهرست کامل `AttachmentOut`.

## ضمیمه‌ها

### `GET /api/attachments/{id}/download`

پاسخ `FileResponse` با نام اصلی فایل (`filename`). اجازه دانلود: مدیر، صاحب درخواست، یا واحدهای عملیاتی وقتی وضعیت درخواست `draft` و `pending_approval` نیست. خطاها: `403` بدون اجازه؛ `404` ضمیمه یا فایل روی دیسک یافت نشد.

نمونه دانلود با توکن:

```bash
curl -o boq.xlsx -H "Authorization: Bearer $TOKEN" \
  http://localhost:8003/api/attachments/3/download
```

## سلام سرویس

### `GET /api/health`

بدون احراز هویت: `{"status": "ok", "app": "wparsa"}` — برای مانیتورینگ و Healthcheck.
