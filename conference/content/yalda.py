"""Public Quantum Yalda pages and participant-only actions."""
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from PIL import Image, ImageOps

from accounts.models import User
from accounts.phones import normalize_phone
from content.models import ProgramBlock, YaldaSection, YaldaWinner
from content.views import (
    public_context,
    published_yalda_event,
    published_yalda_sections,
)
from content.yalda_models import YaldaEntry, YaldaSignup

PHOTO_KEYS = ('golden', 'yalda')
MAX_BYTES = 4 * 1024 * 1024
FORMATS = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}
PAGE_SIZE = 12


def _participant(user):
    return (user.is_authenticated and user.is_active and not user.is_staff and not user.is_superuser
            and user.role in (User.Roles.STUDENT, *User.PROFESSOR_ROLES))


def _authorize(user):
    if not _participant(user):
        raise PermissionDenied


def _section(key, *, chess=False):
    if not chess and key not in PHOTO_KEYS:
        raise Http404
    return get_object_or_404(published_yalda_sections(), key=key)


def _lock(user, section):
    # Stable existing rows serialize even the first submission/vote. Recheck
    # permissions and CMS switches inside the transaction, after waiting.
    actor = get_object_or_404(User.objects.select_for_update(), pk=user.pk)
    _authorize(actor)
    get_object_or_404(ProgramBlock.objects.select_for_update(), slot='yalda', is_published=True)
    return get_object_or_404(YaldaSection.objects.select_for_update(), pk=section.pk,
                             key=section.key, is_published=True)


def _published_entries():
    return YaldaEntry.objects.filter(section__in=published_yalda_sections())


def _works(sections):
    return (_published_entries().filter(section__in=sections, is_visible=True)
            .select_related('user')
            .annotate(score=Count('votes')).order_by('-score', '-created_at', 'pk'))


def _decorate(section, user):
    section.mine = None
    section.remaining = 2
    section.total_votes = 0
    section.voted_ids = set()
    leaders = {winner.rank: winner for winner in section.published_winners}
    if section.key in PHOTO_KEYS:
        votes = section.votes.filter(section__in=published_yalda_sections())
        section.total_votes = votes.filter(entry__is_visible=True).count()
        if _participant(user):
            section.mine = _published_entries().filter(section=section, user=user).first()
            slots = list(votes.filter(user=user).values_list('entry_id', flat=True))
            section.remaining -= len(slots)
            section.voted_ids = set(slots) - {None}
        if not leaders:
            for rank, work in enumerate(_works([section]).filter(score__gt=0)[:3], 1):
                leaders[rank] = SimpleNamespace(rank=rank, name=work.display_name,
                                               detail=f'{work.title} — {work.score} رأی', background='')
    section.leaders = [leaders.get(i) or SimpleNamespace(rank=i, name='', detail='', background='')
                       for i in range(1, 4)]
    return section


def _context(request, section=None):
    event = published_yalda_event().first()
    if section and not event:
        raise Http404
    allowed = _participant(request.user)
    context = dict(public_context(), yalda_event=event, can_participate=allowed,
                   registered=allowed and YaldaSignup.objects.filter(user=request.user).exists())
    winners = YaldaWinner.objects.filter(section__in=published_yalda_sections())
    sections = published_yalda_sections().prefetch_related(
        Prefetch('winners', queryset=winners, to_attr='published_winners'))
    context['sections'] = [_decorate(s, request.user) for s in sections] if event else []
    if section:
        context['section'] = next((s for s in context['sections'] if s.pk == section.pk), None)
        if not context['section']:
            raise Http404
    return context


@require_GET
def landing(request):
    return render(request, 'content/yalda.html', _context(request))


@require_GET
def gallery(request, key=None, pk=None):
    context = _context(request)
    photos = {s.key: s for s in context['sections'] if s.key in PHOTO_KEYS}
    if not photos or (key is not None and key not in photos):
        raise Http404
    active = [photos[key]] if key else list(photos.values())
    works = _works(active)
    sort = 'newest' if request.GET.get('sort') == 'newest' else 'popular'
    if sort == 'newest':
        works = works.order_by('-created_at', 'pk')
    q = '' if pk else request.GET.get('q', '').strip().replace(chr(0), '')[:100]
    if q:
        works = works.filter(Q(title__icontains=q) | Q(user__first_name__icontains=q)
                             | Q(user__last_name__icontains=q) | Q(organization__icontains=q))
    number = request.GET.get('page')
    if pk:
        # Locate the page in the current ordering, not an old shared page number.
        selected = get_object_or_404(works, pk=pk)
        earlier = Q(created_at__gt=selected.created_at) | Q(created_at=selected.created_at, pk__lt=pk)
        if sort == 'popular':
            earlier = Q(score__gt=selected.score) | (Q(score=selected.score) & earlier)
        number = works.filter(earlier).count() // PAGE_SIZE + 1
    entries = Paginator(works, PAGE_SIZE).get_page(number)
    if pk:
        # Rankings can change between counting earlier works and fetching the page.
        entries.object_list = list(entries.object_list)
        if not any(work.pk == pk for work in entries.object_list):
            selected = get_object_or_404(works, pk=pk)
            entries.object_list = [selected] + entries.object_list[:PAGE_SIZE - 1]
    by_id = {s.pk: s for s in active}
    for work in entries:
        work.section = by_id[work.section_id]
        work.voted = work.pk in work.section.voted_ids
    return render(request, 'content/yalda_gallery.html', dict(
        context, entries=entries, selected=pk, q=q, sort=sort, section=photos.get(key),
        tabs=list(photos.values()), gallery_url=reverse('content:yalda_gallery', args=[key] if key else []),
        total_votes=sum(s.total_votes for s in active), voting_open=any(s.voting_open for s in active),
    ))


@never_cache
@require_http_methods(['GET', 'HEAD'])
def image(request, pk):
    work = get_object_or_404(_published_entries(), pk=pk, section__key__in=PHOTO_KEYS)
    if not work.is_visible and not (request.user.is_staff and request.user.has_perm('content.change_yaldaentry')):
        raise Http404
    try:
        stream = work.image.open('rb')
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(stream, content_type='image/webp', filename='photo.webp')
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response


class SignupForm(forms.Form):
    name = forms.CharField(max_length=150)
    university = forms.CharField(max_length=150)
    contact = forms.CharField(max_length=254)
    level = forms.ChoiceField(choices=YaldaSignup.LEVELS)

    def clean_contact(self):
        value = self.cleaned_data['contact']
        return normalize_phone(value) or forms.EmailField().clean(value)


@require_http_methods(['GET', 'POST'])
def chess(request):
    section = _section('chess', chess=True)
    if request.method == 'GET':
        return render(request, 'content/yalda_chess.html', _context(request, section))
    return _signup(request, section)


@login_required(login_url='student:login')
def _signup(request, section):
    _authorize(request.user)
    form = SignupForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'نام، دانشگاه، اطلاعات تماس و سطح بازی را بررسی کنید.')
    else:
        with transaction.atomic():
            section = _lock(request.user, section)
            if not section.submissions_open:
                messages.error(request, 'ثبت‌نام بسته است.')
            else:
                _, created = YaldaSignup.objects.get_or_create(user=request.user, defaults=form.cleaned_data)
                messages.success(request, 'ثبت‌نام انجام شد.' if created else 'قبلاً ثبت‌نام کرده‌اید.')
    return redirect('content:yalda_chess')


class UploadForm(forms.Form):
    title = forms.CharField(max_length=160)
    organization = forms.CharField(max_length=150, required=False)
    description = forms.CharField(max_length=500, required=False)
    image = forms.FileField()

    def clean_image(self):
        upload = self.cleaned_data['image']
        expected = FORMATS.get(Path(upload.name).suffix.lower())
        if not expected or upload.size > MAX_BYTES:
            raise ValidationError('تصویر JPEG، PNG یا WebP تا ۴ مگابایت انتخاب کنید.')
        data = upload.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValidationError('حداکثر حجم تصویر ۴ مگابایت است.')
        try:
            with Image.open(BytesIO(data), formats=[expected]) as probe:
                if (probe.format != expected or probe.width * probe.height > 20_000_000
                        or max(probe.size) > 16383 or getattr(probe, 'is_animated', False)):
                    raise ValidationError('تصویر ثابت تا ۲۰ مگاپیکسل انتخاب کنید.')
                probe.verify()
            with Image.open(BytesIO(data), formats=[expected]) as source:
                source.load()
                ImageOps.exif_transpose(source, in_place=True)
                mode = 'RGBA' if source.has_transparency_data else 'RGB'
                clean = Image.new(mode, source.size)
                clean.paste(source.convert(mode))
                output = BytesIO()
                clean.save(output, 'WEBP', quality=85)
        except (OSError, ValueError, SyntaxError, OverflowError, IndexError, TypeError,
                Image.DecompressionBombError) as exc:
            raise ValidationError('تصویر معتبر نیست.') from exc
        return ContentFile(output.getvalue(), name='photo.webp')


@require_POST
@login_required(login_url='student:login')
def upload(request, key):
    _authorize(request.user)
    section = _section(key)
    if not section.submissions_open:
        messages.error(request, 'ارسال اثر بسته است.')
        return redirect('content:yalda')
    form = UploadForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, form.errors.get('image', ['عنوان، دانشگاه و توضیح عکس را بررسی کنید.'])[0])
        return redirect('content:yalda')
    entry = YaldaEntry(section=section, user=request.user, **form.cleaned_data)
    try:
        with transaction.atomic():
            section = _lock(request.user, section)
            if not section.submissions_open:
                messages.error(request, 'ارسال اثر بسته است.')
            elif section.entries.filter(user=request.user).exists():
                messages.error(request, 'ابتدا اثر قبلی را حذف کنید.')
            else:
                entry.save(force_insert=True)
                messages.success(request, 'اثر شما ثبت شد.')
    except Exception as exc:
        # Storage isn't transactional. Undo a completed write on INSERT/commit failure.
        if entry.image._committed:
            entry.image.delete(save=False)
        if not isinstance(exc, IntegrityError):
            raise
        messages.error(request, 'اثر ثبت نشد. لطفاً صفحه را تازه کنید.')
    return redirect('content:yalda')


@require_POST
@login_required(login_url='student:login')
def delete(request, key, pk):
    _authorize(request.user)
    section = _section(key)
    with transaction.atomic():
        section = _lock(request.user, section)
        work = get_object_or_404(section.entries.select_for_update(), pk=pk, user=request.user)
        if not section.submissions_open:
            messages.error(request, 'امکان تغییر اثر بسته است.')
            return redirect('content:yalda')
        work.delete()
    messages.success(request, 'اثر حذف شد.')
    return redirect('content:yalda')


@require_POST
@login_required(login_url='student:login')
def vote(request, key, pk):
    _authorize(request.user)
    section = _section(key)
    try:
        with transaction.atomic():
            section = _lock(request.user, section)
            work = get_object_or_404(section.entries.select_for_update(), pk=pk, is_visible=True)
            spent = dict(section.votes.select_for_update().filter(user=request.user)
                         .values_list('slot', 'entry_id'))
            if not section.voting_open:
                messages.error(request, 'رأی‌گیری بسته است.')
            elif pk in spent.values():
                messages.error(request, 'قبلاً به این اثر رأی داده‌اید.')
            elif len(spent) >= 2:
                messages.error(request, 'هر دو رأی شما ثبت شده است.')
            else:
                section.votes.create(user=request.user, entry=work, slot=2 if 1 in spent else 1)
                messages.success(request, 'رأی شما ثبت شد.')
    except IntegrityError:
        messages.error(request, 'ثبت رأی تکراری مجاز نیست.')
    return redirect('content:yalda_work', key, pk)
