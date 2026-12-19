"""Export registered users' non-secret details to a server-only CSV file (never web-exposed)."""
import csv
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from accounts.models import User
from accounts.templatetags.fa import jdate
from audit.exports import _csv_value


class Command(BaseCommand):
    help = "Writes all registered users' non-secret details to a private CSV file on the server."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default="",
            help="Optional custom server path for the CSV file.",
        )

    def handle(self, *args, **options):
        out_path = (
            Path(options["output"])
            if options["output"]
            else Path(settings.BASE_DIR) / "private_exports" / "registered_users.csv"
        )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(out_path.parent, 0o700)
        except OSError:
            pass

        headers = [
            "شناسه",
            "نام کاربری",
            "نام",
            "نام خانوادگی",
            "ایمیل",
            "شماره تلفن",
            "دانشگاه یا مؤسسه",
            "شاخه داوری",
            "نقش",
            "فعال",
            "دسترسی پنل",
            "تاریخ عضویت",
        ]
        users = User.objects.all().order_by("id")
        fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            for u in users:
                writer.writerow(
                    _csv_value(v)
                    for v in (
                        u.pk,
                        u.username,
                        u.first_name,
                        u.last_name,
                        u.email,
                        u.phone or "",
                        u.institution,
                        u.review_field,
                        u.get_role_display(),
                        "بله" if u.is_active else "خیر",
                        "بله" if u.is_staff else "خیر",
                        jdate(u.date_joined, "%Y/%m/%d"),
                    )
                )
        self.stdout.write(self.style.SUCCESS(f"Exported {users.count()} users to {out_path}"))
