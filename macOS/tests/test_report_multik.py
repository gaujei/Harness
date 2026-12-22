import importlib
import json

import pytest

report = importlib.import_module("harness2.cli.report")


@pytest.mark.parametrize("sweep_k,expected", [(2, True), (3, False)])
def test_multik_scopes_sweep_coverage(tmp_path, monkeypatch, capsys, sweep_k, expected):
    for k in (1, 2):
        ns = report.judge_cli.namespace_dir(tmp_path, k, None, "demo")
        ns.mkdir(parents=True)
        (ns / report.judge_cli.JUDGED).write_text("[]", encoding="utf-8")
    (tmp_path / "sweep.json").write_text(json.dumps({
        "benchmark": "demo", "k": sweep_k, "seed": None, "modes": ["agg"],
        "observation_tasks": {"agg": 1}, "observation_unknown_tasks": {"agg": 2},
    }), encoding="utf-8")
    monkeypatch.setattr(report.report_core, "summarise", lambda *a, **kw: [object()])
    monkeypatch.setattr(report.report_core, "render", lambda *a, **kw: "scores")
    assert report.main(["--bench", "demo", "--k", "1,2", "--modes", "parallel",
                        "--output", str(tmp_path)]) == 0
    for text in [(tmp_path / "report.txt").read_text(encoding="utf-8"), capsys.readouterr().out]:
        assert ("Sweep k=2" in text) == expected
        assert ("Observations agg: 1 known, 2 unknown" in text) == expected
