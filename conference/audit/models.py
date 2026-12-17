"""Audit trail models."""
from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class Area(models.TextChoices):
        REVIEWER = "reviewer", "داوری"
        PROFESSOR = "professor", "اساتید"
        STUDENT = "student", "دانشجویی"
        CREATOR = "creator", "مدیریت محتوا"
        SUPPORT = "support", "پشتیبانی"
        SYSTEM = "system", "سیستم"

    class Event(models.TextChoices):
        LOGIN_SUCCESS = "login_success", "ورود موفق"
        LOGIN_FAILED = "login_failed", "ورود ناموفق"
        LOGOUT = "logout", "خروج"
        LOCKOUT = "lockout", "قفل شدن حساب"
        PASSWORD_CHANGED = "password_changed", "تغییر رمز عبور"
        REVIEW_SAVED_DRAFT = "review_saved_draft", "ذخیره پیش‌نویس داوری"
        REVIEW_FINALIZED = "review_finalized", "ثبت نهایی داوری"
        REVIEW_REOPENED = "review_reopened", "بازگشایی داوری"
        ADMIN_ADD = "admin_add", "افزودن در پنل مدیریت"
        ADMIN_CHANGE = "admin_change", "ویرایش در پنل مدیریت"
        ADMIN_DELETE = "admin_delete", "حذف در پنل مدیریت"
        EXPORT = "export", "خروجی گرفتن"
        PASSWORD_SETUP_SENT = "password_setup_sent", "ارسال ایمیل تنظیم رمز"
        SUPPORT_CHAT = "support_chat", "پیام چت پشتیبانی"
        SUPPORT_TICKET = "support_ticket", "ثبت/پاسخ تیکت پشتیبانی"
        SUPPORT_BAN = "support_ban", "مسدودسازی کاربر از پشتیبانی"

    area = models.CharField(
        max_length=16, choices=Area.choices, default=Area.SYSTEM, db_index=True
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
        verbose_name="کاربر",
    )
    username_attempted = models.CharField(
        max_length=150, blank=True, verbose_name="نام کاربری تلاش‌شده"
    )
    event = models.CharField(
        max_length=40, choices=Event.choices, db_index=True, verbose_name="رویداد"
    )
    ip = models.GenericIPAddressField(null=True, blank=True, verbose_name="IP")
    user_agent = models.CharField(max_length=300, blank=True, verbose_name="User-Agent")
    object_repr = models.CharField(max_length=300, blank=True, verbose_name="موضوع")
    details = models.JSONField(default=dict, blank=True, verbose_name="جزئیات")
    created_at = models.DateTimeField(
        auto_now_add=True, db_index=True, verbose_name="زمان"
    )

    class Meta:
        verbose_name = "گزارش رویداد"
        verbose_name_plural = "گزارش رویدادها"
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=["area", "-created_at"]),
            models.Index(fields=["event", "-created_at"]),
        ]

    def __str__(self):
        return f"{self.get_event_display()} - {self.username_attempted or self.user_id} @ {self.created_at:%Y-%m-%d %H:%M}"
