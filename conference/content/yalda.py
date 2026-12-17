"""Public Quantum Yalda pages and participant-only actions."""
import hashlib
import json
import math
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from PIL import Image, ImageOps

from accounts.models import User
from accounts.phones import normalize_phone
from content.models import ProgramBlock, TextGroup, YaldaSection, YaldaWinner
from content.views import (
    public_context,
    published_yalda_event,
    published_yalda_sections,
)
from content.yalda_copy import YALDA_COPY, resolve_copy
from content.yalda_models import OptoMazeScore, YaldaEntry, YaldaField, YaldaSignup

PHOTO_KEYS = ('golden', 'yalda')
MAX_BYTES = 4 * 1024 * 1024
FORMATS = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}
PAGE_SIZE = 12
PHOTO_INPUT_IDS = {
    'author': 'author-input',
    'organization': 'org-input',
    'title': 'title-input',
    'description': 'desc-input',
    'image': 'file-input',
}
CHESS_INPUT_IDS = {
    'name': 'chess-player-name',
    'university': 'chess-player-org',
    'contact': 'chess-player-contact',
    'level': 'chess-player-level',
}
MAX_LENGTHS = {
    'organization': 150,
    'title': 160,
    'description': 500,
    'name': 150,
    'university': 150,
    'contact': 254,
}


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


def _ensure_unlocked(yalda_block, section):
    if yalda_block and yalda_block.is_locked:
        raise PermissionDenied(yalda_block.lock_message or 'این بخش در حال حاضر غیرفعال است.')
    if section and section.is_locked:
        raise PermissionDenied(section.lock_message or 'مهلت استفاده از این بخش به پایان رسیده است.')


def _lock(user, section):
    # Stable existing rows serialize even the first submission/vote. Recheck
    # permissions and CMS switches inside the transaction, after waiting.
    actor = get_object_or_404(User.objects.select_for_update(), pk=user.pk)
    _authorize(actor)
    yalda_block = get_object_or_404(ProgramBlock.objects.select_for_update(), slot='yalda', is_published=True)
    locked_section = get_object_or_404(
        YaldaSection.objects.select_for_update(), pk=section.pk, key=section.key, is_published=True
    )
    _ensure_unlocked(yalda_block, locked_section)
    return locked_section


def _published_entries():
    return YaldaEntry.objects.filter(section__in=published_yalda_sections())


def _works(sections):
    return (_published_entries().filter(section__in=sections, is_visible=True)
            .select_related('user')
            .annotate(score=Count('votes')).order_by('-score', '-created_at', 'pk'))


def _input_version(fields):
    payload = [
        (f.pk, f.key, f.kind, f.label, f.placeholder, f.help_text, f.choices, f.order, f.required)
        for f in fields
    ]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()[:16]


def _render_field(section_key, field):
    if section_key == 'chess' and field.key in CHESS_INPUT_IDS:
        input_id = CHESS_INPUT_IDS[field.key]
    elif field.key in PHOTO_INPUT_IDS:
        input_id = f'{section_key}-{PHOTO_INPUT_IDS[field.key]}'
    else:
        input_id = f'{section_key}-{field.key}-input'
    if field.key == 'level':
        choice_list = YaldaSignup.LEVELS
    elif field.kind == 'select':
        choice_list = [(opt, opt) for opt in field.options]
    else:
        choice_list = ()
    return SimpleNamespace(
        key=field.key,
        kind=field.kind,
        label=field.label,
        placeholder=field.placeholder,
        help_text=field.help_text,
        required=field.required,
        custom=field.custom,
        is_author=field.key == 'author',
        input_id=input_id,
        input_name='' if field.key == 'author' else field.key,
        maxlength=MAX_LENGTHS.get(field.key, 2000 if field.kind == 'multiline' else 500),
        choice_list=choice_list,
    )


def _decorate(section, user, copy):
    section.words = copy[section.key]
    fields = getattr(section, 'active_fields', None)
    if fields is None:
        fields = list(section.form_fields.filter(enabled=True))
    section.input_version = _input_version(fields)
    section.rendered_fields = [_render_field(section.key, f) for f in fields]
    section.has_custom_fields = any(f.custom for f in fields)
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
                                               detail=f'{work.title} — {work.score} رأی',
                                               background='', avatar_url=_leader_avatar_url(work.user))
    elif section.key == 'chess' and not leaders:
        for rank, rec in enumerate(OptoMazeScore.objects.select_related('user').filter(total_score__gt=0)[:3], 1):
            full_name = rec.user.get_full_name().strip() or rec.user.username
            leaders[rank] = SimpleNamespace(
                rank=rank,
                name=full_name,
                detail=f'{rec.total_score} امتیاز · مرحله {rec.max_level}',
                background='',
                avatar_url=_leader_avatar_url(rec.user),
            )
    section.leaders = [leaders.get(i) or SimpleNamespace(rank=i, name='', detail='', background='', avatar_url='')
                       for i in range(1, 4)]
    return section


def _context(request, section=None):
    event = published_yalda_event().first()
    if section and not event:
        raise Http404
    allowed = _participant(request.user)
    copy = resolve_copy(TextGroup.overrides_map(YALDA_COPY.keys()), YALDA_COPY.keys())
    context = dict(public_context(), yalda_event=event, can_participate=allowed, copy=copy,
                   registered=allowed and YaldaSignup.objects.filter(user=request.user).exists())
    winners = YaldaWinner.objects.filter(section__in=published_yalda_sections())
    active_fields = YaldaField.objects.filter(enabled=True)
    sections = published_yalda_sections().prefetch_related(
        Prefetch('winners', queryset=winners, to_attr='published_winners'),
        Prefetch('form_fields', queryset=active_fields, to_attr='active_fields'),
    )
    context['sections'] = [_decorate(s, request.user, copy) for s in sections] if event else []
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
    current_section = photos.get(key)
    yalda_ev = context.get('yalda_event')
    gallery_locked = bool(
        (yalda_ev and yalda_ev.is_locked)
        or (current_section and current_section.is_locked)
        or (not current_section and all(s.is_locked for s in active))
    )
    lock_message = (
        (yalda_ev.lock_message if yalda_ev and yalda_ev.is_locked else '')
        or (current_section.lock_message if current_section and current_section.is_locked else '')
        or 'مهلت استفاده از این بخش به پایان رسیده است.'
    )
    return render(request, 'content/yalda_gallery.html', dict(
        context, entries=entries, selected=pk, q=q, sort=sort, section=current_section,
        tabs=list(photos.values()), gallery_url=reverse('content:yalda_gallery', args=[key] if key else []),
        total_votes=sum(s.total_votes for s in active),
        voting_open=(not gallery_locked) and any(s.voting_open and not s.is_locked for s in active),
        gallery_locked=gallery_locked, lock_message=lock_message,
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


def _clean_finite_number(value):
    text = (value or '').strip()
    if not text:
        return ''
    try:
        parsed = float(text)
    except ValueError as exc:
        raise ValidationError('عدد معتبر وارد کنید.') from exc
    if not math.isfinite(parsed):
        raise ValidationError('عدد معتبر وارد کنید.')
    return text


def _clean_contact(value):
    text = (value or '').strip()
    if not text:
        return ''
    return normalize_phone(text) or forms.EmailField().clean(text)


def _clean_photo(upload):
    if upload is None:
        return None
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


def _build_form(section_key, fields, data=None, files=None):
    form_fields = {}
    for field in fields:
        if field.key == 'author':
            continue
        if field.key == 'image':
            form_fields['image'] = forms.FileField(label=field.label, required=field.required)
        elif field.key == 'level':
            choices = YaldaSignup.LEVELS if field.required else [('', ''), *YaldaSignup.LEVELS]
            form_fields['level'] = forms.ChoiceField(label=field.label, required=field.required, choices=choices)
        elif field.kind == 'multiline':
            form_fields[field.key] = forms.CharField(
                label=field.label, required=field.required,
                max_length=MAX_LENGTHS.get(field.key, 2000),
            )
        elif field.kind == 'number':
            form_fields[field.key] = forms.CharField(
                label=field.label, required=field.required, max_length=64,
                validators=[_clean_finite_number],
            )
        elif field.kind == 'select':
            options = [(o, o) for o in field.options]
            choices = options if field.required else [('', ''), *options]
            form_fields[field.key] = forms.ChoiceField(label=field.label, required=field.required, choices=choices)
        elif field.kind == 'checkbox':
            form_fields[field.key] = forms.BooleanField(label=field.label, required=field.required)
        else:
            form_fields[field.key] = forms.CharField(
                label=field.label, required=field.required,
                max_length=MAX_LENGTHS.get(field.key, 500),
            )

    class DynamicForm(forms.Form):
        def clean_contact(self):
            return _clean_contact(self.cleaned_data.get('contact'))

        def clean_image(self):
            return _clean_photo(self.cleaned_data.get('image'))

    for key, form_field in form_fields.items():
        DynamicForm.base_fields[key] = form_field
    DynamicForm.declared_fields = dict(DynamicForm.base_fields)
    return DynamicForm(data, files)


def _extract_submission(fields, cleaned_data):
    builtin = {}
    answers = {}
    for field in fields:
        if field.key == 'author' or field.key not in cleaned_data:
            continue
        value = cleaned_data[field.key]
        if field.custom:
            if field.kind == 'checkbox':
                if value or field.required:
                    answers[field.key] = {'label': field.label, 'kind': field.kind, 'value': bool(value)}
            elif value not in ('', None):
                answers[field.key] = {'label': field.label, 'kind': field.kind, 'value': value.strip() if isinstance(value, str) else value}
        else:
            builtin[field.key] = value
    return builtin, answers


def _form_error_message(form):
    if 'image' in form.errors:
        return form.errors['image'][0]
    labels = [form.fields[name].label or name for name in form.errors if name in form.fields]
    if labels:
        return f"لطفاً {'، '.join(labels)} را بررسی کنید."
    return 'اطلاعات واردشده را بررسی کنید.'


@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def chess(request):
    section = _section('chess', chess=True)
    if request.method == 'GET':
        ctx = _context(request, section)
        user_rec = None
        if request.user.is_authenticated and request.user.is_active:
            user_rec = OptoMazeScore.objects.filter(user=request.user).first()
        ctx['maze_progress'] = {
            'total_score': user_rec.total_score if user_rec else 0,
            'max_level': user_rec.max_level if user_rec else 0,
            'level_scores': user_rec.level_scores if user_rec else {},
        }
        ctx['maze_leaderboard'] = _maze_leaderboard_data(request.user)
        return render(request, 'content/yalda_chess.html', ctx)
    return _signup(request, section)


@login_required(login_url='student:login')
def _signup(request, section):
    _authorize(request.user)
    _ensure_unlocked(published_yalda_event().first(), section)
    fields = list(section.form_fields.filter(enabled=True))
    expected_version = _input_version(fields)
    posted_version = request.POST.get('input_version', '')
    if posted_version and posted_version != expected_version:
        messages.error(request, 'فیلدهای فرم تغییر کرده‌اند. لطفاً صفحه را تازه کنید.')
        return redirect('content:yalda_chess')
    form = _build_form('chess', fields, request.POST)
    if not form.is_valid():
        messages.error(request, _form_error_message(form))
    else:
        builtin, answers = _extract_submission(fields, form.cleaned_data)
        with transaction.atomic():
            section = _lock(request.user, section)
            locked_fields = list(section.form_fields.filter(enabled=True))
            if _input_version(locked_fields) != expected_version:
                messages.error(request, 'فیلدهای فرم تغییر کرده‌اند. لطفاً صفحه را تازه کنید.')
            elif not section.submissions_open:
                messages.error(request, 'ثبت‌نام بسته است.')
            else:
                _, created = YaldaSignup.objects.get_or_create(
                    user=request.user, defaults={**builtin, 'answers': answers},
                )
                messages.success(request, 'ثبت‌نام انجام شد.' if created else 'قبلاً ثبت‌نام کرده‌اید.')
    return redirect('content:yalda_chess')


@require_POST
@login_required(login_url='student:login')
def upload(request, key):
    _authorize(request.user)
    section = _section(key)
    _ensure_unlocked(published_yalda_event().first(), section)
    if not section.submissions_open:
        messages.error(request, 'ارسال اثر بسته است.')
        return redirect('content:yalda')
    fields = list(section.form_fields.filter(enabled=True))
    expected_version = _input_version(fields)
    posted_version = request.POST.get('input_version', '')
    if posted_version and posted_version != expected_version:
        messages.error(request, 'فیلدهای فرم تغییر کرده‌اند. لطفاً صفحه را تازه کنید.')
        return redirect('content:yalda')
    form = _build_form(section.key, fields, request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, _form_error_message(form))
        return redirect('content:yalda')
    builtin, answers = _extract_submission(fields, form.cleaned_data)
    entry = YaldaEntry(section=section, user=request.user, answers=answers, **builtin)
    try:
        with transaction.atomic():
            section = _lock(request.user, section)
            locked_fields = list(section.form_fields.filter(enabled=True))
            if _input_version(locked_fields) != expected_version:
                messages.error(request, 'فیلدهای فرم تغییر کرده‌اند. لطفاً صفحه را تازه کنید.')
            elif not section.submissions_open:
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
    _ensure_unlocked(published_yalda_event().first(), section)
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
    _ensure_unlocked(published_yalda_event().first(), section)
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


LEADER_AVATAR_SALT = 'quantum-yalda-leader-avatar'


def _leader_avatar_url(user):
    if not user or not user.is_active or not getattr(user, 'avatar', None):
        return ''
    token = signing.dumps(user.pk, salt=LEADER_AVATAR_SALT)
    return reverse('content:yalda_leader_avatar', args=[token])


def _top3_winner_user_ids():
    if not published_yalda_event().exists():
        return set()
    pks = set()
    sections = list(published_yalda_sections())
    for sec in sections:
        if sec.key in PHOTO_KEYS:
            for work in _works([sec]).filter(score__gt=0)[:3]:
                pks.add(work.user_id)
        elif sec.key == 'chess':
            for uid in OptoMazeScore.objects.filter(total_score__gt=0).values_list('user_id', flat=True)[:3]:
                pks.add(uid)
    return pks


@never_cache
@require_http_methods(['GET', 'HEAD'])
def leader_avatar(request, token):
    """Serve sanitized WebP profile avatars strictly for current Top 3 winners."""
    try:
        user_pk = signing.loads(token, salt=LEADER_AVATAR_SALT)
    except signing.BadSignature as exc:
        raise Http404 from exc
    if user_pk not in _top3_winner_user_ids():
        raise Http404
    actor = get_object_or_404(User, pk=user_pk, is_active=True)
    if not actor.avatar:
        raise Http404
    try:
        stream = actor.avatar.open('rb')
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(stream, content_type='image/webp', filename='avatar.webp')
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response


def _maze_leaderboard_data(user=None):
    rows = list(OptoMazeScore.objects.select_related('user').filter(total_score__gt=0)[:100])
    board = []
    my_rank = None
    my_score = 0
    for idx, rec in enumerate(rows, 1):
        name = rec.user.get_full_name().strip() or rec.user.username
        item = {
            'rank': idx,
            'name': name,
            'total_score': rec.total_score,
            'max_level': rec.max_level,
            'best_time_s': round(rec.best_time_ms / 1000.0, 1) if rec.best_time_ms else 0,
            'avatar_url': _leader_avatar_url(rec.user) if idx <= 3 else '',
        }
        board.append(item)
        if user and user.is_authenticated and rec.user_id == user.pk:
            my_rank = idx
            my_score = rec.total_score
    return {'top3': board[:3], 'leaderboard': board, 'my_rank': my_rank, 'my_score': my_score}


@require_GET
def chess_leaderboard(request):
    _section('chess', chess=True)
    return JsonResponse(_maze_leaderboard_data(request.user))


MAZE_LEVEL_INVENTORIES = {
    1: 2, 2: 2, 3: 2, 4: 3, 5: 3,
    6: 3, 7: 4, 8: 3, 9: 4, 10: 4,
}
MAZE_MAX_DEATHS = 3


def _maze_max_time_s(level):
    return 22 + level * 9


@require_POST
@login_required(login_url='student:login')
def chess_score(request):
    if not request.user.is_active:
        raise PermissionDenied
    section = _section('chess', chess=True)
    _ensure_unlocked(published_yalda_event().first(), section)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({'ok': False, 'error': 'invalid_json'}, status=400)

    try:
        level = int(payload.get('level', 0))
        time_ms = int(payload.get('time_ms', 0))
        pulses = int(payload.get('pulses', 0))
        deaths = int(payload.get('deaths', 0))
    except (TypeError, ValueError):
        return JsonResponse({'ok': False, 'error': 'invalid_numbers'}, status=400)

    if not (1 <= level <= 10) or pulses < 1 or pulses > 500 or deaths < 0:
        return JsonResponse({'ok': False, 'error': 'out_of_range'}, status=400)

    max_time_s = _maze_max_time_s(level)
    if time_ms < 800 or time_ms > max_time_s * 1000:
        return JsonResponse({'ok': False, 'error': 'time_limit_exceeded'}, status=400)
    if deaths >= MAZE_MAX_DEATHS:
        return JsonResponse({'ok': False, 'error': 'max_deaths_exceeded'}, status=400)

    inv_total = MAZE_LEVEL_INVENTORIES[level]
    if 'elements_used' in payload:
        try:
            elements_used = int(payload.get('elements_used'))
        except (TypeError, ValueError):
            return JsonResponse({'ok': False, 'error': 'invalid_elements'}, status=400)
        if not (0 <= elements_used <= inv_total):
            return JsonResponse({'ok': False, 'error': 'invalid_elements'}, status=400)
    else:
        optical_saved = bool(payload.get('optical_saved', False))
        elements_used = max(0, inv_total - 1) if optical_saved else inv_total

    difficulty = 1.0 + (level - 1) * (2.0 / 9.0)
    base = round(1000 * difficulty)
    elapsed_s = time_ms / 1000.0
    speed_ratio = max(0.0, (max_time_s - elapsed_s) / max_time_s)
    time_bonus = round((speed_ratio ** 1.35) * (1500 + level * 200))
    par_pulses = 10 + level * 4
    pulse_bonus = max(0, (par_pulses - pulses) * 14)
    unused_elements = max(0, inv_total - elements_used)
    optical_bonus = (unused_elements * 400) + (900 if elements_used == 0 else 0)
    no_death_bonus = 350 if deaths == 0 else 0
    death_penalty = deaths * 220
    level_score = max(100, base + time_bonus + pulse_bonus + optical_bonus + no_death_bonus - death_penalty)

    with transaction.atomic():
        get_object_or_404(User.objects.select_for_update(), pk=request.user.pk, is_active=True)
        yalda_block = get_object_or_404(ProgramBlock.objects.select_for_update(), slot='yalda', is_published=True)
        locked_section = get_object_or_404(
            YaldaSection.objects.select_for_update(), pk=section.pk, key=section.key, is_published=True
        )
        _ensure_unlocked(yalda_block, locked_section)
        record, _ = OptoMazeScore.objects.select_for_update().get_or_create(user=request.user)
        scores = dict(record.level_scores or {})
        prev = int(scores.get(str(level), 0))
        if level_score > prev:
            scores[str(level)] = level_score
        record.level_scores = scores
        record.total_score = sum(int(v) for v in scores.values())
        record.max_level = max([int(k) for k in scores.keys()] or [0])
        if record.best_time_ms == 0 or time_ms < record.best_time_ms:
            record.best_time_ms = time_ms
        record.save()

    return JsonResponse({
        'ok': True,
        'level_score': level_score,
        'best_level_score': int(record.level_scores.get(str(level), level_score)),
        'level_scores': record.level_scores,
        'total_score': record.total_score,
        'max_level': record.max_level,
        'breakdown': {
            'base': base,
            'time_bonus': time_bonus,
            'pulse_bonus': pulse_bonus,
            'optical_bonus': optical_bonus,
            'no_death_bonus': no_death_bonus,
            'death_penalty': death_penalty,
            'elements_used': elements_used,
            'unused_elements': unused_elements,
            'max_time_s': max_time_s,
        },
        **_maze_leaderboard_data(request.user),
    })
