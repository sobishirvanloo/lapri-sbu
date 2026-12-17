"""Public site rendered from the editable content models."""
from django.conf import settings
from django.db.models import Exists, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.static import serve as static_serve

from content.models import (
    COMMITTEES,
    DAYS,
    SESSIONS,
    DayProgramItem,
    ImportantDate,
    Page,
    ProgramBlock,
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
        'people_pages': [page for page in pages if page.slug in people_slugs],
        'nav_pages': [page for page in pages if page.slug not in people_slugs],
    }


def home(request):
    blocks = {b.slot: b for b in ProgramBlock.objects.filter(is_published=True)}
    events = {'dates': [], **{key: [] for key, _ in SESSIONS}}
    for event in ImportantDate.objects.filter(is_published=True):
        events[event.category].append(event)
    day_items = {key: [] for key, _ in DAYS}
    for item in DayProgramItem.objects.filter(is_published=True):
        if item.day in day_items:
            day_items[item.day].append(item)
    context = {
        **public_context(),
        "topics": Topic.objects.filter(is_published=True),
        'important_dates': events['dates'],
        'days': [(key, name, blocks.get(key), day_items[key]) for key, name in DAYS],
        'slides': [(key, name, blocks.get(key), events[key]) for key, name in SESSIONS],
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
    context = {
        **public_context(),
        "page": page,
    }
    return render(request, "content/page.html", context)


def published_yalda_event():
    return ProgramBlock.objects.filter(slot='yalda', is_published=True)


def published_yalda_sections():
    # Keep this lazy: child queries must check both publication flags in the same SQL statement.
    return YaldaSection.objects.filter(Exists(published_yalda_event()), is_published=True)


def media_file(request, path):
    """Serve only files explicitly published through the creator panel."""
    if path.startswith('backgrounds/'):
        sources = {
            'sitesettings': SiteSettings.objects.filter(pk=1),
            'sitefile': SiteFile.objects.filter(is_public=True),
            'programblock': ProgramBlock.objects.filter(is_published=True),
            'importantdate': ImportantDate.objects.filter(is_published=True),
            'topic': Topic.objects.filter(is_published=True),
            'page': Page.objects.filter(is_published=True),
        }
        kind = path.split('/')[1]
        condition = Q(background=path)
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
