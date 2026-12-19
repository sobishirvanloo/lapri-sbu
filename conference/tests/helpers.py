"""Shared helpers for the test-suite."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.conf import settings
from django.test import override_settings

# Existing tests exercise the underlying login/signup/ticket workflows without
# solving an interactive challenge; dedicated tests.test_challenge_security
# covers the middleware itself. Keep those older assertions independent.
without_interactive_challenge = override_settings(
    MIDDLEWARE=[m for m in settings.MIDDLEWARE if m != 'accounts.security.ChallengeMiddleware']
)

from reviews.models import Assignment, Paper

User = get_user_model()

PASSWORD = "Str0ng-Passw0rd!"


def seed():
    call_command("setup_groups", verbosity=0)
    call_command("seed_criteria", verbosity=0)


def make_user(username, role, **extra):
    user = User.objects.create_user(
        username=username, password=PASSWORD, role=role, **extra
    )
    return user


def make_reviewer(username="reviewer1", **extra):
    return make_user(username, User.Roles.REVIEWER, **extra)


def make_student(username="student1", **extra):
    return make_user(username, User.Roles.STUDENT, **extra)


def make_staff_admin(username, role, group_name, **extra):
    from django.contrib.auth.models import Group

    user = make_user(username, role, is_staff=True, **extra)
    user.groups.add(Group.objects.get(name=group_name))
    return user


def make_paper(code="OP-01", kind="oral", **extra):
    defaults = {
        "title": f"عنوان مقاله {code}",
        "presenter_name": "ارائه‌دهنده نمونه",
        "corresponding_author": "نویسنده مسئول نمونه",
        "field": "اپتیک",
        "session_hall": "سالن ۱",
    }
    defaults.update(extra)
    return Paper.objects.create(code=code, kind=kind, **defaults)


def assign(reviewer, paper):
    return Assignment.objects.create(reviewer=reviewer, paper=paper)
