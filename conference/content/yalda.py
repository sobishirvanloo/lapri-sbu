"""Public Quantum Yalda pages and participant-only actions."""
import hashlib
import json
import math
import secrets
import time
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Prefetch, Q, Value
from django.db.models.functions import Greatest
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from PIL import Image, ImageOps

from accounts.models import PhotoReviewNotification, User
from accounts.photo_notifications import notify_photo_upload
from accounts.phones import normalize_phone
from content.models import ProgramBlock, TextGroup, YaldaSection, YaldaWinner
from content.views import (
    public_context,
    published_yalda_event,
    published_yalda_sections,
)
from content.opto_consumers import OPTO_MAZE_GROUP
from content.opto_verifier import verify_opto_submission
from content.yalda_copy import YALDA_COPY, resolve_copy
from content.yalda_models import OptoMazeAttempt, OptoMazeRunSession, OptoMazeScore, YaldaEntry, YaldaField, YaldaSignup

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
    'author': YaldaEntry._meta.get_field('author_name').max_length,
    'organization': 150,
    'title': 160,
    'description': 500,
    'name': 150,
    'university': 150,
    'contact': 254,
}


def _participant(user):
    if not user.is_authenticated or not user.is_active or user.is_superuser:
        return False
    if user.role in (User.Roles.STUDENT, *User.PROFESSOR_ROLES):
        return not user.is_staff
    return user.participant_role in (User.Roles.STUDENT, *User.PROFESSOR_ROLES)


def _is_active_superuser(user):
    return bool(user.is_authenticated and user.is_active and user.is_superuser)


def _can_upload_photo(user):
    return _participant(user) or _is_active_superuser(user)


def _authorize(user):
    if not _participant(user):
        raise PermissionDenied


def _authorize_photo_upload(user):
    if not _can_upload_photo(user):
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


def _lock_with_actor(user, section, *, allow_superuser=False):
    # Stable existing rows serialize even the first submission/vote. Recheck
    # permissions and CMS switches inside the transaction, after waiting.
    actor = get_object_or_404(User.objects.select_for_update(), pk=user.pk)
    if not (allow_superuser and _is_active_superuser(actor)):
        _authorize(actor)
    yalda_block = get_object_or_404(ProgramBlock.objects.select_for_update(), slot='yalda', is_published=True)
    locked_section = get_object_or_404(
        YaldaSection.objects.select_for_update(), pk=section.pk, key=section.key, is_published=True
    )
    _ensure_unlocked(yalda_block, locked_section)
    return locked_section, actor


def _lock(user, section):
    locked_section, _ = _lock_with_actor(user, section)
    return locked_section


def _published_entries():
    return YaldaEntry.objects.filter(section__in=published_yalda_sections())


def _works(sections):
    return (_published_entries().filter(section__in=sections, is_visible=True,
                                        moderation_status=YaldaEntry.Moderation.APPROVED)
            .select_related('user')
            .annotate(
                raw_score=Count('votes'),
                score=Greatest(Value(0), F('raw_score') + F('vote_adjustment')),
            )
            .order_by('-score', '-created_at', 'pk'))


def _input_version(fields):
    payload = [
        (f.pk, f.key, f.kind, f.label, f.placeholder, f.help_text, f.choices, f.order, f.required)
        for f in fields
    ]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()[:16]


def _render_field(section_key, field, *, can_set_author=False):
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
    manual_author = field.key == 'author' and can_set_author
    return SimpleNamespace(
        key=field.key,
        kind=field.kind,
        label=field.label,
        placeholder='مثال: سارا نوری' if manual_author else field.placeholder,
        help_text=('نام عکاس را برای همین عکس وارد کنید. اگر خالی بگذارید، نام حساب شما نمایش داده می‌شود.'
                   if manual_author else field.help_text),
        required=field.required,
        custom=field.custom,
        readonly_author=field.key == 'author' and not manual_author,
        input_id=input_id,
        input_name=field.key,
        maxlength=MAX_LENGTHS.get(field.key, 2000 if field.kind == 'multiline' else 500),
        choice_list=choice_list,
    )


def _decorate(section, user, copy):
    section.words = copy[section.key]
    fields = getattr(section, 'active_fields', None)
    if fields is None:
        fields = list(section.form_fields.filter(enabled=True))
    section.input_version = _input_version(fields)
    can_set_author = section.key in PHOTO_KEYS and _is_active_superuser(user)
    section.rendered_fields = [_render_field(section.key, f, can_set_author=can_set_author) for f in fields]
    section.has_custom_fields = any(f.custom for f in fields)
    section.mine = None
    section.my_entries = []
    section.can_upload_photo = _can_upload_photo(user)
    section.can_upload_multiple = _is_active_superuser(user)
    section.remaining = 2
    section.total_votes = 0
    section.voted_ids = set()
    leaders = {winner.rank: winner for winner in section.published_winners}
    if section.key in PHOTO_KEYS:
        votes = section.votes.filter(section__in=published_yalda_sections())
        works = list(_works([section]))
        section.total_votes = sum(work.score for work in works)
        if section.can_upload_photo:
            section.my_entries = list(
                _published_entries().filter(section=section, user=user).select_related('user').order_by('-created_at', 'pk')
            )
            if not section.can_upload_multiple and section.my_entries:
                section.mine = section.my_entries[0]
        if _participant(user):
            slots = list(votes.filter(user=user).values_list('entry_id', flat=True))
            section.remaining -= len(slots)
            section.voted_ids = set(slots) - {None}
        if not leaders:
            for rank, work in enumerate([w for w in works if w.score > 0][:3], 1):
                leaders[rank] = SimpleNamespace(rank=rank, name=work.display_name,
                                               detail=f'{work.title} — {work.score} رأی',
                                               background='',
                                               avatar_url='' if work.author_name else _leader_avatar_url(work.user))
    elif section.key == 'chess' and not leaders:
        for rank, rec in enumerate(OptoMazeScore.objects.select_related('user').filter(total_score__gt=0)[:3], 1):
            full_name = rec.user.get_full_name().strip() or rec.user.username
            leaders[rank] = SimpleNamespace(
                rank=rank,
                name=full_name,
                detail=f'{rec.total_score} امتیاز · مرحله {rec.max_level} · {rec.total_errors} خطا',
                background='',
                avatar_url=_leader_avatar_url(rec.user),
                badge_items=_serialize_badges(rec.badges),
            )
    section.leaders = [
        leaders.get(i) or SimpleNamespace(rank=i, name='', detail='', background='', avatar_url='', badge_items=[])
        for i in range(1, 4)
    ]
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
        account_name = Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
        works = works.filter(Q(title__icontains=q) | Q(organization__icontains=q)
                             | Q(author_name__icontains=q) | (Q(author_name='') & account_name))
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
    if (work.moderation_status != YaldaEntry.Moderation.APPROVED or not work.is_visible) and not (
        request.user.is_staff and request.user.has_perm('content.change_yaldaentry')
    ):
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


def _build_form(section_key, fields, data=None, files=None, *, can_set_author=False):
    form_fields = {}
    for field in fields:
        if field.key == 'author' and not (section_key in PHOTO_KEYS and can_set_author):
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
        attempt_counts = {}
        my_badges = []
        if request.user.is_authenticated and request.user.is_active:
            user_rec = OptoMazeScore.objects.filter(user=request.user).first()
            my_badges = list(user_rec.badges or []) if user_rec else []
            attempt_counts = {
                str(row['level']): row['c']
                for row in OptoMazeAttempt.objects.filter(user=request.user, is_official=True)
                .values('level').annotate(c=Count('id'))
            }
        max_lvl = user_rec.max_level if user_rec else 0
        ctx['maze_progress'] = {
            'total_score': user_rec.total_score if user_rec else 0,
            'max_level': max_lvl,
            'max_unlocked': 10 if (request.user.is_authenticated and request.user.is_superuser) else min(10, max_lvl + 1),
            'total_errors': user_rec.total_errors if user_rec else 0,
            'level_scores': user_rec.level_scores if user_rec else {},
            'attempts': attempt_counts,
            'badges': my_badges,
            'badge_items': _serialize_badges(my_badges),
            'player_name': (
                (request.user.get_full_name().strip() or request.user.username)
                if request.user.is_authenticated and request.user.is_active else ''
            ),
        }
        ctx['maze_leaderboard'] = _maze_leaderboard_data(request.user, limit=50)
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
    _authorize_photo_upload(request.user)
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
    form = _build_form(section.key, fields, request.POST, request.FILES,
                       can_set_author=_is_active_superuser(request.user))
    if not form.is_valid():
        messages.error(request, _form_error_message(form))
        return redirect('content:yalda')
    builtin, answers = _extract_submission(fields, form.cleaned_data)
    entry = YaldaEntry(section=section, user=request.user, answers=answers,
                       moderation_status=YaldaEntry.Moderation.PENDING, **builtin)
    try:
        with transaction.atomic():
            section, actor = _lock_with_actor(request.user, section, allow_superuser=True)
            locked_fields = list(section.form_fields.filter(enabled=True))
            if _input_version(locked_fields) != expected_version:
                messages.error(request, 'فیلدهای فرم تغییر کرده‌اند. لطفاً صفحه را تازه کنید.')
            elif not section.submissions_open:
                messages.error(request, 'ارسال اثر بسته است.')
            elif not actor.is_superuser and section.entries.filter(user=actor).exists():
                messages.error(request, 'ابتدا اثر قبلی را حذف کنید.')
            else:
                if actor.is_superuser:
                    # Recheck the locked actor: privileges may have changed during validation.
                    entry.author_name = form.cleaned_data.get('author', '')
                    entry.moderation_status = YaldaEntry.Moderation.APPROVED
                entry.save(force_insert=True)
                if actor.is_superuser:
                    messages.success(request, 'تصویر با دسترسی مدیر کل ثبت و منتشر شد.')
                else:
                    notify_photo_upload(uploader=actor, kind=PhotoReviewNotification.Kind.COMPETITION,
                                        object_key=entry.pk)
                    messages.success(request, 'اثر شما ثبت شد و در انتظار تأیید ادمین است.')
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
    _authorize_photo_upload(request.user)
    section = _section(key)
    _ensure_unlocked(published_yalda_event().first(), section)
    with transaction.atomic():
        section, actor = _lock_with_actor(request.user, section, allow_superuser=True)
        work = get_object_or_404(section.entries.select_for_update(), pk=pk, user=actor)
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
            work = get_object_or_404(section.entries.select_for_update(), pk=pk, is_visible=True,
                                     moderation_status=YaldaEntry.Moderation.APPROVED)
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
                if not work.author_name:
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


LAB_BADGE_ORDER = ('flawless', 'sniper', 'risk_taker')
LAB_BADGE_META = {
    'flawless': {'slug': 'flawless', 'label': '✨ بدون خطا', 'title': 'عبور با صفر خطا (لیزر، دتکتور و منبع لیزر) · +۱۵٪ امتیاز'},
    'sniper': {'slug': 'sniper', 'label': '🎯 تک‌تیرانداز فوتونی', 'title': 'قفل دتکتور در اولین برخورد بدون آلارم ۰.۵ ثانیه · +۱۰٪ امتیاز'},
    'risk_taker': {'slug': 'risk_taker', 'label': '⚡ ریسک‌پذیر', 'title': 'عبور از مسیر کوتاه و مرگبار در مراحل ۶ تا ۱۰'},
}

MAZE_LEVEL_VARIANTS = {
    5: [
        {'power': 45, 'target': 45, 'tol': 4},
        {'power': 50, 'target': 50, 'tol': 5},
        {'power': 60, 'target': 60, 'tol': 5},
    ],
    6: [
        {'power': 55, 'target': 55, 'tol': 5},
        {'power': 60, 'target': 60, 'tol': 6},
        {'power': 75, 'target': 75, 'tol': 6},
    ],
    7: [
        {'power': 100, 'target': 16, 'tol': 2.0},
        {'power': 120, 'target': 19, 'tol': 2.0},
        {'power': 200, 'target': 10, 'tol': 1.8},
        {'power': 250, 'target': 8,  'tol': 1.5},
        {'power': 500, 'target': 8,  'tol': 1.5},
    ],
    8: [
        {'power': 80,  'pol': 0,  'd2_target': 40, 'd2_tol': 3, 'd1_target': 30, 'd1_tol': 2},
        {'power': 80,  'pol': 0,  'd2_target': 40, 'd2_tol': 3, 'd1_target': 20, 'd1_tol': 2},
        {'power': 100, 'pol': 15, 'd2_target': 50, 'd2_tol': 3, 'd1_target': 25, 'd1_tol': 2},
        {'power': 120, 'pol': 30, 'd2_target': 60, 'd2_tol': 4, 'd1_target': 15, 'd1_tol': 2},
    ],
    9: [
        {'p_red': 60, 'p_green': 60, 'target': 60, 'tol': 6},
        {'p_red': 75, 'p_green': 75, 'target': 75, 'tol': 6},
        {'p_red': 90, 'p_green': 90, 'target': 90, 'tol': 7},
    ],
    10: [
        {'p_red': 80,  'pol': 0,  'd_red_target': 30, 'd_red_tol': 2, 'p_green': 100, 'd_green_target': 16, 'd_green_tol': 2},
        {'p_red': 80,  'pol': 0,  'd_red_target': 20, 'd_red_tol': 2, 'p_green': 100, 'd_green_target': 32, 'd_green_tol': 3},
        {'p_red': 100, 'pol': 15, 'd_red_target': 25, 'd_red_tol': 2, 'p_green': 120, 'd_green_target': 19, 'd_green_tol': 2},
        {'p_red': 120, 'pol': 30, 'd_red_target': 15, 'd_red_tol': 2, 'p_green': 60,  'd_green_target': 30, 'd_green_tol': 3},
    ],
}

ALLOWED_REPLAY_OPTICS = frozenset({
    'mirror', 'prism', 'nd_03', 'nd_05', 'nd_10', 'polarizer', 'splitter', 'dichroic', 'lens',
})


def _serialize_badges(slugs):
    seen = {str(s) for s in (slugs or [])}
    return [dict(LAB_BADGE_META[k]) for k in LAB_BADGE_ORDER if k in seen]


def _pick_level_variant(level):
    choices = MAZE_LEVEL_VARIANTS.get(level)
    if not choices:
        return 0, {}
    idx = secrets.randbelow(len(choices))
    return idx, dict(choices[idx])


def _sanitize_replay(raw):
    if not isinstance(raw, dict):
        return {}
    raw_frames = raw.get('frames')
    if not isinstance(raw_frames, list) or not raw_frames:
        return {}
    frames = []
    for item in raw_frames[:2400]:
        if not isinstance(item, dict):
            continue
        try:
            t_val = round(max(0.0, min(7200.0, float(item.get('t', 0)))), 2)
            x_val = round(max(0.0, min(16.0, float(item.get('x', 1.5)))), 2)
            y_val = round(max(0.0, min(10.0, float(item.get('y', 1.5)))), 2)
            a_val = round(max(-6.3, min(6.3, float(item.get('a', 0.0)))), 2)
        except (TypeError, ValueError):
            continue
        frames.append({'t': t_val, 'x': x_val, 'y': y_val, 'a': a_val})
    if not frames:
        return {}

    optics = []
    raw_optics = raw.get('optics')
    if isinstance(raw_optics, list):
        for ev in raw_optics[:120]:
            if not isinstance(ev, dict) or not isinstance(ev.get('placed'), list):
                continue
            try:
                t_val = round(max(0.0, min(3600.0, float(ev.get('t', 0)))), 2)
            except (TypeError, ValueError):
                continue
            placed_clean = []
            for p in ev['placed'][:10]:
                if not isinstance(p, dict):
                    continue
                kind = str(p.get('kind', ''))
                if kind not in ALLOWED_REPLAY_OPTICS:
                    continue
                try:
                    cx = int(p.get('cx', 0))
                    cy = int(p.get('cy', 0))
                    ang = int(p.get('angle', 0)) % 180
                except (TypeError, ValueError):
                    continue
                if 0 <= cx < 16 and 0 <= cy < 10:
                    placed_clean.append({'cx': cx, 'cy': cy, 'kind': kind, 'angle': ang})
            optics.append({'t': t_val, 'placed': placed_clean})
    return {'frames': frames, 'optics': optics}


def _maze_leaderboard_data(user=None, limit=50, per_level_limit=20):
    rows = list(OptoMazeScore.objects.select_related('user').filter(total_score__gt=0)[:limit])
    board = []
    my_rank = None
    my_score = 0
    my_badges = []
    my_max_level = 0
    my_errors = 0
    my_level_scores = {}
    for idx, rec in enumerate(rows, 1):
        name = rec.user.get_full_name().strip() or rec.user.username
        b_list = list(rec.badges or [])
        item = {
            'rank': idx,
            'name': name,
            'total_score': rec.total_score,
            'max_level': rec.max_level,
            'errors': rec.total_errors,
            'best_time_s': round(rec.best_time_ms / 1000.0, 1) if rec.best_time_ms else 0,
            'badges': b_list,
            'badge_items': _serialize_badges(b_list),
            'avatar_url': _leader_avatar_url(rec.user) if idx <= 3 else '',
        }
        board.append(item)
        if user and user.is_authenticated and rec.user_id == user.pk:
            my_rank = idx
            my_score = rec.total_score
            my_badges = b_list
            my_max_level = rec.max_level
            my_errors = rec.total_errors
            my_level_scores = dict(rec.level_scores or {})

    if user and user.is_authenticated and my_rank is None:
        my_rec = OptoMazeScore.objects.filter(user=user, total_score__gt=0).first()
        if my_rec:
            better = OptoMazeScore.objects.filter(total_score__gt=my_rec.total_score).count()
            my_rank = better + 1
            my_score = my_rec.total_score
            my_badges = list(my_rec.badges or [])
            my_max_level = my_rec.max_level
            my_errors = my_rec.total_errors
            my_level_scores = dict(my_rec.level_scores or {})

    per_level = {str(lvl): [] for lvl in range(1, 11)}
    replay_available = {str(lvl): False for lvl in range(1, 11)}
    official_attempts = (
        OptoMazeAttempt.objects.select_related('user')
        .filter(is_official=True, score__gt=0)
        .order_by('level', '-score', 'time_ms', 'pk')
    )
    seen_per_level = {lvl: set() for lvl in range(1, 11)}
    for att in official_attempts:
        lvl = att.level
        if lvl not in seen_per_level:
            continue
        if isinstance(att.replay_data, dict) and att.replay_data.get('frames'):
            replay_available[str(lvl)] = True
        if att.user_id in seen_per_level[lvl] or len(per_level[str(lvl)]) >= per_level_limit:
            continue
        seen_per_level[lvl].add(att.user_id)
        rank = len(per_level[str(lvl)]) + 1
        a_badges = list(att.badges or [])
        per_level[str(lvl)].append({
            'rank': rank,
            'name': att.user.get_full_name().strip() or att.user.username,
            'score': att.score,
            'time_s': round(att.time_ms / 1000.0, 1) if att.time_ms else 0,
            'errors': att.laser_hits + att.detector_burns + att.overheats,
            'badges': a_badges,
            'badge_items': _serialize_badges(a_badges),
        })

    my_attempts = {}
    if user and user.is_authenticated:
        my_attempts = {
            str(r['level']): r['c']
            for r in OptoMazeAttempt.objects.filter(user=user, is_official=True)
            .values('level').annotate(c=Count('id'))
        }

    return {
        'top3': board[:3],
        'leaderboard': board,
        'per_level': per_level,
        'replay_available': replay_available,
        'my_rank': my_rank,
        'my_score': my_score,
        'my_badges': my_badges,
        'my_badge_items': _serialize_badges(my_badges),
        'my_max_level': my_max_level,
        'my_errors': my_errors,
        'my_level_scores': my_level_scores,
        'my_attempts': my_attempts,
    }


def _broadcast_maze_leaderboard():
    layer = get_channel_layer()
    if layer is None:
        return
    data = _maze_leaderboard_data(None, limit=50, per_level_limit=20)
    async_to_sync(layer.group_send)(
        OPTO_MAZE_GROUP,
        {
            'type': 'leaderboard_update',
            'top3': data['top3'],
            'leaderboard': data['leaderboard'],
            'per_level': data['per_level'],
            'replay_available': data['replay_available'],
        },
    )


@require_GET
def chess_leaderboard(request):
    _section('chess', chess=True)
    return JsonResponse(_maze_leaderboard_data(request.user, limit=50))


@require_GET
def chess_standings(request):
    section = _section('chess', chess=True)
    ctx = _context(request, section)
    raw_lvl = request.GET.get('level', 'all')
    active_level = int(raw_lvl) if raw_lvl.isdigit() and 1 <= int(raw_lvl) <= 10 else 'all'
    board_data = _maze_leaderboard_data(request.user, limit=50, per_level_limit=50)
    rows = board_data['leaderboard'] if active_level == 'all' else board_data['per_level'].get(str(active_level), [])
    ctx['standings_data'] = board_data
    ctx['standings_rows'] = rows
    ctx['active_level'] = active_level
    ctx['level_range'] = range(1, 11)
    return render(request, 'content/yalda_standings.html', ctx)


MAZE_LEVEL_SPECS = {
    1:  {'mult': 1.0, 'inv': 0, 'par_time_s': 25, 'par_pulses': 24, 'min_time_ms': 1500},
    2:  {'mult': 1.2, 'inv': 0, 'par_time_s': 32, 'par_pulses': 28, 'min_time_ms': 1800},
    3:  {'mult': 1.4, 'inv': 0, 'par_time_s': 38, 'par_pulses': 34, 'min_time_ms': 2200},
    4:  {'mult': 1.6, 'inv': 1, 'par_time_s': 36, 'par_pulses': 30, 'min_time_ms': 1800},
    5:  {'mult': 1.9, 'inv': 1, 'par_time_s': 44, 'par_pulses': 34, 'min_time_ms': 2000},
    6:  {'mult': 2.3, 'inv': 2, 'par_time_s': 55, 'par_pulses': 38, 'min_time_ms': 2400},
    7:  {'mult': 2.7, 'inv': 4, 'par_time_s': 65, 'par_pulses': 42, 'min_time_ms': 2600},
    8:  {'mult': 3.1, 'inv': 3, 'par_time_s': 75, 'par_pulses': 46, 'min_time_ms': 2800},
    9:  {'mult': 3.5, 'inv': 3, 'par_time_s': 85, 'par_pulses': 50, 'min_time_ms': 3000},
    10: {'mult': 4.2, 'inv': 8, 'par_time_s': 105, 'par_pulses': 60, 'min_time_ms': 3500},
}
OPTO_RUN_SALT = 'opto-maze-run-v2'
OPTO_OFFICIAL_ATTEMPTS = 2


def _user_max_unlocked_level(user):
    if user and user.is_superuser:
        return 10
    rec = OptoMazeScore.objects.filter(user=user).first()
    return min(10, (rec.max_level if rec else 0) + 1)


def _decode_run_token(raw_token, user, expected_level=None):
    token_str = str(raw_token or '').strip()
    if not token_str:
        return None, JsonResponse({'ok': False, 'error': 'missing_run_token'}, status=400)
    try:
        data = signing.loads(token_str, salt=OPTO_RUN_SALT, max_age=7200)
    except signing.SignatureExpired:
        return None, JsonResponse({'ok': False, 'error': 'expired_run_token'}, status=400)
    except signing.BadSignature:
        return None, JsonResponse({'ok': False, 'error': 'invalid_run_token'}, status=400)
    if (
        not isinstance(data, dict)
        or data.get('u') != user.pk
        or not data.get('jti')
        or (expected_level is not None and data.get('l') != expected_level)
    ):
        return None, JsonResponse({'ok': False, 'error': 'token_mismatch'}, status=403)
    return data, None


@require_POST
@login_required(login_url='student:login')
def chess_start(request):
    if not request.user.is_active:
        raise PermissionDenied
    section = _section('chess', chess=True)
    _ensure_unlocked(published_yalda_event().first(), section)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
        level = int(payload.get('level', 0))
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        return JsonResponse({'ok': False, 'error': 'invalid_level'}, status=400)
    if level not in MAZE_LEVEL_SPECS:
        return JsonResponse({'ok': False, 'error': 'invalid_level'}, status=400)

    # The same user-row lock is used by reset and score submission, so a run
    # cannot be created halfway through a reset and keep a stale token alive.
    with transaction.atomic():
        get_object_or_404(User.objects.select_for_update(), pk=request.user.pk, is_active=True)
        max_unlocked = _user_max_unlocked_level(request.user)
        if level > max_unlocked:
            return JsonResponse({'ok': False, 'error': 'level_locked', 'max_unlocked': max_unlocked}, status=403)
        official_used = OptoMazeAttempt.objects.filter(
            user=request.user, level=level, is_official=True
        ).count()
        variant_index, variant_data = _pick_level_variant(level)
        run_jti = uuid4().hex
        started_at = time.time()
        OptoMazeRunSession.objects.create(
            user=request.user,
            level=level,
            run_jti=run_jti,
            variant_index=variant_index,
            variant_payload=variant_data,
            started_at=started_at,
        )
    token_payload = {
        'u': request.user.pk,
        'l': level,
        't0': started_at,
        'jti': run_jti,
        'vi': variant_index,
        'vp': variant_data,
    }
    run_token = signing.dumps(token_payload, salt=OPTO_RUN_SALT)
    return JsonResponse({
        'ok': True,
        'run_token': run_token,
        'level': level,
        'max_unlocked': max_unlocked,
        'variant_index': variant_index,
        'variant': variant_data,
        'official_used': official_used,
        'official_max': OPTO_OFFICIAL_ATTEMPTS,
        'is_practice': official_used >= OPTO_OFFICIAL_ATTEMPTS,
    })


@require_POST
@login_required(login_url='student:login')
def chess_pause(request):
    if not request.user.is_active:
        raise PermissionDenied
    section = _section('chess', chess=True)
    _ensure_unlocked(published_yalda_event().first(), section)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({'ok': False, 'error': 'invalid_json'}, status=400)

    action = str(payload.get('action', '') or '').strip().lower()
    if action not in ('pause', 'resume'):
        return JsonResponse({'ok': False, 'error': 'invalid_action'}, status=400)

    token_data, err_resp = _decode_run_token(payload.get('run_token'), request.user)
    if err_resp is not None:
        return err_resp

    run_jti = str(token_data['jti'])[:64]
    with transaction.atomic():
        session = (
            OptoMazeRunSession.objects.select_for_update()
            .filter(run_jti=run_jti, user=request.user, consumed_at__isnull=True)
            .first()
        )
        if session is None:
            return JsonResponse({'ok': False, 'error': 'invalid_run_session'}, status=400)
        now = time.time()
        if action == 'pause':
            if session.paused_at is None:
                session.paused_at = now
                session.pause_count = min(65000, session.pause_count + 1)
                session.save(update_fields=['paused_at', 'pause_count'])
            return JsonResponse({'ok': True, 'paused': True, 'paused_ms': session.paused_ms})
        if session.paused_at is not None:
            session.paused_ms += int(max(0.0, (now - session.paused_at) * 1000))
            session.paused_at = None
            session.save(update_fields=['paused_at', 'paused_ms'])
        return JsonResponse({'ok': True, 'paused': False, 'paused_ms': session.paused_ms})


@require_GET
@login_required(login_url='student:login')
def chess_replay(request, level):
    if not request.user.is_active:
        raise PermissionDenied
    section = _section('chess', chess=True)
    _ensure_unlocked(published_yalda_event().first(), section)
    if level not in MAZE_LEVEL_SPECS:
        return JsonResponse({'ok': False, 'error': 'invalid_level'}, status=400)

    official_used = OptoMazeAttempt.objects.filter(
        user=request.user, level=level, is_official=True
    ).count()
    if official_used < OPTO_OFFICIAL_ATTEMPTS and not request.user.is_staff:
        return JsonResponse({
            'ok': False,
            'error': 'complete_two_attempts_first',
            'official_used': official_used,
            'official_max': OPTO_OFFICIAL_ATTEMPTS,
        }, status=403)

    champ = None
    for cand in (
        OptoMazeAttempt.objects.select_related('user')
        .filter(level=level, is_official=True, score__gt=0)
        .order_by('-score', 'time_ms', 'pk')
    ):
        if isinstance(cand.replay_data, dict) and cand.replay_data.get('frames'):
            champ = cand
            break
    if not champ:
        return JsonResponse({'ok': False, 'error': 'replay_not_available'}, status=404)

    return JsonResponse({
        'ok': True,
        'level': level,
        'champion_name': champ.user.get_full_name().strip() or champ.user.username,
        'score': champ.score,
        'time_s': round(champ.time_ms / 1000.0, 1),
        'badges': list(champ.badges or []),
        'badge_items': _serialize_badges(champ.badges),
        'variant_index': champ.variant_index,
        'variant': dict(champ.variant_payload or {}),
        'replay_data': champ.replay_data,
    })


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
        pulses = int(payload.get('pulses', 0))
        laser_hits = int(payload.get('laser_hits', payload.get('deaths', 0)))
        detector_burns = int(payload.get('detector_burns', 0))
        overheats = int(payload.get('overheats', 0))
        elements_used = int(payload.get('elements_used', MAZE_LEVEL_SPECS.get(level, {}).get('inv', 0)))
        client_time_ms = int(payload.get('time_ms', 0))
    except (TypeError, ValueError):
        return JsonResponse({'ok': False, 'error': 'invalid_numbers'}, status=400)

    if level not in MAZE_LEVEL_SPECS:
        return JsonResponse({'ok': False, 'error': 'out_of_range'}, status=400)
    spec = MAZE_LEVEL_SPECS[level]
    if (
        pulses < 1 or pulses > 5000
        or laser_hits < 0 or laser_hits > 500
        or detector_burns < 0 or detector_burns > 500
        or overheats < 0 or overheats > 500
        or elements_used < 0 or elements_used > spec['inv']
    ):
        return JsonResponse({'ok': False, 'error': 'out_of_range'}, status=400)

    token_data, err_resp = _decode_run_token(payload.get('run_token'), request.user, expected_level=level)
    if err_resp is not None:
        return err_resp

    run_jti = str(token_data['jti'])[:64]
    replay_clean = _sanitize_replay(payload.get('replay_data'))

    with transaction.atomic():
        get_object_or_404(User.objects.select_for_update(), pk=request.user.pk, is_active=True)
        yalda_block = get_object_or_404(ProgramBlock.objects.select_for_update(), slot='yalda', is_published=True)
        locked_section = get_object_or_404(
            YaldaSection.objects.select_for_update(), pk=section.pk, key=section.key, is_published=True
        )
        _ensure_unlocked(yalda_block, locked_section)

        run_session = (
            OptoMazeRunSession.objects.select_for_update()
            .filter(run_jti=run_jti, user=request.user)
            .first()
        )
        if run_session is None or run_session.level != level:
            return JsonResponse({'ok': False, 'error': 'invalid_run_session'}, status=400)
        if run_session.consumed_at is not None or OptoMazeAttempt.objects.select_for_update().filter(run_jti=run_jti).exists():
            return JsonResponse({'ok': False, 'error': 'replay_detected'}, status=400)
        if run_session.paused_at is not None:
            return JsonResponse({'ok': False, 'error': 'run_still_paused'}, status=400)

        record, _ = OptoMazeScore.objects.select_for_update().get_or_create(user=request.user)
        max_unlocked = 10 if request.user.is_superuser else min(10, record.max_level + 1)
        if level > max_unlocked:
            return JsonResponse({'ok': False, 'error': 'level_locked', 'max_unlocked': max_unlocked}, status=403)

        server_active_ms = max(0, int((time.time() - float(run_session.started_at)) * 1000) - int(run_session.paused_ms))
        if server_active_ms < spec['min_time_ms']:
            return JsonResponse({'ok': False, 'error': 'too_fast'}, status=400)
        if client_time_ms < server_active_ms - 4500:
            return JsonResponse({'ok': False, 'error': 'time_tampered'}, status=400)
        time_ms = max(server_active_ms, client_time_ms if client_time_ms <= server_active_ms + 3000 else server_active_ms)

        variant_index = int(run_session.variant_index or 0)
        variant_payload = dict(run_session.variant_payload or {})

        ok_ver, err_ver, verified = verify_opto_submission(
            level,
            variant_payload,
            replay_clean,
            time_ms=time_ms,
            laser_hits=laser_hits,
            detector_burns=detector_burns,
            client_sniper=payload.get('first_shot_sniper'),
        )
        if not ok_ver:
            return JsonResponse({'ok': False, 'error': err_ver}, status=400)

        elements_used = int(verified['elements_used'])
        sniper_ok = bool(verified['first_shot_sniper'])
        took_risk_server = bool(verified['took_risk_path'])

        mult = spec['mult']
        base = round(1000 * mult)
        elapsed_s = time_ms / 1000.0
        p_time = round((1200.0 * mult) / (1.0 + (elapsed_s / spec['par_time_s']) ** 1.6))
        unused_elements = max(0, spec['inv'] - elements_used)
        p_opt = max(0, (spec['par_pulses'] - pulses) * 8) + (unused_elements * round(220 * mult))
        penalties = (laser_hits * 150) + (detector_burns * 200) + (overheats * 100)
        raw_subtotal = max(0, base + p_time + p_opt - penalties)

        badges = []
        if laser_hits == 0 and detector_burns == 0 and overheats == 0:
            badges.append('flawless')
        if sniper_ok:
            badges.append('sniper')
        if level >= 6 and took_risk_server:
            badges.append('risk_taker')

        flawless_bonus = round(raw_subtotal * 0.15) if 'flawless' in badges else 0
        sniper_bonus = round(raw_subtotal * 0.10) if 'sniper' in badges else 0
        level_score = max(0, raw_subtotal + flawless_bonus + sniper_bonus)

        official_count = OptoMazeAttempt.objects.select_for_update().filter(
            user=request.user, level=level, is_official=True
        ).count()
        total_count = OptoMazeAttempt.objects.filter(user=request.user, level=level).count()
        is_official = official_count < OPTO_OFFICIAL_ATTEMPTS
        attempt_number = (official_count + 1) if is_official else (total_count + 1)

        OptoMazeAttempt.objects.create(
            user=request.user,
            level=level,
            attempt_number=attempt_number,
            is_official=is_official,
            score=level_score,
            time_ms=time_ms,
            pulses=pulses,
            laser_hits=laser_hits,
            detector_burns=detector_burns,
            overheats=overheats,
            elements_used=elements_used,
            variant_index=variant_index,
            variant_payload=variant_payload,
            badges=badges,
            replay_data=replay_clean,
            run_jti=run_jti,
        )
        run_session.consumed_at = timezone.now()
        run_session.save(update_fields=['consumed_at'])

        if is_official:
            scores = dict(record.level_scores or {})
            prev = int(scores.get(str(level), 0))
            if level_score > prev:
                scores[str(level)] = level_score
            record.level_scores = scores
            record.total_score = sum(int(v) for v in scores.values())
            record.max_level = max([int(k) for k in scores.keys()] or [0])
            if record.best_time_ms == 0 or time_ms < record.best_time_ms:
                record.best_time_ms = time_ms
            official_user_attempts = list(
                OptoMazeAttempt.objects.filter(user=request.user, is_official=True)
            )
            record.total_errors = sum(
                a.laser_hits + a.detector_burns + a.overheats for a in official_user_attempts
            )
            earned_set = set()
            for a in official_user_attempts:
                for b in (a.badges or []):
                    earned_set.add(b)
            record.badges = [b for b in LAB_BADGE_ORDER if b in earned_set]
            record.save()
            transaction.on_commit(_broadcast_maze_leaderboard)

    return JsonResponse({
        'ok': True,
        'level_score': level_score,
        'is_official': is_official,
        'is_practice': not is_official,
        'attempt_number': attempt_number,
        'official_used': official_count + (1 if is_official else 0),
        'official_max': OPTO_OFFICIAL_ATTEMPTS,
        'best_level_score': int((record.level_scores or {}).get(str(level), 0)),
        'level_scores': record.level_scores or {},
        'total_score': record.total_score,
        'max_level': record.max_level,
        'max_unlocked': 10 if request.user.is_superuser else min(10, record.max_level + 1),
        'total_errors': record.total_errors,
        'badges': badges,
        'badge_items': _serialize_badges(badges),
        'variant_index': variant_index,
        'breakdown': {
            'base': base,
            'time_bonus': p_time,
            'opt_bonus': p_opt,
            'laser_penalty': laser_hits * 150,
            'burn_penalty': detector_burns * 200,
            'overheat_penalty': overheats * 100,
            'raw_subtotal': raw_subtotal,
            'flawless_bonus': flawless_bonus,
            'sniper_bonus': sniper_bonus,
            'time_ms': time_ms,
        },
        **_maze_leaderboard_data(request.user, limit=50),
    })
