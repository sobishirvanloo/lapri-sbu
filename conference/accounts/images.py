"""Strict validation and re-encoding for user-uploaded profile avatars."""
from io import BytesIO
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_AVATAR_BYTES = 2 * 1024 * 1024
MAX_AVATAR_PIXELS = 12_000_000
MAX_AVATAR_DIM = 6000
MIN_AVATAR_DIM = 32
AVATAR_SIZE = (320, 320)
AVATAR_FORMATS = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}


def clean_avatar_image(upload):
    """Validate format/magic bytes/size/dimensions and re-encode a clean 320x320 WebP."""
    if upload is None:
        return None
    suffix = Path(getattr(upload, 'name', '') or '').suffix.lower()
    expected = AVATAR_FORMATS.get(suffix)
    if not expected:
        raise ValidationError('فقط تصاویر با پسوند JPG، PNG یا WebP مجاز هستند.')
    if getattr(upload, 'size', 0) > MAX_AVATAR_BYTES:
        raise ValidationError('حداکثر حجم تصویر پروفایل ۲ مگابایت است.')
    data = upload.read(MAX_AVATAR_BYTES + 1)
    if not data:
        raise ValidationError('فایل تصویر خالی است.')
    if len(data) > MAX_AVATAR_BYTES:
        raise ValidationError('حداکثر حجم تصویر پروفایل ۲ مگابایت است.')

    try:
        with Image.open(BytesIO(data), formats=[expected]) as probe:
            if probe.format != expected:
                raise ValidationError('قالب واقعی فایل با پسوند تصویر مطابقت ندارد.')
            if getattr(probe, 'is_animated', False):
                raise ValidationError('تصویر متحرک مجاز نیست؛ لطفاً تصویر ثابت انتخاب کنید.')
            w, h = probe.size
            if w < MIN_AVATAR_DIM or h < MIN_AVATAR_DIM:
                raise ValidationError('حداقل ابعاد تصویر پروفایل ۳۲×۳۲ پیکسل است.')
            if max(w, h) > MAX_AVATAR_DIM or (w * h) > MAX_AVATAR_PIXELS:
                raise ValidationError('ابعاد تصویر بیش از حد مجاز است.')
            probe.verify()

        with Image.open(BytesIO(data), formats=[expected]) as source:
            source.load()
            transposed = ImageOps.exif_transpose(source)
            mode = 'RGBA' if transposed.has_transparency_data else 'RGB'
            fitted = ImageOps.fit(transposed.convert(mode), AVATAR_SIZE, Image.Resampling.LANCZOS)
            # Re-copy pixel data into an empty image so no original metadata/chunks survive.
            clean = Image.new(mode, AVATAR_SIZE)
            clean.paste(fitted)
            output = BytesIO()
            clean.save(output, 'WEBP', quality=86)
    except ValidationError:
        raise
    except (
        OSError,
        ValueError,
        SyntaxError,
        OverflowError,
        IndexError,
        TypeError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValidationError('فایل انتخاب‌شده یک تصویر معتبر و سالم نیست.') from exc

    return ContentFile(output.getvalue(), name='avatar.webp')
