"""Management and complete exports for the shared review workflow."""
import csv
from io import StringIO
from uuid import uuid4

from PIL import Image, ImageDraw, features
from django import forms
from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from admin_sites import reviewer_admin_site
from audit.exports import _load_pdf_fonts, csv_response, pdf_response
from audit.models import AuditLog
from audit.utils import log_event
from reviews.models import Paper, Review, SharedEntry, SharedReview, SharedReviewAccess
from reviews.services import publishability_choices, standing_choices
from reviews.shared import ORAL_DETAILS, form_values, make_form, normalize_code, render_form

DASHBOARD = 'reviewer_admin:shared_review_dashboard'


class AccessForm(forms.Form):
    username = forms.CharField(max_length=150, label='نام کاربری مشترک')
    password = forms.CharField(min_length=12, max_length=128, strip=False, widget=forms.PasswordInput,
                               validators=[validate_password], label='رمز مشترک جدید')


class ImportForm(forms.Form):
    kind = forms.ChoiceField(choices=Paper.Kind.choices, label='نوع ارائه')
    file = forms.FileField(label='فایل CSV تک‌ستونه', widget=forms.ClearableFileInput(attrs={'accept': '.csv,text/csv'}))

    def clean_file(self):
        upload = self.cleaned_data['file']
        if upload.size > 1024 * 1024:
            raise forms.ValidationError('حداکثر حجم CSV یک مگابایت است.')
        codes = set()
        try:
            rows = csv.reader(StringIO(upload.read().decode('utf-8-sig'), newline=''), strict=True)
            first = True
            for row in rows:
                if not row or (len(row) == 1 and not row[0].strip()):
                    continue
                if len(row) != 1:
                    raise ValueError(f'ردیف {rows.line_num} باید فقط یک ستون داشته باشد.')
                value = row[0].strip()
                header = value.lower().replace('_', ' ')
                if first and header in {'code', 'paper code', 'poster code', 'paper number', 'poster number',
                                         'شماره مقاله', 'شماره پوستر', 'کد مقاله', 'کد پوستر', 'کد', 'شماره'}:
                    first = False
                    continue
                first = False
                try:
                    codes.add(normalize_code(value))
                except ValueError as exc:
                    raise ValueError(f'ردیف {rows.line_num}: {exc}') from exc
                if len(codes) > 10000:
                    raise ValueError('هر فایل حداکثر ۱۰٬۰۰۰ کد دارد.')
            if not codes:
                raise ValueError('فایل هیچ شماره‌ای ندارد.')
        except UnicodeError as exc:
            raise forms.ValidationError('CSV را با کدگذاری UTF-8 ذخیره کنید.') from exc
        except (csv.Error, ValueError) as exc:
            raise forms.ValidationError(str(exc)) from exc
        return codes


def page(request, **context):
    return TemplateResponse(request, 'admin/shared_reviews.html', {
        **reviewer_admin_site.each_context(request), 'title': 'داوری با ورود مشترک', **context,
    })


def audit(request, event, label, **details):
    log_event(request=request, user=request.user, event=event, area='reviewer', object_repr=label, details=details)


@require_http_methods(['GET', 'POST'])
@sensitive_post_parameters('password')
def access(request):
    current = SharedReviewAccess.objects.filter(pk=1).first()
    form = AccessForm(request.POST if request.method == 'POST' else None,
                      initial={'username': current.username} if current else None)
    if form.is_valid():
        with transaction.atomic():
            SharedReviewAccess.objects.update_or_create(pk=1, defaults={
                'username': form.cleaned_data['username'], 'password': make_password(form.cleaned_data['password']),
                'revision': uuid4(),
            })
            audit(request, AuditLog.Event.ADMIN_CHANGE, 'تنظیم ورود مشترک داوری')
        messages.success(request, 'ورود مشترک تنظیم شد. نشست‌های قبلی ورود مشترک دیگر معتبر نیستند.')
        return redirect(DASHBOARD)
    return page(request, access_form=form, configuring=True)


FIXED_FIELDS = (
    ('publishability', 'قابلیت انتشار'), ('standing', 'ارزیابی نهایی'),
    ('strengths', 'نقاط قوت'), ('weaknesses', 'نقاط ضعف و پیشنهادها'), ('notes', 'توضیحات تکمیلی'),
)
ORAL_EXPORT_FIELDS = tuple((name, label) for name, label, _ in ORAL_DETAILS)


def human_values(record):
    choices = {'publishability': dict(publishability_choices(record.entry.kind)),
               'standing': dict(standing_choices(record.entry.kind))}
    return {name: choices.get(name, {}).get(value, value) for name, value in record.answers.items()}


def wrapped_pdf_rows(records):
    # The table renderer uses 18px regular text for two columns. Wrap to a
    # conservative fraction of the actual cell width instead of truncating.
    font, _, _ = _load_pdf_fonts(regular_size=18)
    draw = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    rtl = {'direction': 'rtl'} if features.check('raqm') else {}

    def wrap(value, width):
        for line in str(value if value is not None else '').split('\n'):
            line = line.replace('\r', '')
            while draw.textlength(line[:120], font=font, **rtl) > width:
                end = min(120, len(line))
                while end > 1 and draw.textlength(line[:end], font=font, **rtl) > width:
                    end -= 1
                space = line.rfind(' ', 0, end + 1)
                if space > end // 2:
                    end = space
                yield line[:end]
                line = line[end:].lstrip(' ')
            if len(line) > 120:
                yield from wrap(line[:120], width)
                yield from wrap(line[120:], width)
            else:
                yield line

    for record in records:
        values = human_values(record)
        ident = f'{record.entry.get_kind_display()} · {record.entry.code} · فرم {record.slot}'
        fields = [('امتیاز کل', record.total)] + [(label, values[name]) for name, label in (*FIXED_FIELDS, *ORAL_EXPORT_FIELDS) if name in values]
        fields += [(c['text'], f"{values[f'score_{c['pk']}']} / {c['max_score']}") for c in record.rubric]
        for label, value in fields:
            for line in wrap(f'{label}: {value}', 970):
                yield (ident, line)


def export_results(request, records, fmt):
    audit(request, AuditLog.Event.EXPORT, 'خروجی فرم‌های داوری مشترک', format=fmt, rows=len(records))
    if fmt == 'pdf':
        return pdf_response('shared-reviews.pdf', ('ارائه و فرم', 'جزئیات داوری'), wrapped_pdf_rows(records),
                            title='نتایج داوری مشترک', col_weights=(1, 2))
    criteria = {}
    for record in records:
        for c in record.rubric:
            key = (record.entry.kind, c['pk'], c['text'], c['max_score'])
            criteria.setdefault(key, f"{record.entry.get_kind_display()} | {c['text']} | سقف {c['max_score']} | {c['pk']}")
    fields = FIXED_FIELDS + (ORAL_EXPORT_FIELDS if any(r.entry.kind == Paper.Kind.ORAL for r in records) else ())
    headers = ['نوع ارائه', 'شماره', 'فرم', 'امتیاز کل'] + [label for _, label in fields] + list(criteria.values())

    def rows():
        for record in records:
            values = human_values(record)
            scores = {(record.entry.kind, c['pk'], c['text'], c['max_score']): values[f"score_{c['pk']}"] for c in record.rubric}
            yield [record.entry.get_kind_display(), record.entry.code, record.slot, record.total,
                   *(values.get(name, '') for name, _ in fields), *(scores.get(k, '') for k in criteria)]

    return csv_response('shared-reviews.csv', headers, rows())


@require_http_methods(['GET', 'POST'])
def dashboard(request):
    form = ImportForm(request.POST if request.method == 'POST' else None, request.FILES or None)
    if form.is_valid():
        kind, codes = form.cleaned_data['kind'], form.cleaned_data['file']
        with transaction.atomic():
            existing = set(SharedEntry.objects.filter(kind=kind, code__in=codes).values_list('code', flat=True))
            SharedEntry.objects.bulk_create([SharedEntry(kind=kind, code=code) for code in sorted(codes - existing)],
                                            ignore_conflicts=True)
            audit(request, AuditLog.Event.ADMIN_CHANGE, 'ورود شماره‌های داوری مشترک', kind=kind, codes=len(codes))
        messages.success(request, f'{len(codes)} شماره پردازش شد. شماره‌های تکراری جایگزین نشدند.')
        return redirect(DASHBOARD)
    kind = request.GET.get('kind', '')
    raw_code = request.GET.get('code', '')[:100]
    records = SharedReview.objects.select_related('entry').order_by('entry__kind', 'entry__code', 'slot')
    if kind in Paper.Kind.values:
        records = records.filter(entry__kind=kind)
    elif kind:
        raise Http404
    if raw_code.strip():
        try:
            records = records.filter(entry__code=normalize_code(raw_code))
        except ValueError as exc:
            messages.error(request, str(exc))
            records = records.none()
    if request.method == 'GET' and request.GET.get('export') in ('pdf', 'csv'):
        selected = request.GET.getlist('selected')
        if len(selected) > 100 or any(not v.isascii() or not v.isdecimal() or len(v) > 18 for v in selected):
            raise Http404
        if selected:
            records = records.filter(pk__in=selected)
        return export_results(request, list(records), request.GET['export'])
    return page(request, import_form=form, page_obj=Paginator(records, 30).get_page(request.GET.get('page')),
                kinds=Paper.Kind.choices, filter_kind=kind, filter_code=raw_code,
                configured=SharedReviewAccess.objects.filter(pk=1).exists(),
                entries=SharedEntry.objects.count())


@require_http_methods(['GET', 'POST'])
def edit(request, pk):
    record = get_object_or_404(SharedReview.objects.select_related('entry'), pk=pk)
    form = make_form(record.entry, request.POST if request.method == 'POST' else None, saved=record)
    if form.is_valid():
        with transaction.atomic():
            record = get_object_or_404(SharedReview.objects.select_for_update(), pk=pk)
            for key, value in form_values(form).items():
                setattr(record, key, value)
            record.save(update_fields=['rubric', 'answers', 'total', 'updated_at'])
            audit(request, AuditLog.Event.ADMIN_CHANGE, str(record.entry.code), shared_form=pk)
        messages.success(request, 'فرم داوری ویرایش شد.')
        return redirect(DASHBOARD)
    return render_form(request, record.entry, form, admin_mode=True)


@require_http_methods(['GET', 'POST'])
def delete(request, pk):
    record = get_object_or_404(SharedReview.objects.select_related('entry'), pk=pk)
    if request.method == 'POST':
        with transaction.atomic():
            SharedEntry.objects.select_for_update().get(pk=record.entry_id)
            record = get_object_or_404(SharedReview.objects.select_for_update(), pk=pk)
            audit(request, AuditLog.Event.ADMIN_CHANGE, f'حذف فرم {record.entry.code}', shared_form=pk)
            record.delete()
        messages.success(request, 'فرم حذف شد و جای آن برای ثبت دوباره باز است.')
        return redirect(DASHBOARD)
    return page(request, deleting=record)
