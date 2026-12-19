"""Custom user model with an explicit role."""
from functools import partial
from uuid import uuid4

from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DjangoUserManager
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse

from accounts.phones import normalize_phone


def avatar_upload_path(instance, filename):
    return f"avatars/{uuid4().hex}.webp"


class UserManager(DjangoUserManager):
    """Keep ``createsuperuser`` consistent with the role model."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", "superadmin")
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Roles(models.TextChoices):
        PROFESSOR = "professor", "استاد"
        REVIEWER = "reviewer", "داور"
        STUDENT = "student", "دانشجو"
        SUPPORT_AGENT = "support_agent", "ادمین پاسخگو"
        PHOTO_MODERATOR = "photo_moderator", "ناظر تصاویر"
        REVIEWER_ADMIN = "reviewer_admin", "مدیر داوری"
        STUDENT_ADMIN = "student_admin", "مدیر شرکت‌کنندگان"
        CREATOR_ADMIN = "creator_admin", "مدیر محتوا"
        SUPERADMIN = "superadmin", "مدیر کل"

    # Ordinary reviewers are professors with the extra right to review.
    PROFESSOR_ROLES = (Roles.PROFESSOR, Roles.REVIEWER)
    PARTICIPANT_ROLE_CHOICES = (
        (Roles.PROFESSOR, "استاد"),
        (Roles.REVIEWER, "داور"),
        (Roles.STUDENT, "دانشجو"),
    )

    role = models.CharField(
        max_length=20,
        choices=Roles.choices,
        default=Roles.STUDENT,
        db_index=True,
        verbose_name="نقش",
    )
    participant_role = models.CharField(
        "نقش شرکت‌کننده (حفظ‌شده پس از ارتقا)",
        max_length=20,
        choices=PARTICIPANT_ROLE_CHOICES,
        blank=True,
        default="",
        db_index=True,
    )

    institution = models.CharField("دانشگاه یا مؤسسه", max_length=150, blank=True)
    bio = models.CharField("درباره من", max_length=300, blank=True)
    avatar = models.ImageField(
        "تصویر پروفایل",
        upload_to=avatar_upload_path,
        blank=True,
        editable=False,
        storage=FileSystemStorage(file_permissions_mode=0o600, directory_permissions_mode=0o700),
    )
    pending_avatar = models.ImageField(
        "تصویر پروفایل در انتظار تأیید",
        upload_to=avatar_upload_path,
        blank=True,
        editable=False,
        storage=FileSystemStorage(file_permissions_mode=0o600, directory_permissions_mode=0o700),
    )
    review_field = models.CharField("شاخه داوری", max_length=150, blank=True, db_index=True)
    is_support_banned = models.BooleanField("مسدود از پشتیبانی و چت", default=False)
    # Existing and staff-provisioned accounts may not have a phone.
    phone = models.CharField('شماره تلفن', max_length=11, unique=True, null=True, blank=True)
    # Distinct legacy usernames can normalize to the same number.
    username_phone = models.CharField(max_length=11, null=True, editable=False, db_index=True)
    objects = UserManager()

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"

    def _check_phone_aliases(self, alias, phone):
        others = User.objects.exclude(pk=self.pk)
        if (
            alias
            and not User.objects.filter(pk=self.pk, username=self.username).exists()
            and others.filter(models.Q(phone=alias) | models.Q(username_phone=alias)).exists()
        ):
            raise ValidationError({'username': 'این شماره تلفن قبلاً ثبت شده است.'})
        if phone and others.filter(username_phone=phone).exists():
            raise ValidationError({'phone': 'این شماره قبلاً به عنوان نام کاربری استفاده شده است.'})

    def clean(self):
        super().clean()
        self._check_phone_aliases(normalize_phone(self.username or ''), normalize_phone(self.phone or ''))

    def save(self, *args, **kwargs):
        fields = kwargs.get('update_fields')
        alias = phone = None
        if fields is None or 'username' in fields:
            alias = self.username_phone = normalize_phone(self.username or '')
            if fields is not None:
                kwargs['update_fields'] = {*fields, 'username_phone'}
        if fields is None or 'phone' in fields:
            phone = normalize_phone(self.phone or '')
            if phone:
                self.phone = phone
        if not (alias or phone):
            return super().save(*args, **kwargs)
        # Serialize cross-column claims with signup, including non-form writes.
        with transaction.atomic():
            RegistrationPolicy.current(for_update=True)
            self._check_phone_aliases(alias, phone)
            return super().save(*args, **kwargs)

    @property
    def display_name(self):
        full = self.get_full_name().strip()
        return full or self.get_username()

    @property
    def avatar_url(self):
        return reverse("accounts:avatar") if self.avatar else ""

    @property
    def is_reviewer(self):
        return self.role == self.Roles.REVIEWER

    @property
    def is_student(self):
        return self.role == self.Roles.STUDENT

    @property
    def is_reviewer_admin(self):
        return self.is_superuser or self.role == self.Roles.REVIEWER_ADMIN

    @property
    def is_student_admin(self):
        return self.is_superuser or self.role == self.Roles.STUDENT_ADMIN

    @property
    def is_creator_admin(self):
        return self.is_superuser or self.role == self.Roles.CREATOR_ADMIN

    @property
    def is_photo_moderator(self):
        return self.is_superuser or self.role in (self.Roles.CREATOR_ADMIN, self.Roles.PHOTO_MODERATOR)

    @property
    def effective_participant_role(self):
        if self.role in (*self.PROFESSOR_ROLES, self.Roles.STUDENT):
            return self.role
        return self.participant_role or ""

    def has_any_role(self, roles):
        """True if current role or preserved participant_role matches ``roles``.

        ``participant_role`` only ever stores ``student``, ``professor`` or
        ``reviewer``, so it can never elevate a user to any admin role.
        """
        if self.role in roles:
            return True
        if self.participant_role in (*self.PROFESSOR_ROLES, self.Roles.STUDENT):
            return self.participant_role in roles
        return False

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"


@receiver(post_delete, sender=User)
def remove_user_avatar(sender, instance, using, **kwargs):
    for field in (instance.avatar, instance.pending_avatar):
        if field:
            transaction.on_commit(partial(field.storage.delete, field.name), using=using, robust=True)


class AvatarReview(User):
    """Dedicated moderation queue, separate from role-scoped user administration."""

    class Meta(User.Meta):
        proxy = True
        verbose_name = "بررسی تصویر پروفایل"
        verbose_name_plural = "بررسی تصاویر پروفایل"


class PhotoReviewNotification(models.Model):
    """A private alert for one reviewer about one submitted photo."""

    class Kind(models.TextChoices):
        AVATAR = 'avatar', 'تصویر پروفایل'
        COMPETITION = 'competition', 'مسابقه عکاسی'

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='photo_review_notices')
    uploader = models.ForeignKey(User, on_delete=models.SET_NULL, null=True,
                                 related_name='uploaded_photo_notices')
    kind = models.CharField('نوع عکس', max_length=16, choices=Kind.choices)
    object_key = models.CharField('شناسه اثر/کاربر', max_length=40)
    created_at = models.DateTimeField('زمان دریافت', auto_now_add=True)
    read_at = models.DateTimeField('زمان مشاهده', null=True, blank=True)

    class Meta:
        verbose_name = 'اعلان بررسی تصویر'
        verbose_name_plural = 'اعلان‌های بررسی تصاویر'
        ordering = ('-created_at', '-pk')
        indexes = [models.Index(fields=('recipient', 'read_at', '-created_at'))]


class RegistrationPolicy(models.Model):
    student = models.BooleanField('ثبت‌نام دانشجویان', default=False)
    professor = models.BooleanField('ثبت‌نام اساتید', default=False)
    locked = models.BooleanField('قفل سراسری ثبت‌نام', default=False)

    @classmethod
    def current(cls, *, for_update=False):
        rows = cls.objects.select_for_update() if for_update else cls.objects
        return rows.get_or_create(pk=1)[0]

    def open_roles(self):
        if self.locked:
            return []
        return [role for role in (User.Roles.STUDENT, User.Roles.PROFESSOR) if getattr(self, role.value)]
