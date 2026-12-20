"""Shared, database-backed abuse limits and one-use Persian arithmetic challenge."""
import secrets
from hashlib import sha256

from django.core.cache import cache
from django.http import HttpResponse

from audit.utils import get_client_ip


CHALLENGE_ERROR = 'پاسخ پرسش امنیتی نادرست است؛ صفحه را تازه کنید و دوباره تلاش کنید.'
LIMIT_ERROR = 'تعداد درخواست‌ها بیش از حد مجاز است؛ لطفاً کمی بعد دوباره تلاش کنید.'


def check_limit(kind, identity, maximum, period):
    """Return True once the shared per-identity quota has been exhausted."""
    key = 'security:' + sha256(f'{kind}:{identity}'.encode()).hexdigest()
    if cache.add(key, 1, timeout=period):
        return False
    return cache.incr(key) > maximum


def challenge_context(request):
    if 'security_challenge_answer' not in request.session:
        first, second = secrets.randbelow(8) + 1, secrets.randbelow(8) + 1
        request.session['security_challenge_answer'] = first + second
        request.session['security_challenge_question'] = f'{first} + {second}'
    return {'security_challenge_question': request.session['security_challenge_question']}


class ChallengeMiddleware:
    """Guard every role login (including admin), signup, and ticket POST."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info.rstrip('/') + '/'
        login = path == '/reviewer/admin/login/' or (
            path.endswith('/login/') and path.startswith(('/student/', '/professor/', '/creator/', '/support/'))
        )
        signup = path == '/register/'
        ticket = path == '/contact/' and request.user.is_authenticated
        if not (login or signup or ticket):
            return self.get_response(request)
        if request.method == 'GET':
            challenge_context(request)
        elif request.method == 'POST':
            # Only authenticated users may consume the ticket quota.
            ip = get_client_ip(request) or 'unknown'
            kind = 'login' if login else 'signup' if signup else 'ticket'
            maximum, period = (10, 900) if login else (5, 3600) if signup else (10, 3600)
            identities = [f'ip:{ip}']
            if ticket:
                identities.append(f'user:{request.user.pk}')
            limited = any(check_limit(kind, identity, maximum, period) for identity in identities)
            if limited:
                return HttpResponse(LIMIT_ERROR, status=429, content_type='text/plain; charset=utf-8')
            answer = request.session.pop('security_challenge_answer', None)
            request.session.pop('security_challenge_question', None)
            digits = str(request.POST.get('challenge_answer', '')).strip().translate(
                str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')
            )
            if answer is None or digits != str(answer):
                challenge_context(request)
                return HttpResponse(CHALLENGE_ERROR, status=400, content_type='text/plain; charset=utf-8')
            # Invalid form submissions must have a fresh challenge on re-render.
            challenge_context(request)
        return self.get_response(request)
