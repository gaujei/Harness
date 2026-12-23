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

"""core.metrics_export: the sweep metrics file (integers only, aggregates only, add-only)."""

import json
import os

import pytest

from harness2.core import metrics_export as M
from harness2.core.judge import Scored


def _row(task, passed, total, *, label="agg1", base=False, all_pass=False, k=1, mode="agg"):
    return Scored(
        task_id=task,
        mode=mode,
        k=k,
        label=label,
        run_id="r-" + task,
        chosen_is_base=base,
        n_passed=passed,
        n_criteria=total,
        all_pass=all_pass,
    )


ROWS = [
    _row("secret/task-one", 3, 4, all_pass=False),
    _row("secret/task-two", 2, 2, all_pass=True),
    _row("secret/task-three", 0, 3, label="base", base=True),
]
LEDGERS = [
    {"task_id": "secret/task-one", "R": 4, "P": 3, "usd": 0.5, "selection_usd": 0.125},
    {"task_id": "secret/task-two", "R": 4, "P": 3, "usd": 0.25},
    {"task_id": "secret/task-three", "R": 4, "P": 3, "usd": 0.125},
]
SWEEP = {
    "domain_order": ["accounting"],
    "started_at": "2026-12-19T01:00:00+00:00",
    "finished_at": "2026-12-19T01:00:02.500000+00:00",
}


def _doc(**kw):
    args = dict(
        run_id="demo-k1-0001",
        module_version="abc1234",
        rows=ROWS,
        k=1,
        mode="agg",
        benchmark="demo",
        sweep=SWEEP,
        domains=["accounting"],
        ledgers=LEDGERS,
        fell_back=1,
        models={"proposer": "m-a", "selector": "m-a", "judge": "m-j"},
        seed=7,
        now=1_800_000_000,
        platform="macOS",
    )
    args.update(kw)
    return M.build(**args)


def _by_name(doc):
    return {m["name"]: m for m in doc["metrics"]}


def test_values_are_exact_integers():
    m = _by_name(_doc())
    assert m["pass_num"]["points"][0]["value"] == 5000
    assert m["pass_den"]["points"][0]["value"] == 9000
    # 5/9 rounded down at 1e6
    assert m["pass_rate"]["points"][0]["value"] == 555555
    assert m["pass_rate"]["scale"] == 1_000_000 and m["pass_rate"]["source"] == "derived"
    assert m["all_pass_tasks"]["points"][0]["value"] == 1
    assert m["kept_base"]["points"][0]["value"] == 1
    # ledger spend plus the selector's spend, which the ledger does not record
    assert m["cost_usd_micro"]["points"][0]["value"] == 1_000_000
    assert m["rollouts_r"]["points"][0]["value"] == 12
    assert m["sessions_p"]["points"][0]["value"] == 9
    assert m["fell_back"]["points"][0]["value"] == 1
    assert m["wall_ms"]["points"][0]["value"] == 2500
    assert m["pass_num"]["sample_size"] == 3
    assert m["cost_usd_micro"]["sample_size"] == 3


def test_directions_and_header():
    doc = _doc()
    m = _by_name(doc)
    assert m["pass_rate"]["direction"] == "higher_better"
    assert m["cost_usd_micro"]["direction"] == "lower_better"
    assert m["fell_back"]["direction"] == "lower_better"
    assert m["pass_den"]["direction"] == "none"
    assert doc["schema_version"] == "1" and doc["module_id"] == "harness2"
    assert doc["created_at"] == doc["updated_at"] == 1_800_000_000
    assert doc["conditions"]["k"] == 1 and doc["conditions"]["domain"] == "accounting"
    assert doc["parameter_set"]["seed"] == 7
    assert "baseline_run_id" not in doc


def test_no_floats_and_no_task_content():
    text = json.dumps(_doc())

    def no_float(v):
        if isinstance(v, float):
            raise AssertionError("float in document")
        if isinstance(v, dict):
            for x in v.values():
                no_float(x)
        if isinstance(v, list):
            for x in v:
                no_float(x)

    no_float(json.loads(text))
    assert "secret" not in text and "task-one" not in text and "/Users" not in text


def test_unmeasured_values_are_left_out_not_zero():
    doc = _doc(rows=[], ledgers=(), fell_back=None, sweep=None, domains=())
    assert doc["metrics"] == []
    only_rows = _doc(ledgers=(), fell_back=None, sweep=None)
    names = set(_by_name(only_rows))
    assert "cost_usd_micro" not in names and "fell_back" not in names and "wall_ms" not in names
    assert "pass_num" in names


def test_ungraded_rows_do_not_count():
    bad = Scored(task_id="x", mode="agg", k=1, label="agg1", run_id="r", chosen_is_base=False)
    m = _by_name(_doc(rows=[*ROWS, bad]))
    assert m["pass_num"]["sample_size"] == 3
    assert M.task_set_fp(["a"]) != M.task_set_fp(["a", "b"])


def test_zero_denominator_has_no_rate():
    zero = [_row("t", 0, 0)]
    m = _by_name(_doc(rows=zero))
    assert "pass_rate" not in m


def test_task_set_fp_ignores_order_and_hides_ids():
    a = M.task_set_fp(["b", "a", "c"])
    assert a == M.task_set_fp(["c", "a", "b"])
    assert len(a) == 32 and set(a) <= set("0123456789abcdef")
    assert a != M.task_set_fp(["a", "b"])


def test_mixed_k_is_refused():
    with pytest.raises(ValueError, match="different k"):
        _doc(rows=[*ROWS, _row("t4", 1, 1, k=2)])


def test_bad_run_id_and_status_refused():
    for run_id in ("Upper", "has space", "", "x" * 65, "../x"):
        with pytest.raises(ValueError):
            _doc(run_id=run_id)
    with pytest.raises(ValueError, match="status"):
        _doc(status="finished")


def test_validate_rejects_floats_and_wrong_types():
    doc = _doc()
    doc["metrics"][0]["points"][0]["value"] = 1.5
    with pytest.raises(ValueError, match="floating"):
        M.validate(doc)
    doc = _doc()
    doc["conditions"]["k"] = 1.0
    with pytest.raises(ValueError):
        M.validate(doc)
    doc = _doc()
    doc["conditions"]["bad"] = ["list"]
    with pytest.raises(ValueError, match="only bool, int and str"):
        M.validate(doc)


def test_models_default_to_unknown_not_blank():
    doc = _doc(models=None)
    assert doc["conditions"]["proposer_model"] == "unknown"


def test_write_adds_file_atomically_and_never_overwrites(tmp_path):
    doc = _doc()
    out = tmp_path / "metrics"
    path = M.write(out, doc)
    assert path.name == "harness2.demo-k1-0001.metrics.json"
    assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == "demo-k1-0001"
    assert [p.name for p in out.iterdir()] == [path.name]  # no temp file left
    with pytest.raises(FileExistsError):
        M.write(out, doc)
    assert json.loads(path.read_text(encoding="utf-8"))["run_id"] == "demo-k1-0001"


def test_write_refuses_inside_a_git_checkout(tmp_path):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    with pytest.raises(ValueError, match="git checkout"):
        M.write(tmp_path / "repo" / "metrics", _doc())
    assert not (tmp_path / "repo" / "metrics").exists()


def test_sample_size_counts_distinct_tasks():
    rows = [*ROWS, _row("secret/task-one", 1, 1)]  # a second row for an already counted task
    m = _by_name(_doc(rows=rows))
    assert m["pass_num"]["sample_size"] == 3
    assert m["cost_usd_micro"]["sample_size"] == 3
    assert m["fell_back"]["sample_size"] == 3


def test_one_file_holds_one_mode():
    with pytest.raises(ValueError, match="one mode"):
        _doc(rows=[*ROWS, _row("secret/task-one", 1, 1, mode="seq")])


def test_domain_comes_from_the_summaries_not_the_sweep_file():
    assert _doc(domains=["accounting"])["conditions"]["domain"] == "accounting"
    assert _doc(domains=["a", "b"])["conditions"]["domain"] == "multi"
    assert _doc(domains=[])["conditions"]["domain"] == "unknown"
    long = _doc(domains=["x" * 100])["conditions"]["domain"]
    assert len(long) <= 64 and long != "x" * 64


def test_validate_enforces_the_limits():
    def broken(edit):
        doc = _doc()
        edit(doc)
        with pytest.raises(ValueError):
            M.validate(doc)

    broken(lambda d: d["metrics"][0].update(points=[{"t": 1, "step": i, "value": 0} for i in range(2001)]))
    broken(lambda d: d["conditions"].update({"k" * 65: 1}))
    broken(lambda d: d.update(status="zzz"))
    broken(lambda d: d.update(created_at="x"))
    broken(lambda d: d["metrics"][0].update(sample_size=True))
    broken(lambda d: d["metrics"][0]["points"][0].update(value=True))
    broken(lambda d: d["metrics"][0]["points"][0].update(value=2**53 + 1))
    broken(lambda d: d["metrics"][0].update(points=[{"t": 1, "step": 2, "value": 0}, {"t": 2, "step": 1, "value": 0}]))
    broken(lambda d: d["metrics"][0].update(name="x" * 65))
    broken(lambda d: d["metrics"][0].update(unit="u" * 65))
    broken(lambda d: d.update(baseline_run_id="../x"))
    broken(lambda d: d.update(summary="s" * 121))


def test_baseline_run_id_is_checked():
    with pytest.raises(ValueError):
        _doc(baseline_run_id="a/../b")
    assert _doc(baseline_run_id="demo-k1-0000")["baseline_run_id"] == "demo-k1-0000"


def test_run_id_with_trailing_newline_is_refused():
    with pytest.raises(ValueError):
        _doc(run_id="abc\n")


def test_overlong_values_are_refused_not_cut():
    with pytest.raises(ValueError, match="longer"):
        _doc(module_version="v" * 65)
    with pytest.raises(ValueError, match="longer"):
        _doc(models={"judge": "m" * 65})


def test_free_text_values_must_look_like_identifiers():
    for bad in ("two words", "../x", "a\\b", "/abs/path", "host name.local x"):
        with pytest.raises(ValueError):
            _doc(models={"judge": bad})
    ok = _doc(models={"judge": "lmstudio-community/qwen3.6-35b-a3b-mlx"})
    assert ok["conditions"]["judge_model"].startswith("lmstudio-community/")


def test_lone_surrogates_are_refused():
    with pytest.raises(ValueError):
        _doc(summary="bad \ud800 text")


def test_write_creates_only_the_last_directory(tmp_path):
    with pytest.raises(ValueError, match="parent"):
        M.write(tmp_path / "a" / "b", _doc())
    assert not (tmp_path / "a").exists()


def test_write_cleans_up_when_linking_fails(tmp_path, monkeypatch):
    def no_link(*a, **k):
        raise OSError(1, "operation not permitted")

    monkeypatch.setattr(M.os, "link", no_link)
    with pytest.raises(OSError):
        M.write(tmp_path, _doc())
    assert list(tmp_path.iterdir()) == []


def test_write_cleans_up_when_fsync_fails(tmp_path, monkeypatch):
    def no_fsync(*a, **k):
        raise OSError(1, "I/O error")

    monkeypatch.setattr(M.os, "fsync", no_fsync)
    with pytest.raises(OSError):
        M.write(tmp_path, _doc())
    assert list(tmp_path.iterdir()) == []


def test_write_refuses_a_bare_repository(tmp_path):
    bare = tmp_path / "bare.git"
    for name in ("objects", "refs"):
        (bare / name).mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    with pytest.raises(ValueError, match="git"):
        M.write(bare / "out", _doc())


# ---- second review round -------------------------------------------------------------------
def test_identifiers_do_not_look_like_emails_hosts_or_paths():
    for bad in ("a@b.com", "name@host.local", "Users/me/secret", "home/me", "a/b/c", "/etc/passwd", "x@"):
        with pytest.raises(ValueError):
            _doc(models={"judge": bad})
    for good in ("qwen3.8-27b", "org/model-name", "lmstudio-community/qwen3.6-35b-a3b-mlx", "model@q4_k_m"):
        assert _doc(models={"judge": good})["conditions"]["judge_model"] == good


def test_domain_label_never_keeps_an_at_sign_or_a_path():
    assert "@" not in _doc(domains=["a@b.com"])["conditions"]["domain"]
    assert "/" not in _doc(domains=["Finance / Ops"])["conditions"]["domain"]


def test_validate_checks_what_the_first_round_missed():
    def broken(edit, exc=ValueError):
        doc = _doc()
        edit(doc)
        with pytest.raises(exc):
            M.validate(doc)

    broken(lambda d: d["conditions"].update({"a\nb": 1}))
    broken(lambda d: d["metrics"][0].update(downsampled="maybe"))
    broken(lambda d: d["metrics"][0].pop("points"))
    broken(lambda d: d.update(updated_at=d["created_at"] - 1))
    broken(lambda d: d.update(summary=5))
    broken(lambda d: d.pop("module_version"))
    broken(lambda d: d["metrics"][0].update(unit="ms‮"))
    broken(lambda d: d["metrics"][0].update(method_id="a‏b"))
    broken(lambda d: d.update(conditions=["not", "a", "dict"]))
    broken(lambda d: d.update(metrics=["not a dict"]))


def test_a_non_finite_cost_is_refused_cleanly():
    bad = [{"task_id": "t", "R": 1, "P": 1, "usd": float("inf")}]
    with pytest.raises(ValueError, match="finite"):
        _doc(ledgers=bad)
    with pytest.raises(ValueError, match="finite"):
        _doc(ledgers=[{"task_id": "t", "usd": float("nan")}])


def test_wall_time_with_mixed_date_types_is_left_out_not_a_crash():
    sweep = {"started_at": "2026-12-19T01:00:00", "finished_at": "2026-12-19T01:00:02+00:00"}
    assert "wall_ms" not in _by_name(_doc(sweep=sweep))


def test_target_name_is_the_file_write_would_create(tmp_path):
    doc = _doc()
    assert M.target_path(tmp_path, doc["run_id"]) == M.write(tmp_path, doc)


# ---- privacy: shapes that must never reach a metrics file ----------------------------------
PRIVATE_SHAPES = [
    "host.example.com", "my-mac.local", "localhost", "printer.lan", "db.internal",
    "1.2.3.4", "192.168.0.10", "user@host", "abc@localhost", "a@b.com",
    "sk-abcdefghijklmnop1234567890", "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
    "glpat-abcdefghijklmnopqrst", "AKIAABCDEFGHIJKLMNOP", "xoxb-1234567890-abcdef",
    "abcdEFGH1234abcdEFGH1234abcdEFGH1234abcdEFGH1234",
    "C:/Users", "c:/x", "D:\\data", "Users/me/secret", "/etc/passwd", "~/x", "file.json", "notes.txt",
]
FINE_IDENTIFIERS = ["qwen3.8-27b", "org/model-name", "model@q4_k_m", "llama-3.1-8b-instruct", "gpt-oss-20b", "unknown"]


def test_private_shapes_are_refused_as_model_codes():
    for bad in PRIVATE_SHAPES:
        with pytest.raises(ValueError):
            _doc(models={"judge": bad})
    for good in FINE_IDENTIFIERS:
        assert _doc(models={"judge": good})["conditions"]["judge_model"] == good


def test_private_shapes_never_become_a_domain_label():
    for bad in PRIVATE_SHAPES:
        label = _doc(domains=[bad])["conditions"]["domain"]
        assert label.startswith("d-") or label in {"unknown", "multi"}, (bad, label)
        for shape in ("@", "/", "\\", ":", "~"):
            assert shape not in label


def test_validate_refuses_private_text_in_every_free_field():
    def broken(edit):
        doc = _doc()
        edit(doc)
        with pytest.raises(ValueError, match="private"):
            M.validate(doc)

    broken(lambda d: d["conditions"].update(extra="/Users/bob/secret"))
    broken(lambda d: d["conditions"].update(extra="bob@corp.com"))
    broken(lambda d: d["parameter_set"].update(extra="C:/Users/bob"))
    broken(lambda d: d["parameter_set"].update(extra="10.0.0.7"))
    broken(lambda d: d.update(module_version="host.local"))
    broken(lambda d: d.update(summary="mail bob@corp.com"))
    broken(lambda d: d.update(summary="in /Users/bob/x"))
    broken(lambda d: d.update(summary="in C:\\Users\\bob"))
    broken(lambda d: d["metrics"][0].update(unit="sk-abcdefghijklmnop1234567890"))


def test_write_checks_privacy_too(tmp_path):
    doc = _doc()
    doc["conditions"]["extra"] = "bob@corp.com"
    with pytest.raises(ValueError, match="private"):
        M.write(tmp_path, doc)
    assert list(tmp_path.iterdir()) == []


def test_wall_ms_is_one_sample_for_the_whole_sweep():
    # ROWS holds three tasks; wall_ms is one elapsed time for the sweep, so its sample size is 1.
    m = _by_name(_doc())
    assert m["wall_ms"]["sample_size"] == 1
    assert m["pass_num"]["sample_size"] == 3


def test_the_documents_build_makes_pass_the_privacy_check():
    M.validate(_doc())
    M.validate(_doc(seed=7, pool_policy="shared", base_harness_fp="a" * 32))


def test_fractional_scores_are_kept_to_a_thousandth():
    rows = [_row("t/one", 7.5, 10.0), _row("t/two", 0.9, 1.0), _row("t/three", 2.0005, 3.0)]
    m = _by_name(_doc(rows=rows))
    for name, value in (("pass_num", 10401), ("pass_den", 14000)):  # 2.0005 rounds half up to 2001
        assert m[name]["points"][0]["value"] == value
        assert (m[name]["unit"], m[name]["scale"], m[name]["method_id"]) == ("score", 1000, "h2.judge.v2")
    assert m["pass_rate"]["points"][0]["value"] == 10401 * 1_000_000 // 14000
    assert m["pass_rate"]["method_id"] == "h2.judge.v2"
    assert m["all_pass_tasks"]["method_id"] == "h2.judge.v1"


def test_ungraded_tasks_are_counted_and_left_out_of_the_scores():
    rows = [_row("t/one", 1, 2), _row("t/two", None, None), _row("t/three", None, None)]
    m = _by_name(_doc(rows=rows))
    u = m["ungraded_tasks"]
    assert (u["points"][0]["value"], u["unit"], u["direction"], u["scale"]) == (2, "count", "lower_better", 1)
    assert (u["sample_size"], u["source"]) == (3, "derived")
    assert m["pass_num"]["sample_size"] == 1 and m["pass_den"]["points"][0]["value"] == 2000


def test_a_fully_graded_run_reports_zero_ungraded_tasks():
    assert _by_name(_doc())["ungraded_tasks"]["points"][0]["value"] == 0


def test_a_run_where_nothing_was_graded_still_reports_the_count():
    m = _by_name(_doc(rows=[_row("t/one", None, None)]))
    assert m["ungraded_tasks"]["points"][0]["value"] == 1 and "pass_num" not in m


@pytest.fixture
def no_git_env(monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize("name", ["GIT_DIR", "GIT_WORK_TREE"])
@pytest.mark.parametrize("value", ["{tmp}/elsewhere", "relative/path", ".git"])
def test_write_refuses_while_git_variables_name_a_repository(tmp_path, no_git_env, name, value):
    no_git_env.setenv(name, value.format(tmp=tmp_path))
    with pytest.raises(ValueError, match=f"git checkout.*{name}"):
        M.write(tmp_path / "out", _doc())
    assert not (tmp_path / "out").exists()


def test_empty_git_variables_do_not_block_writing(tmp_path, no_git_env):
    no_git_env.setenv("GIT_DIR", "")
    no_git_env.setenv("GIT_WORK_TREE", "")
    assert M.write(tmp_path / "out", _doc()).is_file()


def test_write_checks_again_after_creating_the_folder(tmp_path, no_git_env):
    real_mkdir = M.Path.mkdir

    def mkdir_then_init(self, *a, **k):
        real_mkdir(self, *a, **k)
        if self.name == "out":
            real_mkdir(self.parent / ".git")  # someone runs git init in between

    no_git_env.setattr(M.Path, "mkdir", mkdir_then_init)
    with pytest.raises(ValueError, match="git checkout"):
        M.write(tmp_path / "out", _doc())
    assert not (tmp_path / "out").exists()


def test_an_unreadable_second_check_leaves_no_new_folder(tmp_path, no_git_env):
    real, calls = M._refuse_git_checkout, []

    def fail_second(directory):
        calls.append(directory)
        if len(calls) == 2:
            raise OSError("cannot look")
        real(directory)

    no_git_env.setattr(M, "_refuse_git_checkout", fail_second)
    with pytest.raises(OSError, match="cannot look"):
        M.write(tmp_path / "out", _doc())
    assert not (tmp_path / "out").exists()


def test_a_folder_that_was_already_there_is_never_removed(tmp_path, no_git_env):
    (tmp_path / "out").mkdir()
    real, calls = M._refuse_git_checkout, []

    def fail_second(directory):
        calls.append(directory)
        if len(calls) == 2:
            raise ValueError("git checkout")
        real(directory)

    no_git_env.setattr(M, "_refuse_git_checkout", fail_second)
    with pytest.raises(ValueError):
        M.write(tmp_path / "out", _doc())
    assert (tmp_path / "out").is_dir()


# -- keep only the newest files (moved to the Trash, never deleted) ---------


@pytest.fixture
def trash(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".Trash").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    return home / ".Trash"


def _old_files(directory, count):
    """`count` metrics files of this module, oldest first."""
    directory.mkdir(exist_ok=True)
    made = []
    for n in range(count):
        path = directory / f"harness2.old-{n:03d}.metrics.json"
        path.write_text(json.dumps({"module_id": "harness2", "run_id": f"old-{n:03d}"}), encoding="utf-8")
        os.utime(path, (1_000_000 + n, 1_000_000 + n))
        made.append(path)
    return made


def _trashed(trash):
    return sorted(p.name for p in trash.rglob("*.metrics.json"))


def test_trim_moves_only_what_is_over_the_limit_oldest_first(tmp_path, trash):
    files = _old_files(tmp_path / "out", 53)
    moved = M.trim(tmp_path / "out")
    assert sorted(p.name for p in moved) == [p.name for p in files[:3]]
    assert _trashed(trash) == [p.name for p in files[:3]]
    assert sorted((tmp_path / "out").iterdir()) == files[3:]
    assert M.KEEP_FILES == 50


def test_trim_does_nothing_at_the_limit(tmp_path, trash):
    _old_files(tmp_path / "out", 50)
    assert M.trim(tmp_path / "out") == []
    assert list(trash.iterdir()) == []


def test_trim_always_keeps_the_protected_files(tmp_path, trash):
    files = _old_files(tmp_path / "out", 6)
    moved = M.trim(tmp_path / "out", keep=3, protect=[files[0]])
    assert files[0].is_file()
    assert sorted(p.name for p in moved) == [p.name for p in files[1:4]]


def test_trim_leaves_everything_that_is_not_its_own_file(tmp_path, trash):
    out = tmp_path / "out"
    files = _old_files(out, 2)
    others = {
        "notes.txt": "x",
        "mesh.run-1.metrics.json": json.dumps({"module_id": "mesh"}),
        "harness2.other.metrics.json": json.dumps({"module_id": "mesh"}),
        "harness2.broken.metrics.json": "{",
        "harness2.list.metrics.json": "[]",
        "harness2.Upper.metrics.json": json.dumps({"module_id": "harness2"}),
    }
    for name, text in others.items():
        (out / name).write_text(text, encoding="utf-8")
        os.utime(out / name, (1, 1))
    (out / "harness2.folder.metrics.json").mkdir()
    (out / "harness2.link.metrics.json").symlink_to(files[0])
    moved = M.trim(out, keep=1)
    assert [p.name for p in moved] == [files[0].name]
    for name in others:
        assert (out / name).is_file()
    assert (out / "harness2.link.metrics.json").is_symlink()


def test_trim_twice_never_overwrites_in_the_trash(tmp_path, trash):
    out = tmp_path / "out"
    _old_files(out, 2)
    M.trim(out, keep=1)
    _old_files(out, 2)
    M.trim(out, keep=1)
    assert _trashed(trash) == ["harness2.old-000.metrics.json"] * 2


def test_trim_without_a_trash_keeps_the_files(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "nobody"))
    files = _old_files(tmp_path / "out", 3)
    with pytest.raises(OSError):
        M.trim(tmp_path / "out", keep=1)
    assert all(p.is_file() for p in files)


def test_trim_leaves_oversized_and_deeply_nested_files(tmp_path, trash):
    out = tmp_path / "out"
    _old_files(out, 1)
    big = out / "harness2.big.metrics.json"
    big.write_text(json.dumps({"module_id": "harness2", "pad": "x" * M.MAX_BYTES}), encoding="utf-8")
    deep = out / "harness2.deep.metrics.json"
    deep.write_text("[" * 200_000, encoding="utf-8")
    for path in (big, deep):
        os.utime(path, (1, 1))
    assert M.trim(out, keep=1) == []
    assert big.is_file() and deep.is_file()


def test_trim_goes_by_the_time_inside_the_file_not_the_file_time(tmp_path, trash):
    out = tmp_path / "out"
    out.mkdir()
    for n, created in ((1, 300), (2, 100), (3, 200)):
        path = out / f"harness2.c{n}.metrics.json"
        path.write_text(json.dumps({"module_id": "harness2", "created_at": created}), encoding="utf-8")
        os.utime(path, (1_000_000 + n, 1_000_000 + n))
    assert [p.name for p in M.trim(out, keep=2)] == ["harness2.c2.metrics.json"]


@pytest.mark.parametrize("fail_at,left_in_trash", [(1, 0), (2, 1)])
def test_trim_reports_a_move_that_failed_part_way(tmp_path, trash, monkeypatch, fail_at, left_in_trash):
    _old_files(tmp_path / "out", 3)
    real, calls = os.rename, []

    def rename(src, dst):
        calls.append(src)
        if len(calls) == fail_at:
            raise OSError("cross-device link")
        real(src, dst)

    monkeypatch.setattr(os, "rename", rename)
    with pytest.raises(OSError, match=f"moved {left_in_trash} of 2"):
        M.trim(tmp_path / "out", keep=1)
    assert len(_trashed(trash)) == left_in_trash
    assert len(list(trash.iterdir())) == left_in_trash  # no empty folder is left behind


def test_files_on_another_volume_go_to_that_volumes_trash(tmp_path, trash, monkeypatch):
    volume = tmp_path / "volume"
    (volume / "out").mkdir(parents=True)
    real = M.Path.stat

    def stat(self, *args, **kwargs):
        info = real(self, *args, **kwargs)
        if self == volume or volume in self.parents:
            fields = list(info)
            fields[2] = info.st_dev + 1
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(M.Path, "stat", stat)
    monkeypatch.setattr(M, "_mount_root", lambda path: volume)
    (volume / ".Trashes").mkdir()  # the volume has a Trash
    assert M._trash_for(volume / "out") == volume / ".Trashes" / str(os.getuid())


def test_a_volume_without_a_trash_folder_is_left_alone(tmp_path, monkeypatch):
    volume = tmp_path / "volume"
    (volume / "out").mkdir(parents=True)
    real = M.Path.stat

    def stat(self, *args, **kwargs):
        info = real(self, *args, **kwargs)
        if self == volume or volume in self.parents:
            fields = list(info)
            fields[2] = info.st_dev + 1
            return os.stat_result(fields)
        return info

    monkeypatch.setattr(M.Path, "stat", stat)
    monkeypatch.setattr(M, "_mount_root", lambda path: volume)
    with pytest.raises(OSError, match="no Trash"):
        M._trash_for(volume / "out")
    assert not (volume / ".Trashes").exists()


def test_no_empty_folder_is_left_when_every_old_file_vanished(tmp_path, trash, monkeypatch):
    _old_files(tmp_path / "out", 3)

    def gone(src, dst):
        raise FileNotFoundError(src)

    monkeypatch.setattr(os, "rename", gone)
    assert M.trim(tmp_path / "out", keep=1) == []
    assert list(trash.iterdir()) == []


def test_a_file_too_large_to_write_leaves_no_new_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "MAX_BYTES", 10)
    with pytest.raises(ValueError, match="1 MiB"):
        M.write(tmp_path / "out", _doc())
    assert not (tmp_path / "out").exists()


def test_a_write_that_fails_leaves_no_new_folder(tmp_path, monkeypatch):
    def full(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", full)
    with pytest.raises(OSError, match="disk full"):
        M.write(tmp_path / "out", _doc())
    assert not (tmp_path / "out").exists()


# ---- scoped metrics: graded-only cost, ungraded_cost_usd_micro ----------------------------

def _row_graded(task, passed, total, *, label="agg1", base=False, all_pass=False, k=1, mode="agg"):
    return Scored(
        task_id=task,
        mode=mode,
        k=k,
        label=label,
        run_id="r-" + task,
        chosen_is_base=base,
        n_passed=passed,
        n_criteria=total,
        all_pass=all_pass,
    )


def _row_ungraded(task, *, label="agg1", base=False, all_pass=False, k=1, mode="agg"):
    return Scored(
        task_id=task,
        mode=mode,
        k=k,
        label=label,
        run_id="r-" + task,
        chosen_is_base=base,
        n_passed=None,
        n_criteria=None,
        all_pass=all_pass,
    )


def test_ungraded_ledgers_excluded_from_cost_and_appear_in_ungraded_cost():
    """Ledgers for ungraded tasks are excluded from cost_usd_micro / rollouts_r / sessions_p
    but their summed spend appears in ungraded_cost_usd_micro."""
    rows = [
        _row_graded("g/task-a", 1, 2),
        _row_ungraded("u/task-b"),
    ]
    ledgers = [
        {"task_id": "g/task-a", "R": 4, "P": 3, "usd": 0.5, "selection_usd": 0.1},
        {"task_id": "u/task-b", "R": 2, "P": 1, "usd": 0.3, "selection_usd": 0.05},
    ]
    m = _by_name(_doc(rows=rows, ledgers=ledgers))
    # graded ledger only: 0.5 + 0.1 = 0.6 → 600_000
    assert m["cost_usd_micro"]["points"][0]["value"] == 600_000
    assert m["rollouts_r"]["points"][0]["value"] == 4
    assert m["sessions_p"]["points"][0]["value"] == 3
    # ungraded ledger: 0.3 + 0.05 = 0.35 → 350_000
    assert m["ungraded_cost_usd_micro"]["points"][0]["value"] == 350_000
    assert m["ungraded_cost_usd_micro"]["sample_size"] == 1


def test_no_graded_ledger_omits_cost_but_emits_ungraded_cost():
    """When ledgers exist but none belong to a graded task, cost_usd_micro / rollouts_r /
    sessions_p are omitted; ungraded_cost_usd_micro is still emitted."""
    rows = [_row_ungraded("u/task-x")]
    ledgers = [
        {"task_id": "u/task-x", "R": 3, "P": 2, "usd": 0.75, "selection_usd": 0.25},
    ]
    m = _by_name(_doc(rows=rows, ledgers=ledgers))
    assert "cost_usd_micro" not in m
    assert "rollouts_r" not in m
    assert "sessions_p" not in m
    # 0.75 + 0.25 = 1.0 → 1_000_000
    assert m["ungraded_cost_usd_micro"]["points"][0]["value"] == 1_000_000
    assert m["ungraded_cost_usd_micro"]["sample_size"] == 1


def test_fell_back_and_domains_ignore_ungraded_tasks():
    """fell_back count and domains are collected only from summaries whose task is graded."""
    rows = [
        _row_graded("g/task-a", 1, 2),
        _row_ungraded("u/task-b"),
    ]
    # ledgers for both tasks (build filters them)
    ledgers = [
        {"task_id": "g/task-a", "R": 4, "P": 3, "usd": 0.5},
        {"task_id": "u/task-b", "R": 2, "P": 1, "usd": 0.3},
    ]
    m = _by_name(_doc(rows=rows, ledgers=ledgers, fell_back=5))
    # fell_back is passed through from _read_summaries which already filtered;
    # here we test that the sample_size uses only graded tasks
    assert m["fell_back"]["sample_size"] == 1  # only g/task-a is graded
    assert m["fell_back"]["points"][0]["value"] == 5


def test_multiple_ungraded_ledgers_same_task():
    """Multiple ledgers for the same ungraded task count once in sample_size."""
    rows = [
        _row_graded("g/task-a", 1, 2),
        _row_ungraded("u/task-b"),
    ]
    ledgers = [
        {"task_id": "g/task-a", "R": 4, "P": 3, "usd": 0.5},
        {"task_id": "u/task-b", "R": 2, "P": 1, "usd": 0.3},
        {"task_id": "u/task-b", "R": 1, "P": 1, "usd": 0.2},  # same ungraded task
    ]
    m = _by_name(_doc(rows=rows, ledgers=ledgers))
    # ungraded: two ledgers for same task → sample_size = 1
    assert m["ungraded_cost_usd_micro"]["sample_size"] == 1
    # cost: 0.3 + 0.2 = 0.5 → 500_000
    assert m["ungraded_cost_usd_micro"]["points"][0]["value"] == 500_000


# ---- A5a: missing ledger for a graded task omits cost metrics -----------------------------

def test_missing_ledger_omits_cost_rollouts_sessions():
    """2 graded tasks but a ledger for only one: cost_usd_micro, rollouts_r, sessions_p are absent;
    other metrics (pass_num, pass_den, ungraded_tasks, ungraded_cost_usd_micro) are present."""
    rows = [
        _row_graded("g/task-a", 1, 2),
        _row_graded("g/task-b", 0, 2),
    ]
    # Only a ledger for task-a; task-b has no ledger.
    ledgers = [
        {"task_id": "g/task-a", "R": 4, "P": 3, "usd": 0.5, "selection_usd": 0.1},
        {"task_id": "u/task-x", "R": 2, "P": 1, "usd": 0.3},  # ungraded ledger still OK
    ]
    m = _by_name(_doc(rows=rows, ledgers=ledgers))
    assert "cost_usd_micro" not in m
    assert "rollouts_r" not in m
    assert "sessions_p" not in m
    # Other metrics must still be present.
    assert "pass_num" in m
    assert "ungraded_tasks" in m
    # ungraded_cost_usd_micro should still appear for the truly ungraded ledger.
    assert "ungraded_cost_usd_micro" in m
    assert m["ungraded_cost_usd_micro"]["sample_size"] == 1


def test_all_graded_tasks_have_ledgers_cost_is_present():
    """When every graded task has a matching ledger, cost_usd_micro / rollouts_r / sessions_p
    are emitted with the correct values (unchanged from the baseline)."""
    rows = [
        _row_graded("g/task-a", 1, 2),
        _row_graded("g/task-b", 0, 3),
    ]
    ledgers = [
        {"task_id": "g/task-a", "R": 4, "P": 3, "usd": 0.5, "selection_usd": 0.1},
        {"task_id": "g/task-b", "R": 2, "P": 1, "usd": 0.3},
    ]
    m = _by_name(_doc(rows=rows, ledgers=ledgers))
    # (0.5 + 0.1) + 0.3 = 0.9 → 900_000
    assert m["cost_usd_micro"]["points"][0]["value"] == 900_000
    assert m["rollouts_r"]["points"][0]["value"] == 6
    assert m["sessions_p"]["points"][0]["value"] == 4
