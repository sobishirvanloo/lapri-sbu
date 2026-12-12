"""Import papers from a UTF-8 CSV file (idempotent, keyed on paper code)."""
import csv
import sys

from django.core.management.base import BaseCommand, CommandError

from reviews.models import Paper

KIND_ALIASES = {
    "oral": "oral",
    "شفاهی": "oral",
    "ارائه شفاهی": "oral",
    "poster": "poster",
    "پوستر": "poster",
}

REQUIRED = ("code", "title", "presenter_name", "corresponding_author", "field", "kind")


class Command(BaseCommand):
    help = "Imports/updates papers from CSV (code,title,presenter_name,corresponding_author,field,kind,session_hall)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path")

    def handle(self, *args, **options):
        path = options["csv_path"]
        created = updated = 0
        if path == "-":
            handle = sys.stdin
        else:
            try:
                handle = open(path, encoding="utf-8-sig", newline="")
            except OSError as exc:
                raise CommandError(f"cannot open {path}: {exc}")

        with handle:
            reader = csv.DictReader(handle)
            missing = [name for name in REQUIRED if name not in (reader.fieldnames or [])]
            if missing:
                raise CommandError(f"missing CSV columns: {', '.join(missing)}")

            for line_no, row in enumerate(reader, start=2):
                kind_raw = (row.get("kind") or "").strip()
                kind = KIND_ALIASES.get(kind_raw) or KIND_ALIASES.get(kind_raw.lower())
                if not kind:
                    raise CommandError(
                        f"line {line_no}: unknown kind {kind_raw!r} (use oral/poster)"
                    )
                code = (row.get("code") or "").strip()
                if not code:
                    raise CommandError(f"line {line_no}: empty paper code")

                _obj, was_created = Paper.objects.update_or_create(
                    code=code,
                    defaults={
                        "title": (row.get("title") or "").strip(),
                        "presenter_name": (row.get("presenter_name") or "").strip(),
                        "corresponding_author": (
                            row.get("corresponding_author") or ""
                        ).strip(),
                        "field": (row.get("field") or "").strip(),
                        "kind": kind,
                        "session_hall": (row.get("session_hall") or "").strip(),
                    },
                )
                created += int(was_created)
                updated += int(not was_created)

        self.stdout.write(
            self.style.SUCCESS(f"papers: {created} created, {updated} updated")
        )
