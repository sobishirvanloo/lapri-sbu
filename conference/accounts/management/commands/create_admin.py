"""Create or update an administrator account safely (no default users)."""
import getpass
import sys

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from accounts.role_assignment import ROLE_GROUPS

User = get_user_model()

ROLE_AREAS = {
    User.Roles.REVIEWER_ADMIN: "reviewer",
    User.Roles.STUDENT_ADMIN: "student",
    User.Roles.CREATOR_ADMIN: "creator",
    User.Roles.SUPPORT_AGENT: "support",
}


def read_password(from_stdin):
    if from_stdin:
        password = sys.stdin.readline().rstrip("\n")
        if not password:
            raise CommandError("empty password on stdin")
        return password

    password = getpass.getpass("رمز عبور: ")
    confirm = getpass.getpass("تکرار رمز عبور: ")
    if password != confirm:
        raise CommandError("رمزها یکسان نیستند.")
    if not password:
        raise CommandError("رمز عبور نمی‌تواند خالی باشد.")
    return password


class Command(BaseCommand):
    help = (
        "Creates/updates a reviewer_admin, student_admin, creator_admin or "
        "superadmin account. "
        "The password is prompted securely, or read from stdin with --password-stdin."
    )

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument(
            "--role",
            required=True,
            choices=[
                User.Roles.PHOTO_MODERATOR,
                User.Roles.REVIEWER_ADMIN,
                User.Roles.STUDENT_ADMIN,
                User.Roles.CREATOR_ADMIN,
                User.Roles.SUPPORT_AGENT,
                User.Roles.SUPERADMIN,
            ],
        )
        parser.add_argument("--email", default="")
        parser.add_argument("--first-name", default="")
        parser.add_argument("--last-name", default="")
        parser.add_argument(
            "--password",
            default=None,
            help="Avoid this on shared machines; prefer the interactive prompt.",
        )
        parser.add_argument(
            "--password-stdin",
            action="store_true",
            help="Read the new password from the first line of stdin.",
        )
        parser.add_argument(
            "--inactive",
            action="store_true",
            help="Create/update the account as inactive.",
        )

    def handle(self, *args, **options):
        username = options["username"].strip()
        role = options["role"]
        if not username:
            raise CommandError("username is required")

        user = User.objects.filter(username=username).first()
        created = user is None
        if created:
            user = User(username=username)
        elif (
            user.is_superuser and role != User.Roles.SUPERADMIN
            and not User.objects.filter(is_superuser=True, is_active=True).exclude(pk=user.pk).exists()
        ):
            raise CommandError("این حساب آخرین superadmin فعال است و نمی‌توان نقشش را تغییر داد.")

        other_active_superusers = User.objects.filter(
            is_superuser=True, is_active=True
        )
        if user.pk:
            other_active_superusers = other_active_superusers.exclude(pk=user.pk)
        if (
            role == User.Roles.SUPERADMIN
            and options["inactive"]
            and not other_active_superusers.exists()
        ):
            raise CommandError(
                "نمی‌توان اولین/تنها superadmin فعال را غیرفعال ساخت."
            )

        if not created and not user.participant_role and user.role in (*User.PROFESSOR_ROLES, User.Roles.STUDENT):
            user.participant_role = user.role
        user.role = role
        user.email = (options["email"] or user.email or "").strip()
        user.first_name = (options["first_name"] or user.first_name or "").strip()
        user.last_name = (options["last_name"] or user.last_name or "").strip()
        user.is_active = not options["inactive"]

        # Support operators are not Django admin staff.
        if role == User.Roles.SUPERADMIN:
            user.is_staff = True
            user.is_superuser = True
        else:
            user.is_staff = role != User.Roles.SUPPORT_AGENT
            user.is_superuser = False

        password = options["password"]
        if options["password_stdin"] and password:
            raise CommandError("use either --password or --password-stdin, not both")
        if options["password_stdin"]:
            password = read_password(from_stdin=True)
        elif password is None and created:
            password = read_password(from_stdin=False)

        if password is not None:
            try:
                validate_password(password, user=user)
            except ValidationError as exc:
                raise CommandError("; ".join(exc.messages))
            user.set_password(password)

        if created and password is None:
            user.set_unusable_password()

        try:
            user.save()
        except ValidationError as exc:
            raise CommandError('; '.join(exc.messages)) from exc

        group_name = ROLE_GROUPS.get(role)
        if group_name:
            try:
                group = Group.objects.get(name=group_name)
            except Group.DoesNotExist:
                call_command("setup_groups", verbosity=0)
                group = Group.objects.get(name=group_name)
            user.groups.add(group)
            # An administrator belongs to exactly one area group.
            user.groups.remove(
                *Group.objects.filter(name__in=ROLE_GROUPS.values()).exclude(pk=group.pk)
            )
        else:
            # superadmin does not need a role group; remove stale admin groups.
            user.groups.remove(*Group.objects.filter(name__in=ROLE_GROUPS.values()))

        action = "created" if created else "updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"admin account {action}: {user.username} "
                f"(role={user.role}, staff={user.is_staff}, "
                f"superuser={user.is_superuser}, active={user.is_active})"
            )
        )
        if role == User.Roles.SUPPORT_AGENT:
            self.stdout.write("login at https://<domain>/support/")
        elif role == User.Roles.PHOTO_MODERATOR:
            self.stdout.write("login at https://<domain>/creator/login/ (photo-review only)")
        elif role != User.Roles.SUPERADMIN:
            self.stdout.write(
                f"login at https://<domain>/{ROLE_AREAS[role]}/admin/"
            )
        else:
            self.stdout.write(
                "login at https://<domain>/reviewer/admin/, /student/admin/ "
                "or /creator/admin/"
            )
