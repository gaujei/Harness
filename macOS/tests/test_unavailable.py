"""A missing external item is reported as "not connected", by one recognisable exception (H1 R2/R3)."""

import importlib

import pytest

from harness2.mesh import lmstudio_queue
from harness2.platform import model_manager
from harness2.substrate import codex, opencode
from harness2.unavailable import Unavailable


def test_unavailable_is_a_runtime_error():
    assert issubclass(Unavailable, RuntimeError)


def test_lms_path_can_be_set_by_the_environment(tmp_path, monkeypatch):
    fake = tmp_path / "my-lms"
    fake.write_text('#!/bin/sh\necho \'[{"identifier": "m"}]\'\n', encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("HARNESS2_LMS_BIN", str(fake))
    assert lmstudio_queue.lms_probe()() == [{"identifier": "m"}]


def test_a_missing_lms_command_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS2_LMS_BIN", str(tmp_path / "no-lms"))
    with pytest.raises(Unavailable, match="lms"):
        lmstudio_queue.lms_probe()()


def test_llm_path_can_be_set_by_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS2_LLM_BIN", str(tmp_path / "my-llm"))
    try:
        assert importlib.reload(model_manager).LLM_PATH == tmp_path / "my-llm"
    finally:
        monkeypatch.delenv("HARNESS2_LLM_BIN")
        importlib.reload(model_manager)


def test_a_missing_llm_command_is_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, "LLM_PATH", tmp_path / "no-llm")
    with pytest.raises(Unavailable, match="llm"):
        model_manager._run_llm(["status"])


@pytest.mark.parametrize("missing", ["checkout", "bun"])
def test_opencode_preflight_says_unavailable(tmp_path, monkeypatch, missing):
    checkout = tmp_path / "oc"
    index = checkout / "packages" / "opencode" / "src" / "index.ts"
    if missing != "checkout":
        index.parent.mkdir(parents=True)
        index.write_text("", encoding="utf-8")
    monkeypatch.setattr(opencode, "_OPENCODE_DIR_DEFAULT", checkout)
    monkeypatch.setattr(opencode, "_BUN_DEFAULT", tmp_path / "no-bun")
    with pytest.raises(Unavailable):
        opencode.OpencodeSubstrate().preflight()


def test_codex_preflight_without_settings_is_unavailable(monkeypatch):
    for name in ("HARNESS2_CODEX_BASE_URL", "HARNESS2_CODEX_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(Unavailable):
        codex.CodexSubstrate().preflight()


def test_a_wrong_codex_address_is_a_mistake_not_unavailable(monkeypatch):
    monkeypatch.setenv("HARNESS2_CODEX_BASE_URL", "ftp://x")
    monkeypatch.setenv("HARNESS2_CODEX_API_KEY", "k")
    monkeypatch.setattr(codex, "_CODEX_BASE_URL_DEFAULT", "ftp://x")
    with pytest.raises(RuntimeError) as caught:
        codex.CodexSubstrate().preflight()
    assert not isinstance(caught.value, Unavailable)


@pytest.mark.parametrize("address", ["http://[bad", "http://127.0.0.1:notaport", "http://127.0.0.1:99999"])
def test_an_unreadable_codex_address_is_a_plain_runtime_error(monkeypatch, address):
    monkeypatch.setenv("HARNESS2_CODEX_BASE_URL", address)
    monkeypatch.setenv("HARNESS2_CODEX_API_KEY", "k")
    monkeypatch.setattr(codex, "_CODEX_BASE_URL_DEFAULT", address)
    with pytest.raises(RuntimeError, match="must be an HTTP") as caught:
        codex.CodexSubstrate().preflight()
    assert not isinstance(caught.value, Unavailable)
