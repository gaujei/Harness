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
limited in total, a document type declaration (the vehicle for entity expansion) is refused,
and the output stops at the requested length.
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from typing import Callable
from xml.parsers import expat

SUFFIXES = (".docx", ".xlsx", ".xlsm", ".pptx")
MAX_XML_BYTES = 10 * 1024 * 1024  # unpacked, over all the parts read from one file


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

    def names(self) -> list[str]:
        return list(self._members)

    def parse(
        self,
        name: str,
        start: Callable[[str, dict], None],
        end: Callable[[str], None],
        text: Callable[[str], None],
    ) -> None:
        """Feed one XML part to the handlers. Element names come without their namespace."""
        info = self._members[name]
        # The other methods can need a great deal of memory to unpack; Office uses these two.
        if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise ValueError("unsupported compression")
        parser = expat.ParserCreate(namespace_separator=" ")

        def refuse(*_args) -> None:
            raise ValueError("document type declaration")

        parser.StartDoctypeDeclHandler = refuse
        parser.StartElementHandler = lambda tag, attrs: start(tag.rpartition(" ")[2], attrs)
        parser.EndElementHandler = lambda tag: end(tag.rpartition(" ")[2])
        parser.CharacterDataHandler = text
        with self._zip.open(info) as stream:
            while chunk := stream.read(64 * 1024):
                self._budget -= len(chunk)
                if self._budget < 0:
                    raise ValueError("too large unpacked")
                parser.Parse(chunk, False)
        parser.Parse(b"", True)


def _numbered(names: list[str], pattern: str) -> list[str]:
    found = [(int(m.group(1)), n) for n in names if (m := re.fullmatch(pattern, n))]
    return [name for _, name in sorted(found)]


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
    current: list[str] = []
    inside = False

    def start(tag: str, attrs: dict) -> None:
        nonlocal inside
        if tag == "si":
            current.clear()
        elif tag == "t":
            inside = True

    def end(tag: str) -> None:
        nonlocal inside
        if tag == "t":
            inside = False
        elif tag == "si":
            strings.append("".join(current))

    def text(data: str) -> None:
        if inside:
            current.append(data)

    if "xl/sharedStrings.xml" in archive.names():
        archive.parse("xl/sharedStrings.xml", start, end, text)
    return strings


def _sheet_list(archive: _Archive) -> list[tuple[str, str]]:
    """(sheet name, part name), in workbook order."""
    sheets: list[tuple[str, str]] = []
    targets: dict[str, str] = {}

    def sheet(tag: str, attrs: dict) -> None:
        if tag == "sheet":
            relation = next((v for k, v in attrs.items() if k.endswith(" id")), "")
            sheets.append((attrs.get("name", ""), relation))

    def relationship(tag: str, attrs: dict) -> None:
        if tag == "Relationship":
            target = attrs.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else f"xl/{target}"
            targets[attrs.get("Id", "")] = posixpath.normpath(path)

    def ignore(*_args) -> None:
        pass

    archive.parse("xl/workbook.xml", sheet, ignore, ignore)
    archive.parse("xl/_rels/workbook.xml.rels", relationship, ignore, ignore)
    return [(name, targets[rel]) for name, rel in sheets if targets.get(rel) in archive.names()]


def _sheet(archive: _Archive, name: str, strings: list[str], out: _Output) -> None:
    """One line per row: `A1: value`, with the formula after it when there is one."""
    cell: dict[str, str] = {}
    collecting = ""
    row_has_cells = False

    def start(tag: str, attrs: dict) -> None:
        nonlocal collecting
        if tag == "c":
            cell.clear()
            cell.update(ref=attrs.get("r", "?"), type=attrs.get("t", ""), v="", f="", t="")
        elif tag in ("v", "f", "t") and cell:
            collecting = tag

    def end(tag: str) -> None:
        nonlocal collecting, row_has_cells
        if tag == collecting:
            collecting = ""
        elif tag == "c" and cell:
            value = cell["v"] or cell["t"]
            if cell["type"] == "s" and value.isdigit() and int(value) < len(strings):
                value = strings[int(value)]
            formula = f" (={cell['f']})" if cell["f"] else ""
            if value or formula:
                out.add(("\t" if row_has_cells else "") + f"{cell['ref']}: {value}{formula}")
                row_has_cells = True
            cell.clear()
        elif tag == "row" and row_has_cells:
            out.add("\n")
            row_has_cells = False

    def text(data: str) -> None:
        if collecting:
            cell[collecting] += data

    archive.parse(name, start, end, text)


def _extract(archive: _Archive, suffix: str, out: _Output) -> None:
    if suffix == ".docx":
        _paragraphs(archive, "word/document.xml", out)
        for extra in ("word/footnotes.xml", "word/endnotes.xml"):
            if extra in archive.names():
                _paragraphs(archive, extra, out)
    elif suffix == ".pptx":
        slides = _numbered(archive.names(), r"ppt/slides/slide(\d+)\.xml")
        for number, name in enumerate(slides, 1):
            out.add(f"## Slide {number}\n")
            _paragraphs(archive, name, out)
    else:
        strings = _shared_strings(archive)
        for title, name in _sheet_list(archive):
            out.add(f"## Sheet: {title}\n")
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
