from types import SimpleNamespace

from harness2.core import schedule
from harness2.core.trajectory_contrast import compare_observations


def test_sweep_aggregates_available_mode_counts(tmp_path, monkeypatch):
    counts = compare_observations(
        {"a": SimpleNamespace(ok=True, delivered=True)}, ["a"], ["missing"]
    )["counts"]
    adapter = SimpleNamespace(
        spec=SimpleNamespace(name="demo"),
        substrate=SimpleNamespace(name="demo"),
    )
    monkeypatch.setattr(schedule, "task_stream", lambda *a, **kw: {"a": ["1"], "b": ["2"]})
    monkeypatch.setattr(schedule, "_selector_for", lambda *a: None)

    def domain(name, *args, **kwargs):
        return {"domain": name, "observation_counts": {"agg": counts},
                "observation_tasks": {"agg": 1}}

    monkeypatch.setattr(schedule, "run_domain", domain)
    result = schedule.run_sweep(1, adapter=adapter, prop=None, runs_root=tmp_path,
                                library_root=tmp_path, modes=["agg", "seq"])
    assert result["observation_counts"]["agg"]["baseline"]["delivered"] == 2
    assert result["observation_counts"]["agg"]["candidates"]["missing"] == 2
    assert result["observation_tasks"] == {"agg": 2, "seq": 0}
    assert "seq" not in result["observation_counts"]


def test_domain_collects_task_observations(tmp_path, monkeypatch):
    counts = compare_observations({}, ["base"], [])["counts"]
    adapter = SimpleNamespace(substrate=SimpleNamespace(surface=lambda: None))
    monkeypatch.setattr(schedule.library_store, "Library",
                        lambda **kw: SimpleNamespace(retain=lambda ids: None, entries=lambda: []))

    def task(tid, *args, **kwargs):
        modes = {"agg": {"trajectory": {"contrast": {"counts": counts}}}} if tid == "1" else {}
        return SimpleNamespace(status="ok", modes=modes)

    monkeypatch.setattr(schedule, "run_task", task)
    result = schedule.run_domain("d", ["1", "2"], 1, adapter=adapter, prop=None,
                                 runs_root=tmp_path, library_root=tmp_path, modes=["agg"])
    assert result["observation_tasks"] == {"agg": 1}
    assert result["observation_counts"]["agg"]["baseline"]["missing"] == 1


def test_recover_legacy_trajectory():
    record = {"trajectory": {
        "rollouts": [{"label": "base1", "ok": True, "delivered": False},
                     {"label": "agg1", "ok": True, "delivered": True}],
        "finals": ["agg1"],
    }}
    counts = schedule._recover_observation_counts(record, [{"label": "base1"}])
    assert counts["baseline"]["not_delivered"] == 1
    assert counts["candidates"]["delivered"] == 1


def test_unrecoverable_legacy_is_unknown():
    assert schedule._recover_observation_counts({"ok": True}, []) is None
    assert schedule._recover_observation_counts(
        {"trajectory": {"rollouts": [{"label": "x"}], "finals": ["x"]}},
        [{"label": "base1"}],
    ) is None
