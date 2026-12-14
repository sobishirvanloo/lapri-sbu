"""Public site rendered from the editable content models."""
from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.static import serve as static_serve

from content.models import (
    COMMITTEES,
    DAYS,
    SESSIONS,
    ImportantDate,
    Page,
    ProgramBlock,
    SiteFile,
    SiteSettings,
    Topic,
)


def _nav_pages():
    return Page.objects.filter(is_published=True, show_in_nav=True)


def home(request):
    blocks = {b.slot: b for b in ProgramBlock.objects.filter(is_published=True)}
    events = {'dates': [], **{key: [] for key, _ in SESSIONS}}
    for event in ImportantDate.objects.filter(is_published=True):
        events[event.category].append(event)
    pages = list(_nav_pages())
    people_slugs = {"speakers", "committee", "reviewers", "سخنرانان", "کمیته-علمی", "داوران"}
    context = {
        "site_settings": SiteSettings.load(),
        "topics": Topic.objects.filter(is_published=True),
        'important_dates': events['dates'],
        'days': [(name, blocks.get(key)) for key, name in DAYS],
        'slides': [(key, name, blocks.get(key), events[key]) for key, name in SESSIONS],
        'featured_files': SiteFile.objects.filter(is_public=True).exclude(background=''),
        "people_pages": [page for page in pages if page.slug in people_slugs],
        "nav_pages": [page for page in pages if page.slug not in people_slugs],
    }
    return render(request, "content/home.html", context)


def committee(request):
    blocks = {b.slot: b for b in ProgramBlock.objects.filter(is_published=True)}
    return render(request, 'content/special.html', {
        'site_settings': SiteSettings.load(), 'title': 'کمیته', 'nav_pages': _nav_pages(),
        'groups': [(name, blocks.get(key)) for key, name in COMMITTEES],
    })


def yalda(request):
    return render(request, 'content/special.html', {
        'site_settings': SiteSettings.load(), 'title': 'یلدای کوانتومی', 'nav_pages': _nav_pages(),
        'yalda_event': ProgramBlock.objects.filter(slot='yalda', is_published=True).first(),
    })


def page_detail(request, slug):
    page = get_object_or_404(Page, slug=slug, is_published=True)
    context = {
        "site_settings": SiteSettings.load(),
        "nav_pages": _nav_pages(),
        "page": page,
    }
    return render(request, "content/page.html", context)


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
        source = sources.get(path.split('/')[1])
        if source is None or not source.filter(background=path).exists():
            raise Http404
    elif not SiteFile.objects.filter(file=path, is_public=True).exists():
        raise Http404("فایل در دسترس نیست.")
    return static_serve(request, path, document_root=settings.MEDIA_ROOT)
