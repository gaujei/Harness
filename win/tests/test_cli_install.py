"""WIN-SYNC-05b: install prerequisite check. Checks only; never runs an installer."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness2.cli import install


def _which_all(name):
    return f"C:/tools/{name}.exe"


def _vswhere(tmp_path: Path) -> Path:
    p = tmp_path / "vswhere.exe"
    p.write_text("x", encoding="utf-8")
    return p


def test_all_present_is_ready(tmp_path):
    items = install.collect(
        which=_which_all,
        vswhere=_vswhere(tmp_path),
        run=lambda cmd: "C:\\VS\\2022\\BuildTools\n",
    )
    text, code = install.report(items)
    assert code == 0
    assert "RESULT: READY" in text
    assert "C:\\VS\\2022\\BuildTools" in text


def test_missing_winget_is_not_ready(tmp_path):
    items = install.collect(
        which=lambda n: None if n == "winget" else _which_all(n),
        vswhere=_vswhere(tmp_path),
        run=lambda cmd: "C:\\VS\n",
    )
    text, code = install.report(items)
    assert code == 1
    assert "MISSING  winget" in text


def test_missing_git_is_not_ready(tmp_path):
    items = install.collect(
        which=lambda n: None if n == "git" else _which_all(n),
        vswhere=_vswhere(tmp_path),
        run=lambda cmd: "C:\\VS\n",
    )
    _, code = install.report(items)
    assert code == 1


def test_no_vswhere_means_build_tools_missing(tmp_path):
    items = install.collect(
        which=_which_all,
        vswhere=tmp_path / "absent" / "vswhere.exe",
        run=lambda cmd: "should not run",
    )
    text, code = install.report(items)
    assert code == 1
    assert "vswhere not found" in text
    assert "winget install Microsoft.VisualStudio.2022.BuildTools" in text


def test_vswhere_reports_no_toolchain(tmp_path):
    items = install.collect(
        which=_which_all,
        vswhere=_vswhere(tmp_path),
        run=lambda cmd: "",
    )
    text, code = install.report(items)
    assert code == 1
    assert "C++ toolchain not found" in text


def test_vswhere_run_error_is_reported_not_raised(tmp_path):
    def boom(cmd):
        raise OSError("cannot start")

    items = install.collect(which=_which_all, vswhere=_vswhere(tmp_path), run=boom)
    text, code = install.report(items)
    assert code == 1
    assert "vswhere failed to run" in text


def test_vswhere_queries_the_vc_component(tmp_path):
    seen = {}

    def capture(cmd):
        seen["cmd"] = cmd
        return "C:\\VS\n"

    install.collect(which=_which_all, vswhere=_vswhere(tmp_path), run=capture)
    assert install.BUILD_TOOLS_COMPONENT in seen["cmd"]
    assert "-latest" in seen["cmd"]


def test_main_rejects_arguments(capsys):
    assert install.main(["--install"]) == 2
    assert "installs nothing" in capsys.readouterr().err
