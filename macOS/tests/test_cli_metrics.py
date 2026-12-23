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

"""harness2.cli.metrics on the demo bench, chained after run_sweep and judge."""

import json

import pytest

from harness2.cli import judge as judge_cli
from harness2.cli import metrics as metrics_cli
from harness2.cli import run_sweep as sweep_cli

MODES = ["--modes", "parallel,sequential"]


@pytest.fixture
def judged(tmp_path):
    out = tmp_path / "sweep"
    assert sweep_cli.main(["--bench", "demo", "--k", "2", *MODES, "--output", str(out)]) == 0
    assert judge_cli.main(["--bench", "demo", "--k", "2", *MODES, "--output", str(out)]) == 0
    return out


def _args(judged, tmp_path, *extra):
    return [
        "--bench", "demo", "--k", "2", *MODES,
        "--output", str(judged),
        "--metrics-dir", str(tmp_path / "metrics"),
        *extra,
    ]


def _load(tmp_path, name):
    return json.loads((tmp_path / "metrics" / name).read_text(encoding="utf-8"))


def test_writes_one_file_per_mode_counting_tasks(judged, tmp_path, capsys):
    args = _args(judged, tmp_path, "--run-id", "t1", "--judge-model", "judge-x")
    assert metrics_cli.main(args) == 0
    lines = capsys.readouterr().out.split()
    assert [p.rsplit("/", 1)[-1] for p in lines] == [
        "harness2.t1-agg.metrics.json",
        "harness2.t1-seq.metrics.json",
    ]
    for mode in ("agg", "seq"):
        doc = _load(tmp_path, f"harness2.t1-{mode}.metrics.json")
        m = {x["name"]: x for x in doc["metrics"]}
        assert doc["parameter_set"]["mode"] == mode
        assert doc["conditions"]["k"] == 2 and doc["conditions"]["benchmark"] == "demo"
        assert doc["conditions"]["judge_model"] == "judge-x"
        assert doc["conditions"]["proposer_model"] == "unknown"
        assert doc["conditions"]["domain"] != "unknown"  # read from the summaries
        # 2 tasks in this mode: the number of tasks, not of rows across modes
        assert m["pass_num"]["sample_size"] == 2
        assert m["pass_num"]["points"][0]["value"] == 2000
        assert m["cost_usd_micro"]["sample_size"] == 2
        assert m["rollouts_r"]["points"][0]["value"] > 0
        assert "wall_ms" not in m  # the sweep covered both modes: no per-mode wall time


def test_one_mode_gives_one_file_named_by_the_run_id(judged, tmp_path):
    args = ["--bench", "demo", "--k", "2", "--modes", "parallel", "--output", str(judged),
            "--metrics-dir", str(tmp_path / "metrics"), "--run-id", "solo"]
    assert metrics_cli.main(args) == 0
    assert [p.name for p in (tmp_path / "metrics").iterdir()] == ["harness2.solo.metrics.json"]


def test_cost_is_exactly_ledger_plus_selector_spend(judged, tmp_path):
    for path in judged.glob("runs/*/*/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        summary["modes"]["agg"]["ledger"]["usd"] = 0.25
        summary["selections"]["agg"]["usd"] = 0.5
        path.write_text(json.dumps(summary), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    m = {x["name"]: x for x in _load(tmp_path, "harness2.t1-agg.metrics.json")["metrics"]}
    # 2 tasks x (0.25 ledger + 0.5 selector)
    assert m["cost_usd_micro"]["points"][0]["value"] == 1_500_000
    seq = {x["name"]: x for x in _load(tmp_path, "harness2.t1-seq.metrics.json")["metrics"]}
    assert seq["cost_usd_micro"]["points"][0]["value"] < 1_500_000  # seq was left untouched


def test_a_sweep_file_of_another_k_is_not_used(judged, tmp_path):
    sweep = json.loads((judged / "sweep.json").read_text(encoding="utf-8"))
    sweep["k"] = 9
    (judged / "sweep.json").write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    m = {x["name"] for x in _load(tmp_path, "harness2.t1-agg.metrics.json")["metrics"]}
    assert "wall_ms" not in m


def test_a_second_run_with_the_same_id_is_refused(judged, tmp_path, capsys):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 0
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 1
    assert "already exists" in capsys.readouterr().err
    assert len(list((tmp_path / "metrics").iterdir())) == 2


def test_a_run_id_with_path_characters_writes_nothing(judged, tmp_path, capsys):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "../evil")) == 1
    assert "run_id" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()
    assert not (tmp_path / "evil").exists()


def test_default_run_id_names_bench_and_k(judged, tmp_path):
    assert metrics_cli.main(_args(judged, tmp_path)) == 0
    names = sorted(p.name for p in (tmp_path / "metrics").iterdir())
    assert len(names) == 2
    assert all(n.startswith("harness2.demo-k2-") and n.endswith(".metrics.json") for n in names)


def test_without_judged_rows_nothing_is_written(tmp_path, capsys):
    rc = metrics_cli.main(
        ["--bench", "demo", "--k", "2", "--output", str(tmp_path / "none"),
         "--metrics-dir", str(tmp_path / "metrics")]
    )
    assert rc == 1
    assert "run harness2.cli.judge first" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def test_metrics_dir_is_required():
    with pytest.raises(SystemExit):
        metrics_cli.main(["--bench", "demo"])


def test_upstream_bench_is_refused(tmp_path, capsys):
    assert metrics_cli.main(["--bench", "lab", "--metrics-dir", str(tmp_path / "m")]) == 2
    assert "upstream-only" in capsys.readouterr().err


def test_forwarded_from_the_main_command(judged, tmp_path):
    from harness2.cli import main

    assert main(["metrics", *_args(judged, tmp_path, "--run-id", "t2")]) == 0
    assert (tmp_path / "metrics" / "harness2.t2-agg.metrics.json").is_file()


def test_a_sweep_file_of_another_bench_or_other_modes_is_not_used(judged, tmp_path):
    path = judged / "sweep.json"
    sweep = json.loads(path.read_text(encoding="utf-8"))
    sweep["benchmark"] = "other"
    path.write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "a")) == 0
    assert "wall_ms" not in {x["name"] for x in _load(tmp_path, "harness2.a-agg.metrics.json")["metrics"]}
    # a sweep over both modes gives no per-mode wall time either
    sweep["benchmark"] = "demo"
    path.write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "b")) == 0
    assert "wall_ms" not in {x["name"] for x in _load(tmp_path, "harness2.b-agg.metrics.json")["metrics"]}


def test_all_or_nothing_when_one_mode_file_exists(judged, tmp_path, capsys):
    out = tmp_path / "metrics"
    out.mkdir()
    (out / "harness2.t1-seq.metrics.json").write_text("{}", encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 1
    assert "already exists" in capsys.readouterr().err
    assert [p.name for p in out.iterdir()] == ["harness2.t1-seq.metrics.json"]
    assert (out / "harness2.t1-seq.metrics.json").read_text(encoding="utf-8") == "{}"


def test_a_requested_mode_without_rows_writes_nothing(judged, tmp_path, capsys):
    path = judged / "runs" / "demo-oc-agg2" / "judged.json"
    rows = [r for r in json.loads(path.read_text(encoding="utf-8")) if r["mode"] == "agg"]
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 1
    assert "seq" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def test_corrupt_inputs_end_with_a_message_not_a_traceback(judged, tmp_path, capsys):
    (judged / "runs" / "demo-oc-agg2" / "judged.json").write_text("{not json", encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t1")) == 1
    assert "not written" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def test_the_baseline_follows_the_mode_suffix(judged, tmp_path):
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t2", "--baseline-run-id", "t1")) == 0
    assert _load(tmp_path, "harness2.t2-agg.metrics.json")["baseline_run_id"] == "t1-agg"
    assert _load(tmp_path, "harness2.t2-seq.metrics.json")["baseline_run_id"] == "t1-seq"


def _solo_args(judged, tmp_path, run_id):
    return ["--bench", "demo", "--k", "2", "--modes", "parallel", "--output", str(judged),
            "--metrics-dir", str(tmp_path / "metrics"), "--run-id", run_id]


def _names(tmp_path, name):
    return {x["name"] for x in _load(tmp_path, name)["metrics"]}


def test_a_sweep_file_that_names_exactly_the_one_mode_is_used(judged, tmp_path):
    path = judged / "sweep.json"
    sweep = json.loads(path.read_text(encoding="utf-8"))
    sweep["modes"] = ["agg"]
    path.write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_solo_args(judged, tmp_path, "yes")) == 0
    assert "wall_ms" in _names(tmp_path, "harness2.yes.metrics.json")


@pytest.mark.parametrize("modes_value", ["missing", [], None, "agg", 7, ["seq"], ["agg", "seq"]])
def test_a_sweep_file_without_a_matching_mode_list_is_not_used(judged, tmp_path, modes_value):
    path = judged / "sweep.json"
    sweep = json.loads(path.read_text(encoding="utf-8"))
    if modes_value == "missing":
        sweep.pop("modes", None)
    else:
        sweep["modes"] = modes_value
    path.write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_solo_args(judged, tmp_path, "no")) == 0
    assert "wall_ms" not in _names(tmp_path, "harness2.no.metrics.json")


@pytest.mark.parametrize("modes_value", ["missing", []])
def test_two_modes_never_use_a_sweep_file_even_without_a_mode_list(judged, tmp_path, modes_value):
    path = judged / "sweep.json"
    sweep = json.loads(path.read_text(encoding="utf-8"))
    if modes_value == "missing":
        sweep.pop("modes", None)
    else:
        sweep["modes"] = modes_value
    path.write_text(json.dumps(sweep), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "two")) == 0
    assert "wall_ms" not in _names(tmp_path, "harness2.two-agg.metrics.json")


def test_a_real_single_mode_sweep_is_used_for_wall_time(tmp_path):
    out = tmp_path / "solo-sweep"
    solo = ["--modes", "parallel"]
    assert sweep_cli.main(["--bench", "demo", "--k", "2", *solo, "--output", str(out)]) == 0
    assert judge_cli.main(["--bench", "demo", "--k", "2", *solo, "--output", str(out)]) == 0
    assert metrics_cli.main(_solo_args(out, tmp_path, "real")) == 0
    wall = {x["name"]: x for x in _load(tmp_path, "harness2.real.metrics.json")["metrics"]}["wall_ms"]
    assert wall["points"][0]["value"] >= 0 and wall["sample_size"] == 1


@pytest.mark.parametrize("text", ["[]", "7", '"x"', "null"])
def test_a_sweep_file_that_is_not_an_object_never_blocks_the_export(judged, tmp_path, text):
    # Deliberate: wall time is optional, so a sweep.json that is valid JSON but not an object only
    # drops it; the export still succeeds.
    (judged / "sweep.json").write_text(text, encoding="utf-8")
    assert metrics_cli.main(_solo_args(judged, tmp_path, "odd")) == 0
    assert "wall_ms" not in _names(tmp_path, "harness2.odd.metrics.json")


def test_a_sweep_file_that_is_not_json_stops_with_a_message_and_writes_nothing(judged, tmp_path, capsys):
    (judged / "sweep.json").write_text("{not json", encoding="utf-8")
    assert metrics_cli.main(_solo_args(judged, tmp_path, "broken")) == 1
    assert "not written:" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def _first_summary(judged):
    return sorted(judged.glob("**/summary.json"))[0]


@pytest.mark.parametrize("text", ["[]", "{}", "7", '"x"', "null", '[1, 2]', '[{"mode": "agg"}]'])
def test_judged_rows_of_an_odd_shape_stop_with_a_message(judged, tmp_path, capsys, text):
    (judged / "runs" / "demo-oc-agg2" / "judged.json").write_text(text, encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "o1")) == 1
    err = capsys.readouterr().err
    assert err.startswith(("not written: ValueError:", "no judged rows for mode(s):")), err
    assert not (tmp_path / "metrics").exists()


@pytest.mark.parametrize(
    "text",
    ["[]", "7", "null", '{"modes": {"agg": 5}}',
     '{"modes": {"agg": {"ledger": {}, "fell_back": 3}}}',
     '{"modes": {"agg": {"ledger": {}}}, "selections": {"agg": {"usd": [1]}}}'],
)
def test_a_summary_of_an_odd_shape_stops_with_a_message(judged, tmp_path, capsys, text):
    _first_summary(judged).write_text(text, encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "o2")) == 1
    assert "not written:" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def test_a_program_error_is_not_swallowed_as_bad_input(judged, tmp_path, monkeypatch):
    def broken(*a, **k):
        raise KeyError("bug")

    monkeypatch.setattr(metrics_cli, "_read_summaries", broken)
    with pytest.raises(KeyError):
        metrics_cli.main(_args(judged, tmp_path, "--run-id", "o3"))


def _rewrite_judged(judged, edit):
    path = judged / "runs" / "demo-oc-agg2" / "judged.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        edit(row)
    path.write_text(json.dumps(rows), encoding="utf-8")


@pytest.mark.parametrize(
    "field,value",
    [("n_criteria", "5"), ("n_passed", [1]), ("n_passed", float("inf")), ("n_passed", -1),
     ("n_passed", True), ("n_criteria", 1e400), ("task_id", None), ("task_id", 7), ("task_id", [1]),
     ("mode_label", None), ("label", 3), ("run_id", None), ("k", "2"), ("k", True), ("k", None)],
)
def test_judged_rows_with_wrong_value_types_stop_with_a_message(judged, tmp_path, capsys, field, value):
    if field == "mode_label":
        field = "label"
    _rewrite_judged(judged, lambda row: row.__setitem__(field, value))
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t9")) == 1
    err = capsys.readouterr().err
    assert err.startswith("not written: ValueError:"), err
    assert not (tmp_path / "metrics").exists()


def _set_ledger(judged, key, value):
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for record in summary["modes"].values():
            if isinstance(record.get("ledger"), dict):
                record["ledger"][key] = value
        path.write_text(json.dumps(summary), encoding="utf-8")


@pytest.mark.parametrize(
    "key,value",
    [("usd", [1]), ("usd", 1e303), ("usd", 1e308), ("usd", "x"), ("usd", True), ("usd", -1),
     ("usd", float("nan")), ("R", [1]), ("R", 1e400), ("R", "3"), ("R", -2), ("P", [1]), ("P", 2.5)],
)
def test_ledger_values_of_the_wrong_kind_stop_with_a_message(judged, tmp_path, capsys, key, value):
    _set_ledger(judged, key, value)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t8")) == 1
    err = capsys.readouterr().err
    assert err.startswith("not written: ValueError:"), err
    assert not (tmp_path / "metrics").exists()


def test_two_large_but_allowed_amounts_still_export(judged, tmp_path):
    _set_ledger(judged, "usd", 3.9e9)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t7")) == 0


def test_very_deep_nesting_stops_with_a_message(judged, tmp_path, capsys):
    deep = "[" * 100000 + "]" * 100000
    (judged / "runs" / "demo-oc-agg2" / "judged.json").write_text(deep, encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "t6")) == 1
    assert "not written: ValueError:" in capsys.readouterr().err


def test_a_whole_float_k_is_read_as_a_number(judged, tmp_path):
    _rewrite_judged(judged, lambda row: row.__setitem__("k", 2.0))
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "f1")) == 0
    assert (tmp_path / "metrics").exists()


@pytest.mark.parametrize(
    "changes",
    [{"chosen_is_base": "false"}, {"chosen_is_base": 1}, {"all_pass": "no"}, {"all_pass": None},
     {"n_passed": 99, "n_criteria": 1}, {"k": 2.5}],
)
def test_judged_values_that_would_give_wrong_numbers_are_refused(judged, tmp_path, capsys, changes):
    _rewrite_judged(judged, lambda row: row.update(changes))
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "f2")) == 1
    assert capsys.readouterr().err.startswith("not written: ValueError:")
    assert not (tmp_path / "metrics").exists()


def test_a_deeply_nested_sweep_file_stops_with_a_message(judged, tmp_path, capsys):
    (judged / "sweep.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "f3")) == 1
    assert "not written: ValueError:" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


def test_whole_float_counts_and_extra_ledger_keys_still_export(judged, tmp_path):
    for key, value in (("R", 3.0), ("P", 2.0), ("note", {"any": ["thing"]})):
        _set_ledger(judged, key, value)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "f4")) == 0


def test_odd_but_harmless_domain_and_task_id_values_still_export(judged, tmp_path):
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        summary["domain"] = {"nested": "x" * 2000}
        for record in summary["modes"].values():
            if isinstance(record.get("ledger"), dict):
                record["ledger"]["task_id"] = [1, 2]
        path.write_text(json.dumps(summary), encoding="utf-8")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "f5")) == 0
    text = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "metrics").glob("*.json"))
    assert "x" * 50 not in text


def test_a_total_past_the_format_limit_is_refused_and_writes_nothing(judged, tmp_path, capsys):
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for mode, record in summary["modes"].items():
            if isinstance(record.get("ledger"), dict):
                record["ledger"]["usd"] = 4e9
                summary.setdefault("selections", {}).setdefault(mode, {})["usd"] = 4e9
        path.write_text(json.dumps(summary), encoding="utf-8")
    # two tasks of 8e9 each pass the format's limit: refused with a message, nothing written
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "f6")) == 1
    assert "not written: ValueError:" in capsys.readouterr().err
    assert not (tmp_path / "metrics").exists()


@pytest.mark.parametrize(
    "passed,total",
    [(7.5, 10.0), (0.0, 10.0), (3.0, 4.0), (0.1 + 0.2, 0.3)],  # weighted, no output, rounding
)
def test_fractional_weighted_scores_still_export(judged, tmp_path, passed, total):
    _rewrite_judged(judged, lambda row: row.update(n_passed=passed, n_criteria=total))
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "j1")) == 0
    assert (tmp_path / "metrics").exists()


def test_a_failed_second_write_names_the_file_already_written(judged, tmp_path, capsys, monkeypatch):
    real, calls = metrics_cli.metrics_export.write, []

    def flaky(out_dir, doc):
        calls.append(doc["run_id"])
        if len(calls) == 2:
            raise OSError("disk full")
        return real(out_dir, doc)

    monkeypatch.setattr(metrics_cli.metrics_export, "write", flaky)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "p1")) == 1
    out = capsys.readouterr()
    written = list((tmp_path / "metrics").glob("*.json"))
    assert len(written) == 1
    assert "OSError: disk full" in out.err
    assert "already written" in out.err and written[0].name in out.err
    assert len(calls) == 2
    assert f"not written: {calls[1]}" in out.err


def test_a_failed_os_link_names_the_file_already_written(judged, tmp_path, capsys, monkeypatch):
    real_link, calls = metrics_cli.metrics_export.os.link, []

    def flaky_link(src, dst, **kw):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError("disk full")
        return real_link(src, dst, **kw)

    monkeypatch.setattr(metrics_cli.metrics_export.os, "link", flaky_link)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "p3")) == 1
    out = capsys.readouterr()
    files = list((tmp_path / "metrics").glob("*.json"))
    hidden = [p for p in (tmp_path / "metrics").iterdir() if p.name.startswith(".")]
    assert len(files) == 1
    assert len(hidden) == 0
    assert "only partly written" in out.err


def test_a_failed_first_write_still_says_not_written(judged, tmp_path, capsys, monkeypatch):
    def broken(out_dir, doc):
        raise OSError("disk full")

    monkeypatch.setattr(metrics_cli.metrics_export, "write", broken)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "p2")) == 1
    err = capsys.readouterr().err
    assert "not written: OSError: disk full" in err and "already written" not in err


def _sweep_domains(judged, edit):
    path = judged / "sweep.json"
    sweep = json.loads(path.read_text(encoding="utf-8"))
    edit(sweep)
    path.write_text(json.dumps(sweep), encoding="utf-8")


def _statuses(tmp_path):
    return {json.loads(p.read_text(encoding="utf-8"))["status"] for p in (tmp_path / "metrics").glob("*.json")}


@pytest.mark.parametrize(
    "domains,expected",
    [
        ([{"done": 2, "failed": 0}], "done"),
        ([{"done": 1, "failed": 1}], "aborted"),
        ([{"domain": "d", "error": "RuntimeError: x"}], "aborted"),
        ("odd", "done"),
        ([7, {"failed": "1"}], "done"),
    ],
)
def test_status_follows_the_failures_the_sweep_recorded(judged, tmp_path, domains, expected):
    _sweep_domains(judged, lambda s: s.update(domains=domains))
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "s1")) == 0
    assert _statuses(tmp_path) == {expected}


@pytest.mark.parametrize("key,value", [("k", 99), ("seed", 5), ("benchmark", "other"), ("modes", ["other"])])
def test_failures_of_another_sweep_do_not_change_status(judged, tmp_path, key, value):
    _sweep_domains(judged, lambda s: s.update(domains=[{"done": 0, "failed": 2}], **{key: value}))
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "s2")) == 0
    assert _statuses(tmp_path) == {"done"}


def test_export_moves_old_files_to_the_trash_and_keeps_the_new_ones(judged, tmp_path, monkeypatch, capsys):
    from harness2.core import metrics_export

    (tmp_path / "home" / ".Trash").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(metrics_export, "KEEP_FILES", 2)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "a")) == 0
    capsys.readouterr()
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "b")) == 0
    out = capsys.readouterr()
    assert sorted(p.name for p in (tmp_path / "metrics").iterdir()) == [
        "harness2.b-agg.metrics.json",
        "harness2.b-seq.metrics.json",
    ]
    assert len(list((tmp_path / "home" / ".Trash").rglob("*.metrics.json"))) == 2
    assert "moved 2 old metrics files to the Trash" in out.err
    assert len(out.out.split()) == 2  # standard output still lists only the files written


def test_export_still_succeeds_when_old_files_cannot_be_moved(judged, tmp_path, monkeypatch, capsys):
    from harness2.core import metrics_export

    monkeypatch.setenv("HOME", str(tmp_path / "nobody"))  # no Trash there
    monkeypatch.setattr(metrics_export, "KEEP_FILES", 2)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "a")) == 0
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "b")) == 0
    assert "not all old metrics files were moved" in capsys.readouterr().err
    assert len(list((tmp_path / "metrics").iterdir())) == 4


# ---- scoped metrics: graded-only cost, ungraded_cost_usd_micro ----------------------------

def test_ungraded_task_ledger_excluded_from_cost(judged, tmp_path):
    """A task whose judged row is ungraded (n_passed=None) should have its ledger excluded
    from cost_usd_micro / rollouts_r / sessions_p, and its spend should appear in
    ungraded_cost_usd_micro instead."""
    # Give ledger-2 a visible usd so ungraded_cost_usd_micro is non-zero.
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for record in summary["modes"].values():
            if isinstance(record.get("ledger"), dict) and record["ledger"].get("task_id") == "ledger-2":
                record["ledger"]["usd"] = 0.5
        path.write_text(json.dumps(summary), encoding="utf-8")
    # Make ledger-2 ungraded by clearing n_passed / n_criteria.
    _rewrite_judged(judged, lambda row: row.update(n_passed=None, n_criteria=None) if row["task_id"] == "ledger-2" else None)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "ug1")) == 0
    m = {x["name"]: x for x in _load(tmp_path, "harness2.ug1-agg.metrics.json")["metrics"]}
    # cost_usd_micro should only count the graded task's ledger (sample_size 1).
    assert m["cost_usd_micro"]["sample_size"] == 1
    # ungraded_cost_usd_micro should be present for the ungraded task (sample_size 1).
    assert "ungraded_cost_usd_micro" in m
    assert m["ungraded_cost_usd_micro"]["sample_size"] == 1


def test_fell_back_ignores_ungraded_tasks(judged, tmp_path):
    """fell_back count and its sample_size should only reflect graded tasks."""
    # Make ledger-2 ungraded.
    _rewrite_judged(judged, lambda row: row.update(n_passed=None, n_criteria=None) if row["task_id"] == "ledger-2" else None)
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "fb1")) == 0
    m = {x["name"]: x for x in _load(tmp_path, "harness2.fb1-agg.metrics.json")["metrics"]}
    # Only 1 graded task, so sample_size should be 1.
    assert m["fell_back"]["sample_size"] == 1


@pytest.mark.parametrize("option", [["--substrate", "cx"], ["--subset", "office"]])
def test_metrics_rejects_unsupported_cell_before_reading(option, tmp_path, capsys):
    out = tmp_path / "metrics"
    assert metrics_cli.main(["--bench", "demo", "--metrics-dir", str(out), *option]) == 2
    assert "not supported" in capsys.readouterr().err
    assert not out.exists()


# ---- A5a / A5b: missing ledger warning & ledger/summary task_id mismatch -----------------

def _set_mode_ledger_null(judged):
    """Set every ledger to null across all summaries (no ledgers at all)."""
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for record in summary["modes"].values():
            if isinstance(record.get("ledger"), dict):
                record["ledger"] = None
        path.write_text(json.dumps(summary), encoding="utf-8")


def _set_mode_ledger_to(judged, key, value):
    """Set a single field on every ledger across all summaries."""
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for record in summary["modes"].values():
            if isinstance(record.get("ledger"), dict):
                record["ledger"][key] = value
        path.write_text(json.dumps(summary), encoding="utf-8")


def _remove_one_ledger(judged):
    """Set the ledger to null for only the first task's summary (leaving the other intact)."""
    paths = sorted(judged.glob("**/summary.json"))
    path = paths[0]  # first task: ledger-1
    summary = json.loads(path.read_text(encoding="utf-8"))
    for record in summary["modes"].values():
        if isinstance(record.get("ledger"), dict):
            record["ledger"] = None
    path.write_text(json.dumps(summary), encoding="utf-8")


def test_cli_missing_ledger_omits_cost_and_warns(tmp_path, capsys):
    """CLI end-to-end: one graded task's summary has no ledger while another has;
    stderr contains 'no ledger for graded task', exit code 0, and the written file
    has no cost_usd_micro."""
    # Create a minimal judged + sweep setup with 2 tasks, then remove one task's ledger.
    out = tmp_path / "sweep"
    assert sweep_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                           "--output", str(out)]) == 0
    assert judge_cli.main(["--bench", "demo", "--k", "2", "--modes", "parallel,sequential",
                           "--output", str(out)]) == 0
    # Remove ledger from only the first task (ledger-1); ledger-2 keeps its ledger.
    _remove_one_ledger(out)
    assert metrics_cli.main([
        "--bench", "demo", "--k", "2", "--modes", "parallel",
        "--output", str(out), "--metrics-dir", str(tmp_path / "metrics"), "--run-id", "ml1",
    ]) == 0
    err = capsys.readouterr().err
    assert "no ledger for graded task" in err and "cost, rollouts_r and sessions_p are left out" in err
    files = list((tmp_path / "metrics").glob("*.metrics.json"))
    m = {x["name"]: x for x in json.loads(files[0].read_text(encoding="utf-8"))["metrics"]}
    assert "cost_usd_micro" not in m
    assert "rollouts_r" not in m
    assert "sessions_p" not in m


def test_cli_ledger_task_id_mismatch_errors(judged, tmp_path, capsys):
    """ledger.task_id != summary task_id: exit code non-zero, stderr mentions 'does not match',
    and no metrics file is written."""
    _set_mode_ledger_to(judged, "task_id", "phantom/task-99")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "m1")) == 1
    err = capsys.readouterr().err
    assert "does not match" in err
    assert not (tmp_path / "metrics").exists()


def _set_one_mode_ledger_to(judged, mode, key, value):
    """Set a single field on every ledger of *mode* across all summaries."""
    for path in judged.glob("**/summary.json"):
        summary = json.loads(path.read_text(encoding="utf-8"))
        record = summary["modes"].get(mode)
        if record is not None and isinstance(record.get("ledger"), dict):
            record["ledger"][key] = value
        path.write_text(json.dumps(summary), encoding="utf-8")


def test_cli_empty_ledger_task_id_still_exports(judged, tmp_path):
    """An empty string ledger.task_id is treated as "not given": the summary's own
    task id is used instead, so export succeeds."""
    _set_mode_ledger_to(judged, "task_id", "")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "m2")) == 0
    assert any((tmp_path / "metrics").glob("*.metrics.json"))


def test_cli_mismatch_in_second_mode_refuses_whole_export(judged, tmp_path, capsys):
    """A mismatch confined to the second mode (seq) still refuses the entire export."""
    _set_one_mode_ledger_to(judged, "seq", "task_id", "phantom/task-99")
    assert metrics_cli.main(_args(judged, tmp_path, "--run-id", "m3")) == 1
    err = capsys.readouterr().err
    assert "does not match" in err
    assert not (tmp_path / "metrics").exists()
