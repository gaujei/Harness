"""Tests for reflection_evidence.write_contrast."""

import json
from pathlib import Path
from types import SimpleNamespace


from harness2.core.reflection_evidence import write_contrast


def _run(ok: bool, delivered: bool):
    return SimpleNamespace(ok=ok, delivered=delivered)


class TestWriteContrast:
    """Core correctness checks for *write_contrast*."""

    def test_writes_expected_json(self, tmp_path: Path) -> None:
        rollouts = {
            "baseline_1": _run(True, True),
            "candidate_1": _run(False, True),
        }

        path = write_contrast(
            tmp_path, rollouts, ["baseline_1"], ["candidate_1"]
        )

        assert path == tmp_path / "contrast.json"
        text = path.read_text(encoding="utf-8")

        # verify trailing newline
        assert text.endswith("\n")

        data = json.loads(text)

        # structure keys
        assert list(data.keys()) == ["baseline", "candidates", "counts"]

        # baseline records
        assert data["baseline"] == [
            {"label": "baseline_1", "state": "delivered"}
        ]

        # candidate records – ok=False → "failed"
        assert data["candidates"] == [
            {"label": "candidate_1", "state": "failed"}
        ]

        # counts
        assert data["counts"]["baseline"] == {
            "missing": 0,
            "failed": 0,
            "not_delivered": 0,
            "delivered": 1,
        }
        assert data["counts"]["candidates"] == {
            "missing": 0,
            "failed": 1,
            "not_delivered": 0,
            "delivered": 0,
        }

    def test_content_order_matches_labels(self, tmp_path: Path) -> None:
        rollouts = {
            "z_label": _run(True, True),
            "a_label": _run(True, True),
            "m_label": _run(True, True),
        }

        write_contrast(
            tmp_path, rollouts, ["m_label", "z_label"], ["a_label"]
        )

        text = (tmp_path / "contrast.json").read_text(encoding="utf-8")
        data = json.loads(text)

        # baseline order: m_label before z_label
        assert data["baseline"][0]["label"] == "m_label"
        assert data["baseline"][1]["label"] == "z_label"

        # candidate order: a_label
        assert data["candidates"][0]["label"] == "a_label"

    def test_missing_labels_not_in_rollouts(self, tmp_path: Path) -> None:
        rollouts = {"present": _run(True, True)}

        write_contrast(tmp_path, rollouts, ["present", "gone"], ["gone"])

        text = (tmp_path / "contrast.json").read_text(encoding="utf-8")
        data = json.loads(text)

        assert data["baseline"] == [
            {"label": "present", "state": "delivered"},
            {"label": "gone", "state": "missing"},
        ]
        assert data["candidates"] == [
            {"label": "gone", "state": "missing"},
        ]

    def test_private_fields_not_in_output(self, tmp_path: Path) -> None:
        """Objects with extra / private attributes should only expose ok & delivered."""

        class Secret:
            def __init__(self, ok: bool, delivered: bool):
                self.ok = ok
                self.delivered = delivered
                self._secret = "hidden_value"

        rollouts = {"a": Secret(True, True)}

        path = write_contrast(tmp_path, rollouts, ["a"], ["a"])

        text = path.read_text(encoding="utf-8")
        data = json.loads(text)

        # _secret must not appear anywhere in the JSON
        assert "_secret" not in text

    def test_returns_path_object(self, tmp_path: Path) -> None:
        rollouts = {"x": _run(True, True)}
        path = write_contrast(tmp_path, rollouts, ["x"], [])
        assert isinstance(path, Path)


def test_reflection_receives_contrast_in_copied_context(tmp_path, monkeypatch):
    from harness2.core import selection

    base = tmp_path / "base"
    base.mkdir()
    (base / "system.md").write_text("base", encoding="utf-8")

    def build(root, *args, **kwargs):
        root.mkdir(parents=True)
        return SimpleNamespace(layout="")

    monkeypatch.setattr(selection.context, "build", build)
    monkeypatch.setattr(selection.context, "assert_no_leak_paths", lambda *args: None)
    monkeypatch.setattr(selection.context, "assert_no_grader_verdicts", lambda *args: None)
    monkeypatch.setattr(selection, "_persist", lambda *args: None)
    monkeypatch.setattr(selection, "resolve_prompts", lambda *args: None)
    monkeypatch.setattr(selection.P, "experience", lambda *args: "reflect")
    seen = {}

    class Writer:
        def call(self, mission, workspace, label):
            seen["mission"] = mission
            seen["contrast"] = json.loads((workspace / "contrast.json").read_text(encoding="utf-8"))
            return SimpleNamespace(text="<experience>\ncue: when needed\nlesson: use checks\nevidence: observed\n</experience>", cost_usd=0)

    adapter = SimpleNamespace(
        base_harness=lambda: base,
        spec=SimpleNamespace(leak_globs=[]),
    )
    sel = selection.Selection(task_id="t", mode="agg", k=1, chosen_label="agg1", ok=True)
    rollouts = {
        "base1": _run(True, False),
        "agg1": SimpleNamespace(ok=True, delivered=True, run_dir=tmp_path),
    }
    selection.reflect_adoption(
        "t", sel, rollouts, adapter=adapter, prop=Writer(), work_dir=tmp_path,
        baseline_labels=["base1"], final_labels=["agg1"],
    )
    assert "context/contrast.json" in seen["mission"]
    assert seen["contrast"]["baseline"][0]["state"] == "not_delivered"
    assert seen["contrast"]["candidates"][0]["state"] == "delivered"
    assert sel.experience["observed_counts"]["candidates"]["delivered"] == 1
