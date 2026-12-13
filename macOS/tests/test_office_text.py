# Copyright 2026 Harness² macOS Adaptation Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Text from Office deliverables, including hostile ones."""

import io
import time
import zipfile

import pytest

from harness2.benchmarks import jobbench, office_text
from harness2.benchmarks.office_text import office_text as extract

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
A = (
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
)


def _zip(parts: dict, compression=zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, body in parts.items():
            archive.writestr(name, body)
    return buffer.getvalue()


def _docx(body: str) -> bytes:
    return _zip({"word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>"})


def _xlsx() -> bytes:
    rels = "".join(
        f'<Relationship Id="rId{i}" Target="{target}"/>'
        for i, target in ((1, "worksheets/sheet1.xml"), (2, "/xl/worksheets/sheet2.xml"))
    )
    return _zip(
        {
            "xl/workbook.xml": f"<workbook {S} {R}><sheets>"
            '<sheet name="Totals" r:id="rId1"/><sheet name="Notes" r:id="rId2"/>'
            "</sheets></workbook>",
            "xl/_rels/workbook.xml.rels": f"<Relationships>{rels}</Relationships>",
            "xl/sharedStrings.xml": f"<sst {S}><si><t>Revenue</t></si>"
            "<si><r><t>Net </t></r><r><t>income</t></r></si></sst>",
            "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData>"
            '<row><c r="A1" t="s"><v>0</v></c><c r="B1"><v>42</v></c></row>'
            '<row><c r="A2" t="s"><v>1</v></c><c r="B2"><f>B1*2</f><v>84</v></c></row>'
            '<row><c r="A3"/></row></sheetData></worksheet>',
            "xl/worksheets/sheet2.xml": f"<worksheet {S}><sheetData><row>"
            '<c r="A1" t="inlineStr"><is><t>checked</t></is></c></row></sheetData></worksheet>',
        }
    )


def test_word_paragraphs_and_tables():
    body = (
        "<w:p><w:r><w:t>Quarterly </w:t></w:r><w:r><w:t>report</w:t></w:r></w:p>"
        "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>North</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
    )
    assert extract(_docx(body), ".docx", 1000) == ("Quarterly report\nNorth\n\t", False)


def test_excel_values_formulas_and_sheet_names():
    text, truncated = extract(_xlsx(), ".xlsx", 1000)
    assert text == (
        "## Sheet: Totals\nA1: Revenue\tB1: 42\nA2: Net income\tB2: 84 (=B1*2)\n"
        "## Sheet: Notes\nA1: checked\n"
    )
    assert not truncated


def _pptx(order) -> bytes:
    """A presentation showing slide1.xml, slide2.xml, ... in `order`."""
    ids = "".join(f'<p:sldId id="{255 + n}" r:id="rId{n}"/>' for n in order)
    rels = "".join(f'<Relationship Id="rId{n}" Target="slides/slide{n}.xml"/>' for n in order)
    parts = {
        f"ppt/slides/slide{n}.xml": f"<p:sld {A}><a:p><a:r><a:t>file {n}</a:t></a:r></a:p></p:sld>"
        for n in order
    }
    return _zip(
        {
            "ppt/presentation.xml": f"<p:presentation {A} {R}><p:sldIdLst>{ids}</p:sldIdLst>"
            "</p:presentation>",
            "ppt/_rels/presentation.xml.rels": f"<Relationships>{rels}</Relationships>",
            **parts,
        }
    )


def test_powerpoint_slides_in_the_order_the_presentation_gives():
    assert extract(_pptx((3, 1, 2)), ".pptx", 1000)[0] == (
        "## Slide 1\nfile 3\n## Slide 2\nfile 1\n## Slide 3\nfile 2\n"
    )


def _workbook(sheets: str, rels: str, parts: dict) -> bytes:
    return _zip(
        {
            "xl/workbook.xml": f"<workbook {S} {R}><sheets>{sheets}</sheets></workbook>",
            "xl/_rels/workbook.xml.rels": f"<Relationships>{rels}</Relationships>",
            **parts,
        }
    )


def test_too_many_sheets_are_refused_quickly():
    sheets = '<sheet name="s" r:id="rId1"/>' * 50_000
    padding = {f"x{i}": "" for i in range(20_000)}  # each sheet used to scan all of these
    data = _workbook(sheets, "", padding)
    started = time.monotonic()
    with pytest.raises(ValueError, match="too many"):
        extract(data, ".xlsx", 1000)
    assert time.monotonic() - started < 5


def test_a_sheet_listed_twice_is_read_once():
    sheet = f'<worksheet {S}><sheetData><row><c r="A1"><v>7</v></c></row></sheetData></worksheet>'
    data = _workbook(
        '<sheet name="a" r:id="rId1"/><sheet name="b" r:id="rId1"/>',
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>',
        {"xl/worksheets/sheet1.xml": sheet},
    )
    assert extract(data, ".xlsx", 1000)[0] == "## Sheet: a\nA1: 7\n"


@pytest.mark.parametrize("kind", ["v", "f"])
def test_a_cell_sent_one_character_at_a_time_is_read_quickly(kind):
    body = "&#49;" * 1_000_000  # each reference reaches the parser's handler on its own
    sheet = (
        f'<worksheet {S}><sheetData><row><c r="A1" t="s"><{kind}>{body}</{kind}></c></row>'
        "</sheetData></worksheet>"
    )
    data = _workbook(
        '<sheet name="a" r:id="rId1"/>',
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>',
        {"xl/worksheets/sheet1.xml": sheet},
    )
    started = time.monotonic()
    text, truncated = extract(data, ".xlsx", 1000)
    assert time.monotonic() - started < 5
    assert (len(text), truncated) == (1000, True)


def test_output_stops_at_the_limit():
    data = _docx("<w:p><w:r><w:t>" + "x" * 5000 + "</w:t></w:r></w:p>")
    text, truncated = extract(data, ".docx", 100)
    assert (len(text), truncated) == (100, True)


def test_a_small_file_that_unpacks_huge_is_refused(monkeypatch):
    monkeypatch.setattr(office_text, "MAX_XML_BYTES", 100_000)
    data = _docx("<w:r/>" * 100_000)  # produces no text, so the output limit never stops it
    assert len(data) < 10_000
    with pytest.raises(ValueError, match="too large"):
        extract(data, ".docx", 1000)


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_entity_declarations_are_refused(encoding):
    xml = (
        f'<?xml version="1.0" encoding="{encoding}"?>'
        '<!DOCTYPE d [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        f"<w:document {W}><w:t>&b;</w:t></w:document>"
    )
    with pytest.raises(ValueError, match="document type"):
        extract(_zip({"word/document.xml": xml.encode(encoding)}), ".docx", 1000)


@pytest.mark.parametrize(
    "data",
    [
        b"not a zip",
        _zip({"other.xml": "<a/>"}),
        _zip({"word/document.xml": "<unclosed>"}),
        _zip({"word/document.xml": "<a/>"}, zipfile.ZIP_BZIP2),
        _docx("<w:p/>")[:60],
    ],
    ids=["not-zip", "wrong-parts", "bad-xml", "bzip2", "cut-off"],
)
def test_broken_files_raise_value_error(data):
    with pytest.raises(ValueError):
        extract(data, ".docx", 1000)


def _one_sheet(cells: str, shared: str = "") -> bytes:
    parts = {
        "xl/worksheets/sheet1.xml": f"<worksheet {S}><sheetData><row>{cells}</row>"
        "</sheetData></worksheet>"
    }
    if shared:
        parts["xl/sharedStrings.xml"] = f"<sst {S}>{shared}</sst>"
    return _workbook(
        '<sheet name="a" r:id="rId1"/>',
        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>',
        parts,
    )


@pytest.mark.parametrize("tag", ["v", "f", "t"])
def test_an_element_repeated_in_one_cell_is_read_quickly(tag):
    data = _one_sheet('<c r="A1">' + f"<{tag}>x</{tag}>" * 800_000 + "</c>")
    started = time.monotonic()
    text, truncated = extract(data, ".xlsx", 1000)
    assert time.monotonic() - started < 3
    assert (len(text), truncated) == (1000, True)


def test_nested_shared_strings_are_joined_once():
    nested = "<si>" * 20_000 + "<t>" + "y" * 1_000_000 + "</t>" + "</si>" * 20_000
    data = _one_sheet('<c r="A1" t="s"><v>0</v></c>', nested)
    started = time.monotonic()
    text, _ = extract(data, ".xlsx", 1000)
    assert time.monotonic() - started < 3
    assert text.startswith("## Sheet: a\nA1: yyy")


def test_a_long_namespace_name_is_not_copied_for_every_element():
    xml = '<a xmlns="' + "u" * 1_000_000 + '">' + "<b/>" * 100_000 + "</a>"
    started = time.monotonic()
    assert extract(_zip({"word/document.xml": xml}), ".docx", 1000) == ("", False)
    assert time.monotonic() - started < 3


def test_other_namespace_prefixes_are_understood():
    data = _zip(
        {
            "word/document.xml": '<x:document xmlns:x="urn:w"><x:p><x:t>hello</x:t></x:p>'
            "</x:document>"
        }
    )
    assert extract(data, ".docx", 1000) == ("hello\n", False)


def test_deliverables_show_office_text_and_describe_what_cannot_be_read(tmp_path, monkeypatch):
    folder = tmp_path / "work" / "deliverable"
    folder.mkdir(parents=True)
    (folder / "book.XLSX").write_bytes(_xlsx())
    (folder / "broken.docx").write_bytes(b"nonsense")
    (folder / "scan.pdf").write_bytes(b"%PDF\0\0")
    adapter = jobbench.JobBenchAdapter(tmp_path, runs_root=tmp_path / "runs")
    files = adapter.deliverable_files(tmp_path)
    assert "B2: 84 (=B1*2)" in files["book.XLSX"]
    assert files["broken.docx"] == "(unreadable .docx file, 8 bytes)"
    assert files["scan.pdf"] == "(binary file, 6 bytes)"
    monkeypatch.setattr(jobbench, "OFFICE_MAX_BYTES", 100)
    assert adapter.deliverable_files(tmp_path)["book.XLSX"].startswith("(file too large")


C = 'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"'
BARS = '<conditionalFormatting sqref="D5:D21"><cfRule type="dataBar"/></conditionalFormatting>'
CELLS = '<sheetData><row r="5"><c r="D5"><v>1</v></c></row>'
CELLS += '<row r="6"><c r="D6"><v>2</v></c><c r="D7" s="1"/></row></sheetData>'
CHART = f'<c:chart {C} r:id="rId1"/>'
PLACED = f"<wsDr {R}><twoCellAnchor>{CHART}</twoCellAnchor></wsDr>"
MANIFEST = (
    '<Types><Override PartName="/xl/workbook.xml" ContentType="application/'
    'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>'
)
SERIES = (
    "<c:ser><c:val><c:numRef><c:f>Dashboard!$D$5:$D$6</c:f></c:numRef></c:val></c:ser>"
)


def _rel(target: str) -> str:
    return f'<Relationships><Relationship Id="rId1" Target="{target}"/></Relationships>'


def _visual_parts(
    sheet_name="Dashboard", cells=CELLS, rules="", placed=True, drawing=PLACED, series=SERIES
) -> dict:
    reference = '<drawing r:id="rId1"/>' if placed else ""
    return {
        "[Content_Types].xml": MANIFEST,
        "xl/workbook.xml": f"<workbook {S} {R}><sheets>"
        f'<sheet name="{sheet_name}" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": _rel("worksheets/sheet1.xml"),
        "xl/worksheets/sheet1.xml": f"<worksheet {S} {R}>{cells}{rules}{reference}</worksheet>",
        "xl/worksheets/_rels/sheet1.xml.rels": _rel("../drawings/drawing1.xml"),
        "xl/drawings/drawing1.xml": drawing,
        "xl/drawings/_rels/drawing1.xml.rels": _rel("/xl/charts/chart1.xml"),
        "xl/charts/chart1.xml": f"<c:chartSpace {C}><c:title><c:t>Returns</c:t></c:title>"
        f"<c:barChart>{series}</c:barChart></c:chartSpace>",
    }


def _visuals(**kwargs) -> str:
    return office_text.workbook_visuals(_zip(_visual_parts(**kwargs)))


def test_workbook_visuals_names_charts_and_conditional_formats():
    found = _visuals(rules=BARS)
    assert "## Sheet: 'Dashboard'" in found
    assert "conditional format 'dataBar' on 'D5:D21' (cells with content there: 2)" in found
    assert "chart (barChart), titles 'Returns', data 'Dashboard!$D$5:$D$6'" in found


@pytest.mark.parametrize(
    "kwargs",
    [
        {"placed": False},  # the sheet does not use its drawing
        {"drawing": "<wsDr/>"},  # the drawing places nothing
        {"drawing": f"<wsDr {R}>{CHART}</wsDr>"},  # the chart is in no anchor
        {"series": ""},  # a chart with no data
    ],
)
def test_workbook_visuals_leaves_out_charts_nobody_would_see(kwargs):
    assert _visuals(**kwargs) == ""


def test_workbook_visuals_leaves_out_formats_on_empty_cells():
    assert _visuals(cells="<sheetData/>", rules=BARS, placed=False) == ""


def test_workbook_without_visuals_gives_nothing():
    assert _visuals(placed=False) == ""


def test_workbook_visuals_ignores_blank_cells():
    blank = '<sheetData><row r="5"><c r="D5" t="str"><v> </v></c></row></sheetData>'
    assert _visuals(cells=blank, rules=BARS, placed=False) == ""


@pytest.mark.parametrize("manifest", [None, "<Types/>"])
def test_workbook_visuals_needs_an_excel_package(manifest):
    parts = _visual_parts()
    del parts["[Content_Types].xml"]
    if manifest:
        parts["[Content_Types].xml"] = manifest
    with pytest.raises(ValueError):
        office_text.workbook_visuals(_zip(parts))


def test_workbook_visuals_keeps_solver_names_on_one_line_and_is_bounded(monkeypatch):
    monkeypatch.setattr(office_text, "MAX_VISUAL_RULES", 5000)
    found = _visuals(sheet_name="a&#10;- chart (barChart)", rules=BARS * 5000, placed=False)
    assert found.startswith("## Sheet: 'a\\n- chart (barChart)'\n")
    assert found.endswith("(truncated)\n")
    assert len(found) <= office_text.MAX_VISUAL_CHARS + 20


def test_workbook_visuals_share_one_allowance():
    data = _zip(_visual_parts())
    allowance = office_text.Allowance(2000)
    assert office_text.workbook_visuals(data, allowance)
    with pytest.raises(ValueError):
        for _ in range(5):
            office_text.workbook_visuals(data, allowance)


@pytest.mark.parametrize("data", [b"not a zip", _zip({"xl/workbook.xml": "<!DOCTYPE a><a/>"})])
def test_workbook_visuals_refuses_unreadable_files(data):
    with pytest.raises(ValueError):
        office_text.workbook_visuals(data)
