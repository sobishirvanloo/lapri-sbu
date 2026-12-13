"""Import accounts without changing existing roles or passwords."""
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from config.csv_import import import_rows, save_row

User = get_user_model()


class ImportUsersCommand(BaseCommand):
    role = None

    def add_arguments(self, parser):
        parser.add_argument("csv_path")

    def handle(self, *args, **options):
        created = updated = without_password = 0
        with import_rows(options["csv_path"], ("username",)) as reader:
            for line_no, row in enumerate(reader, start=2):
                username = User.normalize_username((row.get("username") or "").strip())
                if not username:
                    raise CommandError(f"line {line_no}: empty username")
                user = User.objects.select_for_update().filter(username=username).first()
                if user is None:
                    user = User(username=username, role=self.role)
                    created += 1
                elif user.role != self.role or user.is_staff or user.is_superuser:
                    raise CommandError(f"line {line_no}: {username} belongs to another role")
                else:
                    updated += 1
                for field in ("first_name", "last_name", "email"):
                    value = (row.get(field) or "").strip()
                    if value:
                        setattr(user, field, value)
                if user.pk is None:
                    if "initial_password" in row:
                        password = row["initial_password"]
                        if not password.strip():
                            raise CommandError(f"line {line_no}: empty initial password")
                        try:
                            validate_password(password, user=user)
                        except ValidationError:
                            raise CommandError(f"line {line_no}: invalid initial password") from None
                        user.set_password(password)
                    else:
                        # Backwards-compatible roster-only imports cannot log in yet.
                        user.set_unusable_password()
                        without_password += 1
                save_row(user, line_no)
        self.stdout.write(
            self.style.SUCCESS(
                f"{self.role}s: {created} created, {updated} updated. "
                f"{without_password} created without a password. Existing passwords unchanged."
            )
        )
