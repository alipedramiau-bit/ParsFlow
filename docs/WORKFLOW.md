# ماشین وضعیت چرخه کار (Workflow)

این سند مرجع رسمی رفتار چرخه کار وپارساست و مستقیماً از کد `backend/app/models.py` (Enumها) و `backend/app/routers/requests.py` (گذارها) استخراج شده است. هر تغییر در این دو فایل باید همین‌جا و در `docs/API.md` هم منعکس شود.

## وضعیت‌ها (Status)

| مقدار (کد) | برچسب فارسی | توضیح |
|---|---|---|
| `draft` | درخواست اولیه | ثبت‌شده توسط درخواست‌کننده؛ می‌تواند ناقص باشد و بعداً ضمیمه بگیرد |
| `pending_approval` | در انتظار تایید | ارسال‌شده برای تایید شروع چرخه توسط همان درخواست‌کننده |
| `warehouse` | مرحله ۱ — انبار | تامین تجهیزات توسط واحد انبار |
| `technical` | مرحله ۲ — واحد فنی | نظارت فنی و تایید |
| `finance` | مرحله ۳ — واحد مالی | ثبت برآورد هزینه (ریال) و تایید برای اجرا |
| `executing` | مرحله ۴ — در دست اجرا | مجریان کار را انجام می‌دهند و درصد پیشرفت ثبت می‌کنند |
| `office_review` | مرحله ۵ — بررسی دفتر شرکت | سنجش پیشرفت و تصمیم تحویل نهایی یا بازگشت |
| `completed` | تحویل نهایی شد | پایان موفق چرخه (وضعیت پایانی) |
| `rejected` | رد شده | پایان ناموفق (وضعیت پایانی) |

اولویت هر درخواست یکی از `low` / `normal` / `high` / `urgent` است (پیش‌فرض `normal`).

## نمودار گذار

```
                       ثبت درخواست (POST /api/requests)
                                   │
                                   ▼
                              [ draft ]
                                   │ submit (درخواست‌کننده)
                                   ▼
                         [ pending_approval ]
                        تایید ────────────── رد (دلیل الزامی)
                        │                        │
                        ▼                        ▼
                   [ warehouse ]            [ rejected ✗ ]
                  تایید  │  رد
                         ▼
                   [ technical ]
                  تایید  │  رد
                         ▼
                    [ finance ]  ── ثبت برآورد هزینه (ریال)
                  تایید  │  رد
                         ▼
                  [ executing ] ◄──────────────┐
                    │           │              │ بازگشت برای رفع نقص
        progress    │           │ submit-final │ (دفتر شرکت: تایید نکردن)
   (ثبت درصد، بدون  │           ▼              │
    تغییر وضعیت)    │   [ office_review ] ────┘
                    │           │ تایید (ثبت درصد نهایی)
                    ▼           ▼
              [ completed ✓ ]──┘
```

## جدول گذارها — مرجع دقیق

| # | گذار | اندپوینت | نقش مجاز | فیلد(ها) | یادداشت |
|---|---|---|---|---|---|
| 1 | `— → draft` | `POST /api/requests` | فقط `requester` | عنوان (۳–۲۰۰)، سازمان (۲–۲۰۰)، توضیحات (≤۵۰۰۰)، اولویت، فایل‌ها | ضمیمه اختیاری |
| 2 | `draft → pending_approval` | `POST /api/requests/{id}/submit` | صاحب درخواست یا مدیر | `note` اختیاری | — |
| 3 | `pending_approval → warehouse` | `POST /api/requests/{id}/approve` | صاحب درخواست یا مدیر | `note` اختیاری | شروع چرخه واقعی |
| 4 | `pending_approval → rejected` | `POST /api/requests/{id}/reject` | صاحب درخواست یا مدیر | `note` **الزامی** | وضعیت پایانی |
| 5 | `warehouse → technical` | `POST /api/requests/{id}/warehouse` با `approve:true` | `warehouse` یا مدیر | `equipment_note` اختیاری | ذخیره در فیلد انبار |
| 6 | `warehouse → rejected` | همان بالا با `approve:false` | `warehouse` یا مدیر | `equipment_note` | وضعیت پایانی |
| 7 | `technical → finance` | `POST /api/requests/{id}/technical` با `approve:true` | `technical` یا مدیر | `note` اختیاری | ذخیره در فیلد فنی |
| 8 | `technical → rejected` | همان بالا با `approve:false` | `technical` یا مدیر | `note` | وضعیت پایانی |
| 9 | `finance → executing` | `POST /api/requests/{id}/finance` با `approve:true` | `finance` یا مدیر | `estimated_cost` **الزامی ≥ ۰** (ریال) + `note` اختیاری | هزینه در داشبورد نمایش داده می‌شود |
| 10 | `finance → rejected` | همان بالا با `approve:false` | `finance` یا مدیر | همان بالا | وضعیت پایانی |
| 11 | `executing → executing` | `POST /api/requests/{id}/progress` | `executor` یا مدیر | `progress_pct` **۰ تا ۱۰۰** + `note` اختیاری | وضعیت عوض نمی‌شود؛ فقط ثبت پیشرفت |
| 12 | `executing → office_review` | `POST /api/requests/{id}/submit-final` | `executor` یا مدیر | `note` اختیاری | اعلام اتمام کار |
| 13 | `office_review → completed` | `POST /api/requests/{id}/office` با `approve:true` | `office` یا مدیر | `final_progress_pct` **۰–۱۰۰** + `note` | درصد نهایی جایگزین می‌شود |
| 14 | `office_review → executing` | همان بالا با `approve:false` | `office` یا مدیر | `note` | **بازگشت برای رفع نقص** — نه رد |

نکته کلیدی: «رد» فقط از `pending_approval` (توسط صاحب درخواست) و از مراحل ۱ تا ۳ (توسط همان واحد) ممکن است. دفتر شرکت به‌جای رد، درخواست را **به مرحله اجرا برمی‌گرداند** تا نقص رفع شود.

## مدیر سیستم

کاربر با نقش `admin` از همه چک‌های نقش و مالکیت عبور می‌کند (`require_roles` و چک‌های صاحب درخواست): می‌تواند همه درخواست‌ها را ببیند، در هر مرحله اقدام کند و ضمیمه اضافه کند. با این حال گذارها را باید از اندپوینت مربوط به همان مرحله انجام دهد — مثلاً اقدام مالی هنوز با `POST /api/requests/{id}/finance` است.

## ضمیمه‌ها

- افزودن ضمیمه (`POST /api/requests/{id}/attachments`) فقط توسط صاحب درخواست یا مدیر و **تا وقتی چرخه جاری است** — در وضعیت `completed` یا `rejected` با خطای 400 رد می‌شود.
- ثبت درخواست اولیه می‌تواند بدون فایل باشد و بعداً ضمیمه بیشتر اضافه شود (درخواست ناقص).
- حداکثر حجم هر فایل ۲۰ مگابایت؛ پسوند پس از پاکسازی حداکثر ۱۰ کاراکتر ذخیره می‌شود و فایل با نام `uuid4` در `uploads/request_{id}/` نگه‌داری می‌شود.

## تاریخچه (Stage Log)

هر گذار با ثبت یک رکورد در `stage_logs` همراه است: وضعیت مبدأ، وضعیت مقصد، نوع اقدام (`create`، `submit`، `approve`، `reject`، `warehouse`، `technical`، `finance`، `progress`، `final_submit`، `office`، `office_return`)، یادداشت، عامل و زمان. این تاریخچه در پاسخ `GET /api/requests/{id}` داخل `logs` برمی‌گردد و در UI با نام کاربر و زمان نمایش داده می‌شود.

## قواعد نمایش (صف‌کار)

- **مدیر:** همه درخواست‌ها در همه وضعیت‌ها
- **درخواست‌کننده:** فقط درخواست‌هایی که خودش ساخته
- **انبار / فنی / مالی / مجری / دفتر:** فقط درخواست‌هایی که در وضعیت مرحله خودشان هستند (مثلاً انبار فقط `warehouse`)
- دانلود ضمیمه برای واحدهای عملیاتی فقط وقتی مجاز است که درخواست از وضعیت‌های اولیه (`draft` و `pending_approval`) عبور کرده باشد؛ صاحب درخواست و مدیر همیشه مجازند.
