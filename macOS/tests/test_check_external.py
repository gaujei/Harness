"""`harness2 check` covers every external item; an absent one never fails the run (H1 R1)."""

from pathlib import Path

import pytest

from harness2.platform import deps

NAMES = ["bun", "opencode-source", "codex", "lms", "llm"]
VARS = [
    "HARNESS2_BUN_PATH", "HARNESS2_OPENCODE_DIR", "HARNESS2_CODEX_DIST", "HARNESS2_CODEX_BASE_URL",
    "HARNESS2_CODEX_API_KEY", "HARNESS2_LMS_BIN", "HARNESS2_LLM_BIN",
]


@pytest.fixture
def bare(tmp_path, monkeypatch):
    """A machine with none of the external items: an empty home and no settings."""
    for name in VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    return monkeypatch


def _by_name(checks):
    return {c.name: c for c in checks}


def test_every_item_is_absent_and_optional_on_a_bare_machine(bare):
    checks = _by_name(deps.external_checks())
    assert sorted(checks) == sorted(NAMES)
    for c in checks.values():
        assert (c.state, c.required) == ("absent", False), c
        assert c.detail
    assert deps.exit_code(list(checks.values())) == 0


def test_local_checks_includes_them(bare):
    assert set(NAMES) <= set(_by_name(deps.local_checks()))


def _program(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def test_items_at_their_usual_places_are_ok(bare, tmp_path):
    _program(tmp_path / ".bun" / "bin" / "bun")
    _program(tmp_path / ".lmstudio" / "bin" / "lms")
    _program(tmp_path / ".local" / "bin" / "llm")
    _program(tmp_path / "workspaces" / "opencode" / "packages" / "opencode" / "src" / "index.ts")
    _program(tmp_path / ".local" / "share" / "codex-dist" / "codex")
    bare.setenv("HARNESS2_CODEX_BASE_URL", "http://127.0.0.1:9/v1")
    bare.setenv("HARNESS2_CODEX_API_KEY", "not-a-real-key")
    assert {c.state for c in deps.external_checks()} == {"ok"}


@pytest.mark.parametrize("variable,name", [
    ("HARNESS2_BUN_PATH", "bun"), ("HARNESS2_OPENCODE_DIR", "opencode-source"),
    ("HARNESS2_CODEX_DIST", "codex"), ("HARNESS2_LMS_BIN", "lms"), ("HARNESS2_LLM_BIN", "llm"),
])
def test_a_place_the_owner_named_that_is_not_there_is_failed_but_not_fatal(bare, tmp_path, variable, name):
    bare.setenv(variable, str(tmp_path / "nowhere"))
    c = _by_name(deps.external_checks())[name]
    assert (c.state, c.required) == ("failed", False)


def test_codex_detail_never_shows_the_key_or_a_remote_host(bare):
    bare.setenv("HARNESS2_CODEX_BASE_URL", "https://user:pw@example.invalid/v1?t=secret-q")
    bare.setenv("HARNESS2_CODEX_API_KEY", "secret-key-value")
    detail = _by_name(deps.external_checks())["codex"].detail
    for private in ("secret-key-value", "pw", "example.invalid", "secret-q"):
        assert private not in detail


def test_checking_opens_no_connection(bare, monkeypatch):
    import socket

    def refuse(*a, **k):
        raise AssertionError("a check must not connect")

    monkeypatch.setattr(socket, "create_connection", refuse)
    bare.setenv("HARNESS2_CODEX_BASE_URL", "http://127.0.0.1:9/v1")
    bare.setenv("HARNESS2_CODEX_API_KEY", "k")
    deps.external_checks()
