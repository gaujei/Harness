"""WIN-SYNC-05c: read-only preflight. Nothing here starts a process or touches the network."""

from __future__ import annotations

from pathlib import Path

from harness2.cli import preflight


def _touch(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x", encoding="utf-8")
    return p


def _all_present(tmp_path: Path):
    bun = _touch(tmp_path / "bun.exe")
    oc = tmp_path / "oc"
    _touch(oc / "packages" / "opencode" / "src" / "index.ts")
    lms = _touch(tmp_path / "lms.exe")
    ollama = _touch(tmp_path / "ollama.exe")
    return dict(bun=bun, opencode_dir=oc, lms=lms, ollama=ollama, which=lambda n: "C:/c/claude.cmd")


def test_all_present_is_ready(tmp_path):
    text, code = preflight.report(preflight.collect(**_all_present(tmp_path)))
    assert code == 0
    assert "RESULT: READY" in text
    assert "MISSING" not in text


def test_missing_bun_is_not_ready(tmp_path):
    args = _all_present(tmp_path)
    args["bun"] = tmp_path / "nope" / "bun.exe"
    text, code = preflight.report(preflight.collect(**args))
    assert code == 1
    assert "MISSING  bun" in text
    assert "NOT READY" in text


def test_missing_opencode_checkout_is_not_ready(tmp_path):
    args = _all_present(tmp_path)
    args["opencode_dir"] = tmp_path / "empty"
    _, code = preflight.report(preflight.collect(**args))
    assert code == 1


def test_optional_items_do_not_block(tmp_path):
    args = _all_present(tmp_path)
    args["lms"] = None
    args["ollama"] = None
    args["which"] = lambda n: None
    text, code = preflight.report(preflight.collect(**args))
    assert code == 0
    lines = text.splitlines()
    assert any(l.startswith("absent") and "LM Studio" in l for l in lines)
    assert any(l.startswith("absent") and "claude CLI" in l for l in lines)


def test_main_rejects_arguments(capsys):
    assert preflight.main(["--json"]) == 2
    assert "takes no arguments" in capsys.readouterr().err


def test_collect_uses_configured_defaults_when_unset():
    # No arguments: must build a list from the module defaults without raising or running anything.
    items = preflight.collect()
    labels = [i[0] for i in items]
    assert labels == [
        "bun",
        "OpenCode checkout",
        "LM Studio lms.exe",
        "Ollama ollama.exe",
        "claude CLI",
    ]
