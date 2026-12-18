"""Small helpers to build CSV / XLSX / PDF downloads."""
import csv
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont, features


def _csv_value(value):
    # Preserve numeric types. User-provided text must not become a formula.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_response(filename, headers, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(_csv_value(value) for value in row)
    return response


def xlsx_response(filename, headers, rows, sheet_title="results"):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title[:31]
    sheet.sheet_view.rightToLeft = True

    sheet.append(list(headers))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row_index, row in enumerate(rows, start=2):
        for column, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_index, column=column, value=value)
            if isinstance(value, str):
                cell.data_type = "s"  # Excel text, even if it starts with '='.

    for index, header in enumerate(headers, start=1):
        width = max(12, min(40, len(str(header)) + 6))
        sheet.column_dimensions[get_column_letter(index)].width = width

    sheet.freeze_panes = "A2"

    buffer = BytesIO()
    workbook.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


def _pdf_fonts_dir():
    candidates = (
        Path(__file__).resolve().with_name("fonts"),
        Path(settings.BASE_DIR).parent / "conference-root" / "assets" / "fonts",
    )
    for directory in candidates:
        if (directory / "Vazirmatn-Regular.woff2").exists():
            return directory
    return candidates[-1]


def _load_pdf_fonts(regular_size=18, bold_size=19, title_size=24):
    fonts_dir = _pdf_fonts_dir()
    regular_path = fonts_dir / "Vazirmatn-Regular.woff2"
    bold_path = fonts_dir / "Vazirmatn-Bold.woff2"
    try:
        regular = ImageFont.truetype(str(regular_path), regular_size)
        bold_file = str(bold_path if bold_path.exists() else regular_path)
        bold = ImageFont.truetype(bold_file, bold_size)
        title_font = ImageFont.truetype(bold_file, title_size)
        return regular, bold, title_font
    except OSError:
        default = ImageFont.load_default()
        return default, default, default


def _fit_text(draw, text, font, max_width, rtl_kwargs):
    clean = str(text if text is not None else "").replace("\r", " ").replace("\n", " / ").strip()
    if not clean:
        return "—"
    if draw.textlength(clean, font=font, **rtl_kwargs) <= max_width:
        return clean
    ellipsis = "…"
    lo, hi = 0, len(clean)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(clean[:mid] + ellipsis, font=font, **rtl_kwargs) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (clean[:lo] + ellipsis) if lo > 0 else ellipsis


def pdf_response(filename, headers, rows, title="", col_weights=None):
    """Render a multi-page RTL-aware PDF table using Pillow and Vazirmatn."""
    page_w, page_h = 1654, 1170  # A4 landscape @ 150 DPI
    margin = 44
    table_w = page_w - margin * 2
    header_h = 46
    row_h = 40
    top_y = margin + (48 if title else 0)
    rows_per_page = max(1, (page_h - margin - top_y - header_h) // row_h)

    headers = list(headers)
    col_count = max(1, len(headers))
    dense = col_count >= 10
    regular_font, bold_font, title_font = _load_pdf_fonts(
        regular_size=15 if dense else 18,
        bold_size=16 if dense else 19,
        title_size=24,
    )
    rtl_kwargs = {"direction": "rtl"} if features.check("raqm") else {}

    if col_weights and len(col_weights) == col_count and sum(col_weights) > 0:
        total_w = float(sum(col_weights))
        col_widths = [table_w * (float(w) / total_w) for w in col_weights]
    else:
        col_widths = [table_w / col_count] * col_count
    # Right-to-left column order: first header is on the right side.
    col_boxes = []
    cursor = float(page_w - margin)
    for w in col_widths:
        col_boxes.append((cursor - w, cursor))
        cursor -= w

    all_rows = [list(row) for row in rows]
    chunks = [
        all_rows[i : i + rows_per_page]
        for i in range(0, len(all_rows), rows_per_page)
    ] or [[]]

    pages = []
    for page_num, chunk in enumerate(chunks, start=1):
        img = Image.new("RGB", (page_w, page_h), "#FFFFFF")
        draw = ImageDraw.Draw(img)

        if title:
            heading = f"{title} ({page_num}/{len(chunks)})" if len(chunks) > 1 else title
            draw.text(
                (page_w - margin, margin + 8),
                heading,
                fill="#001D3D",
                font=title_font,
                anchor="ra",
                **rtl_kwargs,
            )

        # Table header
        y = top_y
        draw.rectangle((margin, y, page_w - margin, y + header_h), fill="#001D3D")
        for idx, header in enumerate(headers):
            x0, x1 = col_boxes[idx]
            label = _fit_text(draw, header, bold_font, max(24.0, (x1 - x0) - 14), rtl_kwargs)
            draw.text(
                (x1 - 7, y + header_h / 2),
                label,
                fill="#FFD60A",
                font=bold_font,
                anchor="rm",
                **rtl_kwargs,
            )
            if idx > 0:
                draw.line((x1, y, x1, y + header_h), fill="#16456E", width=1)

        # Table rows
        y += header_h
        for row_idx, row in enumerate(chunk):
            bg = "#F8FAFC" if row_idx % 2 else "#FFFFFF"
            draw.rectangle((margin, y, page_w - margin, y + row_h), fill=bg, outline="#CBD5E1")
            for idx in range(col_count):
                x0, x1 = col_boxes[idx]
                val = row[idx] if idx < len(row) else ""
                text = _fit_text(draw, val, regular_font, max(24.0, (x1 - x0) - 14), rtl_kwargs)
                draw.text(
                    (x1 - 7, y + row_h / 2),
                    text,
                    fill="#0F172A",
                    font=regular_font,
                    anchor="rm",
                    **rtl_kwargs,
                )
                if idx > 0:
                    draw.line((x1, y, x1, y + row_h), fill="#E2E8F0", width=1)
            y += row_h

        pages.append(img)

    buffer = BytesIO()
    pages[0].save(
        buffer,
        format="PDF",
        resolution=150.0,
        save_all=True,
        append_images=pages[1:],
    )
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response
