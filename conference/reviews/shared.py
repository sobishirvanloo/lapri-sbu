"""Independent, scoped sessions for the shared judging desks."""
import re
from types import SimpleNamespace
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.hashers import check_password
from django.core.exceptions import PermissionDenied
from django.core.validators import MaxLengthValidator
from django.db import IntegrityError, OperationalError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from accounts.security import check_limit
from audit.models import AuditLog
from audit.utils import get_client_ip, log_event
from reviews.forms import build_review_form, normalize_digits
from reviews.models import Criterion, Paper, SharedEntry, SharedReview, SharedReviewAccess
from reviews.services import criteria_for, criteria_limits

SESSION_KEY = 'shared_review_desks'


def normalize_code(value):
    code = normalize_digits(value.strip()).upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_.-]{0,29}', code):
        raise ValueError('شماره باید ۱ تا ۳۰ نویسه و شامل عدد، حرف لاتین یا خط تیره، زیرخط و نقطه باشد.')
    return code


def kind_label(kind):
    try:
        return Paper.Kind(kind).label
    except ValueError as exc:
        raise Http404 from exc


def private_page(request, template, context, *, status=200):
    response = render(request, template, context, status=status)
    response['X-Robots-Tag'] = 'noindex, nofollow, noarchive'
    response['Referrer-Policy'] = 'no-referrer'
    return response


def desk_session(request, access, kind):
    grant = request.session.get(SESSION_KEY, {}).get(kind, {})
    if access and grant.get('revision') == str(access.revision):
        return UUID(grant['session'])
    return None


@never_cache
@sensitive_post_parameters('password')
@require_http_methods(['GET', 'POST'])
def login(request, kind):
    context = {'kind': kind, 'kind_label': kind_label(kind)}
    if request.method == 'POST':
        if check_limit('shared-review-login', get_client_ip(request) or 'unknown', 20, 300):
            context['error'] = 'تعداد تلاش‌ها زیاد است. چند دقیقه دیگر دوباره امتحان کنید.'
            return private_page(request, 'reviewer/shared_login.html', context, status=429)
        access = SharedReviewAccess.objects.filter(pk=1).first()
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        if access and len(password) <= 128 and check_password(password, access.password) and username == access.username:
            grants = dict(request.session.get(SESSION_KEY, {}))
            previous = desk_session(request, access, kind)
            request.session.cycle_key()
            grants[kind] = {'revision': str(access.revision), 'session': str(previous or uuid4())}
            request.session[SESSION_KEY] = grants
            return redirect('reviews:shared_index', kind)
        context['error'] = 'نام کاربری یا رمز عبور درست نیست، یا ورود هنوز فعال نشده است.'
    return private_page(request, 'reviewer/shared_login.html', context)


@never_cache
@require_http_methods(['POST'])
def logout(request, kind):
    kind_label(kind)
    grants = dict(request.session.get(SESSION_KEY, {}))
    grants.pop(kind, None)
    request.session[SESSION_KEY] = grants
    request.session.cycle_key()
    return redirect('reviews:shared_login', kind)


@never_cache
@require_http_methods(['GET'])
def index(request, kind):
    context = {'kind': kind, 'kind_label': kind_label(kind)}
    access = SharedReviewAccess.objects.filter(pk=1).first()
    session = desk_session(request, access, kind)
    if not session:
        return redirect('reviews:shared_login', kind)
    query = request.GET.get('q', '')[:100]
    context['query'] = query
    if query:
        try:
            code = normalize_code(query)
        except ValueError as exc:
            context['error'] = str(exc)
        else:
            entry = SharedEntry.objects.filter(kind=kind, code=code).first()
            context['entry'] = entry
            if not entry:
                context['error'] = 'این شماره در همین بخش ثبت نشده است.'
            elif entry.forms.filter(submission_session=session).exists():
                context['error'] = 'از این نشست برای این شماره فرم ثبت شده است.'
            elif entry.forms.count() >= entry.capacity:
                context['error'] = 'ظرفیت داوری این شماره تکمیل شده است.'
    return private_page(request, 'reviewer/shared_index.html', context)


def make_form(entry, post=None, *, saved=None):
    criteria = ([Criterion(**c) for c in saved.rubric] if saved is not None else criteria_for(entry.kind))
    if post is not None:
        post = post.copy()
        post['action'] = 'final'

    # The existing form only needs the presentation kind for validation and rendering.
    form_preview = SimpleNamespace(assignment=SimpleNamespace(paper=entry), pk=None)
    form = build_review_form(form_preview, data=post, criteria=criteria, initial_answers=saved.answers if saved else {})
    for field in ('strengths', 'weaknesses', 'notes'):
        if field in form.fields:
            form.fields[field].max_length = 4000

            form.fields[field].validators.append(MaxLengthValidator(4000))
            form.fields[field].widget.attrs['maxlength'] = 4000
    return form


def form_values(form):
    rubric = [{key: getattr(c, key) for key in ('pk', 'text', 'group', 'max_score', 'order')} for c in form.criteria]
    return {'rubric': rubric, 'answers': {name: form.cleaned_data[name] for name in form.fields},
            'total': form.computed_totals()['total']}


def render_form(request, entry, form, *, admin_mode=False, status=200):
    return private_page(request, 'reviewer/review_form.html', {
        'kind': entry.kind, 'paper': entry, 'form': form, 'shared': True, 'shared_admin': admin_mode,
        'score_fields': [(c, form[f'score_{c.pk}']) for c in form.criteria],
        'limits': criteria_limits(entry.kind, form.criteria),
    }, status=status)


@transaction.non_atomic_requests
@never_cache
@require_http_methods(['GET', 'POST'])
def submit(request, kind, pk):
    kind_label(kind)
    access = SharedReviewAccess.objects.filter(pk=1).first()
    session = desk_session(request, access, kind)
    if not session:
        return redirect('reviews:shared_login', kind)
    entry = get_object_or_404(SharedEntry, pk=pk, kind=kind)
    form = make_form(entry, request.POST if request.method == 'POST' else None)
    error = None
    if request.method == 'POST' and form.is_valid() and form.criteria:
        try:
            with transaction.atomic():
                entry = SharedEntry.objects.select_for_update().get(pk=entry.pk)
                access = SharedReviewAccess.objects.select_for_update().filter(pk=1).first()
                if session != desk_session(request, access, kind):
                    raise PermissionDenied
                occupied = dict(entry.forms.select_for_update().values_list('slot', 'submission_session'))
                slot = next((n for n in range(1, entry.capacity + 1) if n not in occupied), None)
                if session in occupied.values():
                    error = 'از این نشست برای این شماره فرم ثبت شده است.'
                elif slot is None:
                    error = 'ظرفیت داوری این شماره تکمیل شده است.'
                else:
                    record = SharedReview.objects.create(entry=entry, slot=slot, submission_session=session, **form_values(form))
                    log_event(event=AuditLog.Event.REVIEW_FINALIZED, area='reviewer', request=request,
                              object_repr=f'{kind}:{entry.code}', details={'shared_form': record.pk, 'slot': slot})
        except IntegrityError:
            error = 'این فرم هم‌زمان ثبت شده یا ظرفیت تکمیل شده است. شماره را دوباره بررسی کنید.'
        except OperationalError as exc:
            if not str(exc).lower().startswith(('database is locked', 'database table is locked')):
                raise
            error = 'ثبت هم‌زمان دیگری در حال انجام است. دوباره تلاش کنید.'
        if not error:
            messages.success(request, 'فرم داوری ثبت شد.')
            return redirect('reviews:shared_index', kind)
    elif request.method == 'GET':
        if entry.forms.filter(submission_session=session).exists():
            error = 'از این نشست برای این شماره فرم ثبت شده است.'
        elif entry.forms.count() >= entry.capacity:
            error = 'ظرفیت داوری این شماره تکمیل شده است.'
    if not form.criteria:
        error = 'برای این نوع ارائه هنوز معیار فعال تعریف نشده است.'
    if error:
        if not form.is_bound:
            return private_page(request, 'reviewer/shared_index.html', {
                'kind': kind, 'kind_label': kind_label(kind), 'query': entry.code, 'error': error,
            }, status=409)
        form.add_error(None, error)
    return render_form(request, entry, form, status=409 if error else 200)
