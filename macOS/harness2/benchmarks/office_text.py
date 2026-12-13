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

import io
import posixpath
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


class _Archive:
    def __init__(self, data: bytes) -> None:
        self._zip = zipfile.ZipFile(io.BytesIO(data))
        self._members = {info.filename: info for info in self._zip.infolist()}
        self._budget = MAX_XML_BYTES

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
                if self._budget < 0:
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
MAX_VISUAL_CHARS = 8_000
_CHART_KINDS = {
    "areaChart", "area3DChart", "barChart", "bar3DChart", "bubbleChart", "doughnutChart",
    "lineChart", "line3DChart", "ofPieChart", "pieChart", "pie3DChart", "radarChart",
    "scatterChart", "stockChart", "surfaceChart", "surface3DChart",
}


def _related(archive: _Archive, part: str) -> list[str]:
    """The parts that `part` refers to through its relationships file."""
    folder, _, file = part.rpartition("/")
    rels = f"{folder}/_rels/{file}.rels"
    if rels not in archive:
        return []
    found: dict[str, None] = {}  # in order, without repeats

    def start(tag: str, attrs: dict) -> None:
        if tag == "Relationship" and attrs.get("TargetMode") != "External":
            target = attrs.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else f"{folder}/{target}"
            path = posixpath.normpath(path)
            if path in archive and len(found) < MAX_PAGES:
                found[path] = None

    archive.parse(rels, start, lambda tag: None, lambda data: None)
    return list(found)


def _shown(value: str) -> str:
    """A name chosen by the solver, kept to one short quoted line."""
    return repr(value[:100])


def _chart(archive: _Archive, name: str) -> str:
    kinds: list[str] = []
    refs: list[str] = []
    titles: list[str] = []  # of the chart and of its axes
    title: list[str] = []
    in_title = 0
    collecting = ""
    ref: list[str] = []

    def start(tag: str, attrs: dict) -> None:
        nonlocal in_title, collecting
        if tag in _CHART_KINDS and tag not in kinds:
            kinds.append(tag)
        elif tag == "title":
            in_title += 1
        elif tag == "f" or (tag == "t" and in_title):
            collecting = tag
            ref.clear()

    def end(tag: str) -> None:
        nonlocal in_title, collecting
        if tag == "title":
            in_title -= 1
            if title and len(titles) < 4:
                titles.append("".join(title))
            title.clear()
        elif tag == collecting:
            if tag == "f" and len(refs) < 12:
                refs.append("".join(ref))
            collecting = ""

    def text(data: str) -> None:
        if collecting == "f":
            ref.append(data)
        elif collecting == "t" and sum(map(len, title)) < 100:
            title.append(data[:100])

    archive.parse(name, start, end, text)
    line = f"chart ({', '.join(kinds) or 'unknown type'})"
    if titles:
        line += ", titles " + ", ".join(_shown(t) for t in titles)
    if refs:
        line += ", data " + ", ".join(_shown(r) for r in refs)
    return line


def _conditional_formats(archive: _Archive, name: str, out: _Output) -> None:
    cells = ""

    def start(tag: str, attrs: dict) -> None:
        nonlocal cells
        if tag == "conditionalFormatting":
            cells = attrs.get("sqref", "")
        elif tag == "cfRule" and cells:
            out.add(f"- conditional format {_shown(attrs.get('type', '?'))} on {_shown(cells)}\n")

    def end(tag: str) -> None:
        nonlocal cells
        if tag == "conditionalFormatting":
            cells = ""

    archive.parse(name, start, end, lambda data: None)


def workbook_visuals(data: bytes) -> str:
    """The charts, pictures and conditional formats of a workbook, sheet by sheet; "" when it
    has none. Raises ValueError when the file cannot be read."""
    out = _Output(MAX_VISUAL_CHARS)
    try:
        archive = _Archive(data)
        for attrs, sheet in _ordered_parts(archive, "xl/workbook.xml", "sheet"):
            found = _Output(MAX_VISUAL_CHARS)
            try:
                _conditional_formats(archive, sheet, found)
                for drawing in _related(archive, sheet):
                    if not drawing.startswith("xl/drawings/"):
                        continue
                    for part in _related(archive, drawing):
                        if part.startswith("xl/charts/"):
                            found.add(f"- {_chart(archive, part)}\n")
                        elif part.startswith("xl/media/"):
                            found.add("- embedded picture\n")
            finally:  # what was found before the limit is still shown
                if found.parts:
                    out.add(f"## Sheet: {_shown(attrs.get('name', ''))}\n" + "".join(found.parts))
    except _Full:
        out.parts.append("\n(truncated)\n")
    except Exception as exc:  # as in office_text
        raise ValueError(f"{type(exc).__name__}: {exc}") from exc
    return "".join(out.parts)
