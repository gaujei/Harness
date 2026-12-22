import importlib
import json

import pytest

report = importlib.import_module("harness2.cli.report")


@pytest.mark.parametrize("sweep", ["valid", "missing", "invalid", "other"])
def test_report_optional_sweep_coverage(tmp_path, monkeypatch, capsys, sweep):
    ns = report.judge_cli.namespace_dir(tmp_path, 1, None, "demo")
    ns.mkdir(parents=True)
    (ns / report.judge_cli.JUDGED).write_text("[]", encoding="utf-8")
    data = {"benchmark": "demo", "k": 1, "seed": None, "modes": ["agg"],
            "observation_tasks": {"agg": 2}, "observation_unknown_tasks": {"agg": 1}}
    states = {"delivered": 2, "not_delivered": 0, "failed": 0, "missing": 1}
    data["observation_counts"] = {"agg": {"baseline": states, "candidates": states}}
    if sweep == "other":
        data["k"] = 2
    if sweep != "missing":
        (tmp_path / "sweep.json").write_text(
            "{bad" if sweep == "invalid" else json.dumps(data), encoding="utf-8"
        )
    monkeypatch.setattr(report.report_core, "summarise", lambda *a, **kw: [object()])
    monkeypatch.setattr(report.report_core, "render", lambda *a, **kw: "scores")
    assert report.main(["--bench", "demo", "--k", "1", "--modes", "parallel",
                        "--output", str(tmp_path)]) == 0
    text = (tmp_path / "report.txt").read_text(encoding="utf-8")
    stdout = capsys.readouterr().out
    assert "scores" in text and "scores" in stdout
    assert ("Observations agg: 2 known, 1 unknown" in text) == (sweep == "valid")
    if sweep == "valid":
        assert "Observations agg: 2 known, 1 unknown" in stdout
        assert "Observations agg baseline: delivered=2" in text
        assert "Observations agg candidates: delivered=2" in stdout
