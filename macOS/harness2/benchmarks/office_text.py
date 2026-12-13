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

"""The text of a .docx, .xlsx or .pptx file, with the standard library only.

Those files are zip archives of XML. The selector compares deliverables as text, so without
this it would see only their size.

The file is written by the solver, so it is treated as hostile: the XML unpacked from it is
limited in total, so is the number of sheets or slides, a document type declaration (the
vehicle for entity expansion) is refused, and the output stops at the requested length. This
runs in the host process, so nothing here may take more than linear time in the input.
"""

from __future__ import annotations

import bisect
import io
import posixpath
import re
import zipfile
from typing import Callable
from xml.parsers import expat

SUFFIXES = (".docx", ".xlsx", ".xlsm", ".pptx")
MAX_XML_BYTES = 10 * 1024 * 1024  # unpacked, over all the parts read from one file
MAX_PAGES = 1000  # sheets of a workbook, slides of a presentation


class _Full(Exception):
    """The output reached its limit."""


class _Output:
    def __init__(self, limit: int) -> None:
        self.parts: list[str] = []
        self.room = limit
        self.truncated = False

    def add(self, text: str) -> None:
        if len(text) > self.room:
            self.parts.append(text[: self.room])
            self.room = 0
            self.truncated = True
            raise _Full
        self.parts.append(text)
        self.room -= len(text)


class Allowance:
    """Unpacked XML that may still be parsed, shared by the files of one job."""

    def __init__(self, left: int) -> None:
        self.left = left


class _Archive:
    def __init__(self, data: bytes, shared: Allowance | None = None) -> None:
        self._zip = zipfile.ZipFile(io.BytesIO(data))
        self._members = {info.filename: info for info in self._zip.infolist()}
        self._budget = MAX_XML_BYTES
        self._shared = shared

    def __contains__(self, name: str) -> bool:
        return name in self._members

    def names(self) -> list[str]:
        return list(self._members)

    def parse(
        self,
        name: str,
        start: Callable[[str, dict], None],
        end: Callable[[str], None],
        text: Callable[[str], None],
    ) -> None:
        """Feed one XML part to the handlers. Element names come without their prefix."""
        info = self._members[name]
        # The other methods can need a great deal of memory to unpack; Office uses these two.
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError("unsupported compression")
        # No namespace processing: it would copy the namespace's full name, which can be
        # megabytes long, for every element that uses it.
        parser = expat.ParserCreate()

        def refuse(*_args) -> None:
            raise ValueError("document type declaration")

        parser.StartDoctypeDeclHandler = refuse
        parser.StartElementHandler = lambda tag, attrs: start(tag.rpartition(":")[2], attrs)
        parser.EndElementHandler = lambda tag: end(tag.rpartition(":")[2])
        parser.CharacterDataHandler = text
        with self._zip.open(info) as stream:
            while chunk := stream.read(64 * 1024):
                self._budget -= len(chunk)
                if self._shared is not None:
                    self._shared.left -= len(chunk)
                if self._budget < 0 or (self._shared is not None and self._shared.left < 0):
                    raise ValueError("too large unpacked")
                parser.Parse(chunk, False)
        parser.Parse(b"", True)


def _paragraphs(archive: _Archive, name: str, out: _Output) -> None:
    """Text of a Word or PowerPoint part: runs joined, one line per paragraph."""
    inside = False

    def start(tag: str, attrs: dict) -> None:
        nonlocal inside
        if tag == "t":
            inside = True
        elif tag == "tab":
            out.add("\t")
        elif tag == "br":
            out.add("\n")

    def end(tag: str) -> None:
        nonlocal inside
        if tag == "t":
            inside = False
        elif tag == "p":
            out.add("\n")
        elif tag == "tc":
            out.add("\t")

    def text(data: str) -> None:
        if inside:
            out.add(data)

    archive.parse(name, start, end, text)


def _shared_strings(archive: _Archive) -> list[str]:
    strings: list[str] = []
    item: list[str] | None = None  # the pieces of the <si> being read
    inside = False

    def start(tag: str, attrs: dict) -> None:
        nonlocal item, inside
        if tag == "si":
            item = []
        elif tag == "t":
            inside = True

    def end(tag: str) -> None:
        nonlocal item, inside
        if tag == "t":
            inside = False
        elif tag == "si" and item is not None:
            strings.append("".join(item))
            item = None  # joined once, however many end tags follow

    def text(data: str) -> None:
        if inside and item is not None:
            item.append(data)

    if "xl/sharedStrings.xml" in archive:
        archive.parse("xl/sharedStrings.xml", start, end, text)
    return strings


def _ordered_parts(
    archive: _Archive, index: str, element: str
) -> list[tuple[dict[str, str], str]]:
    """The parts that `index` lists in `element`s, in its order: (attributes, part name).

    The order and the file behind each entry come from the index and its relationships; the
    numbers in the part names say nothing once pages have been moved.
    """
    folder, _, file = index.rpartition("/")
    entries: list[tuple[dict[str, str], str]] = []
    targets: dict[str, str] = {}

    def listed(tag: str, attrs: dict) -> None:
        if tag == element:
            if len(entries) >= MAX_PAGES:
                raise ValueError("too many pages")
            # The relationship id is the prefixed `id` (usually `r:id`); a plain `id` may
            # sit beside it.
            relation = next(
                (v for k, v in attrs.items() if k.endswith(":id") and k != "xmlns:id"), ""
            )
            entries.append((attrs, relation))

    def relationship(tag: str, attrs: dict) -> None:
        if tag == "Relationship":
            target = attrs.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else f"{folder}/{target}"
            targets[attrs.get("Id", "")] = posixpath.normpath(path)

    def ignore(*_args) -> None:
        pass

    archive.parse(index, listed, ignore, ignore)
    archive.parse(f"{folder}/_rels/{file}.rels", relationship, ignore, ignore)
    found: list[tuple[dict[str, str], str]] = []
    seen: set[str] = set()
    for attrs, relation in entries:
        part = targets.get(relation, "")
        if part in archive and part not in seen:  # each part is read once
            seen.add(part)
            found.append((attrs, part))
    return found


def _sheet(archive: _Archive, name: str, strings: list[str], out: _Output) -> None:
    """One line per row: `A1: value`, with the formula after it when there is one."""
    attributes: dict[str, str] = {}
    # The pieces of the <c> being read, by child element. Text can arrive one character at a
    # time and an element can repeat, so they are joined only once, when the cell ends.
    cell: dict[str, list[str]] | None = None
    collecting = ""
    row_has_cells = False

    def start(tag: str, attrs: dict) -> None:
        nonlocal attributes, cell, collecting
        if tag == "c":
            attributes, cell, collecting = attrs, {"v": [], "f": [], "t": []}, ""
        elif cell is not None and tag in cell:
            collecting = tag

    def end(tag: str) -> None:
        nonlocal cell, collecting, row_has_cells
        if tag == collecting:
            collecting = ""
        elif tag == "c" and cell is not None:
            joined = {key: "".join(pieces) for key, pieces in cell.items()}
            cell, collecting = None, ""
            value = joined["v"] or joined["t"]
            # The length first: converting a very long run of digits is itself slow.
            if attributes.get("t") == "s" and len(value) < 10 and value.isdecimal() and (
                int(value) < len(strings)
            ):
                value = strings[int(value)]
            formula = f" (={joined['f']})" if joined["f"] else ""
            if value or formula:
                separator = "\t" if row_has_cells else ""
                out.add(f"{separator}{attributes.get('r', '?')}: {value}{formula}")
                row_has_cells = True
        elif tag == "row" and row_has_cells:
            out.add("\n")
            row_has_cells = False

    def text(data: str) -> None:
        if cell is not None and collecting:
            cell[collecting].append(data)

    archive.parse(name, start, end, text)


def _extract(archive: _Archive, suffix: str, out: _Output) -> None:
    if suffix == ".docx":
        _paragraphs(archive, "word/document.xml", out)
        for extra in ("word/footnotes.xml", "word/endnotes.xml"):
            if extra in archive:
                _paragraphs(archive, extra, out)
    elif suffix == ".pptx":
        slides = _ordered_parts(archive, "ppt/presentation.xml", "sldId")
        for number, (_, name) in enumerate(slides, 1):
            out.add(f"## Slide {number}\n")
            _paragraphs(archive, name, out)
    else:
        strings = _shared_strings(archive)
        for attrs, name in _ordered_parts(archive, "xl/workbook.xml", "sheet"):
            out.add(f"## Sheet: {attrs.get('name', '')}\n")
            _sheet(archive, name, strings, out)


def office_text(data: bytes, suffix: str, max_chars: int) -> tuple[str, bool]:
    """(text, truncated). Raises ValueError when the file cannot be read as that format."""
    suffix = suffix.lower()
    if suffix not in SUFFIXES:
        raise ValueError(f"not an Office format: {suffix!r}")
    out = _Output(max_chars)
    try:
        _extract(_Archive(data), suffix, out)
    except _Full:
        pass
    except Exception as exc:  # a malformed file can fail in many ways; none may end the run
        raise ValueError(f"{type(exc).__name__}: {exc}") from exc
    return "".join(out.parts), out.truncated


# What a text rendering of a workbook leaves out: whether it has charts or coloured cells.
# Only what a reader of the workbook would see is listed: a chart must be placed on a sheet and
# have data, a conditional format must cover a cell that holds something.
MAX_VISUAL_CHARS = 8_000
MAX_VISUAL_RULES = 50  # conditional formats looked at in one workbook
MAX_RULE_RANGES = 20  # cell ranges looked at in one of them
_CHART_KINDS = {
    "areaChart", "area3DChart", "barChart", "bar3DChart", "bubbleChart", "doughnutChart",
    "lineChart", "line3DChart", "ofPieChart", "pieChart", "pie3DChart", "radarChart",
    "scatterChart", "stockChart", "surfaceChart", "surface3DChart",
}
_ANCHORS = {"twoCellAnchor", "oneCellAnchor", "absoluteAnchor"}
_MAIN_TYPES = ("sheet.main+xml", "sheet.macroEnabled.main+xml")
_CELL = re.compile(r"\$?([A-Z]{1,3})\$?([0-9]{1,7})")


def _relation_id(attrs: dict, name: str = "id") -> str:
    """The value of the prefixed `id` or `embed` attribute (usually `r:id`)."""
    return next(
        (v for k, v in attrs.items() if k.endswith(f":{name}") and not k.startswith("xmlns")), ""
    )


def _related(archive: _Archive, part: str) -> dict[str, str]:
    """Relationship id to the part that `part` refers to with it."""
    folder, _, file = part.rpartition("/")
    rels = f"{folder}/_rels/{file}.rels"
    found: dict[str, str] = {}
    if rels not in archive:
        return found

    def start(tag: str, attrs: dict) -> None:
        if tag == "Relationship" and attrs.get("TargetMode") != "External":
            target = attrs.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else f"{folder}/{target}"
            path = posixpath.normpath(path)
            if path in archive and len(found) < MAX_PAGES:
                found[attrs.get("Id", "")] = path

    archive.parse(rels, start, lambda tag: None, lambda data: None)
    return found


def _shown(value: str) -> str:
    """A name chosen by the solver, kept to one short quoted line."""
    return repr(value[:100])


def _cell(ref: str) -> tuple[int, int] | None:
    """(column, row) of an A1 reference."""
    found = _CELL.fullmatch(ref)
    if not found:
        return None
    column = 0
    for letter in found[1]:
        column = column * 26 + ord(letter) - ord("A") + 1
    return column, int(found[2])


def _filled(columns: dict[int, list[int]], sqref: str) -> int:
    """How many of the cells in `columns` (sorted row numbers) lie in the ranges of `sqref`."""
    total = 0
    for area in sqref[:1000].split()[:MAX_RULE_RANGES]:
        first, _, last = area.partition(":")
        a, b = _cell(first), _cell(last or first)
        if a is None or b is None:
            continue
        for column, rows in columns.items():
            if a[0] <= column <= b[0]:
                total += bisect.bisect_right(rows, b[1]) - bisect.bisect_left(rows, a[1])
    return total


def _sheet_visuals(archive: _Archive, name: str) -> tuple[list[tuple[str, str]], str, dict]:
    """(conditional formats as (type, cells), drawing relationship id, filled cells)."""
    rules: list[tuple[str, str]] = []
    columns: dict[int, list[int]] = {}
    cells, drawing, at = "", "", None
    collecting = ""

    def start(tag: str, attrs: dict) -> None:
        nonlocal cells, drawing, at, collecting
        if tag == "c":
            at = _cell(attrs.get("r", ""))
        elif at is not None and tag in ("v", "f", "t"):
            collecting = tag
        elif tag == "conditionalFormatting":
            cells = attrs.get("sqref", "")
        elif tag == "cfRule" and cells and len(rules) < MAX_VISUAL_RULES:
            rules.append((attrs.get("type", "?"), cells))
        elif tag == "drawing":
            drawing = _relation_id(attrs)

    def end(tag: str) -> None:
        nonlocal cells, at, collecting
        if tag == collecting:
            collecting = ""
        elif tag == "c":
            at = None
        elif tag == "conditionalFormatting":
            cells = ""

    def text(data: str) -> None:
        nonlocal at
        if collecting and at is not None and data.strip():
            columns.setdefault(at[0], []).append(at[1])
            at = None  # counted once

    archive.parse(name, start, end, text)
    for rows in columns.values():
        rows.sort()
    return rules, drawing, columns


def _placed(archive: _Archive, drawing: str) -> list[tuple[str, str]]:
    """(kind, part) of the charts and pictures the drawing actually places."""
    used: list[tuple[str, str]] = []
    anchored = 0

    def start(tag: str, attrs: dict) -> None:
        nonlocal anchored
        if tag in _ANCHORS:
            anchored += 1
        elif anchored and len(used) < MAX_PAGES:
            if tag == "chart":
                used.append(("chart", _relation_id(attrs)))
            elif tag == "blip":
                used.append(("picture", _relation_id(attrs, "embed")))

    def end(tag: str) -> None:
        nonlocal anchored
        if tag in _ANCHORS:
            anchored -= 1

    archive.parse(drawing, start, end, lambda data: None)
    targets = _related(archive, drawing)
    return [(kind, targets[r]) for kind, r in used if r in targets]


def _chart(archive: _Archive, name: str) -> str:
    """One line about the chart, "" when it has no series with data."""
    kinds: list[str] = []
    refs: list[str] = []
    titles: list[str] = []  # of the chart and of its axes
    title: list[str] = []
    ref: list[str] = []
    in_title = in_values = series = 0
    collecting = ""

    def start(tag: str, attrs: dict) -> None:
        nonlocal in_title, in_values, collecting
        if tag in _CHART_KINDS and tag not in kinds:
            kinds.append(tag)
        elif tag == "title":
            in_title += 1
        elif tag in ("val", "yVal"):
            in_values += 1
        elif tag == "f" or (tag == "v" and in_values) or (tag == "t" and in_title):
            collecting = tag
            ref.clear()

    def end(tag: str) -> None:
        nonlocal in_title, in_values, collecting
        if tag == "title":
            in_title -= 1
            if title and len(titles) < 4:
                titles.append("".join(title))
            title.clear()
        elif tag in ("val", "yVal"):
            in_values -= 1
        elif tag == collecting:
            if tag == "f" and len(refs) < 12:
                refs.append("".join(ref))
            collecting = ""

    def text(data: str) -> None:
        nonlocal series
        if collecting in ("f", "v") and in_values and data.strip():
            series += 1
        if collecting == "f":
            ref.append(data)
        elif collecting == "t" and sum(map(len, title)) < 100:
            title.append(data[:100])

    archive.parse(name, start, end, text)
    if not kinds or not series:
        return ""
    line = f"chart ({', '.join(kinds)})"
    if titles:
        line += ", titles " + ", ".join(_shown(t) for t in titles)
    if refs:
        line += ", data " + ", ".join(_shown(r) for r in refs)
    return line


def _declares_workbook(archive: _Archive) -> bool:
    """Whether the package's manifest names a workbook, without which Excel opens nothing."""
    found = False

    def start(tag: str, attrs: dict) -> None:
        nonlocal found
        if tag == "Override" and attrs.get("PartName") == "/xl/workbook.xml":
            found = found or attrs.get("ContentType", "").endswith(_MAIN_TYPES)

    if "[Content_Types].xml" in archive:
        archive.parse("[Content_Types].xml", start, lambda tag: None, lambda data: None)
    return found


def workbook_visuals(data: bytes, shared: Allowance | None = None) -> str:
    """The charts, pictures and conditional formats of a workbook, sheet by sheet; "" when it
    has none. Raises ValueError when the file cannot be read, or `shared` runs out."""
    out = _Output(MAX_VISUAL_CHARS)
    rules_left = MAX_VISUAL_RULES
    try:
        archive = _Archive(data, shared)
        if not _declares_workbook(archive):
            raise ValueError("not an Excel package")
        for attrs, sheet in _ordered_parts(archive, "xl/workbook.xml", "sheet"):
            found = _Output(MAX_VISUAL_CHARS)
            try:
                rules, drawing, columns = _sheet_visuals(archive, sheet)
                for kind, cells in rules[:rules_left]:
                    filled = _filled(columns, cells)
                    if filled:
                        found.add(
                            f"- conditional format {_shown(kind)} on {_shown(cells)} "
                            f"(cells with content there: {filled})\n"
                        )
                rules_left -= len(rules[:rules_left])
                target = _related(archive, sheet).get(drawing) if drawing else None
                for kind, part in _placed(archive, target) if target else []:
                    if kind == "picture":
                        found.add("- embedded picture\n")
                    elif line := _chart(archive, part):
                        found.add(f"- {line}\n")
            finally:  # what was found before the limit is still shown
                if found.parts:
                    out.add(f"## Sheet: {_shown(attrs.get('name', ''))}\n" + "".join(found.parts))
    except _Full:
        out.parts.append("\n(truncated)\n")
    except Exception as exc:  # as in office_text
        raise ValueError(f"{type(exc).__name__}: {exc}") from exc
    return "".join(out.parts)
