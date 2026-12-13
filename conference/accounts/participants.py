"""Participant management, separate from the student-only UserAdmin actions."""
from django import forms
from django.contrib import messages
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods

from accounts.models import User
from admin_sites import student_admin_site
from audit.models import AuditLog
from audit.utils import log_event


class ProfessorCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')


class ProfessorProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'is_active')


def participants():
    return User.objects.filter(
        role__in=(*User.PROFESSOR_ROLES, User.Roles.STUDENT), is_staff=False, is_superuser=False
    )


def participant_stats(request):
    if not student_admin_site.has_permission(request) or not request.user.has_perm('accounts.view_user'):
        raise PermissionDenied
    return participants().aggregate(
        total=Count('pk'), active=Count('pk', filter=Q(is_active=True)),
        students=Count('pk', filter=Q(role=User.Roles.STUDENT)),
        faculty=Count('pk', filter=Q(role__in=User.PROFESSOR_ROLES)),
        reviewers=Count('pk', filter=Q(role=User.Roles.REVIEWER)),
    )


def admin_page(request, template, **context):
    request.current_app = student_admin_site.name
    return TemplateResponse(request, template, {**student_admin_site.each_context(request), **context})


@require_GET
def directory(request, faculty=False):
    if not request.user.has_perm('accounts.view_user'):
        raise PermissionDenied
    people = participants()
    if faculty:
        people = people.filter(role__in=User.PROFESSOR_ROLES)
    query = request.GET.get('q', '').strip()[:150]
    for term in query.split():
        people = people.filter(
            Q(username__icontains=term) | Q(first_name__icontains=term) | Q(last_name__icontains=term)
        )
    page = Paginator(people.order_by('username'), 40).get_page(request.GET.get('page'))
    return admin_page(request, 'participants/directory.html', page=page, query=query,
                      faculty=faculty, title='مدیریت اساتید' if faculty else 'مدیریت حساب‌ها')


@sensitive_post_parameters('password1', 'password2')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def professor(request, pk=None):
    if not request.user.has_perm('accounts.view_user'):
        raise PermissionDenied
    data = request.POST if request.method == 'POST' else None
    if pk is None:
        if not request.user.has_perm('accounts.add_user'):
            raise PermissionDenied
        person = User(role=User.Roles.PROFESSOR)
        form = ProfessorCreationForm(data, instance=person)
        title = 'افزودن استاد'
    else:
        people = participants().filter(role__in=User.PROFESSOR_ROLES)
        if data is not None:
            # Re-read under the same lock used to grant review privileges.
            people = people.select_for_update()
        person = get_object_or_404(people, pk=pk)
        if person.is_reviewer or not request.user.has_perm('accounts.change_user'):
            if data is not None:
                raise PermissionDenied
            return admin_page(request, 'participants/profile.html', person=person, title='مشخصات استاد')
        form = ProfessorProfileForm(data, instance=person)
        title = 'ویرایش مشخصات استاد'
    if form.is_valid():
        if pk is None:
            form.save()
        else:
            person.save(update_fields=ProfessorProfileForm.Meta.fields)
        log_event(
            event=AuditLog.Event.ADMIN_ADD if pk is None else AuditLog.Event.ADMIN_CHANGE,
            area='student', request=request, user=request.user, object_repr=str(person),
            details={'target_id': person.pk, 'fields': [f for f in form.changed_data if f in form.Meta.fields]},
        )
        messages.success(request, f'اطلاعات {person.display_name} ذخیره شد.')
        return redirect('student_admin:professors')
    return admin_page(request, 'participants/profile.html', form=form, person=person, title=title)
