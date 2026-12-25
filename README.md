# Qeymatban (قیمت‌بان)

**لایه اعتماد بازار املاک ایران — تبدیل قیمت مبهم به توضیح قابل دفاع.**

## مسئله

در بازار املاک ایران، قیمت‌گذاری هنوز بیش از حد به حافظه، تجربه و مقایسه‌های شفاهی مشاور وابسته است، نه به تحلیل قابل مشاهده و قابل دفاع. همین ابهام باعث بی‌اعتمادی خریدار، مذاکره فرسایشی و کندی معامله می‌شود.

## راه‌حل

Qeymatban با استفاده از هوش مصنوعی، قیمت یک ملک را از یک عدد خام به یک **توضیح ساختاریافته** تبدیل می‌کند:

- بازه قیمت پیشنهادی و میزان عدم قطعیت
- فایل‌های مشابه (comparables) که مبنای مقایسه بوده‌اند
- سهم هر ویژگی (متراژ، سن بنا، طبقه، نور، ویو، پارکینگ، بازسازی، دسترسی و...) در قیمت نهایی

هدف جایگزینی مشاور نیست؛ شفاف کردن منطق ارزش‌گذاری برای مشاور، مالک و خریدار است.

## مخاطبان اولیه

- دفاتر املاک حرفه‌ای
- پلتفرم‌های آگهی ملک
- سرمایه‌گذاران ملکی و شرکت‌های مدیریت دارایی
- نهادهای مالی (وام، وثیقه، تصمیم سرمایه‌گذاری)

## مدل درآمدی

- SaaS برای دفاتر و پلتفرم‌های آگهی (B2B)
- API ارزش‌گذاری برای مؤسسات مالی و بازیگران بزرگ‌تر بازار

## شروع سریع

```bash
git clone https://github.com/massoudsh/Qeymatban.git
cd Qeymatban
cp .env.example .env          # رمز دیتابیس و کلید API را تنظیم کنید
docker compose up --build
```

پنل روی `http://localhost:3000` و API روی `http://localhost:8000/docs` بالا می‌آید. بدون اجرای Docker:

```bash
cd backend && pip install -r requirements-dev.txt
uvicorn app.main:app --reload          # SQLite، جدول‌ها خودکار ساخته می‌شوند
```

API بدون artifact مدل بالا می‌آید اما `POST /v1/valuations` تا آموزش مدل پاسخ 503 می‌دهد.

## ساختار پروژه

```
backend/    FastAPI + مدل ارزش‌گذاری (Python)
frontend/   پنل Next.js
docs/       چشم‌انداز و معماری فنی
compose.yaml  استک کامل Docker: دیتابیس + API + پنل
```

## اجرا با Docker

کل استک (PostgreSQL، API و پنل) با Compose بالا می‌آید:

```bash
cp .env.example .env      # رمز دیتابیس و کلیدهای API را تنظیم کنید
docker compose up --build
```

- پنل: `http://localhost:3000`
- API: `http://localhost:8000` (مستندات تعاملی: `/docs`)
- سلامت API: `GET /health` — پنل: `/api/health`

جزئیات مهم:

- پورت‌ها با `FRONTEND_PORT` و `BACKEND_PORT` قابل تغییرند؛ پورت دیتابیس به بیرون منتشر نمی‌شود.
- اگر `QEYMATBAN_API_KEYS` را تنظیم کردید، همان مقدار را در `QEYMATBAN_API_KEY` هم بگذارید تا پنل به API دسترسی داشته باشد.
- داده‌های دیتابیس، artifact مدل، خروجی benchmark و فایل‌های دادهٔ برنامه در volumeهای `pgdata`، `models`، `benchmarks` و `appdata` نگه‌داری می‌شوند.
- API بدون artifact مدل بالا می‌آید ولی `POST /v1/valuations` پاسخ 503 می‌دهد تا مدل آموزش داده شود.
- جدول‌ها هنگام startup از ORM ساخته می‌شوند. `backend/migrations/001_init.sql` نسخهٔ کامل جغرافیایی است و فقط وقتی ستون‌های `location` و `feature_embedding` واقعاً پر می‌شوند باید اجرا شود؛ اجرای آن پیش از ORM به‌دلیل `location NOT NULL` با نوشتن‌های فعلی API سازگار نیست.
- سرویس `db` تصویر رسمی و چندمعماری `postgres:16` است، چون کد فعلی به PostGIS یا pgvector وابسته نیست (comparables در حافظه محاسبه می‌شود). تصویر `postgis/postgis` فقط amd64 است و روی Apple Silicon با شبیه‌سازی و نصب pgvector ده‌ها دقیقه طول می‌کشید. وقتی واقعاً به PostGIS/pgvector نیاز داشتید:

  ```bash
  docker compose -f compose.yaml -f compose.geo.yaml up -d --build
  ```
- تصویر API فقط وابستگی‌های سرویس‌دهی را نصب می‌کند (XGBoost، SHAP، scikit-learn)؛ CatBoost، LightGBM و TabPFN فقط برای benchmark لازم‌اند و در تصویر جدا مانده‌اند.
- تصویر API هیچ بستهٔ apt نصب نمی‌کند: wheel رسمی XGBoost خودش `libgomp` را همراه دارد و از طریق `$ORIGIN/../../xgboost.libs` پیدا می‌شود. پس بیلد به `deb.debian.org` وابسته نیست.
- تنها جایی که apt لازم است target `benchmark` است، چون wheel لایت‌جی‌بی‌ام `libgomp` را همراه ندارد؛ آن سرویس در پروفایل `tools` است و `docker compose up` عادی آن را build نمی‌کند.
- کانتینر با root شروع می‌شود تا مالکیت volumeها را درست کند و سپس با `setuid` به کاربر `qeymatban` می‌افتد؛ `curl` و `gosu` در تصویر نیستند.

### عیب‌یابی استارت کانتینر

- اگر `qeymatban-backend-1` با کد خروج ۲ ری‌استارت می‌شود، ابتدا لاگ واقعی را ببینید: `docker compose logs backend`.
- سرویس `backend` باید `target: runtime` داشته باشد. بدون آن، Docker آخرین stage فایل Dockerfile (یعنی `dev` که `CMD` آن `pytest` است) را می‌سازد و کانتینر به‌جای API تست را اجرا می‌کند؛ نتیجه یک ری‌استارت بی‌پایان با کد ۲ است.
- اگر دیتابیس با `backend/migrations/001_init.sql` ساخته شده باشد، ستون `location` به‌صورت `NOT NULL` است و API آن را پر نمی‌کند. هنگام startup این محدودیت خودکار برداشته می‌شود؛ اگر نسخهٔ قدیمی را اجرا می‌کنید، همان migration را یک‌بار دستی اعمال کنید:

  ```sql
  ALTER TABLE properties ALTER COLUMN location DROP NOT NULL;
  ```
- نبود یا خرابی artifact مدل باعث توقف API نمی‌شود؛ در آن حالت `/health` سالم است و `POST /v1/valuations` پاسخ 503 می‌دهد تا مدل آموزش ببیند.

### وقتی Docker Hub در دسترس نیست

اگر `registry-1.docker.io` جواب ندهد (`EOF` یا timeout)، هیچ ایمیج پایه‌ای pull نمی‌شود. نام همهٔ ایمیج‌ها قابل override است، پس بدون تغییر فایل‌ها می‌توانید از میرور استفاده کنید — در `.env`:

```bash
POSTGRES_IMAGE=mirror.example/postgres:16
PYTHON_IMAGE=mirror.example/python:3.12-slim
NODE_IMAGE=mirror.example/node:22-alpine
PIP_INDEX_URL=https://mirror.example/pypi/simple
```

یا فقط برای بیلدهای محلی، رجیستری را در خود داکر تنظیم کنید (`Settings → Docker Engine`):

```json
{ "registry-mirrors": ["https://mirror.example"] }
```

اگر تصویر `postgis/postgis:16-3.5` از قبل در کش شما هست و `postgres:16` نه، می‌توانید همان را استفاده کنید. این مسیر به شبیه‌سازی amd64 نیاز دارد، پس روی Apple Silicon کندتر است:

```bash
docker compose -f compose.yaml -f compose.geo.yaml up -d --build
```

### آموزش مدل داخل کانتینر

```bash
docker compose run --rm benchmark python -m app.scripts.benchmark_models --rows 2400 --seed 42 --output-dir /app/benchmarks
docker compose run --rm backend python -m app.scripts.train_model /app/benchmarks/mock-transactions.csv \
  --benchmark-winner /app/benchmarks/benchmark-winner.json --output-dir /app/models --version dev-local --promote
docker compose restart backend
```

سرویس `benchmark` پروفایل `tools` دارد و فقط هنگام فراخوانی با `docker compose run` ساخته می‌شود؛ اگر فقط XGBoost را می‌سنجید، همان سرویس `backend` کافی است. TabPFN چون PyTorch را دانلود می‌کند اصلاً در تصاویر نیست؛ برای استفاده از آن:

```bash
# The container runs as an unprivileged user, so install into the user site.
docker compose run --rm benchmark python -m pip install --user "tabpfn>=2,<4"
docker compose run --rm benchmark python -m app.scripts.benchmark_models --output-dir /app/benchmarks
```

برای دادهٔ واقعی، CSV تأییدشده را به کانتینر mount کنید و مسیر آن را به `import_transactions` بدهید:

```bash
docker compose run --rm -v "$PWD/data:/data:ro" backend \
  python -m app.scripts.import_transactions /data/raw.csv /app/data/transactions.csv
```

### تست در تصویر Docker

```bash
docker build --target dev -t qeymatban-backend:dev ./backend
docker run --rm qeymatban-backend:dev
```

## مستندات بیشتر

- چشم‌انداز کامل محصول: [`docs/vision.md`](docs/vision.md)
- معماری فنی و stack: [`docs/architecture.md`](docs/architecture.md)
- نقشه معماری یک‌صفحه‌ای و چرخهٔ عمر مدل: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- مدل تهدید و کنترل‌های امنیتی: [`docs/THREAT-MODEL.md`](docs/THREAT-MODEL.md)

## قابلیت‌های رقابتی

- **دفتر مقایسه و بودجه:** در `/compare` تا سه گزینهٔ خرید یا اجاره را با هزینه‌های ورود، پرداخت ماهانه، وجه سال اول و کسری بودجه مقایسه کنید. [منابع و فرمول‌ها](docs/property-planner.md).
- **دقت منتشرشده:** خطای میانه روی معاملات اخیر محاسبه و در همان صفحهٔ نتیجه نمایش داده می‌شود.
- **روند قیمت محله:** میانهٔ ماهانهٔ قیمت هر متر و درصد تغییر، از معاملات ثبت‌شده.
- **ثبت قیمت واقعی:** مالک یا مشاور می‌تواند قیمت فروش واقعی را ثبت کند؛ برآورد اولیه دست‌نخورده می‌ماند.
- **درخواست کارشناسی:** صف کارشناسی انسانی برای هر ارزش‌گذاری.
- **گزارش قابل دانلود:** JSON کامل شامل ورودی‌ها، بازه، سهم ویژگی‌ها، comparables و سلب مسئولیت.

## مدل و داده

- **موقعیت در مدل:** کدگذاری محله با میانهٔ قیمت هر متر، به‌همراه فاصله تا مترو/شریانی/پارک و تراکم نقاط مهم از جدول `points_of_interest`.
- **تعدیل زمانی:** فایل‌های مشابه با شاخص ماهانهٔ بازار به تاریخ ارزش‌گذاری تعدیل می‌شوند؛ `months_of_supply` هم گزارش می‌شود.
- **امتیاز اطمینان واقعی:** از پراکندگی مشابه‌ها، تراکم داده، فاصله از توزیع آموزش و کامل‌بودن ورودی؛ زیر آستانه، عدد منتشر نمی‌شود.
- **شبکهٔ تعدیل فایل مشابه:** دلتای هر ویژگی بین ملک و فایل مشابه.
- **اجاره و بازده:** مدل جداگانه روی `rental_listings` و محاسبهٔ بازده ناخالص.

ورود داده:

```bash
python -m app.scripts.import_points_of_interest pois.csv
python -m app.scripts.import_transactions raw.csv data/transactions.csv --to-database
python -m app.scripts.import_rentals rentals.csv
python -m app.scripts.retrain --output-dir models --promote
```

## امنیت و ارزیابی کیفیت

- `gitleaks` روی هر push اجرا می‌شود؛ کلیدها فقط در env سمت سرور نگه داشته می‌شوند.
- CodeQL روی Python و TypeScript/JavaScript و SBOM (CycloneDX) در CI تولید می‌شود.
- کیفیت مدل با `app/scripts/evaluate.py` روی dataset طلایی سنجیده می‌شود و آستانه‌های MAPE/MAE مانع استقرار نسخهٔ بدتر می‌شوند.
- `app/scripts/retrain.py` فقط نسخه‌ای را promote می‌کند که از نسخهٔ جاری بدتر نباشد و مسیر rollback دارد.

## وضعیت

MVP فنی آماده است: API ارزش‌گذاری artifact نسخه‌دار را بارگذاری می‌کند، مسیر import و آموزش داده وجود دارد، پنل مدرن RTL به API متصل است و CI تست‌های بک‌اند و type-check فرانت‌اند را اجرا می‌کند. برای تولید خروجی واقعی باید داده معاملات معتبر تأمین و مدل روی سرور آموزش داده شود.
