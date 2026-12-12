"""Idempotent seeding of the conference review criteria."""
from django.core.management.base import BaseCommand

from reviews.models import Criterion

ORAL_CRITERIA = [
    (1, "نوآوری و اصالت علمی پژوهش", 10, "speaker"),
    (2, "اهمیت و ارزش علمی و فناورانه موضوع", 5, "speaker"),
    (3, "صحت علمی و انسجام محتوای پژوهش", 5, "speaker"),
    (4, "اعتبار روش تحقیق و روش‌های تجربی یا محاسباتی", 5, "speaker"),
    (5, "کیفیت نتایج، تحلیل داده‌ها و استنتاج‌های علمی", 10, "speaker"),
    (6, "تسلط علمی سخنران بر موضوع", 10, "speaker"),
    (7, "انسجام، ساختار و توالی منطقی ارائه", 5, "speaker"),
    (8, "وضوح بیان و توانایی انتقال مفاهیم علمی", 5, "speaker"),
    (9, "کیفیت اسلایدها، نمودارها و تصاویر", 5, "speaker"),
    (10, "توانایی پاسخ‌گویی به پرسش‌ها و دفاع علمی", 10, "speaker"),
    (11, "مدیریت زمان و رعایت زمان اختصاص‌یافته", 5, "speaker"),
    (12, "جذابیت ارائه و تعامل با مخاطبان", 5, "speaker"),
    (13, "کفایت نتایج و داده‌ها برای تدوین مقاله کامل", 10, "publishability"),
    (14, "عمق تحلیل و قابلیت مقایسه با پژوهش‌های پیشین", 10, "publishability"),
]

POSTER_CRITERIA = [
    (1, "نوآوری و اصالت موضوع و دستاوردهای پژوهش", 5, "general"),
    (2, "اهمیت علمی و فناورانه موضوع", 5, "general"),
    (3, "صحت علمی و انسجام محتوای پژوهش", 5, "general"),
    (4, "تناسب و اعتبار روش تحقیق و روش‌های تجربی یا محاسباتی", 5, "general"),
    (5, "کیفیت نتایج، تحلیل داده‌ها و استنتاج‌های علمی", 5, "general"),
    (6, "کیفیت نگارش، ساختار و سازمان‌دهی محتوای پوستر", 5, "general"),
    (7, "کیفیت نمودارها، تصاویر، جداول و نمایش نتایج", 5, "general"),
    (8, "تسلط ارائه‌دهنده و توانایی پاسخ‌گویی به پرسش‌های داور", 5, "general"),
]


class Command(BaseCommand):
    help = "Creates the 14 oral and 8 poster criteria (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help=(
                "Overwrite text/group of existing criteria too. max_score is "
                "never changed once a criterion has recorded scores."
            ),
        )

    def handle(self, *args, **options):
        force = options["force"]
        created, updated, kept = 0, 0, 0

        for form_kind, rows in (("oral", ORAL_CRITERIA), ("poster", POSTER_CRITERIA)):
            for order, text, maximum, group in rows:
                defaults = {
                    "text": text,
                    "max_score": maximum,
                    "group": group,
                    "is_active": True,
                }
                criterion, created_flag = Criterion.objects.get_or_create(
                    form_kind=form_kind, order=order, defaults=defaults
                )
                if created_flag:
                    created += 1
                elif force:
                    criterion.text = text
                    # Changing the maximum after scores exist would make the
                    # stored values invalid (or above the new maximum).
                    if criterion.scores.exists():
                        if criterion.max_score != maximum:
                            self.stderr.write(
                                f"warning: {form_kind}/{order} already has "
                                f"scores; max_score kept at {criterion.max_score}"
                            )
                    else:
                        criterion.max_score = maximum
                        criterion.group = group
                    criterion.is_active = True
                    criterion.save()
                    updated += 1
                else:
                    kept += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"criteria: {created} created, {updated} updated, {kept} left untouched"
            )
        )
