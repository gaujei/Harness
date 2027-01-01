"""Exercise the sweep CLI with a local stub instead of a model."""
import importlib
import json
from types import SimpleNamespace

import pytest

cli = importlib.import_module("harness2.cli.run_sweep")


@pytest.mark.parametrize("failed", [False, True])
def test_sweep_report_and_coverage(tmp_path, monkeypatch, capsys, failed):
    adapter = SimpleNamespace(spec=SimpleNamespace(runs_root=tmp_path))
    monkeypatch.setattr(cli.C, "build_adapter", lambda *a, **kw: adapter)
    monkeypatch.setattr(cli.C, "build_proposer", lambda *a, **kw: object())
    monkeypatch.setattr(cli, "task_stream", lambda *a, **kw: {"d": ["1"]})  # preflight
    result = {
        "domains": [{"domain": "d", "done": 0 if failed else 2,
                     "failed": int(failed)}],
        "modes": ["agg"],
        "observation_tasks": {"agg": 1},
        "observation_unknown_tasks": {"agg": 1},
    }
    monkeypatch.setattr(cli, "run_sweep", lambda *a, **kw: dict(result))
    assert cli.main(["--bench", "demo", "--output", str(tmp_path)]) == int(failed)
    saved = json.loads((tmp_path / "sweep.json").read_text(encoding="utf-8"))
    assert saved["observation_tasks"] == result["observation_tasks"]
    assert saved["observation_unknown_tasks"] == result["observation_unknown_tasks"]
    assert "Observations agg: 1 known, 1 unknown" in capsys.readouterr().out
