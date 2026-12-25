"""WIN-SYNC-08 work-order checks A1–A3 (A4 = local model reachability: NOT_RUN here).

A1/positive-control needs real Windows AppContainer; skipped elsewhere.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from harness2.core import sandbox_win as sb

WIN = sys.platform == "win32"
needs_win = pytest.mark.skipif(not WIN, reason="AppContainer is Windows-only")


def test_a2_proxy_variables_removed_any_case():
    env = {
        "HTTP_PROXY": "http://p:1", "https_proxy": "http://p:2", "ALL_PROXY": "socks://x",
        "Path": "C:\\bin", "HARNESS2_X": "1",
    }
    out = sb.scrub_env(env)
    assert "HTTP_PROXY" not in out and "https_proxy" not in out and "ALL_PROXY" not in out
    assert out["Path"] == "C:\\bin" and out["HARNESS2_X"] == "1"


def test_d4_junction_pointing_outside_is_rejected(tmp_path: Path):
    if not WIN:
        pytest.skip("junction test is Windows-only")
    outside = tmp_path / "outside"
    outside.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    link = work / "link"
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip(f"cannot create junction here: {r.stderr.strip()}")
    with pytest.raises(sb.SandboxViolation):
        sb.check_workdir(work)


def test_d4_clean_workdir_passes(tmp_path: Path):
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    sb.check_workdir(tmp_path)  # must not raise


@needs_win
def test_a1_appcontainer_cannot_read_home_file_and_can_launch(tmp_path: Path):
    home = Path(os.environ["USERPROFILE"])
    probe = home / f"harness2_sb_probe_{uuid.uuid4().hex}.txt"
    probe.write_text("probe-secret", encoding="utf-8")
    try:
        # positive control: the sandboxed child actually runs and returns its exit code
        rc, _o, _e = sb.run_sandboxed(["cmd.exe", "/c", "exit", "7"], tmp_path, dict(os.environ), 30)
        assert rc == 7, f"sandboxed child did not run (rc={rc})"
        # A1: reading the home-folder probe must fail inside the AppContainer
        rc, out, _e = sb.run_sandboxed(["cmd.exe", "/c", "type", str(probe)], tmp_path, dict(os.environ), 30)
        assert rc != 0 and "probe-secret" not in out, f"home file readable inside sandbox (rc={rc})"
    finally:
        probe.unlink(missing_ok=True)
