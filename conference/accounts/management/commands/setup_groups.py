"""Idempotent creation of the administration groups."""
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

REVIEWER_ADMIN_PERMISSIONS = [
    ("reviews", "paper", ("add", "change", "delete", "view")),
    ("reviews", "reviewsection", ("add", "change", "view")),
    ("reviews", "criterion", ("add", "change", "delete", "view")),
    ("reviews", "assignment", ("add", "change", "delete", "view")),
    ("reviews", "review", ("change", "view")),
    ("reviews", "score", ("change", "view")),
    ("content", "reviewerbankentry", ("view", "change", "delete")),
    ("accounts", "user", ("add", "change", "delete", "view")),
    ("audit", "auditlog", ("view",)),
]

STUDENT_ADMIN_PERMISSIONS = [
    ('content', 'yaldasignup', ('view',)),
    ('content', 'reviewerbankentry', ('view', 'change', 'delete')),
    ('support', 'ticket', ('change', 'view')),
    ('support', 'ticketreply', ('add', 'view')),
    ("accounts", "user", ("add", "change", "delete", "view")),
    ("audit", "auditlog", ("view",)),
]

CREATOR_ADMIN_PERMISSIONS = [
    ('content', 'yaldasection', ('change', 'view')),
    ('content', 'yaldawinner', ('add', 'change', 'delete', 'view')),
    ('content', 'yaldaentry', ('change', 'view')),
    ('content', 'yaldafield', ('add', 'change', 'delete', 'view')),
    ('content', 'reviewerbankfield', ('add', 'change', 'delete', 'view')),
    ('content', 'textgroup', ('add', 'change', 'delete', 'view')),
    ('content', 'sitepopup', ('add', 'change', 'delete', 'view')),
    ("content", "sitesettings", ("change", "view")),
    ("content", "chatwidgetsettings", ("change", "view")),
    ("content", "programblock", ("change", "view")),
    ("content", "dayprogramitem", ("add", "change", "delete", "view")),
    ("content", "scientificcommitteemember", ("add", "change", "delete", "view")),
    ("content", "importantdate", ("add", "change", "delete", "view")),
    ("content", "topic", ("add", "change", "delete", "view")),
    ("content", "page", ("add", "change", "delete", "view")),
    ("content", "sitefile", ("add", "change", "delete", "view")),
    ("audit", "auditlog", ("view",)),
]


class Command(BaseCommand):
    help = "Creates/updates the reviewer_admins, student_admins and creator_admins groups."

    def handle(self, *args, **options):
        self._sync("reviewer_admins", REVIEWER_ADMIN_PERMISSIONS)
        self._sync("student_admins", STUDENT_ADMIN_PERMISSIONS)
        self._sync("creator_admins", CREATOR_ADMIN_PERMISSIONS)
        self.stdout.write(self.style.SUCCESS("Groups are up to date."))

    def _sync(self, group_name, spec):
        group, _created = Group.objects.get_or_create(name=group_name)
        permissions = []
        for app_label, model, actions in spec:
            for action in actions:
                codename = f"{action}_{model}"
                try:
                    permissions.append(
                        Permission.objects.get(
                            content_type__app_label=app_label, codename=codename
                        )
                    )
                except Permission.DoesNotExist:  # pragma: no cover
                    self.stderr.write(
                        f"missing permission {app_label}.{codename} (skipped)"
                    )
        group.permissions.set(permissions)
        self.stdout.write(f"{group_name}: {len(permissions)} permissions")
