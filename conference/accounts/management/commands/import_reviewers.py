"""Import reviewer accounts from CSV (username,first_name,last_name,email)."""
import csv
import sys

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

User = get_user_model()


class Command(BaseCommand):
    help = "Imports reviewer accounts from CSV; no passwords are set."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")

    def handle(self, *args, **options):
        created = updated = 0
        if options["csv_path"] == "-":
            handle = sys.stdin
        else:
            try:
                handle = open(options["csv_path"], encoding="utf-8-sig", newline="")
            except OSError as exc:
                raise CommandError(f"cannot open {options['csv_path']}: {exc}")

        with handle:
            reader = csv.DictReader(handle)
            if "username" not in (reader.fieldnames or []):
                raise CommandError("missing CSV column: username")
            for line_no, row in enumerate(reader, start=2):
                username = (row.get("username") or "").strip()
                if not username:
                    raise CommandError(f"line {line_no}: empty username")
                user, was_created = User.objects.get_or_create(
                    username=username,
                    defaults={
                        "role": User.Roles.REVIEWER,
                        "first_name": (row.get("first_name") or "").strip(),
                        "last_name": (row.get("last_name") or "").strip(),
                        "email": (row.get("email") or "").strip(),
                    },
                )
                if was_created:
                    user.set_unusable_password()
                    user.save(update_fields=["password"])
                    created += 1
                else:
                    user.role = User.Roles.REVIEWER
                    user.first_name = (row.get("first_name") or user.first_name).strip()
                    user.last_name = (row.get("last_name") or user.last_name).strip()
                    if row.get("email"):
                        user.email = row["email"].strip()
                    user.save()
                    updated += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"reviewers: {created} created, {updated} updated. "
                "Send password-setup emails from the reviewer admin."
            )
        )
