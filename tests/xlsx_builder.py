"""Write small XLSX workbooks for tests (standard library only)."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from xml.sax.saxutils import escape


def serial(day: date) -> float:
    """Excel serial number of a date."""
    return float((day - date(1899, 12, 30)).days)


def _col(idx: int) -> str:
    letters = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def build_xlsx(sheets: dict[str, list[list]], shared_strings: bool = True) -> bytes:
    """Build a workbook: {sheet name: rows}; None leaves a cell empty."""
    strings: list[str] = []
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        sheet_entries, rel_entries = [], []
        for pos, (name, rows) in enumerate(sheets.items(), start=1):
            xml_rows = []
            for r, row in enumerate(rows, start=1):
                cells = []
                for c, value in enumerate(row):
                    ref = f"{_col(c)}{r}"
                    if value is None:
                        continue
                    if isinstance(value, str):
                        if shared_strings:
                            strings.append(value)
                            cells.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
                        else:
                            cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
                    else:
                        cells.append(f'<c r="{ref}"><v>{value}</v></c>')
                xml_rows.append(f'<row r="{r}">{"".join(cells)}</row>')
            zf.writestr(
                f"xl/worksheets/sheet{pos}.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{''.join(xml_rows)}</sheetData></worksheet>",
            )
            sheet_entries.append(f'<sheet name="{escape(name)}" sheetId="{pos}" r:id="rId{pos}"/>')
            rel_entries.append(
                f'<Relationship Id="rId{pos}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{pos}.xml"/>'
            )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{''.join(sheet_entries)}</sheets></workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{''.join(rel_entries)}</Relationships>",
        )
        if strings:
            items = "".join(f"<si><t>{escape(s)}</t></si>" for s in strings)
            zf.writestr(
                "xl/sharedStrings.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"{items}</sst>",
            )
    return buf.getvalue()
