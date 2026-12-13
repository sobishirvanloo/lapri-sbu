"""Custom user model with an explicit role."""
from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models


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
        REVIEWER_ADMIN = "reviewer_admin", "مدیر داوری"
        STUDENT_ADMIN = "student_admin", "مدیر شرکت‌کنندگان"
        CREATOR_ADMIN = "creator_admin", "مدیر محتوا"
        SUPERADMIN = "superadmin", "مدیر کل"

    # Ordinary reviewers are professors with the extra right to review.
    PROFESSOR_ROLES = (Roles.PROFESSOR, Roles.REVIEWER)

    role = models.CharField(
        max_length=20,
        choices=Roles.choices,
        default=Roles.STUDENT,
        db_index=True,
        verbose_name="نقش",
    )

    objects = UserManager()

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"

    @property
    def display_name(self):
        full = self.get_full_name().strip()
        return full or self.get_username()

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

    def __str__(self):
        return f"{self.display_name} ({self.get_role_display()})"
