"""Participant data; publication and editorial results live in content.models."""
from functools import partial
from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse


class YaldaSignup(models.Model):
    LEVELS = (('beginner', 'مقدماتی'), ('intermediate', 'متوسط'), ('advanced', 'پیشرفته'))
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField('نام و نام خانوادگی', max_length=150)
    university = models.CharField('دانشگاه یا مؤسسه', max_length=150)
    contact = models.CharField('شماره تماس یا ایمیل', max_length=254)
    level = models.CharField('سطح', max_length=12, choices=LEVELS)
    created_at = models.DateTimeField('زمان ثبت‌نام', auto_now_add=True)

    class Meta:
        verbose_name = 'ثبت‌نام شطرنج نوری'
        verbose_name_plural = 'ثبت‌نام‌های شطرنج نوری'

    def __str__(self):
        return self.name


def yalda_path(instance, filename):
    return f'yalda/{uuid4().hex}.webp'


class WorkImage(models.ImageField):
    class attr_class(models.ImageField.attr_class):
        @property
        def url(self):
            return reverse('content:yalda_image', args=[self.instance.pk])


class YaldaEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    section = models.ForeignKey('content.YaldaSection', on_delete=models.PROTECT, related_name='entries')
    title = models.CharField('عنوان اثر', max_length=160)
    organization = models.CharField('دانشگاه یا تیم پژوهشی', max_length=150, blank=True)
    description = models.CharField('توضیح عکس', max_length=500, blank=True)
    image = WorkImage('تصویر', upload_to=yalda_path, editable=False, storage=FileSystemStorage(
        file_permissions_mode=0o600, directory_permissions_mode=0o700,
    ))
    is_visible = models.BooleanField('نمایش در گالری', default=True)
    created_at = models.DateTimeField('زمان ارسال', auto_now_add=True)

    class Meta:
        verbose_name = 'اثر یلدایی'
        verbose_name_plural = 'آثار یلدایی'
        constraints = (models.UniqueConstraint(fields=('user', 'section'), name='yalda_one_entry'),)

    @property
    def display_name(self):
        # Usernames can be mobile numbers. Never display the login as a fallback.
        return self.user.get_full_name().strip() or 'شرکت‌کننده'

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
