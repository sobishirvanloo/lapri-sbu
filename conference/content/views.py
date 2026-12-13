"""Public site rendered from the editable content models."""
from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.static import serve as static_serve

from accounts.registration import public_form
from content.models import ImportantDate, Page, SiteFile, SiteSettings, Topic


def _nav_pages():
    return Page.objects.filter(is_published=True, show_in_nav=True)


def home(request):
    pages = list(_nav_pages())
    people_slugs = {"speakers", "committee", "reviewers", "سخنرانان", "کمیته-علمی", "داوران"}
    context = {
        "registration_form": public_form(request),
        "site_settings": SiteSettings.load(),
        "topics": Topic.objects.filter(is_published=True),
        "important_dates": ImportantDate.objects.filter(is_published=True),
        "people_pages": [page for page in pages if page.slug in people_slugs],
        "nav_pages": [page for page in pages if page.slug not in people_slugs],
    }
    return render(request, "content/home.html", context)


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
    if not SiteFile.objects.filter(file=path, is_public=True).exists():
        raise Http404("فایل در دسترس نیست.")
    return static_serve(request, path, document_root=settings.MEDIA_ROOT)
