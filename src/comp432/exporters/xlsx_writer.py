"""Zero-dependency pure-Python OOXML (.xlsx) workbook generator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from pathlib import Path
import xml.sax.saxutils as saxutils
import zipfile


def _col_letter(index_zero_based: int) -> str:
    """Convert 0-based column index to Excel column letters (A..Z, AA..ZZ, ...)."""
    n = index_zero_based + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _sanitize_xml_text(value: str) -> str:
    """Strip XML 1.0 illegal control characters and escape entities."""
    cleaned = "".join(
        ch for ch in value if ch in ("\t", "\n", "\r") or (0x20 <= ord(ch) <= 0xD7FF) or (0xE000 <= ord(ch) <= 0xFFFD)
    )
    return saxutils.escape(cleaned)


@dataclass
class SheetSpec:
    name: str
    headers: list[str]
    rows: list[list[Any]]


def _build_sheet_xml(sheet: SheetSpec) -> str:
    all_rows = [sheet.headers] + sheet.rows
    col_count = max((len(r) for r in all_rows), default=1)
    # Estimate column widths from content (clamped 10..60 chars).
    widths = [12] * col_count
    for row in all_rows:
        for idx, val in enumerate(row):
            text_len = len(str(val)) if val is not None else 0
            if text_len + 2 > widths[idx]:
                widths[idx] = min(60, text_len + 2)

    cols_xml = "".join(
        f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(widths)
    )

    row_xml_parts: list[str] = []
    for r_idx, row in enumerate(all_rows, start=1):
        cells: list[str] = []
        style_attr = ' s="1"' if r_idx == 1 else ""
        for c_idx, val in enumerate(row):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if val is None or val == "":
                cells.append(f'<c r="{ref}"{style_attr} t="inlineStr"><is><t></t></is></c>')
            elif isinstance(val, bool):
                text = "TRUE" if val else "FALSE"
                cells.append(f'<c r="{ref}"{style_attr} t="inlineStr"><is><t>{text}</t></is></c>')
            elif isinstance(val, (int, float)) and r_idx > 1:
                cells.append(f'<c r="{ref}" t="n"><v>{val}</v></c>')
            else:
                text = _sanitize_xml_text(str(val))
                cells.append(f'<c r="{ref}"{style_attr} t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        row_xml_parts.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        f'<cols>{cols_xml}</cols>'
        f'<sheetData>{"".join(row_xml_parts)}</sheetData>'
        '</worksheet>'
    )


def write_xlsx_workbook(output_path: str | Path, sheets: list[SheetSpec]) -> Path:
    """Write a valid Excel OOXML .xlsx file using Python standard library only."""
    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    # Sheet names limited to 31 chars in Excel.
    safe_sheets: list[SheetSpec] = []
    seen_names: set[str] = set()
    for s in sheets:
        base = s.name[:31]
        name = base
        suffix = 1
        while name in seen_names:
            name = f"{base[:28]}_{suffix}"
            suffix += 1
        seen_names.add(name)
        safe_sheets.append(SheetSpec(name=name, headers=s.headers, rows=s.rows))

    content_types_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(safe_sheets) + 1)
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f'{content_types_overrides}'
        '</Types>'
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        '</Relationships>'
    )

    workbook_sheets_xml = "".join(
        f'<sheet name="{_sanitize_xml_text(s.name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, s in enumerate(safe_sheets, start=1)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{workbook_sheets_xml}</sheets>'
        '</workbook>'
    )

    wb_rels = "".join(
        f'<Relationship Id="rId{i}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        f'Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(safe_sheets) + 1)
    )
    wb_rels += (
        f'<Relationship Id="rId{len(safe_sheets) + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )
    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{wb_rels}'
        '</Relationships>'
    )

    # Style index 0: default; index 1: bold header with subtle slate fill
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        '</fonts>'
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF1F2937"/><bgColor indexed="64"/></patternFill></fill>'
        '</fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
        '</cellXfs>'
        '</styleSheet>'
    )

    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        for i, sheet in enumerate(safe_sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", _build_sheet_xml(sheet))

    return dest
