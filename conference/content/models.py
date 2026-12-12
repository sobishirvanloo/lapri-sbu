"""Editable content for the public conference website.

The landing page and any extra pages are rendered by Django from these
models, so the ``creator_admin`` role can change the site without touching
files on disk.
"""
from django.db import models
from django.urls import reverse


class SiteSettings(models.Model):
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


class ImportantDate(models.Model):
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


class Topic(models.Model):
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


class Page(models.Model):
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

    def get_absolute_url(self):
        return reverse("content:page", kwargs={"slug": self.slug})


class SiteFile(models.Model):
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
