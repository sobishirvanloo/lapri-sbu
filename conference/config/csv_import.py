"""Shared CSV input for file paths and piped UTF-8 data."""
import csv
import sys
from contextlib import contextmanager, nullcontext

from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.db import transaction


def _validated_rows(reader):
    for row in reader:
        if None in row or None in row.values():
            raise CommandError(f"line {reader.line_num}: wrong number of CSV values")
        yield row


@contextmanager
def import_rows(path, required):
    try:
        with (
            nullcontext(sys.stdin) if path == "-" else open(path, encoding="utf-8-sig", newline="")
        ) as stream, transaction.atomic():
            reader = csv.DictReader(stream, strict=True)
            # stdin is already decoded, so its first header can still have a BOM.
            headers = [key.removeprefix("\ufeff").strip() for key in reader.fieldnames or []]
            if len(set(headers)) != len(headers) or "" in headers:
                raise CommandError("empty or duplicate CSV column name")
            reader.fieldnames = headers
            missing = [key for key in required if key not in headers]
            if missing:
                raise CommandError(f"missing CSV columns: {', '.join(missing)}")
            yield _validated_rows(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        raise CommandError(f"cannot read {path}: {exc}") from exc


def save_row(obj, line_no):
    try:
        obj.full_clean()
    except ValidationError as exc:
        raise CommandError(f"line {line_no}: {'; '.join(exc.messages)}") from exc
    obj.save()
