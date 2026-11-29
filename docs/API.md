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
  -d "username=manager&password=WparsA"
```

پاسخ موفق (`200`):

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "username": "manager",
    "full_name": "مدیر سامانه (منیجر)",
    "role": "manager",
    "is_active": true,
    "sections": []
  }
}
```

خطاها: `401` نام کاربری یا رمز اشتباه؛ `403` حساب توسط منیجر غیرفعال شده است.

### `GET /api/auth/me`

اطلاعات کاربر جاری (همان `user` پاسخ ورود). خطاها: `401` توکن نامعتبر/منقضی یا حساب غیرفعال‌شده.

## نقش‌ها و بخش‌ها

### نقش (`Role`)

| مقدار | شرح |
|---|---|
| `manager` | منیجر — مدیریت کاربران و دسترسی‌ها + عبور از همه چک‌های بخش و مالکیت |
| `user` | کاربر عادی — دسترسی فقط به بخش‌هایی که منیجر تعیین کرده |

### بخش‌های چرخه کار (`Section`) — دامنه دسترسی کاربران

| مقدار | بخش |
|---|---|
| `initial` | ۱. درخواست اولیه (ثبت و ارسال درخواست) |
| `sales` | ۲. دپارتمان فروش |
| `warehouse` | ۳. دپارتمان انبار |
| `technical` | ۴. دپارتمان فنی |
| `finance` | ۵. دپارتمان مالی |
| `final` | ۶. تائید نهایی |

فیلد `sections` کاربر فهرستی از همین مقادیر است؛ کاربر می‌تواند هم‌زمان به چند بخش دسترسی داشته باشد. وضعیت‌های درخواست (`Status`: `initial`، `sales`، `warehouse`، `technical`، `finance`، `final_approval`، `completed`، `rejected`) در `docs/WORKFLOW.md` آمده است.

حساب‌های نمونه در اولین اجرا ساخته می‌شوند: منیجر `manager / WparsA` و بقیه با رمز `123456` (بر استقرار واقعی عوض کنید — ببینید `SECURITY.md`).

## جدول کلی اندپوینت‌ها

| متد و مسیر | دسترسی | کار |
|---|---|---|
| `POST /api/auth/login` | همه | ورود → JWT |
| `GET /api/auth/me` | همه | کاربر جاری |
| `GET /api/users` | فقط منیجر | فهرست کاربران + بخش‌های مجاز |
| `POST /api/users` | فقط منیجر | تعریف کاربر با تعیین بخش‌ها |
| `PUT /api/users/{id}` | فقط منیجر | ویرایش نام/رمز/بخش‌ها/فعال بودن |
| `DELETE /api/users/{id}` | فقط منیجر | حذف کاربر (حساب منیجر حذف نمی‌شود) |
| `POST /api/requests` | بخش `initial` | ثبت درخواست (multipart با فایل‌ها) |
| `GET /api/requests` | همه | فهرست بر اساس دسترسی (+ فیلتر `?status=`) |
| `GET /api/requests/{id}` | مجاز به مشاهده | جزئیات کامل + ضمیمه‌ها + تاریخچه |
| `POST /api/requests/{id}/attachments` | صاحب درخواست یا منیجر | افزودن ضمیمه |
| `POST /api/requests/{id}/submit` | صاحب درخواست یا منیجر | ارسال به مرحله مقصد (پیش‌فرض: دپارتمان فروش) |
| `POST /api/requests/{id}/reject` | صاحب درخواست یا منیجر | انصراف از درخواست اولیه (دلیل الزامی) |
| `POST /api/requests/{id}/sales` | بخش `sales` | تایید فروش → مرحله انتخابی (پیش‌فرض: انبار)، یا رد |
| `POST /api/requests/{id}/warehouse` | بخش `warehouse` | تامین تجهیزات → مرحله انتخابی (پیش‌فرض: فنی)، یا رد |
| `POST /api/requests/{id}/technical` | بخش `technical` | تایید فنی → مرحله انتخابی (پیش‌فرض: مالی)، یا رد |
| `POST /api/requests/{id}/finance` | بخش `finance` | برآورد هزینه → مرحله انتخابی (پیش‌فرض: تائید نهایی)، یا رد |
| `POST /api/requests/{id}/final` | بخش `final` | تائید نهایی (اتمام چرخه)، بازگشت به مرحله قبل با `to_stage`، یا رد |
| `GET /api/attachments/{id}/download` | مجاز | دانلود فایل ضمیمه |
| `GET /api/reports/summary` | همه | خلاصه آماری چرخه کار در دامنه دسترسی کاربر |
| `GET /api/reports/requests.csv` | همه | خروجی CSV درخواست‌های قابل مشاهده (فایل با BOM فارسی) |

جزئیات گذارها و قواعد وضعیت‌ها در `docs/WORKFLOW.md` است.

## کدهای وضعیت HTTP

| کد | معنا در وپارسا |
|---|---|
| `200` / `201` | موفق (`201` برای ساخت درخواست و کاربر جدید) |
| `204` | حذف موفق کاربر |
| `400` | وضعیت چرخه نامناسب برای این اقدام، فیلد نامعتبر، فایل بیش از ۲۰ مگابایت یا نام کاربری تکراری |
| `401` | بدون توکن / توکن نامعتبر یا منقضی / رمز اشتباه / حساب غیرفعال |
| `403` | دسترسی به بخش ندارید یا اجازه مشاهده/اقدام ندارید |
| `404` | درخواست، کاربر، ضمیمه یا فایل روی دیسک یافت نشد |
| `422` | ورودی معتبر ساختار Pydantic نیست (قید طول/محدوده نقض شده) |

## مدیریت کاربران (فقط منیجر)

### `GET /api/users`

پاسخ `200`: فهرست `UserOut` مرتب بر اساس شناسه.

### `POST /api/users`

بدنه JSON:

```json
{
  "username": "warehouse2",
  "password": "رمز حداقل ۶ کاراکتر",
  "full_name": "علی رضایی — انبار",
  "sections": ["warehouse", "technical"]
}
```

- `username`: فقط حروف انگلیسی/عدد/زیرخط (۳ تا ۵۰ کاراکتر) — تکراری → `400`
- `password`: حداقل ۶ و حداکثر ۱۲۸ کاراکتر
- `sections`: هر زیرمجموعه‌ای از شش بخش؛ خالی = کاربر بدون دسترسی

پاسخ `201` با `UserOut`. کاربر ساخته‌شده همیشه `role=user` و `is_active=true` است.

### `PUT /api/users/{id}`

همه فیلدها اختیاری: `full_name`، `password` (اگر داده شود عوض می‌شود)، `sections` (جایگزین کامل)، `is_active`. غیرفعال‌سازی حساب منیجر → `400`. پاسخ `200` با `UserOut`.

### `DELETE /api/users/{id}`

حذف کامل کاربر. حساب منیجر قابل حذف نیست (`400`). پاسخ `204`.

> کاربر غیرفعال: ورود با خطای `403` رد می‌شود و توکن‌های فعلی او هم با `401` بلاک می‌شوند.

## مدل‌های داده

### `UserOut`

```json
{ "id": 2, "username": "requester", "full_name": "رضا محمدی — کارشناس درخواست", "role": "user", "is_active": true, "sections": ["initial"] }
```

### `RequestBrief` (فهرست و پاسخ ثبت)

```json
{
  "id": 1,
  "title": "پیاده‌سازی شبکه و برق اتاق سرور",
  "org_name": "شهرداری منطقه ۵",
  "priority": "high",
  "status": "finance",
  "estimated_cost": 1250000000,
  "created_at": "2026-11-28T08:30:00",
  "updated_at": "2026-11-28T10:12:40",
  "creator": { "id": 2, "username": "requester", "full_name": "رضا محمدی — کارشناس درخواست", "role": "user", "is_active": true, "sections": ["initial"] }
}
```

### `RequestOut` (جزئیات — فیلدهای اضافه بر Brief)

| فیلد | نوع | شرح |
|---|---|---|
| `description` | string | توضیحات درخواست |
| `sales_note` | string \| null | گزارش دپارتمان فروش |
| `warehouse_note` | string \| null | توضیح تامین تجهیزات — انبار |
| `technical_note` | string \| null | نظر دپارتمان فنی |
| `finance_note` | string \| null | توضیح دپارتمان مالی |
| `final_note` | string \| null | نظر تائید نهایی |
| `attachments` | `AttachmentOut[]` | فهرست ضمیمه‌ها |
| `logs` | `LogOut[]` | تاریخچه کامل به ترتیب زمان |

`AttachmentOut`: `{ id, original_name, size, created_at }` — نام ذخیره‌شده روی دیسک هرگز در پاسخ نمی‌آید.

`LogOut`: `{ id, from_status, to_status, action, note, created_at, actor }` — `actor` همان `UserOut` است.

`estimated_cost` بر حسب **ریال** و از نوع صحیح بزرگ (BigInteger) است.

## ثبت و مشاهده درخواست

### `POST /api/requests` — ثبت درخواست اولیه

دسترسی: کاربر با بخش `initial` (یا منیجر). درخواست `multipart/form-data`:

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

پاسخ `201` با بدنه `RequestBrief`. خطاها: `400` اولویت نامعتبر یا فایل بزرگ‌تر از ۲۰MB؛ `403` بدون دسترسی به بخش `initial`.

### `GET /api/requests?status=...`

فهرست بر اساس دسترسی: منیجر همه؛ دیگران **درخواست‌های خود + درخواست‌های در وضعیت بخش‌هایی که دسترسی دارند** (کاربر چندبخشی چند صف می‌بیند). فیلتر اختیاری `status` با یکی از مقادیر وضعیت‌ها؛ مقدار نامعتبر → `400`.

### `GET /api/requests/{id}`

جزئیات کامل. اجازه مشاهده: منیجر، صاحب درخواست، یا کاربری که وضعیت فعلی درخواست وضعیت یکی از بخش‌های مجاز اوست — در غیر این صورت `403`؛ شناسه نادرست → `404`.

## اقدامات چرخه کار

همه با متد `POST` و بدنه `application/json` هستند و پاسخشان `RequestOut` کامل است.

| اندپوینت | بدنه JSON | قیدها |
|---|---|---|
| `/{id}/submit` | `{"note": "", "to_stage": "warehouse"}` | فقط از وضعیت `initial`؛ پیش‌فرض → `sales` |
| `/{id}/reject` | `{"note": "دلیل"}` | فقط از وضعیت `initial`؛ یادداشت **الزامی** (۱–۲۰۰۰ کاراکتر) |
| `/{id}/sales` | `{"approve": true, "note": "", "to_stage": "finance"}` | فقط از وضعیت `sales`؛ پیش‌فرض → `warehouse` |
| `/{id}/warehouse` | `{"approve": true, "note": "", "to_stage": "technical"}` | فقط از وضعیت `warehouse`؛ پیش‌فرض → `technical` |
| `/{id}/technical` | `{"approve": true, "note": "", "to_stage": "finance"}` | فقط از وضعیت `technical`؛ پیش‌فرض → `finance` |
| `/{id}/finance` | `{"approve": true, "estimated_cost": 1250000000, "note": "", "to_stage": "final"}` | هزینه **الزامی**، عدد صحیح ≥ ۰ (ریال)؛ فقط از وضعیت `finance`؛ پیش‌فرض → `final_approval` |
| `/{id}/final` | `{"approve": true, "note": "", "to_stage": "finance"}` | فقط از وضعیت `final_approval`؛ **بدون** `to_stage` → `completed` |

همه یادداشت‌ها حداکثر ۲۰۰۰ کاراکتر دارند. **`to_stage` (اختیاری، از نسخه ۱٫۲):** مرحله مقصد را کاربرِ همان مرحله انتخاب می‌کند — یکی از `initial/sales/warehouse/technical/finance/final`؛ پرش چند مرحله رو به جلو یا بازگشت به مرحله قبل هر دو مجازند، فقط انتخاب **همان مرحله فعلی** → `400`. مقدار ناشناخته → `422`. هر بخش عملیاتی با `approve:false` درخواست را به `rejected` می‌برد (وضعیت پایانی؛ `to_stage` نادیده گرفته می‌شود). اقدام در وضعیت نامناسب → `400`؛ اقدام بدون دسترسی بخش → `403`.

### `POST /api/requests/{id}/attachments`

فقط صاحب درخواست یا منیجر؛ تا وقتی چرخه جاری است (وضعیت `completed` یا `rejected` → `400`). فیلد `files` الزامی است؛ پاسخ `200` با فهرست کامل `AttachmentOut`.

## ضمیمه‌ها

### `GET /api/attachments/{id}/download`

پاسخ `FileResponse` با نام اصلی فایل (`filename`). اجازه دانلود: منیجر، صاحب درخواست، یا کاربر بخش عملیاتی وقتی وضعیت فعلی درخواست وضعیت بخش اوست. خطاها: `403` بدون اجازه؛ `404` ضمیمه یا فایل روی دیسک یافت نشد.

نمونه دانلود با توکن:

```bash
curl -o boq.xlsx -H "Authorization: Bearer $TOKEN" \
  http://localhost:8003/api/attachments/3/download
```

## گزارشات

هر دو اندپوینت با احراز هویت و **فقط روی درخواست‌های در دامنه دسترسی کاربر** کار می‌کنند — همان دامنه فهرست درخواست‌ها (منیجر کل سامانه، بقیه ساخته‌های خود + صف بخش‌های مجاز).

### `GET /api/reports/summary`

پاسخ: خلاصه آماری با این فیلدها —

| فیلد | محتوا |
|---|---|
| `total` | تعداد درخواست‌های قابل مشاهده |
| `by_status` / `by_priority` | شمارش بر اساس ۸ وضعیت و ۴ اولویت |
| `stage_dwell` | میانگین توقف (ثانیه) در هر یک از ۶ مرحله چرخه — از فاصله رکوردهای `StageLog` محاسبه می‌شود |
| `throughput` | تعداد اقدام ثبت‌شده هر بخش (`create`، `submit`، …، `reject`) |
| `avg_cycle_seconds` | میانگین مدت کل چرخه کار درخواست‌های تکمیل‌شده |
| `cost` | جمع و میانگین `estimated_cost` تکمیل‌شده‌ها + جمع همه قابل مشاهده‌ها (ریال) |
| `recent_30d` | روند ۳۰ روز اخیر: ثبت‌شده / تکمیل‌شده / ردشده |
| `slowest` | تا ۸ درخواست فعال با بیشترین روز بی‌جابه‌جایی (id، عنوان، سازمان، وضعیت، اولویت، `days_stuck`) |

### `GET /api/reports/requests.csv`

خروجی CSV با سرستون فارسی (شناسه، عنوان، سازمان، وضعیت، اولویت، برآورد هزینه، تاریخ‌ها، روز از آخرین جابه‌جایی) و BOM برای نمایش درست فارسی در اکسل؛ نام فایل `wparsa-report-YYYYMMDD.csv`.

## سلام سرویس

### `GET /api/health`

بدون احراز هویت: `{"status": "ok", "app": "wparsa"}` — برای مانیتورینگ و Healthcheck.
