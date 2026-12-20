"""Yalda form definitions and participant data, separate from editorial results."""
from functools import partial
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models, transaction
from django.db.models.signals import post_delete, pre_delete
from django.dispatch import receiver
from django.urls import reverse


FORM_SECTIONS = ('golden', 'yalda', 'chess')
ESSENTIAL = ('title', 'image')
CUSTOM_KINDS = (('text', 'متن کوتاه'), ('multiline', 'متن چندخطی'), ('number', 'عدد'),
                ('select', 'انتخاب از فهرست'), ('checkbox', 'تأیید'))


class FieldQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if {'section', 'section_id', 'key', 'pk', 'id'} & kwargs.keys():
            raise ValidationError('جابه‌جایی فیلد یا تغییر شناسه امکان‌پذیر نیست.')
        return super().update(**kwargs)


class YaldaField(models.Model):
    section = models.ForeignKey('content.YaldaSection', on_delete=models.PROTECT, related_name='form_fields',
                                limit_choices_to={'key__in': FORM_SECTIONS}, verbose_name='بخش')
    key = models.CharField('شناسه ثابت', max_length=40, editable=False, blank=True)
    kind = models.CharField('نوع', choices=(*CUSTOM_KINDS, ('file', 'تصویر')), max_length=12, default='text')
    label = models.CharField('برچسب', max_length=160)
    placeholder = models.CharField('متن نمونه', max_length=240, blank=True)
    help_text = models.CharField('راهنما', max_length=500, blank=True)
    choices = models.TextField('گزینه‌ها', max_length=4000, blank=True,
                               help_text='فقط برای فهرست سفارشی؛ هر گزینه در یک خط، حداکثر ۵۰ گزینهٔ ۱۰۰ حرفی.')
    order = models.PositiveSmallIntegerField('ترتیب', default=60)
    enabled = models.BooleanField('فعال', default=True)
    required = models.BooleanField('اجباری', default=False)
    objects = FieldQuerySet.as_manager()

    class Meta:
        verbose_name = 'فیلد فرم یلدا'
        verbose_name_plural = 'فیلدهای فرم‌های یلدا'
        ordering = ('order', 'pk')
        constraints = (
            models.UniqueConstraint(fields=('section', 'key'), name='yalda_unique_field'),
            models.CheckConstraint(condition=~models.Q(key__in=ESSENTIAL) | models.Q(enabled=True, required=True),
                                   name='yalda_essential_field'),
        )

    def __str__(self):
        return self.label

    @property
    def custom(self):
        return not self.key or self.key.startswith('extra_')

    @property
    def options(self):
        return [line.strip() for line in self.choices.splitlines()]

    def clean(self):
        if self._state.adding:
            if self.key or self.pk:
                raise ValidationError('شناسه فیلد خودکار است.')
        elif not YaldaField.objects.filter(pk=self.pk, key=self.key, section_id=self.section_id).filter(
                **({} if self.custom else {'kind': self.kind})).exists():
            raise ValidationError('شناسه، بخش و نوع فیلدهای اصلی قابل تغییر نیست.')
        if self.key in ESSENTIAL and not (self.enabled and self.required):
            raise ValidationError('عنوان و تصویر همیشه فعال و اجباری هستند.')
        if self.key == 'author' and self.required:
            raise ValidationError('نام عکاس نمی‌تواند اجباری باشد. فقط مدیر کل می‌تواند آن را هنگام ارسال وارد کند.')
        if self.custom and self.kind == 'file':
            raise ValidationError('نوع فیلد مجاز نیست.')
        if self.custom and self.kind == 'select':
            options = self.options
            if (not 1 <= len(options) <= 50 or len(set(options)) != len(options)
                    or any(not option or len(option) > 100 for option in options)):
                raise ValidationError({'choices': 'گزینه‌ها باید کوتاه، غیرخالی و غیرتکراری باشند.'})
            self.choices = '\n'.join(options)
        elif self.choices:
            raise ValidationError('گزینه‌ها فقط برای فهرست سفارشی مجازند.')

    def save(self, *args, **kwargs):
        self.full_clean()
        if self._state.adding:
            self.key = f'extra_{uuid4().hex}'
        super().save(*args, **kwargs)


@receiver(pre_delete, sender=YaldaField)
def protect_builtin(sender, instance, **kwargs):
    if not instance.custom:
        raise ValidationError('فیلد اصلی را نمی‌توان حذف کرد.')


class ParticipantAnswers(models.Model):
    answers = models.JSONField('پاسخ‌های خصوصی', default=dict, editable=False, blank=True)

    class Meta:
        abstract = True

    @property
    def answer_summary(self):
        """Plain text for the participant manager only; never consult today's labels."""
        lines = []
        for answer in self.answers.values():
            value = answer['value']
            if isinstance(value, bool):
                value = 'بله' if value else 'خیر'
            lines.append(f"{answer['label']}: {value}")
        return '\n'.join(lines)


class YaldaSignup(ParticipantAnswers):
    LEVELS = (('beginner', 'مقدماتی'), ('intermediate', 'متوسط'), ('advanced', 'پیشرفته'))
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField('نام و نام خانوادگی', max_length=150, blank=True)
    university = models.CharField('دانشگاه یا مؤسسه', max_length=150, blank=True)
    contact = models.CharField('شماره تماس یا ایمیل', max_length=254, blank=True)
    level = models.CharField('سطح', max_length=12, choices=LEVELS, blank=True)
    created_at = models.DateTimeField('زمان ثبت‌نام', auto_now_add=True)

    class Meta:
        verbose_name = 'ثبت‌نام هزارتوی اپتوژنتیک'
        verbose_name_plural = 'ثبت‌نام‌های هزارتوی اپتوژنتیک'

    def __str__(self):
        return self.name or 'شرکت‌کننده'


def yalda_path(instance, filename):
    return f'yalda/{uuid4().hex}.webp'


class WorkImage(models.ImageField):
    class attr_class(models.ImageField.attr_class):
        @property
        def url(self):
            return reverse('content:yalda_image', args=[self.instance.pk])


class YaldaEntry(ParticipantAnswers):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    section = models.ForeignKey('content.YaldaSection', on_delete=models.PROTECT, related_name='entries')
    title = models.CharField('عنوان اثر', max_length=160)
    author_name = models.CharField('نام و نام خانوادگی عکاس', max_length=150, blank=True, editable=False)
    organization = models.CharField('دانشگاه یا تیم پژوهشی', max_length=150, blank=True)
    description = models.CharField('توضیح عکس', max_length=500, blank=True)
    image = WorkImage('تصویر', upload_to=yalda_path, editable=False, storage=FileSystemStorage(
        file_permissions_mode=0o600, directory_permissions_mode=0o700,
    ))
    class Moderation(models.TextChoices):
        PENDING = 'pending', 'در انتظار تأیید ادمین'
        APPROVED = 'approved', 'تأییدشده'
        REJECTED = 'rejected', 'ردشده'

    moderation_status = models.CharField(
        'وضعیت بررسی تصویر', max_length=10, choices=Moderation.choices,
        # Existing published entries stay approved during migration; the upload view
        # explicitly creates every new user submission as pending.
        default=Moderation.APPROVED, db_index=True,
    )
    is_visible = models.BooleanField('نمایش در گالری', default=True)
    vote_adjustment = models.IntegerField('تعدیل دستی آرا', default=0)
    created_at = models.DateTimeField('زمان ارسال', auto_now_add=True)

    class Meta:
        verbose_name = 'اثر یلدایی'
        verbose_name_plural = 'آثار یلدایی'

    @property
    def display_name(self):
        # Usernames can be mobile numbers. Never display the login as a fallback.
        return self.author_name or self.user.get_full_name().strip() or 'شرکت‌کننده'

    def __str__(self):
        return self.title


@receiver(post_delete, sender=YaldaEntry)
def remove_image(sender, instance, using, **kwargs):
    if instance.image:
        transaction.on_commit(partial(instance.image.storage.delete, instance.image.name), using=using, robust=True)


class YaldaVote(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    section = models.ForeignKey('content.YaldaSection', on_delete=models.PROTECT, related_name='votes')
    # Deleting the work removes its score, not the voter's spent slot.
    entry = models.ForeignKey(YaldaEntry, null=True, on_delete=models.SET_NULL, related_name='votes')
    slot = models.PositiveSmallIntegerField(editable=False)
    created_at = models.DateTimeField('زمان رأی', auto_now_add=True)

    class Meta:
        verbose_name = 'رأی یلدا'
        verbose_name_plural = 'آرای یلدا'
        constraints = (
            models.CheckConstraint(condition=models.Q(slot__in=(1, 2)), name='yalda_slot_range'),
            models.UniqueConstraint(fields=('user', 'section', 'slot'), name='yalda_unique_slot'),
            models.UniqueConstraint(fields=('user', 'entry'), name='yalda_unique_vote'),
        )

    def save(self, *args, **kwargs):
        if not self._state.adding or not self.entry_id or self.entry.section_id != self.section_id:
            raise ValueError('Votes must be new and belong to the same competition.')
        kwargs['force_insert'] = True
        super().save(*args, **kwargs)


class OptoMazeScore(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='opto_maze_score',
        verbose_name='بازیکن',
    )
    total_score = models.PositiveIntegerField('مجموع امتیاز', default=0, db_index=True)
    max_level = models.PositiveSmallIntegerField('بالاترین مرحله', default=0)
    best_time_ms = models.PositiveIntegerField('بهترین زمان (میلی‌ثانیه)', default=0)
    total_errors = models.PositiveIntegerField('مجموع خطاهای رسمی', default=0)
    level_scores = models.JSONField('امتیاز هر مرحله', default=dict, blank=True)
    badges = models.JSONField('نشان‌های افتخار', default=list, blank=True)
    updated_at = models.DateTimeField('آخرین ثبت', auto_now=True)

    class Meta:
        verbose_name = 'رکورد هزارتوی اپتوژنتیک'
        verbose_name_plural = 'جدول امتیازات هزارتوی اپتوژنتیک'
        ordering = ('-total_score', '-max_level', 'best_time_ms', 'pk')

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username}: {self.total_score}"


class OptoMazeAttempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='opto_maze_attempts',
        verbose_name='بازیکن',
    )
    level = models.PositiveSmallIntegerField('مرحله', db_index=True)
    attempt_number = models.PositiveSmallIntegerField('شماره تلاش')
    is_official = models.BooleanField('تلاش رسمی (امتیازی)', default=True, db_index=True)
    score = models.PositiveIntegerField('امتیاز', default=0, db_index=True)
    time_ms = models.PositiveIntegerField('زمان (میلی‌ثانیه)', default=0)
    pulses = models.PositiveIntegerField('تعداد پالس', default=0)
    laser_hits = models.PositiveSmallIntegerField('برخورد با لیزر', default=0)
    detector_burns = models.PositiveSmallIntegerField('سوختن دتکتور', default=0)
    overheats = models.PositiveSmallIntegerField('داغ‌شدن منبع لیزر', default=0)
    elements_used = models.PositiveSmallIntegerField('المان‌های مصرفی', default=0)
    variant_index = models.PositiveSmallIntegerField('نوع متغیر آزمایش', default=0)
    variant_payload = models.JSONField('پارامترهای متغیر', default=dict, blank=True)
    badges = models.JSONField('نشان‌های کسب‌شده', default=list, blank=True)
    replay_data = models.JSONField('داده بازپخش', default=dict, blank=True)
    run_jti = models.CharField('شناسه توکن اجرا', max_length=64, unique=True)
    created_at = models.DateTimeField('زمان ثبت', auto_now_add=True)

    class Meta:
        verbose_name = 'تلاش هزارتوی اپتوژنتیک'
        verbose_name_plural = 'تاریخچه تلاش‌های هزارتوی اپتوژنتیک'
        ordering = ('-score', 'time_ms', 'pk')
        indexes = (
            models.Index(fields=('user', 'level', 'is_official')),
            models.Index(fields=('level', 'is_official', '-score', 'time_ms')),
        )

    def __str__(self):
        kind = 'رسمی' if self.is_official else 'تمرینی'
        return f"{self.user.username} - L{self.level} #{self.attempt_number} ({kind}): {self.score}"


class OptoMazeRunSession(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='opto_maze_sessions',
        verbose_name='بازیکن',
    )
    level = models.PositiveSmallIntegerField('مرحله', db_index=True)
    run_jti = models.CharField('شناسه اجرا', max_length=64, unique=True)
    variant_index = models.PositiveSmallIntegerField('شماره واریانت', default=0)
    variant_payload = models.JSONField('پارامترهای متغیر', default=dict, blank=True)
    started_at = models.FloatField('زمان شروع سرور')
    paused_at = models.FloatField('زمان توقف فعلی', null=True, blank=True)
    paused_ms = models.PositiveIntegerField('مجموع زمان توقف (میلی‌ثانیه)', default=0)
    pause_count = models.PositiveSmallIntegerField('تعداد توقف', default=0)
    consumed_at = models.DateTimeField('زمان پایان و ثبت', null=True, blank=True)
    created_at = models.DateTimeField('زمان ایجاد', auto_now_add=True)

    class Meta:
        verbose_name = 'نشست اجرای هزارتوی اپتوژنتیک'
        verbose_name_plural = 'نشست‌های اجرای هزارتوی اپتوژنتیک'
        indexes = (
            models.Index(fields=('user', 'level', 'created_at')),
        )

    def __str__(self):
        state = 'پایان‌یافته' if self.consumed_at else 'در حال اجرا'
        return f"{self.user.username} - L{self.level} ({state}) [{self.run_jti[:8]}]"
