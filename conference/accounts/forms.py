"""Authentication forms with role gates and Persian messages."""
from typing import ClassVar

from django import forms
from django.contrib.auth.forms import (
    AdminPasswordChangeForm,
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)
from django.core.exceptions import PermissionDenied

from accounts.images import clean_avatar_image
from accounts.models import User
from accounts.phones import normalize_phone

GENERIC_LOGIN_ERROR = "شناسهٔ ورود یا رمز عبور نادرست است."
LOCKED_OUT_ERROR = (
    "به دلیل تلاش‌های ناموفق متعدد، ورود به‌طور موقت مسدود شده است. "
    "لطفاً ۱۵ دقیقه دیگر دوباره تلاش کنید."
)


class AreaAuthenticationForm(AuthenticationForm):
    """Login form restricted to one area.

    Each area accepts its normal users, its own administrators and the
    superadmin. A correct password with a foreign role produces the very same
    generic error as a wrong password (no role disclosure).
    """

    allowed_roles = ()
    error_messages: ClassVar = {
        "invalid_login": GENERIC_LOGIN_ERROR,
        "inactive": GENERIC_LOGIN_ERROR,
    }

    username = forms.CharField(
        label="نام کاربری یا شماره تلفن",
        widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}),
    )
    password = forms.CharField(
        label="رمز عبور",
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    def clean_username(self):
        identifier = self.cleaned_data['username']
        phone = normalize_phone(identifier)
        if not phone or User.objects.filter(username=identifier).exists():
            return identifier
        # Pass the same username to authentication, lockout and audit for both logins.
        return User.objects.filter(phone=phone).values_list('username', flat=True).first() or identifier

    def confirm_login_allowed(self, user):
        if not user.is_active:
            raise forms.ValidationError(GENERIC_LOGIN_ERROR, code="invalid_login")
        if user.is_superuser:
            return
        if not user.has_any_role(self.allowed_roles):
            raise forms.ValidationError(GENERIC_LOGIN_ERROR, code="invalid_login")

    def clean(self):
        try:
            return super().clean()
        except PermissionDenied:
            # Raised by django-axes when the account/IP is locked out.
            raise forms.ValidationError(LOCKED_OUT_ERROR, code="locked_out")


class ReviewerLoginForm(AreaAuthenticationForm):
    allowed_roles = (
        User.Roles.REVIEWER,
        User.Roles.REVIEWER_ADMIN,
    )


class ProfessorLoginForm(AreaAuthenticationForm):
    allowed_roles = User.PROFESSOR_ROLES


class StudentLoginForm(AreaAuthenticationForm):
    allowed_roles = (
        User.Roles.STUDENT,
        User.Roles.STUDENT_ADMIN,
    )


class CreatorLoginForm(AreaAuthenticationForm):
    allowed_roles = (User.Roles.CREATOR_ADMIN, User.Roles.PHOTO_MODERATOR)


class PasswordOnlySaveMixin:
    def save(self, commit=True):
        # A concurrent access change must not be undone by saving a stale user.
        user = super().save(commit=False)
        if commit:
            user.save(update_fields=["password"])
        return user


class AccountSetPasswordForm(PasswordOnlySaveMixin, SetPasswordForm):
    pass


class AccountAdminPasswordForm(PasswordOnlySaveMixin, AdminPasswordChangeForm):
    pass


class StyledPasswordChangeForm(PasswordOnlySaveMixin, PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "رمز عبور فعلی"
        self.fields["new_password1"].label = "رمز عبور جدید"
        self.fields["new_password2"].label = "تکرار رمز عبور جدید"


class AreaPasswordResetForm(PasswordResetForm):
    """Only let an area's own users request a reset on that area's page.

    Superadmins are accepted in both areas. Other roles are silently ignored,
    which also avoids revealing whether a foreign account exists.
    """

    allowed_roles = ()

    def get_users(self, email):
        users = super().get_users(email)
        return [
            user
            for user in users
            if user.is_superuser or user.has_any_role(self.allowed_roles)
        ]


class ReviewerPasswordResetForm(AreaPasswordResetForm):
    allowed_roles = (User.Roles.REVIEWER, User.Roles.REVIEWER_ADMIN)


class ProfessorPasswordResetForm(AreaPasswordResetForm):
    allowed_roles = User.PROFESSOR_ROLES


class StudentPasswordResetForm(AreaPasswordResetForm):
    allowed_roles = (User.Roles.STUDENT, User.Roles.STUDENT_ADMIN)


class CreatorPasswordResetForm(AreaPasswordResetForm):
    allowed_roles = (User.Roles.CREATOR_ADMIN,)


def _strip_controls(value):
    return "".join(ch for ch in (value or "").strip() if ch >= " " or ch in "\n\t")


class UserProfileForm(forms.ModelForm):
    """Self-service profile editor exposing only safe personal fields + avatar."""

    avatar_file = forms.FileField(
        label="تصویر جدید پروفایل (JPG / PNG / WebP — حداکثر ۲ مگابایت)",
        required=False,
    )
    remove_avatar = forms.BooleanField(label="حذف تصاویر فعلی و در انتظار پروفایل", required=False)

    class Meta:
        model = User
        fields = ("first_name", "last_name", "institution", "email", "bio")
        labels = {
            "first_name": "نام",
            "last_name": "نام خانوادگی",
            "institution": "دانشگاه یا مؤسسه",
            "email": "ایمیل",
            "bio": "درباره من (معرفی کوتاه)",
        }
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3, "maxlength": 300, "placeholder": "گرایش پژوهشی یا معرفی کوتاه..."}),
        }

    def clean_first_name(self):
        return _strip_controls(self.cleaned_data.get("first_name"))[:150]

    def clean_last_name(self):
        return _strip_controls(self.cleaned_data.get("last_name"))[:150]

    def clean_institution(self):
        return _strip_controls(self.cleaned_data.get("institution"))[:150]

    def clean_bio(self):
        return _strip_controls(self.cleaned_data.get("bio"))[:300]

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        if email and email.lower() != (self.instance.email or "").lower():
            if User.objects.exclude(pk=self.instance.pk).filter(email__iexact=email).exists():
                raise forms.ValidationError("این ایمیل قبلاً برای حساب دیگری ثبت شده است.")
        return email

    def clean_avatar_file(self):
        upload = self.cleaned_data.get("avatar_file")
        if upload:
            return clean_avatar_image(upload)
        return None
