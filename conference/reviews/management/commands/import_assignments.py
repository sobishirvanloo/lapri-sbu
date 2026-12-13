"""Import reviewer<->paper assignments from CSV (paper_code,reviewer_username)."""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from config.csv_import import import_rows
from reviews.models import Assignment, Paper

User = get_user_model()


class Command(BaseCommand):
    help = "Imports assignments from CSV (paper_code,reviewer_username)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")

    def handle(self, *args, **options):
        path = options["csv_path"]
        created = skipped = 0
        with import_rows(path, ("paper_code", "reviewer_username")) as reader:
            for line_no, row in enumerate(reader, start=2):
                code = (row.get("paper_code") or "").strip()
                username = (row.get("reviewer_username") or "").strip()
                if not code or not username:
                    raise CommandError(f"line {line_no}: paper_code and reviewer_username are required")

                try:
                    paper = Paper.objects.get(code=code)
                except Paper.DoesNotExist:
                    raise CommandError(f"line {line_no}: unknown paper code {code}")

                reviewer = User.objects.select_for_update().filter(
                    username=username, role=User.Roles.REVIEWER, is_active=True
                ).first()
                if reviewer is None:
                    raise CommandError(
                        f"line {line_no}: no reviewer account with username {username}"
                    )

                _obj, was_created = Assignment.objects.get_or_create(
                    reviewer=reviewer, paper=paper
                )
                created += int(was_created)
                skipped += int(not was_created)

        self.stdout.write(
            self.style.SUCCESS(
                f"assignments: {created} created, {skipped} already existed"
            )
        )
