# زیرساخت sbu-lapri

پروژه‌ی Docker Compose قابل حمل برای دامنه‌ی `sbu-lapri.ir`:

- **Caddy** به‌عنوان reverse proxy و HTTPS خودکار (Let's Encrypt / ACME HTTP-01)
- **MySQL 8.4** با دو دیتابیس و دو کاربر کاملاً جدا
- دامنه‌ی اصلی: صفحه‌ی خالی placeholder
- `conference.sbu-lapri.ir`: صفحه‌ی فارسی کنفرانس + اپلیکیشن جنگو (پنل اساتید/داوران/دانشجویان/مدیران محتوا و سه سایت مدیریت)
- امکان افزودن هر تعداد subdomain جدید با یک فایل کوچک

> تنها جایی که دامنه نوشته می‌شود فایل `.env` است (متغیر `DOMAIN`). هیچ فایل دیگری دامنه را hard-code نمی‌کند.

---

## تغییرات سامانهٔ کنفرانس پس از `d61e3fc`

این نسخه پنل اساتید را از داوری جدا می‌کند و دامنهٔ مدیریت دانشجویان را به همهٔ شرکت‌کنندگان گسترش می‌دهد. **داوران فعلی به حساب دوم و مدیران دانشجویان به تغییر گروه یا نام کاربری نیاز ندارند.**

### پنل اساتید و دسترسی داوری

- صفحهٔ عمومی کنفرانس ورودی جداگانهٔ اساتید دارد. استاد از `/professor/login/` وارد می‌شود و در `/professor/` برنامه، تاریخ‌های منتشرشده و گزینهٔ تغییر رمز را می‌بیند. صفحه‌های ناهار و اسکان فقط وضعیت سرویس را نشان می‌دهند.
- استاد عادی (`professor`) به داوری دسترسی ندارد. داور (`reviewer`) با همان حساب بین پنل اساتید و داوری جابه‌جا می‌شود. خروج و تغییر رمز در هر دو پنل اثر دارد. بازیابی رمز از مسیر اساتید نیز در گزارش رویدادها ثبت می‌شود.
- مدیر کل و مدیر داوری در `/reviewer/admin/accounts/user/professor-access/` دسترسی داوری را فعال یا لغو می‌کنند. لغو مجوز، ذخیرهٔ فرم‌های باز را هم متوقف می‌کند؛ حساب استاد، تخصیص‌ها و آرای قبلی حذف نمی‌شوند.
- مدیر داوری حق ثبت رأی یا امتیاز ندارد، حتی اگر پیش از تغییر نقش مقاله‌ای به او تخصیص یافته باشد. داور عادی فقط روی تخصیص‌های خودش کار می‌کند.

### داشبورد مدیریت شرکت‌کنندگان

عنوان «مدیر دانشجویان» به «مدیر شرکت‌کنندگان» تغییر کرده است. شناسهٔ نقش `student_admin`، گروه `student_admins` و مسیر ورود `/student/login/` ثابت‌اند. پس از ورود، مدیر داشبورد مدیریتی می‌بیند و دانشجو همچنان داشبورد شخصی خود را دارد.

| بخش | مسیر | امکانات و محدودیت‌ها |
|---|---|---|
| نمای کلی | `/student/admin/` | تعداد کل شرکت‌کنندگان، حساب‌های فعال، دانشجویان، اساتید و داوران؛ پیوند گزارش فعالیت‌های همین حوزه |
| مدیریت حساب‌ها | `/student/admin/participants/` | جست‌وجو با نام، نام خانوادگی یا نام کاربری؛ نمایش نقش و وضعیت حساب، ۴۰ حساب در هر صفحه |
| دانشجویان | `/student/admin/accounts/user/` | افزودن و مدیریت دانشجویان؛ عملیات گروهی مدیر شرکت‌کنندگان به حساب داوران تسری ندارد |
| اساتید | `/student/admin/professors/` | ویرایش نام، نام خانوادگی، ایمیل و وضعیت استاد غیر‌داور؛ مشخصات داور فقط خواندنی است |
| افزودن استاد | `/student/admin/professors/add/` | ساخت حساب با رمز اولیه، بدون اعطای مجوز داوری یا مدیریت |

در آمار، داور زیرمجموعهٔ اساتید است؛ مثلاً یک دانشجو، یک استاد عادی و یک داور در مجموع سه شرکت‌کننده‌اند. حساب‌های مدیریتی در این آمار نیستند. تغذیه و اسکان فقط با برچسب «غیرفعال» نمایش داده می‌شوند و این نسخه امکان رزرو اضافه نمی‌کند.

مجوز ویرایش هنگام ذخیره دوباره بررسی می‌شود. اگر در فاصلهٔ باز شدن فرم و ذخیره، استاد داور شود، درخواست ویرایش مدیر شرکت‌کنندگان با `403` رد می‌شود. ایجاد و ویرایش حساب استاد بدون ذخیرهٔ رمز در گزارش رویدادها ثبت می‌شود.

### ورود گروهی و حفظ سوابق داوری

- دستور `import_professors` به فرمان‌های ورود دانشجو و داور اضافه شده است. ستون اختیاری `initial_password` امکان ورود اولیه بدون ایمیل را می‌دهد. ورود مجدد فایل، رمز حساب موجود را بازنویسی نمی‌کند و راهی برای تغییر نقش نیست.
- اعتبارسنجی CSV از ثبت ناقص حساب‌ها یا تخصیص‌ها در صورت خطای یک ردیف جلوگیری می‌کند. قالب فایل‌ها و مثال‌ها در بخش «داده‌های مرجع و ایمپورت CSV» آمده‌اند.
- هنگام ذخیرهٔ داوری، دسترسی داور، تخصیص و معیارها دوباره بررسی می‌شوند. امتیاز معیار غیرفعال به ثبت جدید منتقل نمی‌شود؛ نمایش و چاپ رأی نهایی، معیارهای امتیازگرفتهٔ همان رأی را حفظ می‌کند. ثبت نهایی بدون معیار فعال مجاز نیست.

### ارتقای نصب موجود

پیش از ارتقا نسخهٔ پشتیبان بگیرید. فایل‌های مهاجرت زیر باید همراه کد منتشر شوند؛ برای این تغییرات نیازی به ساخت مجدد مهاجرت نیست:

- `accounts/0005_alter_user_role` — افزودن نقش استاد به گزینه‌های نقش کاربر.
- `accounts/0006_alter_user_role` — تغییر عنوان نمایشی مدیر دانشجویان، بدون تغییر مقدار ذخیره‌شدهٔ `student_admin`.
- `accounts/0007_registrationpolicy_user_institution` — تنظیمات ثبت‌نام عمومی و فیلد دانشگاه یا مؤسسه؛ برای حساب‌های قبلی این فیلد خالی است.
- `audit/0003_alter_auditlog_area` — افزودن حوزهٔ اساتید به رویدادها.

پس از بازسازی سرویس `conference` طبق بخش «به‌روزرسانی پس از تغییر کد»، `entrypoint.sh` مهاجرت‌ها را اعمال می‌کند، فایل‌های استاتیک را جمع‌آوری می‌کند و گروه‌ها و داده‌های مرجع را به‌روز می‌کند. برای بررسی وضعیت مهاجرت‌ها:

```bash
docker compose exec conference python manage.py showmigrations accounts audit
```

## ساختار پوشه‌ها

```
sbu-lapri/
├── docker-compose.yml
├── Caddyfile
├── .env.example          # نمونه‌ی قابل commit
├── .env                  # واقعی؛ ساخته‌شده توسط اسکریپت؛ gitignored
├── .gitignore
├── sites/
│   └── conference.caddy  # یک فایل کوچک برای هر subdomain
├── site-root/index.html          # placeholder دامنه‌ی اصلی
├── conference-root/              # assets قالب static صفحهٔ عمومی
│   └── assets/{css,js,img}/
├── conference/                   # اپلیکیشن Django (فاز ۲)
│   ├── Dockerfile
│   ├── entrypoint.sh
│   ├── requirements.txt
│   ├── manage.py
│   ├── config/                   # settings, urls, wsgi
│   ├── accounts/                 # کاربر سفارشی، ورود/رمز، پنل کاربران
│   ├── reviews/                  # مقاله، معیار، تخصیص، داوری، امتیاز
│   ├── content/                  # محتوای قابل ویرایش سایت + پنل مدیر محتوا
│   ├── audit/                    # AuditLog و mixinهای مدیریت
│   ├── services/                 # رزرو ناهار/خوابگاه (اسکلت فاز بعد)
│   ├── templates/                # قالب‌های فارسی RTL
│   ├── static/                   # CSS/JS بدون CDN
│   └── tests/                    # آزمون‌های Django، از جمله نقش‌ها، داوری و ورود CSV
├── db-init/01-conference.sh
├── scripts/
│   ├── init-env.sh
│   ├── backup.sh
│   ├── restore.sh
│   ├── add-subdomain.sh
│   └── check.sh
└── README.md
```

نام volumeها ثابت و مستقل از نام پوشه است:

| volume | نام واقعی |
|---|---|
| `db_data` | `sbu_lapri_db_data` |
| `caddy_data` | `sbu_lapri_caddy_data` |
| `caddy_config` | `sbu_lapri_caddy_config` |
| `media_data` | `sbu_lapri_media_data` |

به همین دلیل کپی کردن پوشه به سرور دیگر یا تغییر نام پوشه، چیزی را خراب نمی‌کند.

---

## پیش‌نیازها

- Linux (هر توزیع مدرن)
- Docker Engine 24+ و Docker Compose plugin (دستور `docker compose`، نه `docker-compose`)
- `openssl`، `tar`، `curl` و `sha256sum` (از GNU coreutils)
- دسترسی به پورت‌های 80/tcp، 443/tcp و 443/udp
- DNS دامنه در اختیار شما

بررسی نصب:

```bash
docker --version
docker compose version
```

---

## اجرای اولیه

```bash
cd sbu-lapri

# 1) ساخت .env با پسوردهای تصادفی قوی (اگر .env وجود داشته باشد خطا می‌دهد)
scripts/init-env.sh

# 2) بازبینی دامنه و تنظیمات ACME
nano .env        # حداقل DOMAIN و در صورت نیاز ACME_EMAIL

# 3) بالا آوردن سرویس‌ها (بار اول ایمیج جنگو build می‌شود)
docker compose up -d --build

# 4) وضعیت
docker compose ps
docker compose logs -f caddy
docker compose logs -f conference
```

سرویس `conference` هنگام بالا آمدن به‌صورت خودکار این کارها را انجام می‌دهد: منتظر healthy شدن MySQL می‌ماند، `migrate`، `collectstatic`، `setup_groups`، `seed_criteria` و `seed_content` را اجرا می‌کند و سپس gunicorn را روی پورت داخلی 8000 بالا می‌آورد. این سرویس هیچ پورتی روی هاست publish نمی‌کند.

### ساخت حساب‌های مدیریتی (بدون کاربر پیش‌فرض)

پروژه عمداً هیچ کاربر یا رمز پیش‌فرضی نمی‌سازد. برای ساخت مدیر از دستور `create_admin` استفاده کنید؛ این دستور نقش، `is_staff`، `is_superuser` و عضویت گروه را خودکار تنظیم می‌کند و رمز را به‌صورت امن می‌پرسد:

```bash
# مدیر کل (دسترسی به همهٔ پنل‌ها)
docker compose exec conference python manage.py create_admin \
  --username root --role superadmin --email root@example.com

# مدیر حوزه‌ی داوری
docker compose exec conference python manage.py create_admin \
  --username reviewer-admin --role reviewer_admin --email rev@example.com

# مدیر شرکت‌کنندگان
docker compose exec conference python manage.py create_admin \
  --username student-admin --role student_admin --email stu@example.com

# مدیر محتوای سایت
docker compose exec conference python manage.py create_admin \
  --username content-admin --role creator_admin --email content@example.com
```

رمز عبور دو بار به‌صورت مخفی پرسیده می‌شود. برای اسکریپت/CI می‌توانید رمز را از stdin بدهید:

```bash
printf '%s\n' 'Str0ng-Passw0rd!' | docker compose exec -T conference \
  python manage.py create_admin --username root --role superadmin --password-stdin
```

اجرای مجدد دستور برای همان کاربر، نقش/گروه را اصلاح می‌کند و اگر رمزی ندهید رمز فعلی را تغییر نمی‌دهد. پسوردهای ضعیف با اعتبارسنج‌های Django رد می‌شوند.

معادل دستی (در صورت نیاز):

```bash
docker compose exec conference python manage.py createsuperuser
docker compose exec conference python manage.py shell -c \
  "from accounts.models import User; u=User.objects.get(username='<username>'); u.role='superadmin'; u.is_staff=True; u.is_superuser=True; u.save()"
```

### فهرست کامل لینک‌های ورود و پنل‌ها

همهٔ آدرس‌ها روی دامنهٔ `https://conference.<domain>/` هستند. هیچ مسیر `/admin/` سراسری وجود ندارد و درخواست به آن `404` می‌دهد.

| نقش | صفحهٔ ورود | پنل کاربری | پنل مدیریت |
|---|---|---|---|
| `professor` (استاد) | `/professor/login/` | `/professor/` | — |
| `reviewer` (استاد و داور) | `/professor/login/` یا `/reviewer/login/` | `/professor/` و `/reviewer/` | — |
| `student` (دانشجو) | `/student/login/` | `/student/` | — |
| `reviewer_admin` (مدیر داوری) | `/reviewer/login/` | `/reviewer/` | `/reviewer/admin/` |
| `student_admin` (مدیر شرکت‌کنندگان) | `/student/login/` | `/student/` | `/student/admin/` |
| `creator_admin` (مدیر محتوا) | `/creator/login/` | `/creator/` | `/creator/admin/` |
| `superadmin` (مدیر کل) | هر چهار صفحهٔ ورود | هر چهار پنل کاربری | هر سه پنل مدیریت |

**نحوهٔ ورود هر نقش:**

- **استاد (`professor`)** به برنامهٔ کنفرانس، تاریخ‌های منتشرشده و تغییر رمز دسترسی دارد. رزرو ناهار و اسکان هنوز فعال نیست. حساب استاد به‌تنهایی مجوز داوری نمی‌دهد.
- **داور (`reviewer`)** با همان حساب و یک‌بار ورود از هر دو پنل استفاده می‌کند. تغییر رمز و خروج برای هر دو پنل مشترک است. فقط مقالات تخصیص‌یافتهٔ خودش را داوری می‌کند.
- **دانشجو (`student`)** فقط از `https://conference.<domain>/student/login/` وارد می‌شود و به داشبورد `/student/` و خدمات دانشجویی دسترسی دارد.
- **مدیر داوری (`reviewer_admin`)** از `/reviewer/login/` وارد می‌شود و به `/reviewer/` و `/reviewer/admin/` دسترسی دارد، نه به مدیریت شرکت‌کنندگان.
- **مدیر شرکت‌کنندگان (`student_admin`)** با حساب قبلی از `/student/login/` وارد داشبورد اختصاصی می‌شود. مسیر مدیریت `/student/admin/` و گروه `student_admins` تغییر نکرده‌اند.
- **مدیر محتوا (`creator_admin`)** از `https://conference.<domain>/creator/login/` وارد می‌شود و به داشبورد `/creator/` و پنل مدیریت محتوا `/creator/admin/` دسترسی دارد. او هیچ دسترسی‌ای به کاربران، داوری یا داده‌های دانشجویی ندارد.
- **مدیر کل (`superadmin`)** در هر چهار صفحهٔ ورود پذیرفته می‌شود و پس از ورود به همهٔ این پنل‌ها دسترسی دارد:
  - `/professor/`
  - `/reviewer/` و `/reviewer/admin/`
  - `/student/` و `/student/admin/`
  - `/creator/` و `/creator/admin/`

**مسیرهای بازیابی/تغییر رمز:**

| بخش | بازیابی رمز | تغییر رمز (بعد از ورود) |
|---|---|---|
| داوران | `/reviewer/password/reset/` | `/reviewer/password/change/` |
| اساتید | `/professor/password/reset/` | `/professor/password/change/` |
| دانشجویان | `/student/password/reset/` | `/student/password/change/` |
| مدیران محتوا | `/creator/password/reset/` | `/creator/password/change/` |

**ورود مستقیم به خود پنل مدیریت:** علاوه بر صفحه‌های ورود بالا، هر سایت مدیریت صفحهٔ ورود مخصوص خودش را هم دارد (`/reviewer/admin/login/`، `/student/admin/login/` و `/creator/admin/login/`). ورود از این صفحه‌ها فقط برای کاربران `is_staff` و عضو گروه مدیریتی متناظر مجاز است؛ روش توصیه‌شده همان ورود از صفحهٔ حوزه (مثلاً `/reviewer/login/`) است.

اگر کاربری `is_staff` باشد اما عضو گروه مدیریتی متناظر نباشد، به پنل دسترسی ندارد. گروه‌ها با دستور idempotent `setup_groups` ساخته/به‌روز می‌شوند و `create_admin` عضویت گروه درست را خودکار اضافه می‌کند. برای ساخت مدیر محتوا، `superadmin` وارد `/creator/admin/` می‌شود و از بخش «کاربران» یک کاربر با نقش «مدیر محتوا» می‌سازد.

نکته: اسکریپت‌های `db-init/` فقط زمانی اجرا می‌شوند که volume دیتابیس **خالی** باشد. اگر بعداً `01-conference.sh` را تغییر دادید یا روی volume موجود نیاز به اجرای دستی داشتید:

```bash
docker compose exec -T db bash -c 'bash /docker-entrypoint-initdb.d/01-conference.sh'
```

اسکریپت idempotent است (`CREATE ... IF NOT EXISTS` و `ALTER USER`) و اجرای مجدد آن بی‌خطر است.

---

## صفحهٔ اصلی کنفرانس

صفحهٔ اصلی `conference.sbu-lapri.ir` توسط Django و از روی مدل‌های اپ `content` رندر می‌شود، بنابراین مدیر محتوا می‌تواند متن‌ها را بدون build/restart تغییر دهد:

```text
conference-root/assets/       # فقط CSS/JS/تصاویر قالب (static، read-only)
conference/content/           # مدل‌ها، ادمین و قالب‌های صفحهٔ اصلی و صفحه‌های عمومی
```

- عنوان، متن معرفی، درباره، محورهای علمی، تاریخ‌های مهم و پانوشت از `/creator/admin/` ویرایش می‌شوند و بلافاصله روی سایت دیده می‌شوند.
- صفحه‌های جدید با مدل `Page` ساخته می‌شوند و در آدرس `/p/<slug>/` و در صورت انتخاب در منوی سایت نمایش داده می‌شوند.
- فایل‌ها (تصویر/PDF) از بخش «فایل‌های سایت» بارگذاری و از `/media/...` سرو می‌شوند.
- در داشبورد مدیر محتوا، «برنامهٔ کنفرانس و صفحات ویژه» به `/creator/admin/content/programblock/` می‌رود. برای دو پوستر روز اول و دوم، سه اسلاید زمان‌بندی، سه گروه کمیته و یلدای کوانتومی، عنوان، زیرعنوان، متن چندخطی و تصویر پس‌زمینه را ویرایش و «منتشر شود» را فعال کنید. جایگاه‌ها ثابت‌اند و به‌صورت پیش‌نویس ایجاد می‌شوند. نشانی‌ها: `/#program`، `/#schedule`، `/committee/` و `/quantum-yalda/`.
- در «جدول زمان‌بندی و تاریخ‌های مهم» برای هر ردیف، بخش، زمان، عنوان، برچسب، ترتیب و وضعیت انتشار را تعیین کنید. انتخاب «سخنرانی عمومی»، «ارائه شفاهی» یا «ارائه پوستر» ردیف را به اسلاید مربوط می‌برد. انتشار هر ردیف مستقل از متن و تصویر اسلاید است. موارد قبلی در «تاریخ‌های مهم» باقی می‌مانند.
- پس‌زمینهٔ اختیاری برای معرفی سایت، صفحات، محورها، ردیف‌های زمان‌بندی، فایل‌ها و بخش‌های برنامه: تصویر ثابت JPEG، PNG یا WebP تا ۵ مگابایت و ۲۰ مگاپیکسل. فایل عمومی دارای پس‌زمینه در بخش فایل‌های کنفرانس صفحهٔ اصلی هم نمایش داده می‌شود. تصویر پیش‌نویس یا فایل خصوصی از نشانی عمومی سرو نمی‌شود.
- ارتقا: پس از پشتیبان‌گیری، سرویس `conference` را با وابستگی جدید Pillow بازسازی کنید. راه‌اندازی سرویس، مهاجرت `content/0002_program_backgrounds` و `setup_groups` را اجرا می‌کند. حذف داده یا Volume لازم نیست.
- صفحهٔ اصلی با قالب `content/home.html` و فایل‌های `assets/css/conference.css` و `assets/js/conference.js` اجرا می‌شود. فونت وزیرمتن و بنرهای `final_banner_desktop.jpeg` و `final_banner_mobile.jpeg` محلی‌اند. مرورگر در حالت عمودی تا عرض ۷۰۰ پیکسل بنر موبایل را انتخاب می‌کند.
- منوی «ورود و ثبت‌نام» سه گروه دارد: شرکت‌کنندگان، داوری علمی و مدیریت. مدیر کل از ورودی مدیریت محتوا می‌تواند به هر سه پنل برود. لینک‌ها جایگزین کنترل دسترسی سمت سرور نیستند.
- صفحهٔ اصلی فرم یا گزینهٔ مستقل ثبت‌نام ندارد. در منوی «ورود و ثبت‌نام» یکی از دو پنل دانشجویان یا اساتید را انتخاب کنید. در `/student/login/` و `/professor/login/` فقط در صورت باز بودن ثبت‌نام همان گروه، زبانهٔ ثبت‌نام دیده می‌شود. در `/register/?role=student` و `/register/?role=professor` سرور مطابقت نقش ارسالی با گروه انتخابی و باز بودن ثبت‌نام را کنترل می‌کند. مسیر عمومی `/register/` برای لینک‌های قبلی باقی مانده است.
- تمام فرم‌های ورود و ثبت‌نام، از جمله `/student/admin/login/`، `/reviewer/admin/login/` و `/creator/admin/login/`، از قالب `auth/entry.html` و تم سرمه‌ای و زرد `css/portal.css` استفاده می‌کنند. در ورودی‌های مدیریتی ثبت‌نام وجود ندارد و احراز هویت همچنان با فرم مدیریت جنگو انجام می‌شود. داشبوردهای مدیریتی پس از ورود و نسخهٔ چاپی تم قبلی را حفظ می‌کنند. برای دریافت قالب‌ها و فایل‌های استاتیک جدید، سرویس `conference` را بازسازی کنید.
- در ثبت‌نام دانشجویان و اساتید، نام، نام خانوادگی، نام کاربری، رمز و تکرار رمز الزامی‌اند. دانشگاه یا مؤسسه و ایمیل اختیاری‌اند. ایمیل واردشده باید معتبر و غیرتکراری باشد. بدون ثبت ایمیل، بازیابی رمز از طریق ایمیل ممکن نیست. ثبت موفق، کاربر را بدون تأیید ایمیل به پنل دانشجو یا استاد وارد می‌کند. ثبت‌نام عمومی مجوز داوری یا مدیریت نمی‌دهد.
- در `/student/admin/registration/` مدیر شرکت‌کنندگان و مدیر کل دو تیک مستقل برای دانشجویان و اساتید دارند. هر دو در ابتدا خاموش‌اند. فقط مدیر کل می‌تواند قفل سراسری را تغییر دهد. تا رفع قفل هر دو مسیر بسته و تنظیمات گروه‌ها ثابت می‌مانند. بعد از رفع قفل انتخاب‌های قبلی دوباره اعمال می‌شوند.
- وضعیت ثبت‌نام هنگام ذخیره در سرور بررسی می‌شود. بستن ثبت‌نام مانع ورود کاربران قبلی نیست. رمز حساب جدید با هش نمک‌دار Argon2 جنگو ذخیره می‌شود، نه متن رمز. تغییر تنظیمات در گزارش مدیریتی ثبت می‌شود.
- برای بخش «افراد و ارکان علمی»، صفحه‌ای با شناسهٔ `speakers`، `committee` یا `reviewers` بسازید و «منتشر شود» و «نمایش در منو» را فعال کنید. بدون چنین صفحه‌ای این بخش پنهان است. فهرست حساب‌ها منبع نمایش عمومی افراد نیست.
- داده‌های اولیه (۶ محور و ۴ تاریخ مهم) با دستور idempotent `seed_content` ساخته می‌شوند؛ entrypoint هم آن را خودکار اجرا می‌کند.

---

## اپلیکیشن کنفرانس (فاز ۲)

### معماری و مسیرها

Caddy همهٔ مسیرها را (به‌جز `/assets/*` که static از `conference-root` سرو می‌شود) به کانتینر `conference` پروکسی می‌کند؛ صفحهٔ اصلی و صفحه‌های عمومی از دیتابیس رندر می‌شوند:

| مسیر | مقصد | توضیح |
|---|---|---|
| `/reviewer`, `/reviewer/*` | Django | ورود داوران، داشبورد، فرم‌های داوری، پنل مدیریت داوری |
| `/student`, `/student/*` | Django | داشبورد دانشجو و مدیریت شرکت‌کنندگان؛ رزرو ناهار/خوابگاه در فاز بعد |
| `/professor`, `/professor/*` | Django | ورود و داشبورد مشترک اساتید و داوران |
| `/creator`, `/creator/*` | Django | ورود مدیران محتوا، داشبورد، پنل مدیریت محتوا |
| `/_static/*` | Django (WhiteNoise) | فایل‌های CSS/JS اپلیکیشن |
| `/media/*` | Django | فایل‌های بارگذاری‌شده توسط مدیر محتوا |
| `/`, `/p/*` | Django | صفحهٔ اصلی و صفحه‌های عمومی سایت (از دیتابیس) |
| `/assets/*` | `conference-root` | CSS/JS/تصاویر static قالب سایت |

هیچ مسیر `/admin/` سراسری وجود ندارد و درخواست به آن `404` است. سه سایت مدیریت جداگانه داریم:

- `/reviewer/admin/` — مقالات، معیارها، تخصیص‌ها، داوری‌ها، نتایج، کاربران داور
- `/student/admin/` — مدیریت شرکت‌کنندگان؛ جست‌وجوی همهٔ حساب‌های شرکت‌کنندگان در `/student/admin/participants/` و مدیریت اساتید در `/student/admin/professors/`
- `/creator/admin/` — متن‌ها و صفحه‌های سایت، محورها، تاریخ‌های مهم، فایل‌ها؛ و ساخت مدیران محتوا (فقط توسط superadmin)

### نقش‌ها و جداسازی دسترسی

مدل کاربر سفارشی (`accounts.User`) هفت نقش دارد:

| نقش | دسترسی |
|---|---|
| `professor` | فقط `/professor/`؛ بدون دسترسی به مقاله‌ها، داوری و چاپ |
| `reviewer` | `/professor/` و `/reviewer/`؛ فقط داوری مقالات تخصیص‌یافته به خودش؛ سایر مقاله‌ها `404` |
| `student` | فقط پنل دانشجویی و صفحه‌های معرفی خدمات؛ بدون رزرو فعال |
| `reviewer_admin` | `/reviewer/` و `/reviewer/admin/` برای مدیریت و نظارت؛ بدون ثبت رأی یا امتیاز |
| `student_admin` | مدیریت دانشجویان، ایجاد و ویرایش استاد غیر‌داور، مشاهدهٔ مشخصات استاد داور، آمار و گزارش فعالیت‌های این بخش |
| `creator_admin` | `/creator/` (داشبورد محتوا) **و** `/creator/admin/` (ویرایش محتوای سایت و فایل‌ها) |
| `superadmin` | ورود به هر چهار پنل کاربری و هر سه پنل مدیریت؛ ساخت `creator_admin` از `/creator/admin/` |

قواعد تکمیلی:

- برای ایجاد حساب استاد، مدیر کل در بخش کاربران نقش «استاد» را انتخاب می‌کند و رمز اولیهٔ اختصاصی می‌دهد. داوران فعلی نیازی به حساب دوم ندارند.
- در مدیریت داوری، مدیر کل و مدیر داوری از «دسترسی داوری اساتید» در `/reviewer/admin/accounts/user/professor-access/` استفاده می‌کنند. نام یا نام کاربری را جست‌وجو و «فعال‌سازی داوری» یا «لغو داوری» را انتخاب کنید. این عملیات در گزارش رویدادها ثبت می‌شود.
- لغو دسترسی روی همان حساب در درخواست بعدی اثر می‌کند؛ نقش به «استاد» برمی‌گردد. تخصیص‌ها، پیش‌نویس‌ها و نتایج قبلی باقی می‌مانند. فعال‌سازی مجدد، دسترسی به تخصیص‌های قبلی را هم برمی‌گرداند، بدون بازگشایی رأی نهایی. غیرفعال‌کردن حساب با لغو داوری فرق دارد و ورود به هر دو پنل را می‌بندد.
- پنل داوران دو فرم نظرسنجی (شفاهی و پوستر) دارد. این فرم‌ها فقط برای داوران و بر اساس تخصیص خودشان است.
- پنل مدیریت داوران **فرم نظرسنجی ندارد**؛ فقط مدیریت داوران/مقالات/تخصیص‌ها، مشاهده‌ی داوری‌های ثبت‌شده و لاگ رویدادهای داوران.
- مدیر شرکت‌کنندگان از «افزودن استاد» حساب با رمز اولیه می‌سازد. برای استاد غیر‌داور، نام، نام خانوادگی، ایمیل و وضعیت حساب قابل ویرایش است. استاد داور فقط خواندنی است، حتی اگر هنگام باز بودن فرم به داور تبدیل شود. این مدیر به تغییر مجوز داوری، مقاله‌ها و آرا دسترسی ندارد.
- در آمار، داور زیرمجموعهٔ اساتید است و دوباره شمرده نمی‌شود. تغذیه و اسکان فعلاً غیرفعال‌اند و امکان ثبت یا لغو رزرو وجود ندارد.
- `reviewer_admin` و `student_admin` فقط وارد پنل حوزهٔ خودشان می‌شوند؛ تلاش برای ورود به حوزهٔ دیگر پیام عمومی خطا می‌دهد.
- `superadmin` در هر چهار فرم ورود پذیرفته می‌شود و به هر سه سایت مدیریت دسترسی دارد.
- `creator_admin` فقط به بخش محتوا دسترسی دارد و هیچ دسترسی‌ای به کاربران، داوری یا داده‌های دانشجویی ندارد. ساخت و مدیریت حساب `creator_admin` فقط از پنل `/creator/admin/` و فقط توسط `superadmin` انجام می‌شود.
- `createsuperuser` به‌صورت خودکار نقش `superadmin` می‌دهد؛ حساب‌های superuser قدیمی هم با migration `accounts.0003_sync_superuser_roles` همگام می‌شوند.
- آخرین `superadmin` فعال نه از طریق پنل و نه با `create_admin` قابل تنزل/غیرفعال‌سازی نیست؛ حذف حساب جاری هم در پنل مسدود است.
- داوری که داوری نهایی ثبت‌شده دارد حذف نمی‌شود (برای حفظ نتایج)؛ به‌جای حذف او را غیرفعال کنید.
- غیرفعال‌کردن یک کاربر، نشست باز او را در اولین درخواست بعدی باطل می‌کند (به صفحه‌ی ورود همان حوزه هدایت می‌شود).
- فرم بازیابی رمز هر حوزه فقط کاربران همان حوزه (و `superadmin`) را می‌پذیرد؛ ایمیل کاربر حوزه‌ی دیگر بی‌صدا نادیده گرفته می‌شود.

- ورود اشتباه با نقش نادرست، همان پیام عمومی «نام کاربری یا رمز عبور نادرست است» را نشان می‌دهد (بدون افشای وجود کاربر).
- `django-axes` بعد از ۵ تلاش ناموفق، ورود را برای ۱۵ دقیقه بر اساس ترکیب «نام کاربری + IP» قفل می‌کند.
- `X-Forwarded-For` فقط از CIDRهای خصوصی/proxy مورد اعتماد خوانده می‌شود (`CONF_TRUSTED_PROXY_CIDRS`؛ پیش‌فرض شبکه‌های داخلی Docker). چون پورت ۸۰۰۰ روی هاست publish نیست، جعل هدر از بیرون ممکن نیست.
- رمزها با Argon2 هش می‌شوند.
- قالب‌ها فارسی و RTL هستند و هیچ CDN یا فونت/استایل بیرونی بارگذاری نمی‌شود.

### مدیریت محتوای سایت (creator_admin)

- پنل `creator_admin` در `/creator/admin/` است و فقط این مدل‌ها را نشان می‌دهد:
  `SiteSettings` (تک‌رکورد تنظیمات)، `Page` (صفحه‌های عمومی)، `Topic` (محورهای علمی)،
  `ImportantDate` (تاریخ‌های مهم) و `SiteFile` (فایل‌های بارگذاری‌شده) به‌همراه Audit فقط‌خواندنی.
- `creator_admin` به کاربران، مقالات، داوری‌ها یا داده‌های دانشجویی دسترسی ندارد.
- ساخت حساب مدیر محتوا: `superadmin` وارد `/creator/admin/` می‌شود و از بخش «کاربران» یک کاربر با نقش `مدیر محتوا` می‌سازد. نقش، `is_staff` و عضویت گروه `creator_admins` خودکار تنظیم می‌شود. همین کار با دستور `create_admin --role creator_admin` هم ممکن است.
- محتوای عمومی (صفحهٔ اصلی و `/p/<slug>/`) مستقیماً از دیتابیس رندر می‌شود؛ بنابراین نیازی به `collectstatic` یا restart پس از ویرایش محتوا نیست.
- فایل‌های بارگذاری‌شده در volume با نام `sbu_lapri_media_data` نگهداری می‌شوند. `backup.sh` آن را در `media_data.tar.gz` و `restore.sh` آن را (در صورت وجود) برمی‌گرداند.
- در `sites/conference.caddy` فقط `/assets/*` به‌صورت static از `conference-root` سرو می‌شود و بقیهٔ مسیرها (از جمله `/`) به Django پروکسی می‌شوند.

### چرخه‌ی داوری

1. **ورود داده**: مقالات، داوران و تخصیص‌ها با دستورهای CSV ایمپورت می‌شوند (بخش بعد).
2. **امتیازدهی**: داور برای هر مقاله یک فرم دارد.
   - فرم شفاهی: ۱۴ معیار؛ ۱۲ معیار «سخنران» با مجموع ۸۰ و ۲ معیار «قابلیت انتشار» با مجموع ۲۰؛ جمع کل ۱۰۰.
   - فرم پوستر: ۸ معیار با مجموع ۴۰.
   - ارقام فارسی/عربی در ورودی امتیاز پذیرفته و به عدد صحیح تبدیل می‌شوند.
3. **پیش‌نویس**: ذخیره‌ی ناقص مجاز است.
4. **ثبت نهایی**: نیازمند امتیاز همه‌ی معیارها، انتخاب «قابلیت انتشار» و «ارزیابی نهایی»، و برای فرم شفاهی متن نقاط قوت/ضعف است. جمع‌ها همیشه در سرور از امتیازهای ذخیره‌شده محاسبه می‌شوند؛ هیچ عدد ارسالی از مرورگر پذیرفته نمی‌شود.
5. **قفل نهایی**: پس از ثبت نهایی، داور نمی‌تواند آن را ویرایش کند (درخواست POST ویرایش `403` می‌دهد). در پنل مدیریت داوری، اقدام «بازگشایی داوری نهایی» رأی را به پیش‌نویس برمی‌گرداند و رویداد را در `AuditLog` ثبت می‌کند. این اقدام با فعال‌سازی دوبارهٔ دسترسی داور متفاوت است.
6. **نتایج**: صفحه‌ی `/reviewer/admin/reviews/review/results/` رتبه‌بندی مقالات را با فیلتر نوع/حوزه/سالن نمایش می‌دهد و خروجی CSV و XLSX می‌دهد. رتبه‌بندی پیش‌فرض میانگین امتیاز داوری‌های نهایی است (برای شفاهی: میانگین جمع سخنران؛ برای پوستر: میانگین جمع کل). این قاعده فقط در تابع `reviews.services.rank_value` تعریف شده و تغییر آن نیازی به تغییر جای دیگری ندارد.

> **فرض مستندشده:** متن فرم Word به «ردیف‌های ۱۳ تا ۱۵» اشاره می‌کند اما جدول در واقع ۱۴ ردیف دارد. مجموع ۱۰۰ تنها با ۱۴ ردیف (۸۰ + ۲۰) به‌دست می‌آید؛ بنابراین سامانه ۱۴ معیار شفاهی پیاده‌سازی شده است.

### داده‌های مرجع و ایمپورت CSV

دستورهای زیر idempotent هستند و تکرارشان داده‌ی تکراری نمی‌سازد:

```bash
# گروه‌ها، معیارها و محتوای اولیه (entrypoint هم خودکار اجرا می‌کند)
docker compose exec conference python manage.py setup_groups
docker compose exec conference python manage.py seed_criteria
docker compose exec conference python manage.py seed_content

# مقالات: code,title,presenter_name,corresponding_author,field,kind,session_hall
docker compose exec -T conference python manage.py import_papers - < papers.csv

# اساتید بدون داوری: username,first_name,last_name,email,initial_password
docker compose exec -T conference python manage.py import_professors - < professors.csv

# داوران: username,first_name,last_name,email,initial_password
docker compose exec -T conference python manage.py import_reviewers - < reviewers.csv

# تخصیص‌ها: paper_code,reviewer_username
docker compose exec -T conference python manage.py import_assignments - < assignments.csv

# دانشجویان: username,first_name,last_name,email,initial_password
docker compose exec -T conference python manage.py import_students - < students.csv
```

دستورهای CSV مسیر فایل می‌گیرند؛ برای stdin از `-` استفاده کنید. فایل باید UTF-8 (با یا بدون BOM) باشد. `kind` مقادیر `oral`/`poster` (و معادل‌های فارسی) را می‌پذیرد.

در فایل حساب‌ها `username` الزامی است. برای ورود بدون وابستگی به ایمیل، در ستون `initial_password` برای هر فرد رمز اولیهٔ قوی و متفاوت قرار دهید. فایل حاوی رمز را در مخزن یا مسیر عمومی نگذارید؛ رمز هر نفر را جداگانه و امن تحویل دهید و نسخهٔ حاوی رمز را نگه ندارید. کاربر می‌تواند پس از ورود رمز را تغییر دهد.

اگر ستون رمز وجود دارد، مقدار خالی یا نامعتبر برای حساب جدید کل عملیات را برمی‌گرداند. بدون این ستون، مانند قبل، حساب جدید تا تعیین رمز امکان ورود ندارد. ورود مجدد فایل، رمز کاربران موجود را تغییر نمی‌دهد. نام کاربری با نقش متفاوت پذیرفته نمی‌شود؛ برای تغییر دسترسی استاد از پنل مدیریت داوری استفاده کنید.

### ایمیل و SMTP

- اگر `CONF_SMTP_HOST` خالی باشد، ایمیل‌ها با backend کنسول فقط در لاگ کانتینر چاپ می‌شوند (مناسب تست).
- برای SMTP واقعی، متغیرهای `CONF_SMTP_*` را در `.env` پر کنید و `docker compose up -d` را دوباره اجرا کنید.
- لینک تنظیم رمز با `default_token_generator` ساخته می‌شود و ۳ روز اعتبار دارد. کاربرانی که هنوز رمز قابل استفاده ندارند هم می‌توانند این لینک را دریافت کنند.
- هر ارسال/تغییر رمز در AuditLog ثبت می‌شود.

### Audit و خروجی‌ها

- `AuditLog` رویدادهای ورود موفق/ناموفق، خروج، تغییر رمز، ذخیره‌ی پیش‌نویس، ثبت نهایی، بازگشایی، تغییرات مدیریتی و exportها را با کاربر، IP، area و جزئیات ثبت می‌کند.
- صفحه‌ی Audit در هر پنل فقط‌خواندنی است (افزودن/ویرایش/حذف `403`) و بر اساس area فیلتر می‌شود.
- اکشن‌های CSV روی مقالات، معیارها، تخصیص‌ها، داوری‌ها، کاربران و Audit موجودند؛ خروجی نتایج به‌صورت CSV و XLSX است. هر export یک رکورد Audit با فرمت و تعداد ردیف ثبت می‌کند.
- اکشن «تخصیص مقالات انتخاب‌شده به یک داور» امکان تخصیص گروهی از changelist مقالات را می‌دهد و تخصیص‌های تکراری را نادیده می‌گیرد.

### آزمون‌ها و بررسی محلی

سناریوهای آزمون در `conference/tests/` شامل این موارد هستند:

1. جداسازی نقش‌ها و ریدایرکت/۴۰۳ مناسب.
2. پیام یکسان برای رمز اشتباه و نقش اشتباه.
3. دسترسی سطح شیء: تخصیص داور دیگر `404`.
4. اعتبارسنجی امتیاز (منفی، بیش از حداکثر، غیرعدد) و پذیرش ارقام فارسی.
5. محاسبه‌ی جمع در سرور، نادیده‌گرفتن جمع ارسالی کلاینت، قفل پس از ثبت نهایی.
6. جداسازی سایت‌های مدیریت، ۴۰۴ بودن `/admin/`، فقط‌خواندنی بودن Audit.
7. ثبت Audit برای ورود موفق/ناموفق، ثبت نهایی و تغییرات مدیریتی.
8. محتوای دقیق خروجی CSV و XLSX و فیلتر شدن ردیف‌ها.
9. جداسازی پنل `creator_admin`، ممنوعیت مدیریت کاربران برای او، ساخت مدیر محتوا توسط superadmin، رندر محتوای قابل ویرایش در صفحهٔ عمومی و دسترسی‌پذیری فقط فایل‌های عمومی `/media/`.

10. حفظ پیش‌نویس و امتیاز صفر، کنترل تغییر معیار و تخصیص، حفظ نتایج نهایی و بازگشت به صفحهٔ درخواست‌شده پس از ورود.
11. واردکردن CSV با یا بدون BOM؛ شکست یک ردیف کل عملیات فایل را برمی‌گرداند. تغییر نقش کاربران از طریق واردکردن فایل مجاز نیست.
12. ورود مشترک استاد داور، تغییر و بازیابی رمز، لغو داوری در نشست فعال و جلوگیری از ثبت رأی مدیر داوری (`test_professor.py`).
13. تفکیک داشبورد مدیر و دانشجو، آمار بدون شمارش تکراری، محدودیت ویرایش داور، کنترل عضویت گروه و CSRF (`test_participants.py`).

14. نمایش بنرها، مسیرهای ورود، وضعیت ثبت‌نام، صفحات منتشرشدهٔ افراد و دسترسی دوگانهٔ داور (`test_landing.py`).
15. کنترل ثبت‌نام عمومی، قفل سراسری، اعتبارسنجی، هش رمز و ورود مستقیم به پنل متناظر (`test_registration.py`).

16. دو پوستر، سه گروه ارائه، صفحات کمیته و یلدا، بارگذاری پس‌زمینه و قطع دسترسی عمومی پس از لغو انتشار (`test_program.py`).

**نتیجهٔ بررسی محلی این نسخه:** ۱۳۲ آزمون Django با SQLite در حافظه و ۱۷ آزمون مستقل اسکریپت‌ها با Docker شبیه‌سازی‌شده موفق بودند. آزمون‌های `scripts/tests/test_operations.py` شامل راه‌اندازی، پشتیبان‌گیری، بازیابی و افزودن زیردامنه‌اند. این نتایج به معنی آزمون روی MySQL یا استقرار روی سرور نیستند.

اجرا داخل کانتینر با دیتابیس تست SQLite و ایمیل درون‌حافظه‌ای (بدون نیاز به مجوز ساخت دیتابیس در MySQL):

```bash
docker compose exec -T -e DJANGO_DB_ENGINE=sqlite -e DOMAIN=example.test \
  -e CONF_EMAIL_BACKEND=django.core.mail.backends.locmem.EmailBackend \
  conference python manage.py test tests -v 2
```

اجرای محلی بدون Docker (SQLite، فقط برای توسعه/CI):

```bash
cd conference
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
CONF_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(40))')" \
  DJANGO_DB_ENGINE=sqlite DOMAIN=example.test CONF_ALLOWED_HOSTS=testserver \
  CONF_EMAIL_BACKEND=django.core.mail.backends.locmem.EmailBackend python manage.py test tests -v 2
cd ..
# تست منطق اسکریپت‌ها با Docker شبیه‌سازی‌شده؛ بدون تماس با سرویس واقعی
python -m unittest discover -s scripts/tests -v
```

### به‌روزرسانی پس از تغییر کد

```bash
docker compose up -d --build conference
docker compose logs -f conference
```

`entrypoint.sh` در هر بار بالا آمدن، مایگریشن‌ها و داده‌های مرجع را idempotent اعمال می‌کند. برای ساخت مایگریشن جدید در توسعه:

```bash
docker compose exec conference python manage.py makemigrations
```

---

## رکوردهای DNS

در پنل registrar:

| Type | Name | Value |
|---|---|---|
| A | `@` | IP سرور |
| A | `conference` | IP سرور |

یا به‌جای رکورد `conference` می‌توانید یک رکورد wildcard بگذارید:

| Type | Name | Value |
|---|---|---|
| A | `*` | IP سرور |

**دو نکته‌ی مهم:**

1. رکورد wildcard دامنه‌ی bare (`sbu-lapri.ir` بدون زیردامنه) را پوشش **نمی‌دهد**؛ رکورد `@` همیشه لازم است.
2. گواهی TLS wildcard واقعی نیاز به چالش **DNS-01** دارد که خارج از محدوده‌ی این پروژه است. این پروژه برای هر host یک گواهی جدا با HTTP-01 می‌گیرد (که با wildcard DNS هم درست کار می‌کند).

قبل از بالا آوردن، بررسی کنید DNS درست resolve می‌شود:

```bash
dig +short sbu-lapri.ir
dig +short conference.sbu-lapri.ir
```

---

## Firewall

فقط این پورت‌ها را باز کنید:

```bash
# UFW (نمونه)
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw enable
```

پورت 3306 هرگز publish نمی‌شود و فقط داخل شبکه‌ی compose (`sbu_lapri_net`) در دسترس است.

---

## بررسی HTTPS و لاگ‌ها

```bash
# ریدایرکت HTTP به HTTPS
curl -I http://sbu-lapri.ir

# صفحه‌ی اصلی و صفحه‌ی کنفرانس
curl -I https://sbu-lapri.ir
curl -s https://conference.sbu-lapri.ir | head

# لاگ‌های Caddy (صدور گواهی، خطاهای ACME، درخواست‌ها)
docker compose logs -f caddy

# اعتبار گواهی
echo | openssl s_client -connect sbu-lapri.ir:443 -servername sbu-lapri.ir 2>/dev/null | openssl x509 -noout -dates -subject
```

تست محلی وقتی DNS هنوز به این سرور اشاره نمی‌کند:

```bash
curl --resolve sbu-lapri.ir:443:127.0.0.1 https://sbu-lapri.ir/
curl --resolve conference.sbu-lapri.ir:443:127.0.0.1 https://conference.sbu-lapri.ir/
```

اگر از **staging CA** استفاده می‌کنید گواهی trusted نیست؛ با `-k` یا `--cacert` تست کنید.

### خطای `SSL_ERROR_INTERNAL_ERROR_ALERT`

اگر مرورگر هنگام باز کردن `https://conference.<domain>/...` خطای
`SSL_ERROR_INTERNAL_ERROR_ALERT` می‌دهد، یعنی Caddy نتوانسته برای آن hostname
گواهی TLS تهیه/ارائه کند. این خطا به مسیر URL ربطی ندارد؛ اگر صفحهٔ اصلی باز
می‌شود معمولاً از کش یا اتصال قبلی مرورگر است.

ابتدا بررسی کنید دامنه واقعاً در DNS عمومی وجود دارد و به این سرور اشاره می‌کند:

```bash
getent ahosts sbu-lapri.ir
getent ahosts conference.sbu-lapri.ir
docker compose logs caddy | grep -iE 'acme|certificate|error|tls' | tail -30
```

اگر `getent` خروجی ندارد (NXDOMAIN)، Let's Encrypt هرگز نمی‌تواند گواهی صادر کند.
در این حالت باید دامنه ثبت/فعال شود و رکوردهای `A`/`AAAA` برای `@`، `www` و
`conference` به IP عمومی سرور اشاره کنند؛ همچنین پورت‌های 80 و 443 از اینترنت
باز باشند. سپس:

```bash
docker compose restart caddy
```

اگر دامنه عمداً فقط داخلی/آزمایشی است و نمی‌خواهید از Let's Encrypt استفاده کنید،
Caddy را روی CA داخلی خودش بگذارید:

```bash
# در .env
TLS_ISSUER=internal

docker compose up -d --force-recreate caddy

# استخراج گواهی ریشهٔ CA برای نصب روی کلاینت‌ها
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-root.crt
```

سپس `caddy-root.crt` را روی سیستم‌عامل و مرورگر خود به‌عنوان Root CA نصب کنید
(در Firefox: Settings → Privacy & Security → Certificates → View Certificates →
Authorities → Import). برای بازگشت به گواهی عمومی، `TLS_ISSUER=acme` بگذارید.

---

## افزودن subdomain

دو روش:

**الف) با اسکریپت (توصیه‌شده)** — فایل می‌سازد، `caddy validate` می‌گیرد و بدون downtime reload می‌کند:

```bash
scripts/add-subdomain.sh api conference 8000
```

این دستور فایل `sites/api.caddy` را با این محتوا می‌سازد:

```caddyfile
api.{$DOMAIN} {
	import security_headers
	encode zstd gzip
	reverse_proxy conference:8000
}
```

اگر validation شکست بخورد، فایل جدید حذف می‌شود و خطا چاپ می‌شود.

**ب) دستی** — یک فایل کوچک در `sites/` بسازید (مثلاً `sites/blog.caddy` با محتوای بالا) و:

```bash
docker compose exec -T caddy caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile
docker compose exec -T caddy caddy reload  --adapter caddyfile --config /etc/caddy/Caddyfile
```

فراموش نکنید رکورد DNS زیردامنه را هم اضافه کنید.

---

## بکاپ

```bash
scripts/backup.sh
```

خروجی در `backup/<UTC timestamp>/`:

| فایل | محتوا |
|---|---|
| `databases.sql` | dump منطقی هر دو دیتابیس (`--single-transaction --routines --triggers`) |
| `caddy_data.tar.gz` | volume گواهی‌ها (`sbu_lapri_caddy_data`) |
| `media_data.tar.gz` | فایل‌های بارگذاری‌شده (`sbu_lapri_media_data`)؛ در صورت وجود |
| `project.tar.gz` | پوشه‌ی پروژه به‌جز `backup/` و `.git` و محیط‌های `.venv` |
| `SHA256SUMS` | چک‌سام فایل‌های ورودی بازیابی (SQL، گواهی و در صورت وجود رسانه) |

اعتبارنامه‌ها **داخل container** از env خوانده می‌شوند و هیچ‌وقت روی command line هاست قرار نمی‌گیرند.

> بکاپ شامل `.env` و داده‌های دیتابیس است؛ دسترسی فایل‌ها را محدود نگه دارید.

---

## بازیابی

```bash
scripts/restore.sh backup/20240101T000000Z
```

اگر هر یک از volumeهای مقصد (دیتابیس، گواهی و در صورت وجود بکاپ رسانه، فایل‌های بارگذاری‌شده) داده دارد، اسکریپت **امتناع** می‌کند. پیش از توقف سرویس‌ها آرشیوها و چک‌سام بکاپ جدید بررسی می‌شوند. بکاپ دارای `.incomplete` قابل بازیابی نیست. برای بکاپ قدیمی بدون چک‌سام، کامل بودن SQL را جداگانه بررسی کنید. فقط از بکاپ مورد اعتماد استفاده کنید. دستور زیر داده‌های مقصد را **پاک و جایگزین** می‌کند:

```bash
scripts/restore.sh backup/20240101T000000Z --force
```

مراحل داخلی: توقف stack، پاک‌کردن `sbu_lapri_db_data` (در حالت `--force`)، بالا آوردن `db` و انتظار برای `healthy`، بازیابی dump (که خودش `CREATE DATABASE`/`USE` دارد، پس نام دیتابیس داده نمی‌شود)، بازیابی volume گواهی‌ها، و در پایان `docker compose up -d`.

---

## مهاجرت به سرور جدید

1. **قبل از هر چیز** TTL رکوردهای DNS را به مقدار کم (مثلاً 300 ثانیه) کاهش دهید و چند ساعت صبر کنید.
2. روی سرور قدیمی بکاپ بگیرید: `scripts/backup.sh`
3. پوشه‌ی پروژه + آخرین پوشه‌ی `backup/` را به سرور جدید منتقل کنید (مثلاً `rsync -av`).
4. روی سرور جدید Docker/Compose را نصب کنید و مطمئن شوید پورت‌ها باز هستند.
5. در پوشه‌ی پروژه:
   ```bash
   scripts/restore.sh backup/<timestamp> --force
   ```
6. رکوردهای A دامنه را به IP سرور جدید تغییر دهید.
7. تست: `curl -I https://sbu-lapri.ir` و `scripts/check.sh` (با `SKIP_HTTPS=1` تا DNS propagate شود).
8. پس از پایدار شدن، سرور قدیمی را خاموش کنید و TTL را به مقدار قبلی برگردانید.

نکته: اگر پوشه‌ی پروژه را کپی می‌کنید، `.env` هم همراه آن می‌آید؛ پسوردهای دیتابیس باید همان قبلی‌ها باشند تا بازیابی بدون تناقض انجام شود.

---

## Let's Encrypt: rate limit و staging

- Let's Encrypt سقف‌هایی دارد: حدوداً ۵۰ گواهی برای هر دامنه در هفته و ۵ خطای validation در هر hostname در ساعت. در تست‌های مکرر به این سقف می‌خورید.
- برای تست، CA را در `.env` به **staging** تغییر دهید (نیازی به ویرایش Caddyfile نیست):
  ```dotenv
  ACME_CA=https://acme-staging-v02.api.letsencrypt.org/directory
  ```
  گواهی staging در مرورگر معتبر نیست؛ برای تست از `curl -k` یا `CHECK_INSECURE=1 scripts/check.sh` استفاده کنید.
- بعد از موفقیت تست، برگردانید به production:
  ```dotenv
  ACME_CA=https://acme-v02.api.letsencrypt.org/directory
  ```
  سپس:
  ```bash
  docker compose restart caddy
  ```
  اگر گواهی staging قبلاً ذخیره شده باشد، ممکن است لازم باشد `sbu_lapri_caddy_data` پاک شود (فقط در محیط تست!).
- `ACME_EMAIL` اختیاری است؛ اگر خالی باشد compose یک آدرس dummy جایگزین می‌کند تا Caddy هنگام startup خطا ندهد.

---

## عیب‌یابی سرورهای داخل ایران

### دسترسی کند/مسدود به Let's Encrypt

- اگر ACME timeout می‌دهد، ابتدا با staging تست کنید تا مطمئن شوید مشکل DNS/فایروال نیست.
- **ZeroSSL** به‌عنوان CA جایگزین: در Caddyfile مقدار `acme_ca` را به endpoint زیر تغییر دهید:
  ```caddyfile
  acme_ca https://acme.zerossl.com/v2/DV90
  ```
  ZeroSSL به **EAB** نیاز دارد (Key ID و HMAC Key از پنل آن‌ها). این مقادیر با block تنظیمات issuer در Caddyfile اعمال می‌شوند:
  ```caddyfile
  tls {
      issuer acme {
          ca https://acme.zerossl.com/v2/DV90
          eab {
              key_id <KEY_ID>
              mac_key <HMAC_KEY>
          }
      }
  }
  ```
  (این کار نیاز به ویرایش Caddyfile دارد و صرفاً با `.env` انجام نمی‌شود.)
- اگر HTTP-01 کلاً بسته است، گزینه‌ی بعدی DNS-01 است که خارج از محدوده‌ی این پروژه است.

### دسترسی کند/مسدود به Docker Hub

- اگر build با خطای `403 Forbidden` روی `python:3.12.8-slim-bookworm` متوقف شد، تصویر پایه‌ی اپلیکیشن را از یک mirror بگیرید. متغیر `PYTHON_IMAGE` در `.env` این کار را بدون تغییر Dockerfile انجام می‌دهد:
  ```bash
  echo 'PYTHON_IMAGE=public.ecr.aws/docker/library/python:3.12.8-slim-bookworm' >> .env
  sudo docker compose build --no-cache conference
  sudo docker compose up -d
  ```
  گزینه‌های جایگزین: `docker.arvancloud.ir/python:3.12.8-slim-bookworm` یا هر mirror دیگری که manifest همان tag را ارائه می‌دهد.
- از registry mirror استفاده کنید (در `/etc/docker/daemon.json`):
  ```json
  {
    "registry-mirrors": ["https://docker.arvancloud.ir"]
  }
  ```
  سپس `systemctl restart docker`.
- یا تصاویر را روی یک ماشین با دسترسی آزاد آماده و به‌صورت offline منتقل کنید:
  ```bash
  # روی ماشین با اینترنت
  docker pull caddy:2.8.4
  docker pull mysql:8.4
  docker pull python:3.12.8-slim-bookworm
  docker pull alpine:3.20
  docker save caddy:2.8.4 mysql:8.4 python:3.12.8-slim-bookworm alpine:3.20 | gzip > images.tar.gz

  # انتقال فایل به سرور، سپس
  gunzip -c images.tar.gz | docker load
  ```
  (تصویر `alpine` برای اسکریپت‌های backup/restore لازم است.)
- قبل از `docker compose up -d` مطمئن شوید هر تصویر لازم موجود است: `docker images`.

---

## چک‌لیست پذیرش (Acceptance Criteria)

`scripts/check.sh` همه‌ی موارد زیر را بررسی و به‌ازای هرکدام PASS/FAIL چاپ می‌کند:

1. `docker compose config` بدون خطا و بدون warning متغیر تعریف‌نشده.
2. `docker compose up -d` هر سه سرویس `caddy`، `db` و `conference` را بالا می‌آورد و `db` وضعیت `healthy` می‌گیرد.
3. هر دو دیتابیس وجود دارند؛ `${DB_USER}` فقط `${DB_NAME}` و `${CONF_DB_USER}` فقط `${CONF_DB_NAME}` را می‌بیند؛ هر دو `utf8mb4`.
4. پورت 3306 (و پورت 8000 اپلیکیشن) روی هاست publish نشده است.
5. `http://<domain>` به HTTPS ریدایرکت می‌شود؛ دامنه‌ی اصلی صفحه‌ی placeholder و `conference.<domain>` صفحهٔ اصلی کنفرانس را برمی‌گرداند؛ `/assets/css/style.css` هم static سرو می‌شود (با پشتیبانی `curl --resolve` و staging).
6. `caddy validate` پاس می‌شود؛ فقط با `RUN_SITE_TEST=1` یک زیردامنهٔ موقت اضافه و سپس حذف می‌شود.
7. فقط با `RUN_RESTORE_TEST=1` آزمون مخرب بازیابی اجرا می‌شود. این گزینه با `--force` داده‌ها را پاک می‌کند؛ فقط برای محیط آزمایشی دورریختنی با volumeهای کاملاً جداست. تغییر نام پوشه کافی نیست، چون نام volumeها ثابت است.
8. `.env` در `.gitignore` است و رمزهای دیتابیس در فایل‌های تحت کنترل Git پیدا نمی‌شوند.
9. `/reviewer/login/`، `/student/login/` و `/creator/login/` با کد ۲۰۰ توسط اپلیکیشن سرو می‌شوند؛ `/_static/css/app.css` با کد ۲۰۰ برمی‌گردد؛ `/admin/` کد ۴۰۴ می‌دهد.
10. تست‌های Django داخل کانتینر با SQLite و ایمیل درون‌حافظه‌ای اجرا می‌شوند. این تست‌ها جای آزمون جداگانهٔ MySQL را نمی‌گیرند.

### دستورهای اجرای پذیرش

```bash
cd sbu-lapri

# 0) پیش‌نیاز: .env ساخته شده باشد
scripts/init-env.sh

# 1) بررسی پیش‌فرض؛ سرویس‌ها را بالا می‌آورد، بازیابی و تغییر زیردامنه غیرفعال است
scripts/check.sh

# 2) همان چک‌لیست، وقتی DNS/گواهی هنوز آماده نیست
SKIP_HTTPS=1 scripts/check.sh

# 3) فقط در محیط آزمایشی، همراه با آزمون زیردامنهٔ موقت
RUN_SITE_TEST=1 scripts/check.sh

# 4) با staging CA
CHECK_INSECURE=1 scripts/check.sh
```

خروجی در پایان خلاصه می‌دهد: `PASS: n  FAIL: n  SKIP: n` و در صورت وجود FAIL با کد غیرصفر خارج می‌شود.

### بررسی‌های دستی معادل

```bash
# 1
docker compose config -q && echo OK

# 2
docker compose up -d && docker compose ps

# 3
docker compose exec -T db bash -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot -e "SHOW DATABASES;"'
docker compose exec -T db bash -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u"$MYSQL_USER" -e "SHOW DATABASES;"'
docker compose exec -T db bash -c 'MYSQL_PWD="$CONF_DB_PASSWORD" mysql -u"$CONF_DB_USER" -e "SHOW DATABASES;"'

# 4
docker compose port db 3306   # باید خطا بدهد

# 5
curl -I http://sbu-lapri.ir
curl -s https://conference.sbu-lapri.ir
curl -s -o /dev/null -w '%{http_code}\n' https://conference.sbu-lapri.ir/reviewer/login/   # 200
curl -s -o /dev/null -w '%{http_code}\n' https://conference.sbu-lapri.ir/student/login/    # 200
curl -s -o /dev/null -w '%{http_code}\n' https://conference.sbu-lapri.ir/creator/login/     # 200
curl -s -o /dev/null -w '%{http_code}\n' https://conference.sbu-lapri.ir/_static/css/app.css # 200
curl -s -o /dev/null -w '%{http_code}\n' https://conference.sbu-lapri.ir/admin/              # 404

# 5b) آزمون‌های اپلیکیشن
docker compose exec -T -e DJANGO_DB_ENGINE=sqlite -e DOMAIN=example.test \
  -e CONF_EMAIL_BACKEND=django.core.mail.backends.locmem.EmailBackend \
  conference python manage.py test tests -v 2

# 6
docker compose exec -T caddy caddy validate --adapter caddyfile --config /etc/caddy/Caddyfile
scripts/add-subdomain.sh test conference 8000 && rm sites/test.caddy
docker compose exec -T caddy caddy reload --adapter caddyfile --config /etc/caddy/Caddyfile

# 7) بکاپ؛ بازیابی اجباری را روی سرور اصلی برای آزمایش اجرا نکنید
scripts/backup.sh
```

---

## نکات امنیتی

- `.env` هرگز commit نمی‌شود؛ اسکریپت راه‌اندازی برای هر رمز ۳۲ بایت تصادفی با `openssl rand` تولید و به‌صورت ۶۴ رقم هگزادسیمال ذخیره می‌کند.
- کاربر `root` دیتابیس فقط برای admin و اسکریپت‌های init استفاده می‌شود؛ هیچ اپلیکیشنی از root استفاده نمی‌کند.
- هر کاربر اپلیکیشن فقط به دیتابیس خودش privilege دارد.
- پورت 3306 روی هاست باز نیست.
- هدرهای امنیتی پایه (`nosniff`، `frame deny`، `referrer policy`) در snippet مشترک `security_headers` تعریف شده و توسط همه‌ی سایت‌ها import می‌شود.
- بکاپ‌ها شامل secret و داده‌ی واقعی هستند؛ آن‌ها را رمزگذاری یا در محل امن نگه دارید.
- رمزهای کاربران با **Argon2** هش می‌شوند.
- **django-axes** پس از ۵ تلاش ناموفق، ورود را ۱۵ دقیقه بر اساس «نام کاربری + IP» قفل می‌کند.
- `X-Forwarded-For` فقط از proxyهای داخلی/Docker خوانده می‌شود؛ پورت اپلیکیشن روی هاست باز نیست.
- پروژه هیچ کاربر یا رمز پیش‌فرضی ندارد؛ نخستین `superuser` را دستی بسازید.
- مسیر `/admin/` غیرفعال است؛ دسترسی مدیریتی فقط از سه مسیر `/reviewer/admin/`، `/student/admin/` و `/creator/admin/` و بر اساس گروه‌های `reviewer_admins` / `student_admins` / `creator_admins` ممکن است.
- تمام ورودی‌های امتیاز در سرور اعتبارسنجی و جمع‌ها در سرور محاسبه می‌شوند؛ قفل داوری نهایی نیز سمت سرور اعمال می‌شود.
