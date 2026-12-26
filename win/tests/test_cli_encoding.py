"""`harness2 --help` must not crash on a legacy code-page console (e.g. cp950, zh-TW Windows)."""

from __future__ import annotations

import io

import pytest

from harness2.cli import main


def test_help_survives_cp950_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = io.BytesIO()
    fake_out = io.TextIOWrapper(raw, encoding="cp950", newline="\n")
    monkeypatch.setattr("sys.stdout", fake_out)
    monkeypatch.setattr("sys.stderr", io.TextIOWrapper(io.BytesIO(), encoding="cp950"))
    rc = main(["--help"])
    fake_out.flush()
    assert rc == 0
    assert b"harness2" in raw.getvalue()
