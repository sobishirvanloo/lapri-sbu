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
from accounts.phones import normalize_phone
from accounts.templatetags.fa import jdate
from admin_sites import student_admin_site
from audit.exports import csv_response, pdf_response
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


class SupportAgentCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')


def participants():
    return User.objects.filter(
        Q(role__in=(*User.PROFESSOR_ROLES, User.Roles.STUDENT), is_staff=False, is_superuser=False)
        | ~Q(participant_role='')
    )


def participant_stats(request):
    if not student_admin_site.has_permission(request) or not request.user.has_perm('accounts.view_user'):
        raise PermissionDenied
    from content.models import ReviewerBankEntry
    from content.yalda_models import OptoMazeScore, YaldaEntry, YaldaSignup
    from support.models import ChatMessage, ChatRoom, Ticket

    base = participants().aggregate(
        total=Count('pk'), active=Count('pk', filter=Q(is_active=True)),
        students=Count('pk', filter=Q(role=User.Roles.STUDENT) | Q(participant_role=User.Roles.STUDENT)),
        faculty=Count('pk', filter=Q(role__in=User.PROFESSOR_ROLES) | Q(participant_role__in=User.PROFESSOR_ROLES)),
        reviewers=Count('pk', filter=Q(role=User.Roles.REVIEWER) | Q(participant_role=User.Roles.REVIEWER)),
    )
    golden_count = YaldaEntry.objects.filter(section__key='golden').count()
    yalda_count = YaldaEntry.objects.filter(section__key='yalda').count()
    chess_uids = set(OptoMazeScore.objects.values_list('user_id', flat=True)) | set(
        YaldaSignup.objects.values_list('user_id', flat=True)
    )
    ticket_qs = Ticket.objects.all()
    if not request.user.is_superuser:
        ticket_qs = ticket_qs.filter(category=Ticket.Category.EXECUTIVE)
    ticket_agg = ticket_qs.aggregate(
        total=Count('pk'),
        open=Count('pk', filter=Q(status__in=(Ticket.Status.OPEN, Ticket.Status.IN_PROGRESS))),
    )
    base.update({
        'golden_entries': golden_count,
        'yalda_entries': yalda_count,
        'chess_participants': len(chess_uids),
        'competition_participations': golden_count + yalda_count + len(chess_uids),
        'tickets_total': ticket_agg['total'],
        'tickets_open': ticket_agg['open'],
        'support_agents': User.objects.filter(role=User.Roles.SUPPORT_AGENT).count(),
        'bank_entries': ReviewerBankEntry.objects.count(),
        'chat_rooms': ChatRoom.objects.count() if request.user.is_superuser else 0,
        'chat_messages': ChatMessage.objects.count() if request.user.is_superuser else 0,
    })
    return base


def admin_page(request, template, **context):
    request.current_app = student_admin_site.name
    return TemplateResponse(request, template, {**student_admin_site.each_context(request), **context})


@require_http_methods(['GET', 'POST'])
@transaction.atomic
def release_phone(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    person = None
    if request.method == 'POST':
        phone = normalize_phone(request.POST.get('phone', '')[:33])
        if phone and len(request.POST['phone']) <= 32:
            person = participants().select_for_update().filter(phone=phone).first()
        if person is None:
            messages.error(request, 'شرکت‌کننده‌ای با این شماره پیدا نشد.')
        elif 'account' in request.POST:
            if request.POST['account'] != str(person.pk):
                messages.error(request, 'حساب مرتبط تغییر کرده است. دوباره جست‌وجو کنید.')
                person = None
            elif request.POST.get('verified') != 'on':
                messages.error(request, 'ابتدا احراز هویت و مالکیت شماره را تأیید کنید.')
            else:
                person.phone = None
                person.save(update_fields=['phone'])
                log_event(event=AuditLog.Event.ADMIN_CHANGE, area='student', user=request.user,
                          request=request, object_repr='آزادسازی شماره تلفن پس از احراز هویت دستی',
                          details={'action': 'release_phone', 'account': person.pk})
                messages.success(request, 'شماره آزاد شد. ورود با نام کاربری همچنان امکان‌پذیر است.')
                return redirect('student_admin:registration')
    return admin_page(request, 'participants/release_phone.html', person=person, title='آزادسازی شماره تلفن')


@require_GET
def directory(request, faculty=False):
    if not request.user.has_perm('accounts.view_user'):
        raise PermissionDenied
    people = participants()
    if faculty:
        people = people.filter(Q(role__in=User.PROFESSOR_ROLES) | Q(participant_role__in=User.PROFESSOR_ROLES))
    query = request.GET.get('q', '').strip()[:150]
    for term in query.split():
        people = people.filter(
            Q(username__icontains=term) | Q(first_name__icontains=term) | Q(last_name__icontains=term)
        )
    ordered = people.order_by('username')
    export_fmt = request.GET.get('export')
    if export_fmt in ('csv', 'pdf'):
        headers = ['نام کاربری', 'نام', 'نام خانوادگی', 'ایمیل', 'شماره تلفن', 'دانشگاه یا مؤسسه', 'نقش', 'فعال', 'تاریخ عضویت']
        rows = [
            [
                p.username,
                p.first_name,
                p.last_name,
                p.email,
                p.phone or '',
                p.institution,
                'استاد و داور' if p.is_reviewer else p.get_role_display(),
                'بله' if p.is_active else 'خیر',
                jdate(p.date_joined, '%Y/%m/%d'),
            ]
            for p in ordered
        ]
        log_event(
            event=AuditLog.Event.EXPORT,
            area='student',
            user=request.user,
            request=request,
            object_repr='اساتید' if faculty else 'شرکت‌کنندگان',
            details={'format': export_fmt, 'rows': len(rows)},
        )
        base_name = 'professors' if faculty else 'participants'
        if export_fmt == 'pdf':
            return pdf_response(f'{base_name}.pdf', headers, rows, title='مدیریت اساتید' if faculty else 'فهرست شرکت‌کنندگان')
        return csv_response(f'{base_name}.csv', headers, rows)
    page = Paginator(ordered, 40).get_page(request.GET.get('page'))
    return admin_page(request, 'participants/directory.html', page=page, query=query,
                      faculty=faculty, title='مدیریت اساتید' if faculty else 'مدیریت حساب‌ها')


@require_GET
def competitions(request):
    """Unified directory of all 3 competition participants, sorted by votes & score."""
    if not student_admin_site.has_permission(request) or not request.user.has_perm('accounts.view_user'):
        raise PermissionDenied
    from accounts.competitions_report import (
        COMPETITION_TABS,
        SORT_MODES,
        build_competition_export,
        build_competitions_report,
    )

    report = build_competitions_report(
        competition=request.GET.get('competition', 'all'),
        query=request.GET.get('q', ''),
        sort_mode=request.GET.get('sort', 'votes_first'),
    )
    export_fmt = request.GET.get('export')
    if export_fmt in ('csv', 'pdf'):
        filename, headers, rows, title, col_weights = build_competition_export(report, export_fmt)
        log_event(
            event=AuditLog.Event.EXPORT,
            area='student',
            user=request.user,
            request=request,
            object_repr=title,
            details={
                'format': export_fmt,
                'competition': report['competition'],
                'rows': len(rows),
                'query': report['query'],
            },
        )
        if export_fmt == 'pdf':
            return pdf_response(filename, headers, rows, title=title, col_weights=col_weights)
        return csv_response(filename, headers, rows)

    page = Paginator(report['rows'], 40).get_page(request.GET.get('page'))
    return admin_page(
        request,
        'participants/competitions.html',
        page=page,
        report=report,
        tabs=COMPETITION_TABS,
        sort_modes=SORT_MODES,
        title='شرکت‌کنندگان و رتبه‌بندی مسابقات',
    )


@sensitive_post_parameters('password1', 'password2')
@require_http_methods(['GET', 'POST'])
@transaction.atomic
def support_agents(request):
    """Participants admin creates limited chat-support agent accounts."""
    if not student_admin_site.has_permission(request) or not request.user.has_perm('accounts.add_user'):
        raise PermissionDenied
    if request.method == 'POST' and request.POST.get('action') == 'assign_existing':
        if not request.user.is_superuser:
            raise PermissionDenied
        from accounts.role_assignment import assign_member

        result = assign_member(request, User.Roles.SUPPORT_AGENT)
        return result or redirect('student_admin:support_agents')
    form = SupportAgentCreationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        agent = form.save(commit=False)
        agent.role = User.Roles.SUPPORT_AGENT
        agent.is_staff = False
        agent.is_superuser = False
        agent.is_active = True
        agent.save()
        from accounts.role_assignment import ROLE_GROUPS
        from django.contrib.auth.models import Group

        group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[User.Roles.SUPPORT_AGENT])
        agent.groups.add(group)
        log_event(
            event=AuditLog.Event.ADMIN_ADD,
            area='support',
            request=request,
            user=request.user,
            object_repr=f'support agent: {agent.username}',
            details={'target_id': agent.pk, 'target_username': agent.username, 'role': agent.role},
        )
        messages.success(request, f'ادمین پاسخگو {agent.display_name} ساخته شد.')
        return redirect('student_admin:support_agents')
    agents = User.objects.filter(role=User.Roles.SUPPORT_AGENT).order_by('username')
    query = request.GET.get('q', '').strip()[:150] if request.user.is_superuser else ''
    if request.user.is_superuser:
        from accounts.role_assignment import search_members
        candidates = Paginator(search_members(query), 25).get_page(request.GET.get('page'))
    else:
        candidates = None
    return admin_page(
        request,
        'participants/support_agents.html',
        form=form,
        agents=agents,
        query=query,
        candidates=candidates,
        title='ادمین‌های پاسخگوی چت',
    )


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
        person = User(role=User.Roles.PROFESSOR, participant_role=User.Roles.PROFESSOR)
        form = ProfessorCreationForm(data, instance=person)
        title = 'افزودن استاد'
    else:
        people = participants().filter(Q(role__in=User.PROFESSOR_ROLES) | Q(participant_role__in=User.PROFESSOR_ROLES))
        if data is not None:
            # Re-read under the same lock used to grant review privileges.
            people = people.select_for_update()
        person = get_object_or_404(people, pk=pk)
        if (
            person.is_reviewer
            or person.is_staff
            or person.is_superuser
            or person.role != User.Roles.PROFESSOR
            or not request.user.has_perm('accounts.change_user')
        ):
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
