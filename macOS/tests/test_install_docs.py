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

"""The install guide and the packaging README must match the code and the files.

macOS adaptation notes:
    - Reads documents only. Installs nothing, opens no port, runs no subprocess.
"""

import argparse
import re
from pathlib import Path

import pytest

from harness2.cli import _FORWARDED, _LOCAL, main

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "docs" / "安裝說明.md").read_text(encoding="utf-8")
PKG_README = (ROOT / "packaging" / "README.md").read_text(encoding="utf-8")
PYPROJECT = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
COMMANDS = sorted([*_FORWARDED, *_LOCAL])


class _Parsed(Exception):
    """Raised right after argparse accepted the arguments, so nothing runs."""


def _section(title):
    m = re.search(rf"^## \d+\. {title}\n(.*?)(?=^## |\Z)", GUIDE, re.M | re.S)
    assert m, title
    return m.group(1)


def _documented_commands():
    names = []
    for row in re.findall(r"^\| ((?:`[^`]+`(?:、)?)+) \|", _section("使用"), re.M):
        for cell in re.findall(r"`([^`]+)`", row):
            names.append(cell.split()[0])
    return sorted(set(names))


def _harness2_lines():
    for block in re.findall(r"```bash\n(.*?)```", GUIDE, re.S):
        for line in block.splitlines():
            line = line.split("#", 1)[0].strip()
            m = re.search(r"(?:^|/)harness2 (.+)$", line)
            if m and "<" not in line and "--help" not in line:
                yield m.group(1).split()


def test_usage_table_matches_the_real_subcommands_both_ways():
    assert _documented_commands() == COMMANDS


def test_guide_has_the_required_sections():
    for title in ("需求", "使用", "解除安裝", "限制", "疑難排解"):
        assert re.search(rf"^## \d+\. {title}", GUIDE, re.M), title


@pytest.mark.parametrize("argv", list(_harness2_lines()), ids=lambda a: " ".join(a))
def test_every_documented_command_line_is_accepted_by_its_parser(argv, monkeypatch):
    if argv[0] in _LOCAL:
        assert argv[0] in COMMANDS
        return
    real = argparse.ArgumentParser.parse_args

    def parse_then_stop(self, args=None, namespace=None):
        real(self, args, namespace)  # exits with status 2 on a bad flag or a missing argument
        raise _Parsed

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parse_then_stop)
    try:
        main(argv)
    except _Parsed:
        pass


def test_documents_state_the_current_version():
    version = re.search(r'^version = "([^"]+)"', PYPROJECT, re.M).group(1)
    assert f"版本 {version}" in GUIDE
    assert f"版本 {version}" in PKG_README
    assert f"{version}.tar.gz" in PKG_README or f"{version}-" in PKG_README


def test_documents_do_not_claim_a_release_or_a_signature():
    for text in (GUIDE, PKG_README):
        assert "沒有任何正式發布" in text
        for claim in ("已發布", "已簽署", "已公證", "已簽章", "已用 `brew install`", "brew install 試過且"):
            assert claim not in text, claim
    assert "草稿" in PKG_README and "草稿" in GUIDE


def test_referenced_files_exist():
    for rel in re.findall(r"`((?:packaging|docs)/[^`<>]+\.(?:md|rb))`", GUIDE + PKG_README):
        assert (ROOT / rel).is_file(), rel
    for rel in ("README.md", "packaging/harness2.rb"):
        assert (ROOT / rel).is_file(), rel
    assert list((ROOT / "packaging").glob("產物清單-*.md"))


def test_formula_builds_offline_from_the_wheelhouse():
    formula = (ROOT / "packaging" / "harness2.rb").read_text(encoding="utf-8")
    assert "--no-index" in formula and "--find-links" in formula and "wheelhouse" in formula
    assert "packaging, which wheel needs" in formula  # wheel needs the packaging wheel offline


def test_documents_hold_no_local_paths():
    for text in (GUIDE, PKG_README):
        assert not re.search(r"/(?:Users|home)/[A-Za-z0-9_.-]+", text)
