"""Support ticketing and live-chat models."""
from django.conf import settings
from django.db import models


class Ticket(models.Model):
    class Category(models.TextChoices):
        TECHNICAL = "technical", "فنی"
        EXECUTIVE = "executive", "پیام به پشتیبانی"

    class Status(models.TextChoices):
        OPEN = "open", "باز"
        IN_PROGRESS = "in_progress", "در حال بررسی"
        CLOSED = "closed", "بسته‌شده"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_tickets",
        verbose_name="کاربر",
    )
    category = models.CharField(
        "دسته‌بندی",
        max_length=20,
        choices=Category.choices,
        default=Category.EXECUTIVE,
        db_index=True,
    )
    status = models.CharField(
        "وضعیت",
        max_length=20,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )
    subject = models.CharField("موضوع", max_length=200)
    message = models.TextField("شرح درخواست", max_length=4000)
    ip_address = models.GenericIPAddressField("IP", null=True, blank=True)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("آخرین تغییر", auto_now=True)

    class Meta:
        verbose_name = "تیکت پشتیبانی"
        verbose_name_plural = "تیکت‌های پشتیبانی"
        ordering = ("-created_at",)

    def __str__(self):
        return f"#{self.pk} — {self.subject}"


class TicketReply(models.Model):
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="replies",
        verbose_name="تیکت",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="نویسنده",
    )
    author_name = models.CharField("نام نویسنده", max_length=160)
    body = models.TextField("متن پاسخ", max_length=4000)
    is_staff_reply = models.BooleanField("پاسخ پشتیبانی", default=False)
    created_at = models.DateTimeField("زمان ثبت", auto_now_add=True)

    class Meta:
        verbose_name = "پاسخ تیکت"
        verbose_name_plural = "پاسخ‌های تیکت"
        ordering = ("created_at",)

    def __str__(self):
        return f"پاسخ #{self.ticket_id} توسط {self.author_name}"


class SupportAgentStatus(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_status",
        verbose_name="ادمین پاسخگو",
    )
    is_online = models.BooleanField("آنلاین", default=False, db_index=True)
    last_seen_at = models.DateTimeField("آخرین فعالیت", auto_now=True, db_index=True)

    class Meta:
        verbose_name = "وضعیت اپراتور چت"
        verbose_name_plural = "وضعیت اپراتورهای چت"

    def __str__(self):
        return f"{self.user} ({'آنلاین' if self.is_online else 'آفلاین'})"


class ChatRoom(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "باز"
        CLOSED = "closed", "بسته‌شده"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="support_chats",
        verbose_name="کاربر",
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_chats",
        verbose_name="ادمین پاسخگو",
    )
    status = models.CharField(
        "وضعیت",
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
        db_index=True,
    )
    created_at = models.DateTimeField("زمان شروع", auto_now_add=True)
    updated_at = models.DateTimeField("آخرین پیام", auto_now=True)
    agent_last_read_message_id = models.PositiveBigIntegerField(default=0)

    class Meta:
        verbose_name = "گفت‌وگوی آنلاین"
        verbose_name_plural = "گفت‌وگوهای آنلاین"
        ordering = ("-updated_at",)

    def __str__(self):
        return f"چت #{self.pk} — {self.user.username}"


class ChatMessage(models.Model):
    room = models.ForeignKey(
        ChatRoom,
        on_delete=models.CASCADE,
        related_name="messages",
        verbose_name="اتاق چت",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        verbose_name="فرستنده",
    )
    sender_name = models.CharField("نام و نام خانوادگی فرستنده", max_length=160)
    sender_username = models.CharField("نام کاربری فرستنده", max_length=150)
    is_agent = models.BooleanField("ارسال توسط اپراتور", default=False)
    body = models.TextField("متن پیام", max_length=2000)
    sender_ip = models.GenericIPAddressField("IP", null=True, blank=True)
    created_at = models.DateTimeField("زمان ارسال", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "پیام چت"
        verbose_name_plural = "پیام‌های چت"
        ordering = ("created_at", "pk")

    def __str__(self):
        return f"{self.sender_username}: {self.body[:40]}"


class TicketRead(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="reads")
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("ticket", "agent"), name="unique_support_ticket_read")]
