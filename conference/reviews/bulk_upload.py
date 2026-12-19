"""Bulk paper importer: safe ZIP extraction + Excel/CSV metadata mapping."""
import csv
import io
import os
import stat
import zipfile
from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.db import transaction
from openpyxl import load_workbook

from accounts.models import User
from reviews.models import Paper, ReviewSection
from reviews.services import sync_reviewer_branch_assignments

ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx"}
MAX_ZIP_FILES = 500
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 150 * 1024 * 1024


class BulkUploadError(Exception):
    """Raised with a list of human-readable Persian validation errors."""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("\n".join(self.errors))


def _normalize_header(text):
    return (
        str(text or "")
        .strip()
        .replace("ي", "ی")
        .replace("ك", "ک")
        .replace("\u200c", " ")
        .strip()
    )


def _is_safe_zip_member(raw_name):
    if not raw_name or "\x00" in raw_name:
        return False
    normalized = raw_name.replace("\\", "/")
    if normalized.startswith("/") or ":" in normalized.split("/", 1)[0]:
        return False
    parts = PurePosixPath(normalized).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        return False
    resolved = os.path.normpath(normalized)
    if resolved.startswith("..") or os.path.isabs(resolved):
        return False
    return True


def _valid_magic(ext, data):
    if ext == ".pdf":
        return data.startswith(b"%PDF-")
    if ext == ".doc":
        return data.startswith(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1")
    if ext == ".docx":
        if not data.startswith(b"PK\x03\x04"):
            return False
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as docx_zip:
                return "[Content_Types].xml" in docx_zip.namelist()
        except zipfile.BadZipFile:
            return False
    return False


def _extract_zip_entries(zip_file):
    errors = []
    files_by_code = {}
    total_size = 0

    try:
        zip_file.seek(0)
        zf = zipfile.ZipFile(zip_file)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BulkUploadError(["فایل فشرده (ZIP) معتبر نیست."]) from exc

    with zf:
        members = [m for m in zf.infolist() if not m.is_dir() and not m.filename.endswith("/")]
        if not members:
            raise BulkUploadError(["فایل فشرده (ZIP) خالی است."])
        if len(members) > MAX_ZIP_FILES:
            raise BulkUploadError([f"حداکثر تعداد فایل مجاز در آرشیو {MAX_ZIP_FILES} عدد است."])

        for info in members:
            if not _is_safe_zip_member(info.filename):
                errors.append(f"مسیر غیرایمن در آرشیو ZIP شناسایی و مسدود شد: {info.filename}")
                continue
            if stat.S_ISLNK(info.external_attr >> 16):
                errors.append(f"پیوند نمادین (symlink) در آرشیو مجاز نیست: {info.filename}")
                continue

            basename = PurePosixPath(info.filename.replace("\\", "/")).name
            if basename.startswith("."):
                continue
            ext = PurePosixPath(basename).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                errors.append(f"فرمت فایل «{basename}» مجاز نیست. فقط PDF و Word (.doc / .docx) مجازند.")
                continue

            if info.file_size > MAX_FILE_BYTES:
                errors.append(f"حجم فایل «{basename}» بیشتر از حد مجاز (۲۵ مگابایت) است.")
                continue
            total_size += info.file_size
            if total_size > MAX_TOTAL_BYTES:
                errors.append("مجموع حجم فایل‌های داخل آرشیو بیشتر از حد مجاز (۱۵۰ مگابایت) است.")
                break

            with zf.open(info, "r") as stream:
                payload = stream.read(MAX_FILE_BYTES + 1)
            if len(payload) > MAX_FILE_BYTES:
                errors.append(f"حجم فایل «{basename}» بیشتر از حد مجاز است.")
                continue
            if not _valid_magic(ext, payload):
                errors.append(f"محتوای فایل «{basename}» با فرمت مجاز PDF/Word مطابقت ندارد.")
                continue

            code = PurePosixPath(basename).stem.strip()
            if not code:
                errors.append(f"نام فایل «{basename}» بدون شماره مقاله است.")
                continue
            if code in files_by_code:
                errors.append(f"فایل تکراری برای شماره مقاله «{code}» در آرشیو ZIP وجود دارد.")
                continue

            files_by_code[code] = (basename, ext, payload)

    if errors:
        raise BulkUploadError(errors)
    return files_by_code


def _read_metadata_rows(meta_file):
    name = (meta_file.name or "").lower()
    meta_file.seek(0)
    if name.endswith(".csv"):
        raw = meta_file.read()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise BulkUploadError(["فایل CSV باید با کدگذاری UTF-8 ذخیره شده باشد."]) from exc
        rows = list(csv.reader(io.StringIO(text)))
    elif name.endswith(".xlsx"):
        try:
            wb = load_workbook(meta_file, read_only=True, data_only=True)
            ws = wb.active
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
        except Exception as exc:
            raise BulkUploadError(["فایل اکسل (.xlsx) معتبر نیست."]) from exc
    else:
        raise BulkUploadError(["فایل متادیتا باید با فرمت Excel (.xlsx) یا CSV (.csv) باشد."])

    if not rows:
        raise BulkUploadError(["فایل متادیتا خالی است."])
    return rows


def _parse_metadata(meta_file, default_kind):
    raw_rows = _read_metadata_rows(meta_file)
    header_row = [_normalize_header(c) for c in raw_rows[0]]

    required_cols = {"شماره مقاله", "عنوان مقاله", "نویسندگان"}
    missing_cols = [col for col in required_cols if col not in header_row]
    if missing_cols:
        raise BulkUploadError([f"ستون‌های الزامی در فایل متادیتا یافت نشدند: {'، '.join(sorted(missing_cols))}"])

    col_idx = {name: header_row.index(name) for name in header_row if name}
    errors = []
    parsed = []
    seen_codes = set()

    for line_no, raw in enumerate(raw_rows[1:], start=2):
        if not any(str(cell or "").strip() for cell in raw):
            continue

        def cell(col_name):
            idx = col_idx.get(col_name)
            if idx is None or idx >= len(raw) or raw[idx] is None:
                return ""
            return str(raw[idx]).strip()

        code = cell("شماره مقاله")
        title = cell("عنوان مقاله")
        authors = cell("نویسندگان")
        hall = cell("سالن/نشست") or cell("سالن")
        kind_raw = _normalize_header(cell("نوع ارائه"))

        if not code:
            errors.append(f"ردیف {line_no}: «شماره مقاله» خالی است.")
            continue
        if len(code) > 30:
            errors.append(f"ردیف {line_no}: طول «شماره مقاله» ({code}) بیش از ۳۰ کاراکتر است.")
            continue
        if code in seen_codes:
            errors.append(f"ردیف {line_no}: شماره مقاله «{code}» در فایل متادیتا تکراری است.")
            continue
        seen_codes.add(code)

        if not title:
            errors.append(f"ردیف {line_no} (مقاله {code}): «عنوان مقاله» خالی است.")
        if not authors:
            errors.append(f"ردیف {line_no} (مقاله {code}): «نویسندگان» خالی است.")

        kind = default_kind
        if kind_raw:
            if kind_raw in ("oral", "شفاهی", "ارائه شفاهی"):
                kind = Paper.Kind.ORAL
            elif kind_raw in ("poster", "پوستر"):
                kind = Paper.Kind.POSTER
            else:
                errors.append(f"ردیف {line_no} (مقاله {code}): نوع ارائه «{kind_raw}» نامعتبر است.")

        parsed.append({
            "code": code,
            "title": title[:300],
            "authors": authors[:150],
            "hall": hall[:100],
            "kind": kind,
        })

    if not parsed and not errors:
        errors.append("هیچ ردیف داده‌ای در فایل متادیتا وجود ندارد.")
    if errors:
        raise BulkUploadError(errors)
    return parsed


def import_category_papers(*, category, kind, zip_file, metadata_file, reviewer=None):
    """Validate and import a category's ZIP archive + Excel/CSV metadata atomically."""
    category = (category or "").strip()
    if not category:
        raise BulkUploadError(["دسته موضوعی الزامی است."])
    if reviewer is not None and reviewer.review_field and reviewer.review_field != category:
        raise BulkUploadError([
            f"شاخهٔ داور انتخاب‌شده («{reviewer.review_field}») با دسته موضوعی («{category}») مطابقت ندارد."
        ])

    zip_files = _extract_zip_entries(zip_file)
    rows = _parse_metadata(metadata_file, kind)

    excel_codes = {row["code"] for row in rows}
    zip_codes = set(zip_files.keys())
    errors = []
    missing_in_zip = sorted(excel_codes - zip_codes)
    missing_in_excel = sorted(zip_codes - excel_codes)
    if missing_in_zip:
        errors.append(f"برای شماره‌مقاله‌های زیر در فایل متادیتا، فایلی در ZIP یافت نشد: {'، '.join(missing_in_zip)}")
    if missing_in_excel:
        errors.append(f"فایل‌های زیر در ZIP وجود دارند اما در فایل متادیتا ثبت نشده‌اند: {'، '.join(missing_in_excel)}")
    if errors:
        raise BulkUploadError(errors)

    created_count = 0
    updated_count = 0
    with transaction.atomic():
        for row in rows:
            ReviewSection.objects.get_or_create(category=category, kind=row["kind"])
        for row in rows:
            code = row["code"]
            basename, ext, payload = zip_files[code]
            paper, created = Paper.objects.get_or_create(
                code=code,
                defaults={
                    "title": row["title"],
                    "presenter_name": row["authors"],
                    "corresponding_author": row["authors"],
                    "field": category,
                    "kind": row["kind"],
                    "session_hall": row["hall"],
                    "document_name": basename[:120],
                },
            )
            if not created:
                if paper.document:
                    paper.document.delete(save=False)
                paper.title = row["title"]
                paper.presenter_name = row["authors"]
                paper.corresponding_author = row["authors"]
                paper.field = category
                paper.kind = row["kind"]
                paper.session_hall = row["hall"]
                paper.document_name = basename[:120]
                updated_count += 1
            else:
                created_count += 1
            paper.document.save(f"{code}{ext}", ContentFile(payload), save=True)

        if reviewer is not None:
            if not reviewer.review_field:
                reviewer.review_field = category
                reviewer.save(update_fields=["review_field"])
            sync_reviewer_branch_assignments(reviewer)

        for branch_reviewer in User.objects.filter(
            role=User.Roles.REVIEWER, is_active=True, review_field=category
        ):
            sync_reviewer_branch_assignments(branch_reviewer)

    return created_count, updated_count, len(rows)
