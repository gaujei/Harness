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

"""H1 group A: `harness2 check --json` (facts only) and `harness2 uninstall --list` (read only)."""

import json
import os
from pathlib import Path

import pytest

from harness2.cli import check as check_cli
from harness2.cli import uninstall as uninstall_cli
from harness2.platform import deps


# ---- check --json -------------------------------------------------------------------------
def _states(checks):
    return {item["name"]: item["state"] for item in deps.report_json(checks)["checks"]}


def test_state_is_ok_absent_or_failed():
    checks = [
        deps.Check("a", True, "fine"),
        deps.Check("b", False, "no server", missing=True),
        deps.Check("c", False, "exited 1"),
    ]
    assert _states(checks) == {"a": "ok", "b": "absent", "c": "failed"}


def test_the_sandbox_is_never_reported_as_absent(tmp_path):
    check = deps.check_sandbox(str(tmp_path / "no-such-sandbox-exec"))
    assert not check.ok and check.required
    assert deps.report_json([check])["checks"][0]["state"] == "failed"


def test_a_default_opencode_that_is_missing_is_absent_but_a_chosen_one_is_failed(tmp_path, monkeypatch):
    import harness2.config as config

    monkeypatch.delenv("HARNESS2_OPENCODE_BIN", raising=False)
    monkeypatch.setattr(config, "OPENCODE_BIN", "no-such-opencode-xyz")
    assert deps.check_opencode().state == "absent"
    assert deps.check_opencode(str(tmp_path / "chosen")).state == "failed"
    monkeypatch.setenv("HARNESS2_OPENCODE_BIN", str(tmp_path / "chosen"))
    assert deps.check_opencode().state == "failed"


def test_no_lm_studio_server_is_absent(monkeypatch):
    monkeypatch.setattr(deps.lmstudio, "model_states", lambda base, **k: None)
    assert deps.check_lm_studio("http://127.0.0.1:9/v1").state == "absent"


def test_a_wrong_model_id_on_a_running_server_is_failed_not_absent(monkeypatch):
    monkeypatch.setattr(deps.lmstudio, "list_model_ids", lambda base=None, **k: ["real-model"])
    check = deps.check_model("typo-model", "http://127.0.0.1:1/v1")
    assert check.state == "failed"


def test_a_model_check_with_no_server_is_absent(monkeypatch):
    monkeypatch.setattr(deps.lmstudio, "list_model_ids", lambda base=None, **k: [])
    monkeypatch.setattr(deps.lmstudio, "model_states", lambda base, **k: None)
    assert deps.check_model("any-model", "http://127.0.0.1:1/v1").state == "absent"


def test_a_server_with_no_models_and_a_wanted_one_is_failed(monkeypatch):
    monkeypatch.setattr(deps.lmstudio, "list_model_ids", lambda base=None, **k: [])
    monkeypatch.setattr(deps.lmstudio, "model_states", lambda base, **k: {})
    assert deps.check_model("any-model", "http://127.0.0.1:1/v1").state == "failed"


# ---- scrubbing -----------------------------------------------------------------------------
@pytest.fixture
def home_ab(monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path("/Users/ab")))


def test_scrub_replaces_only_the_home_folder(home_ab):
    assert deps.scrub_home("/Users/ab/x and /Users/ab") == "~/x and ~"
    assert deps.scrub_home("cwd=/Users/ab;") == "cwd=~;"


def test_scrub_leaves_other_users_alone(home_ab):
    assert deps.scrub_home("/Users/abc/x") == "/Users/abc/x"
    assert deps.scrub_home("/Users/ab.old/x") == "/Users/ab.old/x"
    assert deps.scrub_home("/Users/ab-2/x") == "/Users/ab-2/x"


def test_scrub_handles_case_and_private_prefix(home_ab):
    assert deps.scrub_home("/users/ab/y") == "~/y"
    assert deps.scrub_home("/private/Users/ab/z") == "~/z"


def test_scrub_does_nothing_when_home_is_the_root(monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path("/")))
    assert deps.scrub_home("/usr/bin/x") == "/usr/bin/x"


# ---- connection addresses -------------------------------------------------------------------
def test_address_shows_local_hosts_and_hides_credentials_and_remote_hosts():
    assert deps.safe_url("http://127.0.0.1:1234/v1") == "http://127.0.0.1:1234/v1"
    assert deps.safe_url("http://user:tok@127.0.0.1:1234/v1?x=1") == "http://127.0.0.1:1234/v1"
    assert deps.safe_url("https://secret-host.example:8443/v1") == "https://<remote host>:8443/v1"
    assert deps.safe_url("not a url") == "<unreadable address>"


def test_lm_studio_detail_never_carries_credentials(monkeypatch):
    monkeypatch.setattr(deps.lmstudio, "model_states", lambda base, **k: None)
    check = deps.check_lm_studio("http://bob:hunter2@lmbox.local:1234/v1")
    assert "hunter2" not in check.detail and "bob" not in check.detail and "lmbox" not in check.detail


def test_json_has_the_documented_shape():
    doc = deps.report_json([deps.Check("a", True, "fine", required=False)])
    assert doc == {
        "schema_version": "1",
        "module_id": "harness2",
        "checks": [{"name": "a", "state": "ok", "required": False, "detail": "fine"}],
    }


def test_home_folder_never_appears_in_the_json():
    home = str(Path.home())
    doc = deps.report_json([deps.Check("a", False, f"not found: {home}/bin/x ({home})", missing=True)])
    text = json.dumps(doc)
    assert home not in text and "~/bin/x" in text


def test_json_flag_prints_only_json_and_keeps_the_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(
        deps,
        "local_checks",
        lambda **kw: [deps.Check("a", True, "fine"), deps.Check("b", False, "gone", missing=True)],
    )
    code = check_cli.main(["--bench", "demo", "--json"])
    out = capsys.readouterr().out
    assert code == 1  # a required check is not ok, exactly as without --json
    assert json.loads(out)["checks"][1]["state"] == "absent"


def test_optional_absence_does_not_fail_the_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(
        deps, "local_checks", lambda **kw: [deps.Check("x", False, "gone", required=False, missing=True)]
    )
    assert check_cli.main(["--bench", "demo", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["checks"][0]["state"] == "absent"


def test_plain_check_output_is_unchanged(monkeypatch, capsys):
    monkeypatch.setattr(deps, "local_checks", lambda **kw: [deps.Check("a", True, "fine")])
    assert check_cli.main(["--bench", "demo"]) == 0
    assert "== local dependencies ==" in capsys.readouterr().out


# ---- uninstall --list ---------------------------------------------------------------------
@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".local" / "share" / "harness2" / "runs").mkdir(parents=True)
    (home / ".local" / "share" / "harness2" / "runs" / "a.json").write_text("12345", encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    (scratch / "harness2-harvest-abc").mkdir()
    (scratch / "harness2-harvest-abc" / "x").write_text("xx", encoding="utf-8")
    (scratch / "adapt-cx-root-zzz").mkdir()
    (scratch / "unrelated").mkdir()
    monkeypatch.setattr(uninstall_cli.tempfile, "gettempdir", lambda: str(scratch))
    return home


def test_requires_the_list_flag(fake_home, capsys):
    assert uninstall_cli.main([]) == 2
    assert "--list" in capsys.readouterr().err


def test_lists_default_folders_and_temporary_leftovers(fake_home, capsys):
    assert uninstall_cli.main(["--list"]) == 0
    out = capsys.readouterr().out
    assert "~/.local/share/harness2/runs" in out and "5 bytes" in out
    assert "harness2-harvest-*" in out and "1 folder(s), 2 bytes" in out
    assert "adapt-cx-root-*" in out
    assert "unrelated" not in out and "abc" not in out
    assert "nothing was deleted" in out
    assert str(fake_home) not in out


def test_lists_nothing_destructive(fake_home):
    before = sorted(p.relative_to(fake_home.parent) for p in fake_home.parent.rglob("*"))
    uninstall_cli.main(["--list"])
    assert before == sorted(p.relative_to(fake_home.parent) for p in fake_home.parent.rglob("*"))


def test_symlinks_are_not_followed(fake_home, tmp_path, capsys):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "big").write_text("x" * 1000, encoding="utf-8")
    os.symlink(outside, fake_home / ".local" / "share" / "harness2" / "runs" / "link")
    uninstall_cli.main(["--list"])
    out = capsys.readouterr().out
    assert "1005 bytes" not in out and "outside" not in out


def test_absent_folders_are_reported_as_absent(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "nohome"))
    monkeypatch.setattr(uninstall_cli.tempfile, "gettempdir", lambda: str(tmp_path / "notmp"))
    assert uninstall_cli.main(["--list"]) == 0
    assert "absent" in capsys.readouterr().out


def test_unreadable_subfolders_mark_the_size_as_incomplete(fake_home, capsys):
    locked = fake_home / ".local" / "share" / "harness2" / "runs" / "locked"
    locked.mkdir()
    (locked / "f").write_text("data", encoding="utf-8")
    locked.chmod(0)
    try:
        uninstall_cli.main(["--list"])
    finally:
        locked.chmod(0o700)
    assert "bytes (incomplete)" in capsys.readouterr().out


def test_hard_links_are_counted_once(fake_home, capsys):
    runs = fake_home / ".local" / "share" / "harness2" / "runs"
    os.link(runs / "a.json", runs / "b.json")
    uninstall_cli.main(["--list"])
    assert "5 bytes" in capsys.readouterr().out


def test_the_entry_budget_is_shared_by_all_folders(fake_home, monkeypatch, capsys):
    monkeypatch.setattr(uninstall_cli, "_MAX_ENTRIES", 2)
    scratch = Path(uninstall_cli.tempfile.gettempdir())
    for n in range(3):
        d = scratch / f"adapt-oc-{n}"
        d.mkdir()
        (d / "f").write_text("x", encoding="utf-8")
    uninstall_cli.main(["--list"])
    assert "(incomplete)" in capsys.readouterr().out


def test_folders_of_other_owners_are_not_listed(fake_home, monkeypatch, capsys):
    monkeypatch.setattr(uninstall_cli.os, "getuid", lambda: os.stat(uninstall_cli.tempfile.gettempdir()).st_uid + 1)
    uninstall_cli.main(["--list"])
    assert "harness2-harvest-*" not in capsys.readouterr().out


def test_an_unreadable_temporary_folder_does_not_crash(fake_home, monkeypatch, capsys):
    monkeypatch.setattr(uninstall_cli.tempfile, "gettempdir", lambda: str(fake_home / "no-such"))
    assert uninstall_cli.main(["--list"]) == 0


def test_uninstall_is_reachable_through_the_main_command(fake_home, capsys):
    from harness2 import cli

    assert cli.main(["uninstall", "--list"]) == 0
    assert "nothing was deleted" in capsys.readouterr().out
    assert cli.main(["uninstall"]) == 2


def test_the_home_is_scrubbed_in_uninstall_lines_too(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: Path("/Users/ab")))
    assert uninstall_cli._show(Path("/Users/abc/x")) == "/Users/abc/x"
    assert uninstall_cli._show(Path("/Users/ab/x")) == "~/x"
