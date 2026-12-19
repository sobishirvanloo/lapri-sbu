"""Superadmin-only search and conversion of existing accounts to area roles."""
from django.contrib import messages
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.http import require_http_methods

from accounts.models import User
from audit.models import AuditLog
from audit.utils import log_event

ROLE_GROUPS = {
    User.Roles.PHOTO_MODERATOR: 'photo_moderators',
    User.Roles.REVIEWER_ADMIN: 'reviewer_admins',
    User.Roles.STUDENT_ADMIN: 'student_admins',
    User.Roles.CREATOR_ADMIN: 'creator_admins',
    User.Roles.SUPPORT_AGENT: 'support_agents',
}
ADMIN_GROUPS = tuple(ROLE_GROUPS.values())


def search_members(query):
    people = User.objects.filter(is_superuser=False).select_related()
    if not query or len(query) > 150:
        return User.objects.none()
    for term in query.split():
        people = people.filter(Q(username__icontains=term) | Q(first_name__icontains=term) |
                               Q(last_name__icontains=term) | Q(email__icontains=term) |
                               Q(phone__icontains=term))
    return people.order_by('username')


@transaction.atomic
def assign_member(request, role):
    """Convert an existing account, protecting its password and other profile data."""
    if not request.user.is_superuser:
        raise PermissionDenied
    pk = request.POST.get('user_id', '')
    if (role not in ROLE_GROUPS or not pk.isascii() or not pk.isdecimal() or len(pk) > 18 or
            request.POST.get('confirm') != 'on'):
        return HttpResponseBadRequest('درخواست نامعتبر است؛ تأیید و نقش را بررسی کنید.')
    person = get_object_or_404(User.objects.select_for_update().filter(is_superuser=False), pk=int(pk))
    if person.role != request.POST.get('source_role') or person.role == role:
        return HttpResponseBadRequest('نقش حساب تغییر کرده است؛ دوباره جست‌وجو کنید.')
    previous = person.role
    update_fields = ['role', 'is_staff', 'is_superuser']
    if not person.participant_role and previous in (*User.PROFESSOR_ROLES, User.Roles.STUDENT):
        person.participant_role = previous
        update_fields.append('participant_role')
    person.role = role
    person.is_staff = role != User.Roles.SUPPORT_AGENT
    person.is_superuser = False
    person.save(update_fields=update_fields)
    group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
    person.groups.add(group)
    person.groups.remove(*Group.objects.filter(name__in=ADMIN_GROUPS).exclude(pk=group.pk))
    log_event(event=AuditLog.Event.ADMIN_CHANGE, area='system', request=request, user=request.user,
              object_repr=f'account role: {person.username}',
              details={'target_id': person.pk, 'target_username': person.username,
                       'old_role': previous, 'new_role': role})
    messages.success(request, f'نقش {person.display_name} تغییر کرد؛ حساب و رمز او حفظ شد.')
    return None


@require_http_methods(['GET', 'POST'])
def assign_existing(request, site):
    if not site.has_permission(request) or not request.user.is_superuser:
        raise PermissionDenied
    if request.method == 'POST':
        result = assign_member(request, request.POST.get('role'))
        return result or redirect(f'{site.name}:assign_existing')
    query = request.GET.get('q', '').strip()
    page = Paginator(search_members(query), 25).get_page(request.GET.get('page'))
    defaults = {'reviewer': User.Roles.REVIEWER_ADMIN,
                'student': User.Roles.STUDENT_ADMIN, 'creator': User.Roles.CREATOR_ADMIN}
    request.current_app = site.name
    response = TemplateResponse(request, 'admin/assign_existing.html', {
        **site.each_context(request), 'title': 'افزودن عضو موجود به گروه مدیران',
        'query': query[:150], 'page': page, 'role_choices': [(key, User.Roles(key).label) for key in ROLE_GROUPS],
        'default_role': defaults[site.area],
    })
    response['Cache-Control'] = 'private, no-store'
    return response
