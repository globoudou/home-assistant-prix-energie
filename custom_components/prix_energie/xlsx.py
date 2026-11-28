"""Minimal XLSX reader (standard library only).

Enough to read the cell values of the CRE open data workbooks: no styles,
formulas are read as their cached values, dates stay Excel serial numbers.
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL_DOC = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_REL_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"

_CELL_REF = re.compile(r"([A-Z]+)(\d+)")
MAX_SHEET_BYTES = 30 * 1024 * 1024

Cell = str | float | None
Sheet = list[list[Cell]]


class XlsxError(Exception):
    """The file is not a readable XLSX workbook."""


def _col_index(letters: str) -> int:
    idx = 0
    for char in letters:
        idx = idx * 26 + (ord(char) - 64)
    return idx - 1


def _text(node: ET.Element) -> str:
    """Concatenate every <t> under a shared/inline string (rich text runs)."""
    return "".join(t.text or "" for t in node.iter(f"{NS_MAIN}t"))


def read_xlsx(raw: bytes) -> dict[str, Sheet]:
    """Return {sheet name: rows of cell values} for every worksheet."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as err:
        raise XlsxError("not an xlsx file") from err

    def read(name: str) -> bytes:
        info = archive.getinfo(name)
        if info.file_size > MAX_SHEET_BYTES:
            raise XlsxError(f"{name} too large")
        return archive.read(name)

    names = set(archive.namelist())
    try:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            root = ET.fromstring(read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.iter(f"{NS_MAIN}si")]

        workbook = ET.fromstring(read("xl/workbook.xml"))
        rels: dict[str, str] = {}
        if "xl/_rels/workbook.xml.rels" in names:
            for rel in ET.fromstring(read("xl/_rels/workbook.xml.rels")).iter(f"{NS_REL_PKG}Relationship"):
                target = rel.get("Target", "")
                target = target.lstrip("/") if target.startswith("/") else posixpath.join("xl", target)
                rels[rel.get("Id", "")] = posixpath.normpath(target)

        sheets: dict[str, Sheet] = {}
        for pos, sheet in enumerate(workbook.iter(f"{NS_MAIN}sheet"), start=1):
            path = rels.get(sheet.get(f"{NS_REL_DOC}id", ""), f"xl/worksheets/sheet{pos}.xml")
            if path not in names:
                continue
            sheets[sheet.get("name", f"Sheet{pos}")] = _read_sheet(read(path), shared)
    except (KeyError, ET.ParseError) as err:
        raise XlsxError(f"malformed xlsx: {err}") from err
    if not sheets:
        raise XlsxError("no worksheet")
    return sheets


def _read_sheet(xml: bytes, shared: list[str]) -> Sheet:
    rows: dict[int, dict[int, Cell]] = {}
    for row in ET.fromstring(xml).iter(f"{NS_MAIN}row"):
        for pos, cell in enumerate(row.iter(f"{NS_MAIN}c")):
            match = _CELL_REF.match(cell.get("r", ""))
            if match:
                col, row_no = _col_index(match.group(1)), int(match.group(2))
            else:  # references are optional: fall back to document order
                col, row_no = pos, int(row.get("r", len(rows) + 1))
            kind = cell.get("t", "n")
            value_node = cell.find(f"{NS_MAIN}v")
            raw = value_node.text if value_node is not None else None
            value: Cell = None
            if kind == "s" and raw is not None:
                value = shared[int(raw)] if int(raw) < len(shared) else None
            elif kind == "inlineStr":
                inline = cell.find(f"{NS_MAIN}is")
                value = _text(inline) if inline is not None else None
            elif kind in ("str", "e", "b") or raw is None:
                value = raw
            else:
                try:
                    value = float(raw)
                except ValueError:
                    value = raw
            if isinstance(value, str):
                value = re.sub(r"\s+", " ", value).strip() or None
            if value is not None:
                rows.setdefault(row_no, {})[col] = value
    result: Sheet = []
    for row_no in sorted(rows):
        cells = rows[row_no]
        result.append([cells.get(i) for i in range(max(cells) + 1)])
    return result
