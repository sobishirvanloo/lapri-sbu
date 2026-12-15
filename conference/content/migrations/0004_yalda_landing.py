"""Enable only the original, unused Yalda slot from 0002/0003."""
from typing import ClassVar

from django.db import migrations, transaction

# Frozen text from 0003. Never infer publication from an empty banner alone:
# section copy, media and contest data can all be private behind the same gate.
DEFAULT_SECTIONS = (
    ('golden', 'بخش اول • مسابقه عکاسی علمی و پدیده‌های نوری', 'جایزه فوتون طلایی (Golden Photon)',
     'ثبت شگفتی‌های اپتیک، شکست نور، آزمایش‌های لیزری و پدیده‌های فوتونیکی'),
    ('yalda', 'بخش دوم • مسابقه عکاسی خلاقانه شب یلدا و علم', 'جایزه فوتون یلدایی (Yalda Photon)',
     'روایت تصویری از پیوند آیین شب یلدا، رنگ اناری و مفاهیم دنیای کوانتوم'),
    ('chess', 'بخش سوم • رقابت استراتژیک اپتیک و لیزر', 'مسابقه شطرنج نوری (Optical Chess)',
     'در بازی شطرنج نوری، بازیکنان با چیدمان هوشمندانه آینه‌ها، شکافنده‌های پرتو (Beam Splitters) و منشورها بر روی صفحه بازی، مسیر پرتو لیزر را هدایت می‌کنند تا ضمن محافظت از هسته مرکزی خود، به هدف حریف اصابت کنند.'),
    ('innovation', 'بخش چهارم • پایان مهلت ارسال آثار • اعلام برگزیدگان نهایی',
     'نفرات و تیم‌های برتر چالش نوآوری',
     'مرحله ارسال ایده‌ها و داوری تخصصی به پایان رسیده است؛ ۳ برگزیده برتر نهایی چالش نوآوری کوانتومی معرفی می‌شوند.'),
)


def enable_untouched_landing(apps, schema_editor):
    db = schema_editor.connection.alias

    def records(model, app='content'):
        return apps.get_model(app, model).objects.using(db)

    with transaction.atomic(using=db):
        slot = records('ProgramBlock').select_for_update().filter(slot='yalda').first()
        if not slot or slot.is_published or any((slot.title, slot.subtitle, slot.body,
                                                 slot.background, slot.yalda_mobile)):
            return
        sections = records('YaldaSection').select_for_update().order_by('pk')
        if tuple((s.key, s.eyebrow, s.title, s.description) for s in sections) != DEFAULT_SECTIONS:
            return
        for section in sections:
            if (not section.is_published or section.background or section.poster
                    or section.submissions_open != (section.key != 'innovation')
                    or section.voting_open != (section.key in ('golden', 'yalda'))):
                return
        if any(records(name).exists() for name in ('YaldaWinner', 'YaldaEntry', 'YaldaVote', 'YaldaSignup')):
            return
        # An editor may have explicitly withdrawn a page with empty overrides.
        edits = records('LogEntry', 'admin').filter(content_type__app_label='content')
        if edits.filter(content_type__model='programblock', object_id=str(slot.pk)).exists():
            return
        if edits.filter(content_type__model__startswith='yalda').exists():
            return
        # AuditLog survives editor deletion and records each section by its title.
        names = ['یلدای کوانتومی', *(title for _, _, title, _ in DEFAULT_SECTIONS)]
        if records('AuditLog', 'audit').filter(event__startswith='admin_', object_repr__in=names).exists():
            return
        records('ProgramBlock').filter(pk=slot.pk).update(is_published=True)


class Migration(migrations.Migration):
    dependencies: ClassVar = [
        ('admin', '0003_logentry_add_action_flag_choices'),
        ('audit', '0003_alter_auditlog_area'),
        ('content', '0003_quantum_yalda'),
    ]
    operations: ClassVar = [migrations.RunPython(enable_untouched_landing, migrations.RunPython.noop)]
