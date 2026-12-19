"""Public site rendered from the editable content models."""
from pathlib import Path

from django.conf import settings
from django.db.models import Exists, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.views.static import serve as static_serve

from content.models import (
    COMMITTEES,
    DAYS,
    DayProgramItem,
    ImportantDate,
    Page,
    ProgramBlock,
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
