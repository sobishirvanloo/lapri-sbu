"""Reset one player's maze progress without changing their account or registration."""
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event
from content.yalda_models import OptoMazeAttempt, OptoMazeRunSession, OptoMazeScore


def reset_maze_progress(user_id):
    """Serialize against score submissions; revoke all pre-reset run tokens."""
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        sessions, _ = OptoMazeRunSession.objects.filter(user=user).delete()
        attempts, _ = OptoMazeAttempt.objects.filter(user=user).delete()
        scores, _ = OptoMazeScore.objects.filter(user=user).delete()
        from content.yalda import _broadcast_maze_leaderboard
        transaction.on_commit(_broadcast_maze_leaderboard, robust=True)
    return {'user': user, 'sessions': sessions, 'attempts': attempts, 'scores': scores}


@never_cache
@require_http_methods(['GET', 'POST'])
def maze_reset_view(request):
    """Creator-admin-only search, review and deliberate per-user reset."""
    from admin_sites import creator_admin_site

    if not request.user.is_creator_admin or not creator_admin_site.has_permission(request):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    raw_id = request.POST.get('user_id', '') if request.method == 'POST' else request.GET.get('user_id', '')
    raw_id = str(raw_id).strip()
    if raw_id and (not raw_id.isascii() or not raw_id.isdecimal() or len(raw_id) > 18):
        return HttpResponseBadRequest('شناسه کاربر نامعتبر است.')
    if request.method == 'POST':
        if not raw_id or request.POST.get('confirm') != '1':
            return HttpResponseBadRequest('تأیید بازنشانی و انتخاب کاربر الزامی است.')
        target = get_object_or_404(User, pk=int(raw_id))
        result = reset_maze_progress(target.pk)
        log_event(event=AuditLog.Event.ADMIN_CHANGE, area='creator', user=request.user, request=request,
                  object_repr='بازنشانی هزارتوی اپتوژنتیک', details={
                      'target_id': target.pk, 'attempts_deleted': result['attempts'],
                      'sessions_deleted': result['sessions'], 'scores_deleted': result['scores'],
                  })
        messages.success(request, f'امتیاز و تلاش‌های هزارتوی {target.username} از ابتدا بازنشانی شد.')
        return redirect(reverse('creator_admin:opto_maze_reset') + f'?user_id={target.pk}')

    query = request.GET.get('q', '').strip()[:60]
    users = []
    if query:
        users = list(User.objects.filter(Q(username__icontains=query) | Q(first_name__icontains=query)
                                         | Q(last_name__icontains=query)).order_by('username')[:30])
    selected = get_object_or_404(User, pk=int(raw_id)) if raw_id else None
    context = creator_admin_site.each_context(request)
    context.update({
        'title': 'بازنشانی امتیاز هزارتوی اپتوژنتیک',
        'query': query,
        'users': users,
        'selected': selected,
        'score': OptoMazeScore.objects.filter(user=selected).first() if selected else None,
        'attempt_count': OptoMazeAttempt.objects.filter(user=selected).count() if selected else 0,
        'official_count': OptoMazeAttempt.objects.filter(user=selected, is_official=True).count() if selected else 0,
        'session_count': OptoMazeRunSession.objects.filter(user=selected).count() if selected else 0,
    })
    return TemplateResponse(request, 'admin/opto_maze_reset.html', context)
