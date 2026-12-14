"""Shared phone format for signup and participant login."""
import re

_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def normalize_phone(value):
    number = re.sub(r'[\s().-]', '', value.translate(_DIGITS))
    match = re.fullmatch(r'(?:0|(?:\+|00)?98)([1-9][0-9]{9})', number)
    return '0' + match[1] if match else None
