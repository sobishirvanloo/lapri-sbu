"""Import papers from a UTF-8 CSV file (idempotent, keyed on paper code)."""
from django.core.management.base import BaseCommand, CommandError

from config.csv_import import import_rows, save_row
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
        with import_rows(path, REQUIRED) as reader:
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

                paper = Paper.objects.select_for_update().filter(code=code).first()
                was_created = paper is None
                if was_created:
                    paper = Paper(code=code)
                paper.kind = kind
                for field in ("title", "presenter_name", "corresponding_author", "field", "session_hall"):
                    if field in row:
                        setattr(paper, field, (row[field] or "").strip())
                save_row(paper, line_no)
                created += int(was_created)
                updated += int(not was_created)

        self.stdout.write(
            self.style.SUCCESS(f"papers: {created} created, {updated} updated")
        )
