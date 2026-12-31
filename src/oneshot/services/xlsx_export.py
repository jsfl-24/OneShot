"""Write the single worksheet used by the approved-shot workbook."""

import re
from collections.abc import Iterable
from io import BytesIO
from xml.etree.ElementTree import Element, SubElement, tostring
from zipfile import ZIP_DEFLATED, ZipFile

_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def _relations(*targets: tuple[str, str]) -> str:
    entries = "".join(
        f'<Relationship Id="rId{index}" Type="{_REL}/{kind}" Target="{path}"/>'
        for index, (kind, path) in enumerate(targets, 1)
    )
    return f'<Relationships xmlns="{_PACKAGE_REL}">{entries}</Relationships>'


_PARTS = {
    "xl/workbook.xml": (
        f'<workbook xmlns="{_MAIN}" xmlns:r="{_REL}">'
        '<bookViews><workbookView/></bookViews>'
        '<sheets><sheet name="Approved shots" sheetId="1" r:id="rId1"/></sheets></workbook>'
    ),
    "xl/styles.xml": (
        f'<styleSheet xmlns="{_MAIN}">'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border/></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
        '<alignment wrapText="1" vertical="top"/></xf></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'
    ),
    "_rels/.rels": _relations(("officeDocument", "xl/workbook.xml")),
    "xl/_rels/workbook.xml.rels": _relations(
        ("worksheet", "worksheets/sheet1.xml"), ("styles", "styles.xml"),
    ),
}
_CONTENT_TYPES = (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    + "".join(
        f'<Override PartName="/{path}" ContentType="application/vnd.openxmlformats-officedocument.{kind}+xml"/>'
        for path, kind in (
            ("xl/workbook.xml", "spreadsheetml.sheet.main"),
            ("xl/styles.xml", "spreadsheetml.styles"),
            ("xl/worksheets/sheet1.xml", "spreadsheetml.worksheet"),
        )
    )
    + "</Types>"
)
_ESCAPE = re.compile(r"_(?=x[0-9a-fA-F]{4}_)|[\x00-\x08\x0b-\x0d\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _inline_text(value: str) -> str:
    # SpreadsheetML reserves these sequences and XML cannot store control characters directly.
    return _ESCAPE.sub(lambda match: f"_x{ord(match[0]):04X}_", value[:32767])


def shot_workbook(columns: tuple[str, ...], rows: Iterable[tuple[str | int | None, ...]]) -> bytes:
    sheet = Element("worksheet", xmlns=_MAIN)
    view = SubElement(SubElement(sheet, "sheetViews"), "sheetView", workbookViewId="0")
    SubElement(view, "pane", ySplit="1", topLeftCell="A2", activePane="bottomLeft", state="frozen")
    SubElement(sheet, "sheetFormatPr", defaultRowHeight="15")
    cols = SubElement(sheet, "cols")
    for first, last, width in ((1, 12, 20), (13, len(columns), 42)):
        SubElement(cols, "col", min=str(first), max=str(last), width=str(width), customWidth="1")
    data = SubElement(sheet, "sheetData")
    last_row = 1

    def write_row(number: int, cells: tuple[str | int | None, ...]):
        row = SubElement(data, "row", r=str(number))
        for index, value in enumerate(cells):
            cell = SubElement(row, "c", r=f"{chr(ord('A') + index)}{number}")
            if number == 1 or index >= 12:
                cell.set("s", "1" if number == 1 else "2")
            if isinstance(value, int):
                SubElement(cell, "v").text = str(value)
            elif value is not None:
                cell.set("t", "inlineStr")
                SubElement(SubElement(cell, "is"), "t", {"xml:space": "preserve"}).text = _inline_text(value)

    write_row(1, columns)
    for last_row, cells in enumerate(rows, start=2):
        write_row(last_row, cells)
    SubElement(sheet, "autoFilter", ref=f"A1:{chr(ord('A') + len(columns) - 1)}{last_row}")
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as workbook:
        for path, content in _PARTS.items():
            workbook.writestr(path, content)
        workbook.writestr("[Content_Types].xml", _CONTENT_TYPES)
        workbook.writestr("xl/worksheets/sheet1.xml", tostring(sheet, encoding="utf-8"))
    return output.getvalue()
