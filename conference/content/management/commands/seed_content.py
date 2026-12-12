"""Idempotently seed the editable public content with the original texts."""
from django.core.management.base import BaseCommand

from content.models import ImportantDate, SiteSettings, Topic

TOPICS = [
    (
        "اپتیک و لیزر",
        "لیزرهای جامد، فیبری و نیمه‌هادی، اپتیک غیرخطی و قطعات اپتیکی.",
        Topic.Icon.LASER,
    ),
    (
        "فوتونیک و اپتیک کوانتومی",
        "منابع فوتون، اطلاعات کوانتومی، اپتیک کوانتومی و فناوری‌های نوین.",
        Topic.Icon.QUANTUM,
    ),
    (
        "نانوفوتونیک و مواد",
        "ساختارهای نانومقیاس، متامواد، پلاسمونیک و مواد اپتیکی پیشرفته.",
        Topic.Icon.NANO,
    ),
    (
        "طیف‌سنجی و تصویربرداری",
        "طیف‌سنجی اپتیکی، تصویربرداری پیشرفته و سنجش از دور.",
        Topic.Icon.SPECTROSCOPY,
    ),
    (
        "پلاسما و کاربردها",
        "فیزیک پلاسما، پلاسمای سرد، گداخت و کاربردهای صنعتی.",
        Topic.Icon.PLASMA,
    ),
    (
        "فوتونیک پزشکی و زیستی",
        "تشخیص و درمان با نور، لیزر در پزشکی و حسگرهای زیستی.",
        Topic.Icon.MEDICAL,
    ),
]

DATES = [
    ("مرحلهٔ اول", "فراخوان و ارسال مقالات", "به‌زودی"),
    ("مرحلهٔ دوم", "پایان مهلت ارسال", "به‌زودی"),
    ("مرحلهٔ سوم", "اعلام نتایج داوری", "به‌زودی"),
    ("رویداد اصلی", "برگزاری کنفرانس", "به‌زودی"),
]


class Command(BaseCommand):
    help = "Seed default site content (singleton settings, topics, important dates)."

    def handle(self, *args, **options):
        SiteSettings.load()
        self.stdout.write("site settings: ready")

        if not Topic.objects.exists():
            for index, (title, description, icon) in enumerate(TOPICS):
                Topic.objects.create(
                    title=title, description=description, icon=icon, order=index
                )
        self.stdout.write(f"topics: {Topic.objects.count()}")

        if not ImportantDate.objects.exists():
            for index, (label, title, date_text) in enumerate(DATES):
                ImportantDate.objects.create(
                    label=label, title=title, date_text=date_text, order=index
                )
        self.stdout.write(f"important dates: {ImportantDate.objects.count()}")
