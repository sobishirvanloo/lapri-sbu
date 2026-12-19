"""Public site rendered from the editable content models."""
import math
from datetime import timedelta
from pathlib import Path

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Exists, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.views.static import serve as static_serve

from audit.utils import get_client_ip
from content.models import (
    COMMITTEES,
    DAYS,
    DayProgramItem,
    ImportantDate,
    Page,
    ProgramBlock,
    ReviewerBankEntry,
    ReviewerBankField,
    ScientificCommitteeMember,
    SiteFile,
    SiteSettings,
    TextGroup,
    Topic,
    YaldaSection,
    YaldaWinner,
)
from content.yalda_copy import SITE_COPY, resolve_copy


def _nav_pages():
    return Page.objects.filter(is_published=True, show_in_nav=True)


def public_context():
    pages = list(_nav_pages())
    people_slugs = {'speakers', 'committee', 'reviewers', 'سخنرانان', 'کمیته-علمی', 'داوران'}
    return {
        'site_settings': SiteSettings.load(),
        'site_copy': resolve_copy(TextGroup.overrides_map(SITE_COPY.keys()), SITE_COPY.keys()),
        'people_pages': [page for page in pages if page.slug in people_slugs and not page.document],
        'nav_pages': [page for page in pages if page.slug not in people_slugs or page.document],
    }


def home(request):
    blocks = {b.slot: b for b in ProgramBlock.objects.filter(is_published=True)}
    day_items = {key: [] for key, _ in DAYS}
    for item in DayProgramItem.objects.filter(is_published=True):
        if item.day in day_items:
            day_items[item.day].append(item)
    context = {
        **public_context(),
        "topics": Topic.objects.filter(is_published=True),
        'committee_members': ScientificCommitteeMember.objects.filter(is_published=True),
        'days': [(key, name, blocks.get(key), day_items[key]) for key, name in DAYS],
        'featured_files': SiteFile.objects.filter(is_public=True).exclude(background=''),
    }
    return render(request, "content/home.html", context)


def committee(request):
    blocks = {b.slot: b for b in ProgramBlock.objects.filter(is_published=True)}
    ctx = public_context()
    return render(request, 'content/special.html', {
        **ctx, 'title': ctx['site_copy']['committee_page']['title'],
        'groups': [(name, blocks.get(key)) for key, name in COMMITTEES],
    })


def page_detail(request, slug):
    page = get_object_or_404(Page, slug=slug, is_published=True)
    if page.document:
        return render(request, 'content/page_document.html', {'page': page})
    context = {
        **public_context(),
        "page": page,
    }
    return render(request, "content/page.html", context)


DOCUMENT_TYPES = {'.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                  '.png': 'image/png', '.webp': 'image/webp'}


def _page_document_response(slug, *, download):
    page = get_object_or_404(Page, slug=slug, is_published=True)
    if not page.document:
        raise Http404
    extension = Path(page.document.name).suffix.lower()
    content_type = DOCUMENT_TYPES.get(extension)
    if content_type is None:
        raise Http404
    try:
        stream = page.document.open('rb')
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(stream, as_attachment=download,
                            filename=f'{page.slug}{extension}', content_type=content_type)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cross-Origin-Resource-Policy'] = 'same-origin'
    if not download:
        # The site defaults to DENY; allow only this published file to be
        # framed by its same-origin full-viewport document page.
        response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def page_file(request, slug):
    return _page_document_response(slug, download=False)


def page_download(request, slug):
    return _page_document_response(slug, download=True)


def published_yalda_event():
    return ProgramBlock.objects.filter(slot='yalda', is_published=True)


def published_yalda_sections():
    # Keep this lazy: child queries must check both publication flags in the same SQL statement.
    return YaldaSection.objects.filter(Exists(published_yalda_event()), is_published=True)


def media_file(request, path):
    """Serve only files explicitly published through the creator panel."""
    if path.startswith('backgrounds/'):
        sources = {
            'scientificcommitteemember': ScientificCommitteeMember.objects.filter(is_published=True),
            'sitesettings': SiteSettings.objects.filter(pk=1),
            'sitefile': SiteFile.objects.filter(is_public=True),
            'programblock': ProgramBlock.objects.filter(is_published=True),
            'importantdate': ImportantDate.objects.filter(is_published=True),
            'topic': Topic.objects.filter(is_published=True),
            'page': Page.objects.filter(is_published=True),
        }
        kind = path.split('/')[1]
        condition = Q(photo=path) if kind == 'scientificcommitteemember' else Q(background=path)
        if kind in ('yaldasection', 'yaldawinner'):
            sections = published_yalda_sections()
            sources['yaldasection'] = sections
            sources['yaldawinner'] = YaldaWinner.objects.filter(section__in=sections)
            if kind == 'yaldasection':
                condition |= Q(poster=path)
        elif kind == 'programblock':
            condition |= Q(slot='yalda', yalda_mobile=path)
        source = sources.get(kind)
        if source is None or not source.filter(condition).exists():
            raise Http404
    elif not SiteFile.objects.filter(file=path, is_public=True).exists():
        raise Http404("فایل در دسترس نیست.")
    return static_serve(request, path, document_root=settings.MEDIA_ROOT)


def _clean_bank_number(value):
    text = (value or "").strip()
    if not text:
        return ""
    try:
        parsed = float(text)
    except ValueError as exc:
        raise ValidationError("عدد معتبر وارد کنید.") from exc
    if not math.isfinite(parsed):
        raise ValidationError("عدد معتبر وارد کنید.")
    return text


def _build_reviewer_bank_form(fields, data=None):
    max_lengths = {
        "full_name": 200,
        "academic_rank": 120,
        "education": 200,
        "specialties": 1500,
        "affiliation": 250,
        "phone": 80,
        "email": 254,
        "notes": 1000,
    }
    form_fields = {}
    for field in fields:
        attrs = {"placeholder": field.placeholder} if field.placeholder else {}
        if field.kind == "email":
            form_fields[field.key] = forms.EmailField(
                label=field.label,
                required=field.required,
                max_length=254,
                help_text=field.help_text,
                widget=forms.EmailInput(attrs={**attrs, "dir": "ltr"}),
            )
        elif field.kind == "multiline":
            form_fields[field.key] = forms.CharField(
                label=field.label,
                required=field.required,
                max_length=max_lengths.get(field.key, 1500),
                help_text=field.help_text,
                widget=forms.Textarea(attrs={**attrs, "rows": 3}),
            )
        elif field.kind == "number":
            form_fields[field.key] = forms.CharField(
                label=field.label,
                required=field.required,
                max_length=64,
                help_text=field.help_text,
                validators=[_clean_bank_number],
                widget=forms.NumberInput(attrs={**attrs, "step": "any"}),
            )
        elif field.kind == "select":
            opts = [(o, o) for o in field.options]
            choices = opts if field.required else [("", "---"), *opts]
            form_fields[field.key] = forms.ChoiceField(
                label=field.label,
                required=field.required,
                choices=choices,
                help_text=field.help_text,
            )
        elif field.kind == "checkbox":
            form_fields[field.key] = forms.BooleanField(
                label=field.label,
                required=field.required,
                help_text=field.help_text,
            )
        else:
            form_fields[field.key] = forms.CharField(
                label=field.label,
                required=field.required,
                max_length=max_lengths.get(field.key, 300),
                help_text=field.help_text,
                widget=forms.TextInput(attrs=attrs),
            )

    form_cls = type("ReviewerBankForm", (forms.Form,), form_fields)
    return form_cls(data)


@require_http_methods(["GET", "POST"])
def reviewer_bank(request):
    ctx = public_context()
    fields = list(ReviewerBankField.objects.filter(enabled=True))
    rate_limited = False
    if request.method == "POST":
        form = _build_reviewer_bank_form(fields, request.POST)
        ip = get_client_ip(request)
        cutoff = timezone.now() - timedelta(minutes=10)
        if ip and ReviewerBankEntry.objects.filter(ip_address=ip, created_at__gte=cutoff).count() >= 5:
            rate_limited = True
        elif fields and form.is_valid():
            builtin = {}
            answers = {}
            for field in fields:
                val = form.cleaned_data.get(field.key)
                if field.custom:
                    if field.kind == "checkbox":
                        if val or field.required:
                            answers[field.key] = {"label": field.label, "kind": field.kind, "value": bool(val)}
                    elif val not in ("", None):
                        answers[field.key] = {
                            "label": field.label,
                            "kind": field.kind,
                            "value": val.strip() if isinstance(val, str) else val,
                        }
                else:
                    builtin[field.key] = val or ""
            ReviewerBankEntry.objects.create(ip_address=ip, answers=answers, **builtin)
            return redirect(f"{request.path}?submitted=1")
    else:
        form = _build_reviewer_bank_form(fields)

    copy = ctx["site_copy"]["reviewer_bank"]
    guide_rows = [
        (copy.get(f"cat_{i}_title", ""), copy.get(f"cat_{i}_sub", ""))
        for i in range(1, 9)
        if copy.get(f"cat_{i}_title") or copy.get(f"cat_{i}_sub")
    ]
    return render(
        request,
        "content/reviewer_bank.html",
        {
            **ctx,
            "fields": fields,
            "form": form,
            "submitted": request.GET.get("submitted") == "1",
            "rate_limited": rate_limited,
            "guide_rows": guide_rows,
        },
    )
