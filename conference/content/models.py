"""Editable content for the public conference website.

The landing page and any extra pages are rendered by Django from these
models, so the ``creator_admin`` role can change the site without touching
files on disk.
"""
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.urls import reverse
from PIL import Image


def background_path(instance, name):
    return f'backgrounds/{instance._meta.model_name}/{uuid4().hex}.{name.rsplit(".", 1)[-1].lower()}'


def validate_background(value):
    formats = {'jpg': 'JPEG', 'jpeg': 'JPEG', 'png': 'PNG', 'webp': 'WEBP'}
    try:
        if value.size > 5 * 1024 * 1024:
            raise ValidationError('حداکثر حجم تصویر ۵ مگابایت است.')
        value.seek(0)
        with Image.open(value) as image:
            if image.format != formats.get(value.name.rsplit('.', 1)[-1].lower()):
                raise ValidationError('نوع تصویر و پسوند آن باید یکسان و از نوع JPEG، PNG یا WebP باشد.')
            if image.width * image.height > 20000000 or getattr(image, 'is_animated', False):
                raise ValidationError('تصویر ثابت با حداکثر ۲۰ مگاپیکسل انتخاب کنید.')
            image.verify()
        value.seek(0)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError('فایل تصویر معتبر نیست.') from exc


class Illustrated(models.Model):
    background = models.ImageField('تصویر پس‌زمینه', blank=True, upload_to=background_path,
                                   validators=[validate_background], help_text='JPEG، PNG یا WebP؛ حداکثر ۵ مگابایت')

    class Meta:
        abstract = True


SESSIONS = (('general', 'سخنرانی عمومی'), ('oral', 'ارائه شفاهی'), ('poster', 'ارائه پوستر'))
DAYS = (('day1', 'روز اول'), ('day2', 'روز دوم'))
COMMITTEES = (('science', 'کمیتهٔ علمی'), ('executive', 'کمیتهٔ اجرایی'), ('student', 'کمیتهٔ دانشجویی'))


class ProgramBlock(Illustrated):
    slot = models.CharField('جایگاه', max_length=20, unique=True,
                            choices=DAYS + SESSIONS + COMMITTEES + (('yalda', 'یلدای کوانتومی'),))
    title = models.CharField('عنوان', max_length=200, blank=True)
    subtitle = models.CharField('زیرعنوان، تاریخ یا مکان', max_length=240, blank=True)
    body = models.TextField('متن', blank=True, help_text='هر برنامه یا نام را در یک خط بنویسید.')
    yalda_mobile = models.ImageField('بنر موبایل یلدا', blank=True, upload_to=background_path,
                                     validators=[validate_background])
    poster_image = models.ImageField(
        'تصویر برنامه (جایگزین جدول)',
        blank=True,
        upload_to=background_path,
        validators=[validate_background],
        help_text='در صورت آپلود، به‌جای جدول برنامه به‌صورت کامل و فیت‌شده نمایش داده می‌شود.',
    )
    is_published = models.BooleanField('منتشر شود', default=False)
    is_locked = models.BooleanField(
        'غیرفعال و محو (بلندر) شود',
        default=False,
        help_text='با فعال‌سازی، این بخش روی سایت محو و قفل می‌شود و پیام زیر روی آن نمایش داده می‌شود.',
    )
    lock_message = models.CharField(
        'متن پیام روی بخش غیرفعال',
        max_length=240,
        blank=True,
        default='مهلت استفاده از این بخش به پایان رسیده است.',
    )

    class Meta:
        verbose_name = 'بخش برنامه'
        verbose_name_plural = 'پوسترها، اسلایدها، کمیته و یلدای کوانتومی'
        ordering = ('pk',)

    def __str__(self):
        return self.get_slot_display()


class DayProgramItem(models.Model):
    day = models.CharField('روز', max_length=10, choices=DAYS, db_index=True)
    time_text = models.CharField('ساعت', max_length=80, help_text='مثلاً ۰۹:۰۰ تا ۱۰:۳۰')
    title = models.CharField('عنوان برنامه', max_length=200)
    detail = models.CharField('سخنران یا توضیح', max_length=240, blank=True)
    order = models.PositiveSmallIntegerField('ترتیب نمایش', default=0)
    is_published = models.BooleanField('منتشر شود', default=True)

    class Meta:
        verbose_name = 'آیتم برنامه روزانه'
        verbose_name_plural = 'جدول برنامه روز اول و روز دوم'
        ordering = ('day', 'order', 'pk')

    def __str__(self):
        return f"{self.get_day_display()} — {self.time_text} — {self.title}"


class ScientificCommitteeMember(models.Model):
    name = models.CharField('نام و نام خانوادگی', max_length=180)
    role_title = models.CharField('سمت در کمیته', max_length=180, blank=True)
    affiliation = models.CharField('دانشگاه یا وابستگی سازمانی', max_length=240, blank=True)
    description = models.TextField('اطلاعات تکمیلی', blank=True)
    photo = models.ImageField('عکس عضو', blank=True, upload_to=background_path,
                              validators=[validate_background],
                              help_text='JPEG، PNG یا WebP؛ حداکثر ۵ مگابایت')
    order = models.PositiveSmallIntegerField('ترتیب نمایش', default=0)
    is_published = models.BooleanField('منتشر شود', default=True)

    class Meta:
        verbose_name = 'عضو کمیته علمی'
        verbose_name_plural = 'اسلایدهای کمیته علمی'
        ordering = ('order', 'pk')

    def __str__(self):
        return self.name


class YaldaSection(Illustrated):
    key = models.CharField('بخش', max_length=16, unique=True, choices=(
        ('golden', 'فوتون طلایی'), ('yalda', 'فوتون یلدایی'),
        ('chess', 'هزارتوی اپتوژنتیک'), ('innovation', 'چالش نوآوری'),
    ))
    eyebrow = models.CharField('برچسب بخش', max_length=160, blank=True)
    title = models.CharField('عنوان', max_length=200)
    description = models.TextField('معرفی', blank=True)
    poster = models.ImageField('پوستر مسابقه', blank=True, upload_to=background_path,
                               validators=[validate_background])
    is_published = models.BooleanField('منتشر شود', default=True)
    is_locked = models.BooleanField(
        'غیرفعال و محو (بلندر) شود',
        default=False,
        help_text='با فعال‌سازی، بخش روی سایت محو و قفل می‌شود و تمام عملیات ثبت‌نام/ارسال/رأی در سرور مسدود می‌گردد.',
    )
    lock_message = models.CharField(
        'متن پیام روی بخش غیرفعال',
        max_length=240,
        blank=True,
        default='مهلت استفاده از این بخش به پایان رسیده است.',
    )
    submissions_open = models.BooleanField('ارسال اثر یا ثبت‌نام بازی باز است', default=True)
    voting_open = models.BooleanField('رأی‌گیری باز است', default=True)

    class Meta:
        ordering = ('pk',)
        verbose_name = 'بخش یلدای کوانتومی'
        verbose_name_plural = 'بخش‌ها و برترین‌های یلدای کوانتومی'

    def __str__(self):
        return self.title


class YaldaWinner(Illustrated):
    section = models.ForeignKey(YaldaSection, related_name='winners', on_delete=models.CASCADE)
    rank = models.PositiveSmallIntegerField('رتبه', choices=((1, 'اول'), (2, 'دوم'), (3, 'سوم')))
    name = models.CharField('نام فرد یا تیم', max_length=160)
    detail = models.CharField('توضیح یا امتیاز', max_length=200, blank=True)

    class Meta:
        ordering = ('rank',)
        verbose_name = 'برگزیده'
        verbose_name_plural = 'برگزیدگان دستی (در مسابقات عکس جایگزین رتبه‌بندی خودکار می‌شوند)'
        constraints = (
            models.UniqueConstraint(fields=('section', 'rank'), name='yalda_unique_rank'),
            models.CheckConstraint(condition=models.Q(rank__range=(1, 3)), name='yalda_first_three'),
        )

    def __str__(self):
        return self.name


class SiteSettings(Illustrated):
    """A singleton row with the global texts of the public site."""

    site_title = models.CharField(
        max_length=200,
        default="سی‌وسومین کنفرانس اپتیک و فوتونیک ایران",
        verbose_name="عنوان سایت",
    )
    short_title = models.CharField(
        max_length=120,
        default="کنفرانس اپتیک و فوتونیک ایران",
        verbose_name="عنوان کوتاه",
    )
    meta_description = models.TextField(
        blank=True,
        verbose_name="توضیح متا (SEO)",
        help_text="توضیح کوتاه صفحه برای موتورهای جستجو.",
    )

    hero_eyebrow = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="خط بالای عنوان",
        default="دانشگاه شهید بهشتی · پژوهشکده لیزر و پلاسما",
    )
    hero_title = models.CharField(
        max_length=200,
        default="سی‌وسومین کنفرانس اپتیک و فوتونیک ایران",
        verbose_name="عنوان اصلی",
    )
    hero_subtitle = models.CharField(
        max_length=200,
        blank=True,
        default="و نوزدهمین کنفرانس مهندسی و فناوری فوتونیک ایران",
        verbose_name="زیرعنوان",
    )
    hero_lead = models.TextField(
        blank=True,
        verbose_name="متن معرفی",
        default=(
            "گردهمایی پژوهشگران، استادان، متخصصان و دانشجویان برای ارائهٔ "
            "تازه‌ترین دستاوردهای علمی و فناوری در حوزهٔ اپتیک، فوتونیک و پلاسما."
        ),
    )
    venue = models.CharField(
        max_length=150,
        blank=True,
        default="تهران، دانشگاه شهید بهشتی",
        verbose_name="محل برگزاری",
    )
    event_date_text = models.CharField(
        max_length=150,
        blank=True,
        default="به‌زودی اعلام می‌شود",
        verbose_name="زمان برگزاری",
    )

    about_kicker = models.CharField(
        max_length=100, blank=True, default="دربارهٔ کنفرانس", verbose_name="تیتر کوچک درباره"
    )
    about_title = models.CharField(
        max_length=200,
        blank=True,
        default="محلی برای هم‌افزایی جامعهٔ اپتیک و فوتونیک کشور",
        verbose_name="عنوان درباره",
    )
    about_body = models.TextField(
        blank=True,
        verbose_name="متن درباره (HTML)",
        help_text="می‌توانید از تگ‌های سادهٔ HTML مانند <p> و <strong> استفاده کنید.",
        default=(
            "<p>کنفرانس اپتیک و فوتونیک ایران با هدف ایجاد بستری برای تبادل دانش، "
            "معرفی پژوهش‌های بنیادین و کاربردی و توسعهٔ همکاری‌های علمی میان "
            "دانشگاه‌ها، پژوهشکده‌ها و صنعت برگزار می‌شود.</p>"
            "<p>در این دوره نیز برنامه‌هایی شامل سخنرانی‌های کلیدی، ارائهٔ مقالات، "
            "نشست‌های تخصصی و کارگاه‌های علمی در نظر گرفته شده است.</p>"
        ),
    )

    topics_kicker = models.CharField(
        max_length=100, blank=True, default="محورهای علمی", verbose_name="تیتر کوچک محورها"
    )
    topics_title = models.CharField(
        max_length=200, blank=True, default="حوزه‌های اصلی کنفرانس", verbose_name="عنوان محورها"
    )
    topics_lead = models.TextField(
        blank=True,
        default="مقالات و دستاوردهای علمی در محورهای زیر پذیرفته و بررسی می‌شوند.",
        verbose_name="توضیح محورها",
    )

    committee_title = models.CharField(
        max_length=200, default='کمیته علمی', verbose_name='عنوان بخش کمیته علمی'
    )

    dates_kicker = models.CharField(
        max_length=100, blank=True, default="برنامهٔ زمانی", verbose_name="تیتر کوچک تاریخ‌ها"
    )
    dates_title = models.CharField(
        max_length=200, blank=True, default="تاریخ‌های مهم", verbose_name="عنوان تاریخ‌ها"
    )
    dates_lead = models.TextField(
        blank=True,
        default="تاریخ‌های دقیق فراخوان، ارسال و داوری مقالات از همین صفحه اعلام می‌شود.",
        verbose_name="توضیح تاریخ‌ها",
    )

    footer_text = models.CharField(
        max_length=250,
        blank=True,
        default="دبیرخانهٔ کنفرانس · پژوهشکده لیزر و پلاسما، دانشگاه شهید بهشتی",
        verbose_name="متن پانوشت",
    )
    footer_note = models.TextField(
        blank=True,
        default="این صفحه در حال تکمیل است و اطلاعات تکمیلی به‌تدریج منتشر می‌شود.",
        verbose_name="یادداشت پانوشت",
    )
    footer_organizer = models.CharField(
        max_length=250,
        blank=True,
        default="برگزارکننده: پژوهشکده لیزر و پلاسما، دانشگاه شهید بهشتی",
        verbose_name="برگزارکننده در پانوشت",
    )
    footer_copyright = models.CharField(
        max_length=250,
        blank=True,
        default="© ۱۴۰۵ تمامی حقوق برای دبیرخانهٔ کنفرانس محفوظ است.",
        verbose_name="متن کپی‌رایت کنفرانس در پانوشت",
    )
    contact_email = models.EmailField(blank=True, verbose_name="ایمیل تماس")
    contact_phone = models.CharField(max_length=50, blank=True, verbose_name="تلفن تماس")

    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین ویرایش")

    class Meta:
        verbose_name = "تنظیمات سایت"
        verbose_name_plural = "تنظیمات سایت"

    def __str__(self):
        return "تنظیمات سایت"

    def save(self, *args, **kwargs):
        # Guarantee a single row with a fixed primary key.
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj


class ImportantDate(Illustrated):
    category = models.CharField('بخش زمان‌بندی', max_length=20, default='dates',
                                choices=(('dates', 'تاریخ‌های مهم'),) + SESSIONS)
    label = models.CharField(max_length=100, blank=True, verbose_name="برچسب مرحله")
    title = models.CharField(max_length=200, verbose_name="عنوان")
    date_text = models.CharField(
        max_length=150, blank=True, default="به‌زودی", verbose_name="زمان"
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب")
    is_published = models.BooleanField(default=True, verbose_name="منتشر شود")

    class Meta:
        verbose_name = "تاریخ مهم"
        verbose_name_plural = "تاریخ‌های مهم"
        ordering = ("order", "pk")

    def __str__(self):
        return f"{self.title} — {self.date_text}"


class Topic(Illustrated):
    class Icon(models.TextChoices):
        LASER = "laser", "اپتیک و لیزر"
        QUANTUM = "quantum", "کوانتومی"
        NANO = "nano", "نانو"
        SPECTROSCOPY = "spectroscopy", "طیف‌سنجی"
        PLASMA = "plasma", "پلاسما"
        MEDICAL = "medical", "پزشکی"

    title = models.CharField(max_length=150, verbose_name="عنوان")
    description = models.TextField(blank=True, verbose_name="توضیح")
    icon = models.CharField(
        max_length=20, choices=Icon.choices, default=Icon.LASER, verbose_name="نشانک"
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب")
    is_published = models.BooleanField(default=True, verbose_name="منتشر شود")

    class Meta:
        verbose_name = "محور علمی"
        verbose_name_plural = "محورهای علمی"
        ordering = ("order", "pk")

    def __str__(self):
        return self.title


def page_document_path(instance, filename):
    return f'page-documents/{uuid4().hex}{Path(filename).suffix.lower()}'


def validate_page_document(value):
    """Keep the public inline viewer restricted to browser-native safe formats."""
    extension = Path(value.name).suffix.lower()
    formats = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}
    try:
        if value.size > 20 * 1024 * 1024:
            raise ValidationError('حجم فایل نباید بیشتر از ۲۰ مگابایت باشد.')
        value.seek(0)
        if extension == '.pdf':
            if value.read(5) != b'%PDF-':
                raise ValidationError('فایل PDF معتبر نیست.')
            value.seek(max(value.size - 4096, 0))
            if b'%%EOF' not in value.read():
                raise ValidationError('فایل PDF معتبر نیست.')
        elif extension in formats:
            with Image.open(value) as image:
                if image.format != formats[extension] or image.width * image.height > 20000000 or getattr(image, 'is_animated', False):
                    raise ValidationError('تصویر ثابت JPEG، PNG یا WebP با حداکثر ۲۰ مگاپیکسل انتخاب کنید.')
                image.verify()
        else:
            raise ValidationError('فقط فایل‌های PDF، JPEG، PNG یا WebP قابل نمایش هستند.')
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValidationError('فایل انتخاب‌شده معتبر نیست.') from exc
    finally:
        value.seek(0)


class Page(Illustrated):
    slug = models.SlugField(
        max_length=160,
        unique=True,
        allow_unicode=True,
        verbose_name="نشانی (slug)",
        help_text="بخشی از آدرس صفحه، مثلاً «درباره». فقط حروف، عدد، خط تیره و زیرخط.",
    )
    title = models.CharField(max_length=200, verbose_name="عنوان")
    meta_description = models.TextField(blank=True, verbose_name="توضیح متا (SEO)")
    body = models.TextField(
        blank=True,
        verbose_name="محتوا (HTML)",
        help_text="می‌توانید از تگ‌های HTML استفاده کنید. این محتوا فقط توسط مدیران محتوا نوشته می‌شود.",
    )
    document = models.FileField(
        'فایل نمایش تمام‌صفحه', blank=True, upload_to=page_document_path,
        validators=[validate_page_document],
        help_text='اختیاری؛ PDF یا تصویر JPEG/PNG/WebP، حداکثر ۲۰ مگابایت. با بارگذاری فایل، به‌جای متن صفحه نمایش داده می‌شود.',
    )
    show_in_nav = models.BooleanField(default=True, verbose_name="نمایش در منو")
    nav_label = models.CharField(
        max_length=120, blank=True, verbose_name="برچسب منو", help_text="خالی = عنوان صفحه"
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب")
    is_published = models.BooleanField(default=True, verbose_name="منتشر شود")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ایجاد")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین ویرایش")

    class Meta:
        verbose_name = "صفحه"
        verbose_name_plural = "صفحات"
        ordering = ("order", "title")

    def __str__(self):
        return self.title

    @property
    def menu_label(self):
        return self.nav_label or self.title

    @property
    def document_extension(self):
        if not self.document:
            return ""
        return Path(self.document.name).suffix.lower()

    @property
    def is_pdf_document(self):
        return self.document_extension == ".pdf"

    def get_absolute_url(self):
        return reverse("content:page", kwargs={"slug": self.slug})


class SiteFile(Illustrated):
    title = models.CharField(max_length=200, verbose_name="عنوان")
    description = models.CharField(
        max_length=300, blank=True, verbose_name="توضیح کوتاه"
    )
    file = models.FileField(upload_to="site-files/%Y/%m/", verbose_name="فایل")
    is_public = models.BooleanField(
        default=True,
        verbose_name="قابل استفاده در سایت",
        help_text="فایل‌های عمومی از آدرس /media/... قابل دسترسی‌اند.",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان بارگذاری")

    class Meta:
        verbose_name = "فایل سایت"
        verbose_name_plural = "فایل‌های سایت"
        ordering = ("-uploaded_at",)

    def __str__(self):
        return self.title

    @property
    def filename(self):
        return self.file.name.rsplit("/", 1)[-1]

    @property
    def is_pdf(self):
        return Path(self.file.name).suffix.lower() == ".pdf" if self.file else False


from .yalda_copy import AREA_CHOICES
from .yalda_models import OptoMazeAttempt, OptoMazeRunSession, OptoMazeScore, YaldaEntry, YaldaField, YaldaSignup, YaldaVote  # noqa: F401


class TextGroup(models.Model):
    area = models.CharField('بخش', max_length=24, unique=True, choices=AREA_CHOICES)
    overrides = models.JSONField('متن‌های سفارشی', default=dict, blank=True)

    class Meta:
        ordering = ('pk',)
        verbose_name = 'گروه متون صفحه'
        verbose_name_plural = 'متن‌های صفحات و بخش‌ها'

    def __str__(self):
        return self.get_area_display()

    @classmethod
    def overrides_map(cls, areas=None):
        qs = cls.objects.all()
        if areas is not None:
            qs = qs.filter(area__in=areas)
        return dict(qs.values_list('area', 'overrides'))


class ChatWidgetSettings(models.Model):
    """Singleton row controlling the floating live-chat avatar and panel."""

    class Theme(models.TextChoices):
        ICY = "icy", "روشن یخی (پیش‌فرض)"
        TEAL = "teal", "فیروزه‌ای کوانتومی"

    class LauncherSize(models.TextChoices):
        SMALL = "sm", "کوچک (۸۸ پیکسل)"
        MEDIUM = "md", "ایده‌آل / متوسط (۱۲۰ پیکسل)"
        LARGE = "lg", "بزرگ (۱۴۴ پیکسل)"

    is_enabled = models.BooleanField(
        default=True,
        verbose_name="فعال‌سازی ویجت چت آنلاین",
    )
    default_theme = models.CharField(
        max_length=16,
        choices=Theme.choices,
        default=Theme.ICY,
        verbose_name="پوستهٔ پیش‌فرض چت",
    )
    allow_theme_toggle = models.BooleanField(
        default=True,
        verbose_name="نمایش دکمهٔ تغییر رنگ",
    )
    launcher_size = models.CharField(
        max_length=8,
        choices=LauncherSize.choices,
        default=LauncherSize.MEDIUM,
        verbose_name="اندازهٔ آواتار ربات",
    )
    robot_animations = models.BooleanField(
        default=True,
        verbose_name="انیمیشن و دنبال‌کردن موس توسط ربات",
    )

    title = models.CharField(
        max_length=120,
        default="پشتیبانی آنلاین همایش",
        verbose_name="عنوان بالای پنجره چت",
    )
    subtitle_connecting = models.CharField(
        max_length=120,
        default="در حال اتصال…",
        verbose_name="متن وضعیت در حال اتصال",
    )
    subtitle_waiting = models.CharField(
        max_length=120,
        default="در انتظار اتصال به اپراتور…",
        verbose_name="متن وضعیت در انتظار اپراتور",
    )
    subtitle_agent_prefix = models.CharField(
        max_length=80,
        default="پاسخگوی شما:",
        verbose_name="پیشوند نام اپراتور پاسخگو",
    )
    welcome_message = models.TextField(
        max_length=500,
        default="سلام! چطور می‌توانیم کمکتان کنیم؟ پیام‌تان را بنویسید.",
        verbose_name="پیام خوشامدگویی اولیه",
    )
    input_placeholder = models.CharField(
        max_length=160,
        default="پیام خود را بنویسید…",
        verbose_name="متن راهنمای کادر پیام",
    )
    send_button_label = models.CharField(
        max_length=40,
        default="ارسال",
        verbose_name="متن دکمهٔ ارسال",
    )
    theme_toggle_label = models.CharField(
        max_length=40,
        default="تغییر رنگ",
        verbose_name="متن دکمهٔ تغییر رنگ",
    )
    guest_prompt = models.TextField(
        max_length=300,
        default="برای گفت‌وگوی آنلاین با پشتیبانی، ابتدا وارد حساب کاربری خود شوید.",
        verbose_name="پیام راهنما برای کاربران مهمان",
    )
    contact_link_label = models.CharField(
        max_length=100,
        default="صفحه ارتباط با ما و ثبت تیکت",
        verbose_name="متن لینک صفحه ارتباط با ما",
    )
    quick_replies = models.TextField(
        blank=True,
        default="",
        verbose_name="سوالات سریع (هر خط یک سوال)",
        help_text="هر خط به‌عنوان یک دکمهٔ سوال سریع بالای کادر تایپ نمایش داده می‌شود. برای غیرفعال‌کردن، خالی بگذارید.",
    )

    bg_color = models.CharField(max_length=20, default="#F8FAFC", verbose_name="رنگ پس‌زمینهٔ چت")
    header_bg_color = models.CharField(max_length=20, default="#0369A1", verbose_name="رنگ پس‌زمینهٔ هدر")
    header_text_color = models.CharField(max_length=20, default="#FFFFFF", verbose_name="رنگ متن هدر")
    border_color = models.CharField(max_length=20, default="#38BDF8", verbose_name="رنگ حاشیه و درخشش")
    accent_color = models.CharField(max_length=20, default="#0284C7", verbose_name="رنگ اصلی دکمه و پیام کاربر")
    accent_text_color = models.CharField(max_length=20, default="#FFFFFF", verbose_name="رنگ متن دکمه و پیام کاربر")
    agent_bubble_bg_color = models.CharField(max_length=20, default="#E2E8F0", verbose_name="رنگ حباب پیام پشتیبانی")
    agent_bubble_text_color = models.CharField(max_length=20, default="#0F172A", verbose_name="رنگ متن پیام پشتیبانی")
    chip_bg_color = models.CharField(max_length=20, default="#E0F2FE", verbose_name="رنگ پس‌زمینهٔ سوالات سریع")
    chip_text_color = models.CharField(max_length=20, default="#0369A1", verbose_name="رنگ متن سوالات سریع")
    chip_border_color = models.CharField(max_length=20, default="#7DD3FC", verbose_name="رنگ حاشیهٔ سوالات سریع")

    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین ویرایش")

    class Meta:
        verbose_name = "تنظیمات ویجت و صفحه چت"
        verbose_name_plural = "تنظیمات ویجت و صفحه چت"

    def __str__(self):
        return "تنظیمات ویجت و صفحه چت"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def quick_reply_list(self):
        return [line.strip() for line in (self.quick_replies or "").splitlines() if line.strip()]

    @property
    def launcher_px(self):
        return {"sm": 88, "md": 120, "lg": 144}.get(self.launcher_size, 120)


POPUP_COLOR = RegexValidator(r'^#[0-9a-fA-F]{6}$', 'رنگ باید به‌شکل ‎#RRGGBB باشد.')


class SitePopup(models.Model):
    """A curated, session-once site announcement; inactive by default."""

    class Audience(models.TextChoices):
        ALL = 'all', 'همه بازدیدکنندگان'
        GUEST = 'guest', 'فقط مهمانان'
        AUTHENTICATED = 'authenticated', 'فقط کاربران واردشده'

    class Width(models.TextChoices):
        NORMAL = 'normal', 'معمولی'
        WIDE = 'wide', 'عریض'

    is_active = models.BooleanField('انتشار روی سایت', default=False)
    title = models.CharField('عنوان', max_length=160)
    eyebrow = models.CharField('برچسب بالای عنوان', max_length=70, blank=True, default='اطلاعیه سایت')
    body = models.TextField('متن اطلاعیه', max_length=4000, help_text='متن ساده؛ هر خط جداگانه نمایش داده می‌شود.')
    image = models.ImageField('تصویر اختیاری', blank=True, upload_to=background_path,
                              validators=[validate_background])
    image_alt = models.CharField('شرح تصویر برای دسترس‌پذیری', max_length=180, blank=True)
    button_label = models.CharField('متن دکمه لینک', max_length=60, blank=True)
    button_url = models.CharField('لینک دکمه (آدرس امن یا مسیر سایت)', max_length=500, blank=True)
    dismiss_label = models.CharField('متن دکمه بستن', max_length=60, default='متوجه شدم')
    audience = models.CharField('نمایش به', choices=Audience.choices, max_length=16, default=Audience.ALL)
    starts_at = models.DateTimeField('شروع نمایش', null=True, blank=True)
    ends_at = models.DateTimeField('پایان نمایش', null=True, blank=True)
    priority = models.IntegerField('اولویت', default=0, help_text='اگر چند اعلان فعال باشد، اعلان با اولویت بالاتر نشان داده می‌شود.')
    width = models.CharField('اندازه پنجره', choices=Width.choices, max_length=8, default=Width.NORMAL)
    background_color = models.CharField('رنگ زمینه', max_length=7, default='#001D3D', validators=[POPUP_COLOR])
    text_color = models.CharField('رنگ متن', max_length=7, default='#F4F7FF', validators=[POPUP_COLOR])
    accent_color = models.CharField('رنگ دکمه و حاشیه', max_length=7, default='#FFD60A', validators=[POPUP_COLOR])
    blur_pixels = models.PositiveSmallIntegerField('شدت محوشدگی پشت پنجره', default=8,
                                                    validators=[MinValueValidator(0), MaxValueValidator(20)])
    version = models.UUIDField(default=uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'اعلان پاپ‌آپ'
        verbose_name_plural = 'اعلان‌های پاپ‌آپ سایت'
        ordering = ('-priority', '-created_at', '-pk')

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        errors = {}
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            errors['ends_at'] = 'زمان پایان باید پس از شروع باشد.'
        if bool(self.button_label) != bool(self.button_url):
            errors['button_url'] = 'متن و آدرس دکمه باید هر دو تکمیل شوند.'
        if self.button_url:
            url = self.button_url.strip()
            try:
                parsed = urlsplit(url)
                is_https = parsed.scheme == 'https' and parsed.netloc and not parsed.username and not parsed.password
            except ValueError:
                is_https = False
            if not ((url.startswith('/') and not url.startswith('//') and '\\' not in url and
                     not any(ord(ch) < 32 for ch in url)) or
                    (is_https and '\\' not in url and not any(ord(ch) < 32 for ch in url))):
                errors['button_url'] = 'فقط مسیر داخلی /... یا لینک امن https:// پذیرفته می‌شود.'
        if self.image and not self.image_alt:
            errors['image_alt'] = 'برای تصویر شرح کوتاه وارد کنید.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.version = uuid4()
        update_fields = kwargs.get('update_fields')
        if update_fields is not None:
            kwargs['update_fields'] = set(update_fields) | {'version'}
        super().save(*args, **kwargs)


class ReviewerBankField(models.Model):
    KINDS = (
        ('text', 'متن کوتاه'),
        ('multiline', 'متن چندخطی'),
        ('email', 'ایمیل'),
        ('number', 'عدد'),
        ('select', 'انتخاب از فهرست'),
        ('checkbox', 'تأیید'),
    )
    BUILTIN_KEYS = (
        'full_name',
        'academic_rank',
        'education',
        'specialties',
        'affiliation',
        'phone',
        'email',
        'notes',
    )

    key = models.CharField('شناسه ثابت', max_length=40, editable=False, blank=True, unique=True)
    kind = models.CharField('نوع', choices=KINDS, max_length=12, default='text')
    label = models.CharField('برچسب', max_length=160)
    placeholder = models.CharField('متن نمونه', max_length=240, blank=True)
    help_text = models.CharField('راهنما', max_length=500, blank=True)
    choices = models.TextField(
        'گزینه‌ها',
        max_length=4000,
        blank=True,
        help_text='فقط برای فهرست انتخابی؛ هر گزینه در یک خط، حداکثر ۵۰ گزینه.',
    )
    order = models.PositiveSmallIntegerField('ترتیب', default=90)
    enabled = models.BooleanField('فعال', default=True)
    required = models.BooleanField('اجباری', default=False)

    class Meta:
        verbose_name = 'فیلد فرم بانک داوران'
        verbose_name_plural = 'فیلدهای فرم بانک داوران و اساتید'
        ordering = ('order', 'pk')

    def __str__(self):
        return self.label

    @property
    def custom(self):
        return self.key not in self.BUILTIN_KEYS

    @property
    def options(self):
        return [line.strip() for line in self.choices.splitlines() if line.strip()]

    def clean(self):
        if self.kind == 'select':
            options = self.options
            if (
                not 1 <= len(options) <= 50
                or len(set(options)) != len(options)
                or any(len(option) > 100 for option in options)
            ):
                raise ValidationError({'choices': 'گزینه‌ها باید کوتاه، غیرخالی و غیرتکراری باشند.'})
            self.choices = '\n'.join(options)
        elif self.choices:
            raise ValidationError({'choices': 'گزینه‌ها فقط برای فهرست انتخابی مجازند.'})

    def save(self, *args, **kwargs):
        if self._state.adding and not self.key:
            self.key = f'extra_{uuid4().hex[:16]}'
        self.full_clean()
        super().save(*args, **kwargs)


class MealOption(models.Model):
    title = models.CharField('نام وعده غذایی', max_length=160)
    student_price = models.PositiveIntegerField('قیمت دانشجو (تومان)')
    guest_price = models.PositiveIntegerField('قیمت غیر دانشجو (تومان)')
    sort_order = models.PositiveSmallIntegerField('ترتیب نمایش', default=100)
    is_active = models.BooleanField('نمایش در پنل‌ها', default=True)
    legacy_code = models.SlugField(max_length=24, null=True, unique=True, editable=False)

    class Meta:
        verbose_name = 'وعده غذایی'
        verbose_name_plural = 'منو و قیمت غذا'
        ordering = ('sort_order', 'pk')

    def __str__(self):
        return self.title

    @property
    def input_prefix(self):
        return self.legacy_code or f'meal_{self.pk}'


class ReviewerBankEntry(models.Model):
    full_name = models.CharField('نام و نام خانوادگی (فارسی / لاتین)', max_length=200, blank=True)
    academic_rank = models.CharField('مرتبه علمی', max_length=120, blank=True)
    education = models.CharField('مقطع و رشته تحصیلی', max_length=200, blank=True)
    specialties = models.TextField('زمینه‌های تخصصی و کلیدواژه‌ها', max_length=1500, blank=True)
    affiliation = models.CharField('محل کار / وابستگی سازمانی', max_length=250, blank=True)
    phone = models.CharField('شماره تماس (همراه / ثابت)', max_length=80, blank=True)
    email = models.EmailField('پست الکترونیک (ایمیل)', max_length=254, blank=True)
    notes = models.TextField('وضعیت و توضیحات', max_length=1000, blank=True)
    answers = models.JSONField('پاسخ‌های سفارشی', default=dict, blank=True)
    ip_address = models.GenericIPAddressField('IP', null=True, blank=True)
    created_at = models.DateTimeField('زمان ثبت', auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = 'ثبت‌نام بانک داوران و اساتید'
        verbose_name_plural = 'بانک اطلاعات داوران و اساتید'
        ordering = ('-created_at', '-pk')

    def __str__(self):
        return self.full_name or self.email or f'رکورد #{self.pk}'

    @property
    def custom_answers_summary(self):
        lines = []
        for answer in (self.answers or {}).values():
            value = answer.get('value', '')
            if isinstance(value, bool):
                value = 'بله' if value else 'خیر'
            lines.append(f"{answer.get('label', '')}: {value}")
        return '\n'.join(lines)
