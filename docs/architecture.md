# معماری فنی Qeymatban

این سند تصمیم‌های فنی تأییدشده برای فاز اول پروژه را ثبت می‌کند.

## نمای کلی

```
Next.js (پنل/فرانت)  →  FastAPI (Python, API + مدل ارزش‌گذاری)  →  PostgreSQL + PostGIS
```

## بک‌اند و مدل ارزش‌گذاری — Python / FastAPI

هسته محصول «توضیح‌پذیری قیمت» است، پس این بخش مهم‌ترین لایه پروژه است:

| مؤلفه | ابزار | نقش |
|---|---|---|
| مدل قیمت پایه | XGBoost / LightGBM | پیش‌بینی قیمت روی داده تابولار (متراژ، سن بنا، طبقه، محله، ...) |
| فایل‌های مشابه (comparables) | Embeddings + Nearest Neighbor | یافتن نزدیک‌ترین فایل‌های واقعی به ملک هدف برای مقایسه |
| بازه عدم قطعیت | Quantile Regression یا Conformal Prediction | تولید بازه قیمت به‌جای یک عدد قطعی |
| تفسیرپذیری | SHAP | توضیح سهم هر ویژگی (نور، طبقه، ویو، پارکینگ و...) در قیمت نهایی |
| API سرویس‌دهی | FastAPI | serving مدل + endpoint های B2B/SaaS و API مالی |

## فرانت‌اند — Next.js

داشبورد دفاتر املاک و پلتفرم‌های آگهی: نمایش بازه قیمت، فایل‌های مشابه، نمودار سهم ویژگی‌ها. پشتیبانی کامل RTL/فارسی.

## دیتابیس — PostgreSQL + PostGIS

داده ساختاریافته ملک، معامله و ویژگی‌ها در PostgreSQL؛ پسوند PostGIS برای پرس‌وجوهای جغرافیایی (محله، خیابان، فاصله تا نقاط مرجع) که ورودی مستقیم مدل ارزش‌گذاری هستند.

## قابلیت‌های متمایز نسبت به بازار ایران

- **زمینهٔ محله و قیمت هر متر:** نتیجه علاوه بر بازهٔ کل، قیمت هر متر، محله، تعداد نمونه و منبع زمینه را نشان می‌دهد.
- **اعتماد و provenance:** confidence، نسخهٔ مدل و زمان اندازه‌گیری زمینهٔ بازار کنار نتیجه ثبت می‌شوند.
- **سناریوهای تصمیم:** کاربر می‌تواند اثر تقریبی بازسازی یا فروش سریع را بدون ادعای آموزش مجدد مدل مقایسه کند.
- **گزارش قابل چاپ:** نتیجه برای ارائه به مشتری یا بایگانی دفتر با یک action چاپ آماده است.
- **داشبورد داده‌محور:** تاریخچه و KPIها از API واقعی می‌آیند، نه دادهٔ ثابت UI.

## عملیات داده و مدل

- `import_transactions.py` صادرات معاملات را به schema آموزشی canonical تبدیل می‌کند و تاریخ، شناسه، بازهٔ سال ساخت، طبقه و امتیازهای کیفی را اعتبارسنجی می‌کند.
- `benchmark_models.py --data <csv>` benchmark را روی دادهٔ واقعیِ اعتبارسنجی‌شده اجرا می‌کند؛ نبودن `--data` فقط برای تست pipeline از دادهٔ مصنوعی استفاده می‌کند.
- `train_model.py --promote` artifact نسخه‌دار و metadata شامل SHA-256 داده را تولید و نسخهٔ انتخاب‌شده را به `models/current.joblib` تبدیل می‌کند.
- دادهٔ مصنوعی برای اعتبارسنجی فنی است و نباید برای تصمیم قیمت‌گذاری production استفاده شود.

## استقرار با Docker

- `compose.yaml` سه سرویس دارد: `db` (تصویر چندمعماری `postgres:16`)، `backend` (FastAPI) و `frontend` (Next.js standalone). کد فعلی به PostGIS/pgvector وابسته نیست؛ برای schema جغرافیایی از `compose.geo.yaml` استفاده می‌شود.
- تصویر backend چندمرحله‌ای است: وابستگی‌ها در venv ساخته و به تصویر نهایی منتقل می‌شوند؛ اپ با کاربر غیرروت اجرا می‌شود و entrypoint مالکیت volumeهای `models` و `appdata` را اصلاح و تا آماده‌شدن PostgreSQL صبر می‌کند.
- تصویر frontend از خروجی `output: "standalone"` استفاده می‌کند و healthcheck آن روی `/api/health` است؛ این route مستقل از API اصلی پاسخ می‌دهد.
- تصویر دیتابیس پیش‌فرض official `postgres:16` است و اسکریپت init فقط `pgcrypto` را می‌سازد. override اختیاری `compose.geo.yaml` تصویر `postgis/postgis` را با `pgvector` فعال می‌کند؛ چون آن تصویر فقط amd64 است، در ARM شبیه‌سازی و کند است.
- تصویر backend هیچ بستهٔ apt ندارد؛ wheel رسمی XGBoost `libgomp` را همراه دارد. فقط target `benchmark` برای LightGBM به `libgomp1` نیاز دارد.
- جدول‌ها با `Base.metadata.create_all` ساخته می‌شوند؛ `001_init.sql` نسخهٔ کامل جغرافیایی است و به‌دلیل `location NOT NULL` نباید پیش از ORM روی محیط فعلی اجرا شود.
- پورت دیتابیس منتشر نمی‌شود؛ پورت API و پنل با `BACKEND_PORT`/`FRONTEND_PORT` قابل تنظیم است.
- تصویر runtime شامل TabPFN/PyTorch است؛ برای کاهش حجم می‌توان `tabpfn` را از requirements حذف کرد.

## پاک‌سازی ساختار

- `frontend/next.config.mjs` حذف شد؛ `frontend/next.config.ts` تنها منبع تنظیمات Next.js است.
- کامپوننت‌های UI مشترک در `frontend/components/ui/` نگه داشته شدند و flow ارزش‌گذاری در `/valuation` متمرکز است.

## وضعیت پیاده‌سازی

- [x] تصمیم stack نهایی شد
- [x] FastAPI با endpoint ارزش‌گذاری، model status و API key
- [x] پنل Next.js مدرن و RTL با proxy امن سمت سرور
- [x] طراحی schema اولیه PostgreSQL/PostGIS
- [x] pipeline اولیه مدل قیمت‌گذاری و artifact نسخه‌دار
- [x] import/validation داده و گزارش MAE/MAPE آموزش
- [x] CI برای تست backend و type-check frontend
- [x] اتصال persistence API به دیتابیس برای ذخیره property و valuation
- [x] سازگاری ORM با PostgreSQL (`uuid`, `DATABASE_URL`) و upgrade بدون حذف داده برای schema قدیمی
- [x] endpointهای تاریخچه و آمار داشبورد و اتصال داشبورد به داده‌های واقعی
- [x] benchmark تکرارپذیر XGBoost/CatBoost/LightGBM/TabPFN با دادهٔ mock و split زمانی/محله‌ای
- [ ] تأمین داده واقعی معاملات، اجرای benchmark واقعی و آموزش مدل production
- [ ] استقرار production و زمان‌بندی retrain دوره‌ای

## تحلیل رقبا و پنج قابلیت اضافه‌شده (2026-11-30)

پنج رقیب ایرانی و بین‌المللی بررسی شد و قابلیت‌هایی که در قیمت‌بان نبود ولی در آن‌ها استاندارد است، اضافه شد. هر قابلیت فقط از داده‌های واقعی دیتابیس محاسبه می‌شود؛ وقتی داده کافی نباشد عدد ساختگی نمایش داده نمی‌شود.

| رقیب | قابلیت مرجع | معادل در قیمت‌بان |
|---|---|---|
| Zillow (Zestimate) | انتشار خطای میانه و دقت به‌تفکیک وضعیت بازار | `GET /v1/model/accuracy` — بازآزمون زمانی روی معاملات اخیر و نمایش خطای میانه در نتیجه |
| HouseCanary | MdAPE و hit rate با اعتبارسنجی دوره‌ای | همان endpoint؛ نامشخص‌بودن داده با پیام صریح گزارش می‌شود |
| Kilid | نمودار روند قیمت و تاریخچهٔ معاملات ساختمان | `GET /v1/neighborhoods/{name}/trend` — میانهٔ ماهانهٔ قیمت هر متر و درصد تغییر |
| Zillow / Aloomelk | اصلاح مشخصات توسط مالک یا ثبت قیمت واقعی | `POST /v1/valuations/{id}/feedback` — ثبت قیمت واقعی فروش بدون بازنویسی برآورد اولیه |
| Kilid / Aloomelk | درخواست کارشناسی انسانی در کنار برآورد الگوریتمی | `POST /v1/valuations/{id}/review` و `GET /v1/review-requests` |
| Aloomelk / Propision | گزارش قابل دانلود و قابل استناد | `GET /v1/valuations/{id}/report` — JSON کامل با provenance و سلب مسئولیت |

نکته‌های طراحی:
- `valuation_feedback` از `valuations` جدا است تا برآورد اصلی هرگز بازنویسی نشود و مدل بتواند بعداً با واقعیت سنجیده شود.
- دقت با holdout زمانی (۲۰٪ انتهایی) محاسبه می‌شود، نه روی دادهٔ آموزش؛ زیر ۱۰ نمونه عدد منتشر نمی‌شود.
- مسیر مرورگر برای این endpointها از یک proxy با allowlist عبور می‌کند (`frontend/app/api/backend/[...path]/route.ts`) و کلید API سمت سرور می‌ماند.
