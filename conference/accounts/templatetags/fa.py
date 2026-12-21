"""Template filters: Persian digits and Jalali dates."""
import re

from django import template
from django.utils import timezone

from django_jalali.templatetags.jformat import jformat

register = template.Library()

_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


@register.filter
def fa_digits(value):
    """Convert ASCII digits in a value to Persian digits for display."""
    if value is None:
        return ""
    return str(value).translate(_DIGITS)


@register.filter
def fa_grouped_integer(value):
    return fa_digits(format(value, ',d').replace(',', '٬'))


@register.filter
def jdate(value, fmt="%Y/%m/%d %H:%M"):
    """Render a (timezone-aware) datetime in the Jalali calendar, Tehran time."""
    if not value:
        return ""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    try:
        return jformat(value, fmt)
    except Exception:
        return ""


@register.filter
def to_fa(value):
    """Alias kept for templates that prefer a short name."""
    return fa_digits(value)


@register.filter
def normalize_query(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()
