"""JobBench rubric scoring, with a stand-in for the official judge program."""

import errno
import json
import os
import resource
import sqlite3
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from harness2 import config
from harness2.benchmarks import jb_judge
from harness2.benchmarks import jobbench
from harness2.benchmarks.jobbench import JobBenchAdapter
from harness2.core.judge import judge_one

TASK = "analyst/task1"
_REAL_CHECK = jb_judge._check_environment
RUBRICS = {
    "rubrics": [
        {"rubric": "Total", "weight": 3, "criterion": ["states the total", "total is right"]},
        {"rubric": "Style", "weight": 1, "criterion": ["is short"]},
    ]
}

# Records how it was called, then writes the report the test asked for in `mode.txt`.
FAKE_JUDGE = r'''
# Has the patch's JUDGE_REASONING_EFFORT, which is what the check looks for.
import argparse, json, os, sys, time
from pathlib import Path
parser = argparse.ArgumentParser()
for name in ("output-dir", "rubrics-file", "details-file", "judge-model", "api-base",
             "max-workers", "max-retries", "timeout-per-rubric", "evaluated-model"):
    parser.add_argument("--" + name)
args = parser.parse_args()
here = Path(__file__).parent
output = Path(args.output_dir)
files = {p.relative_to(output).as_posix(): p.read_text(errors="replace")[:200]
         for p in sorted(output.rglob("*")) if p.is_file()}
started = time.time()
mode = (here / "mode.txt").read_text() if (here / "mode.txt").exists() else "ok"
if mode == "slow":
    time.sleep(0.5)
elif mode == "hang":
    time.sleep(30)
with open(here / "calls.jsonl", "a") as log:
    log.write(json.dumps({"files": files, "env": dict(os.environ), "output": str(output),
                          "model": args.judge_model, "api_base": args.api_base,
                          "from": started, "to": time.time()}) + "\n")
passed = {"result": {"criteria_count": 2, "criteria_passed": 2, "overall_reasoning": "fine"}}
missed = {"result": {"criteria_count": 1, "criteria_passed": 0, "overall_reasoning": "long"}}
report = {"judge_model": args.judge_model, "total_score": 3, "max_score": 4,
          "total_count": 2, "rubrics": [passed, missed]}
if mode == "error":
    report = {"error": "No judge API key provided"}
elif mode == "worker-failed":
    missed["result"]["overall_reasoning"] = "Judge raised an exception: connection refused"
elif mode == "partial":
    report["rubrics"] = [passed]
elif mode == "crash":
    sys.exit(3)
Path(args.details_file).write_text(json.dumps(report))
'''


@pytest.fixture
def repo(tmp_path, monkeypatch):
    repo = tmp_path / "job-bench-eval"
    (repo / "eval").mkdir(parents=True)
    (repo / "eval" / "judge.py").write_text(FAKE_JUDGE, encoding="utf-8")
    monkeypatch.setattr(config, "jb_repo", lambda: repo)
    monkeypatch.setattr(config, "jb_judge_python", lambda: Path(sys.executable))
    monkeypatch.setattr(config, "JUDGE_MODEL", "lmstudio/grader")
    monkeypatch.setattr(config, "JUDGE_BASE_URL", "http://127.0.0.1:1234/v1")
    monkeypatch.setattr(config, "JUDGE_API_KEY", "")
    # What the judge's Python has is checked on its own, below.
    monkeypatch.setattr(jb_judge, "_check_environment", lambda python: None)
    return repo / "eval"


@pytest.fixture
def adapter(tmp_path):
    task = tmp_path / "dataset" / "analyst" / "task1"
    (task / "task_folder").mkdir(parents=True)
    (task / "RUBRICS.json").write_text(json.dumps(RUBRICS), encoding="utf-8")
    return JobBenchAdapter(tmp_path / "dataset", runs_root=tmp_path / "runs", model="lmstudio/m")


@pytest.fixture
def run_dir(tmp_path):
    run = tmp_path / "runs" / "r1"
    (run / "work" / "deliverable" / "sub").mkdir(parents=True)
    (run / "work" / "deliverable" / "answer.txt").write_text("TOTAL=7", encoding="utf-8")
    (run / "work" / "deliverable" / "sub" / "note.md").write_text("note", encoding="utf-8")
    (run / "result.json").write_text('{"status": "success"}', encoding="utf-8")
    return run


def calls(repo):
    path = repo / "calls.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_weighted_score(repo, adapter, run_dir):
    got = adapter.score(run_dir, TASK)
    assert (got["n_passed"], got["n_criteria"], got["all_pass"]) == (3.0, 4.0, False)
    assert (got["criteria_passed"], got["criteria_count"], got["metric"]) == (2, 3, "weighted")


def test_core_judge_reads_the_score(repo, adapter, run_dir):
    scored = judge_one(adapter, TASK, "parallel", 2, "A", "r1", run_dir)
    assert (scored.graded, scored.frac, scored.error) == (True, 0.75, "")


def test_judge_gets_only_the_deliverables(repo, adapter, run_dir, tmp_path):
    (run_dir / "stream.jsonl").write_text("{}", encoding="utf-8")
    (run_dir / "work" / "AGENTS.md").write_text("harness", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("SECRET", encoding="utf-8")
    (run_dir / "work" / "deliverable" / "link.txt").symlink_to(secret)
    (run_dir / "work" / "deliverable" / "linkdir").symlink_to(tmp_path)
    adapter.score(run_dir, TASK)
    (call,) = calls(repo)
    assert call["files"] == {"answer.txt": "TOTAL=7", "sub/note.md": "note"}
    assert call["model"] == "grader"
    assert call["api_base"] == "http://127.0.0.1:1234/v1"


def test_judge_does_not_inherit_the_hosts_secrets(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-host")
    monkeypatch.setenv("SOMETHING_PRIVATE", "x")
    adapter.score(run_dir, TASK)
    env = calls(repo)[0]["env"]
    assert env["JUDGE_API_KEY"] == "local"
    assert "OPENAI_API_KEY" not in env and "SOMETHING_PRIVATE" not in env


def test_oversized_file_is_noted_not_copied(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setattr(jobbench, "OFFICE_MAX_BYTES", 10)
    (run_dir / "work" / "deliverable" / "big.xlsx").write_bytes(b"x" * 11)
    adapter.score(run_dir, TASK)
    files = calls(repo)[0]["files"]
    assert "big.xlsx" not in files and "not shown" in files["big.xlsx.too-large.txt"]


def test_report_is_reused_until_something_changes(repo, adapter, run_dir, monkeypatch):
    first = adapter.score(run_dir, TASK)
    assert adapter.score(run_dir, TASK) == first
    assert len(calls(repo)) == 1
    (run_dir / "work" / "deliverable" / "answer.txt").write_text("TOTAL=8", encoding="utf-8")
    adapter.score(run_dir, TASK)
    assert len(calls(repo)) == 2
    monkeypatch.setattr(config, "JUDGE_MODEL", "other-grader")
    adapter.score(run_dir, TASK)
    assert len(calls(repo)) == 3


def test_cached_report_needs_no_judge(repo, adapter, run_dir, monkeypatch):
    first = adapter.score(run_dir, TASK)
    monkeypatch.setattr(config, "jb_judge_python", lambda: Path("/nonexistent"))
    assert adapter.score(run_dir, TASK) == first


@pytest.mark.parametrize("mode", ["error", "worker-failed", "partial", "crash"])
def test_judge_failure_is_not_a_zero(repo, adapter, run_dir, mode):
    (repo / "mode.txt").write_text(mode)
    assert adapter.score(run_dir, TASK) is None
    # And it does not stick: the next attempt judges again.
    (repo / "mode.txt").write_text("ok")
    assert adapter.score(run_dir, TASK)["n_passed"] == 3.0
    assert len(calls(repo)) == 2


def test_nothing_delivered_is_a_zero_without_asking_the_judge(repo, adapter, tmp_path):
    empty = tmp_path / "runs" / "r2"
    (empty / "work" / "deliverable").mkdir(parents=True)
    (empty / "result.json").write_text('{"status": "failed"}', encoding="utf-8")
    got = adapter.score(empty, TASK)
    assert (got["n_passed"], got["n_criteria"], got["no_output"]) == (0.0, 4.0, True)
    assert got["criteria_count"] == 3
    assert calls(repo) == []


@pytest.mark.parametrize(
    "setting,value",
    [
        ("JUDGE_MODEL", ""),
        ("JUDGE_BASE_URL", "https://judge.example.com/v1"),  # elsewhere, and no key given
        ("jb_judge_python", lambda: Path("/nonexistent")),
        ("jb_repo", lambda: Path("/nonexistent")),
    ],
)
def test_without_a_usable_judge_there_is_no_score(
    repo, adapter, run_dir, monkeypatch, setting, value
):
    monkeypatch.setattr(config, setting, value)
    assert adapter.score(run_dir, TASK) is None
    assert calls(repo) == []


def test_remote_judge_with_a_key(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setattr(config, "JUDGE_BASE_URL", "https://judge.example.com/v1")
    monkeypatch.setattr(config, "JUDGE_API_KEY", "given-for-the-judge")
    assert adapter.score(run_dir, TASK) is not None
    assert calls(repo)[0]["env"]["JUDGE_API_KEY"] == "given-for-the-judge"


def test_run_that_never_started_has_no_score(repo, adapter, tmp_path):
    assert adapter.score(tmp_path / "runs" / ".missing" / "r9", TASK) is None
    assert adapter.score(tmp_path / "runs" / "work" / "missing", TASK) is None
    no_result = tmp_path / "runs" / "r3"
    (no_result / "work" / "deliverable").mkdir(parents=True)
    assert adapter.score(no_result, TASK) is None
    refused = tmp_path / "runs" / "r4"
    (refused / "work" / "deliverable").mkdir(parents=True)
    (refused / "result.json").write_text('{"status": "launch_error"}', encoding="utf-8")
    assert adapter.score(refused, TASK) is None
    assert calls(repo) == []


def test_report_depends_on_the_judge_and_where_it_is_asked(repo, adapter, run_dir, monkeypatch):
    adapter.score(run_dir, TASK)
    monkeypatch.setattr(config, "JUDGE_BASE_URL", "http://127.0.0.1:9999/v1")
    adapter.score(run_dir, TASK)
    assert len(calls(repo)) == 2
    (repo / "judge.py").write_text(FAKE_JUDGE + "\n# updated\n", encoding="utf-8")
    adapter.score(run_dir, TASK)
    assert len(calls(repo)) == 3


def test_unpatched_judge_is_refused(repo, adapter, run_dir):
    (repo / "judge.py").write_text(FAKE_JUDGE.replace("JUDGE_REASONING_EFFORT", "X"))
    assert adapter.score(run_dir, TASK) is None


def test_judge_works_in_a_place_solvers_cannot_read(repo, adapter, run_dir, tmp_path):
    adapter.score(run_dir, TASK)
    assert Path(calls(repo)[0]["output"]).is_relative_to((tmp_path / "runs" / ".judge").resolve())


def test_hidden_files_do_not_push_the_answer_out(repo, adapter, run_dir):
    for number in range(300):
        (run_dir / "work" / "deliverable" / f".junk{number}").write_text("x", encoding="utf-8")
    adapter.score(run_dir, TASK)
    assert "answer.txt" in calls(repo)[0]["files"]


def test_unreadable_file_counts_as_not_delivered_but_our_errors_do_not(
    repo, adapter, run_dir, monkeypatch
):
    (run_dir / "work" / "deliverable" / "locked.txt").write_text("x", encoding="utf-8")
    (run_dir / "work" / "deliverable" / "locked.txt").chmod(0)
    assert adapter.score(run_dir, TASK) is not None
    assert "locked.txt" not in calls(repo)[0]["files"]

    def too_many_files(*args):
        raise OSError(errno.EMFILE, "Too many open files")

    monkeypatch.setattr(jobbench, "_open_in_run", too_many_files)
    (run_dir / "work" / "deliverable" / "other.txt").write_text("y", encoding="utf-8")
    assert adapter.score(run_dir, TASK) is None


def test_very_deep_name_still_reaches_the_judge(repo, adapter, run_dir):
    folder = run_dir / "work" / "deliverable"
    for _ in range(4):
        folder = folder / ("d" * 100)
        folder.mkdir()
    (folder / "deep.txt").write_text("deep", encoding="utf-8")
    assert adapter.score(run_dir, TASK) is not None
    assert any(name.endswith("deep.txt") for name in calls(repo)[0]["files"])


def test_archive_that_unpacks_to_too_much_is_not_given_to_the_judge(
    repo, adapter, run_dir, monkeypatch
):
    monkeypatch.setattr(jobbench, "ZIP_MAX_BYTES", 1000)
    with zipfile.ZipFile(run_dir / "work" / "deliverable" / "bomb.docx", "w") as archive:
        archive.writestr("word/document.xml", "a" * 5000)
    adapter.score(run_dir, TASK)
    assert "not shown" in calls(repo)[0]["files"]["bomb.docx.too-large.txt"]


def test_sqlite_file_is_rendered_within_bounds(repo, adapter, run_dir):
    path = run_dir / "work" / "deliverable" / "data.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t (a INTEGER, big BLOB GENERATED ALWAYS AS (zeroblob(900000)) VIRTUAL)")
    con.executemany("INSERT INTO t (a) VALUES (?)", [(n,) for n in range(30)])
    con.commit()
    con.close()
    assert path.stat().st_size < 20_000
    adapter.score(run_dir, TASK)
    shown = calls(repo)[0]["files"]
    assert "data.db" not in shown
    assert "CREATE TABLE t" in shown["data.db.txt"]
    text = (jobbench.jb_judge.sqlite_text(path))
    assert len(text) < 250_000


def test_judge_that_grows_too_large_is_stopped_and_gives_no_score(
    repo, adapter, run_dir, monkeypatch
):
    (repo / "mode.txt").write_text("hang")
    monkeypatch.setattr(jb_judge, "MAX_RSS_BYTES", 1)
    start = time.monotonic()
    assert adapter.score(run_dir, TASK) is None
    assert time.monotonic() - start < 10


def test_only_two_judges_run_at_once(repo, adapter, tmp_path):
    (repo / "mode.txt").write_text("slow")
    runs = []
    for number in range(6):
        run = tmp_path / "runs" / f"c{number}"
        (run / "work" / "deliverable").mkdir(parents=True)
        (run / "work" / "deliverable" / "a.txt").write_text(str(number), encoding="utf-8")
        (run / "result.json").write_text('{"status": "success"}', encoding="utf-8")
        runs.append(run)
    scores = []
    threads = [
        threading.Thread(target=lambda r=r: scores.append(adapter.score(r, TASK))) for r in runs
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(scores) == 6 and all(scores)
    spans = [(c["from"], c["to"]) for c in calls(repo)]
    busiest = max(sum(a <= start < b for a, b in spans) for start, _ in spans)
    assert busiest <= 2


def _python_that(tmp_path, name, *, prints="", fails="", counter=None):
    script = tmp_path / name
    count = f"echo x >> {counter}\n" if counter else ""
    script.write_text(
        "#!/bin/sh\n" + count
        + (f"echo '{fails}' >&2\nexit 1\n" if fails else f"echo '{prints}'\n")
    )
    script.chmod(0o755)
    return script


def test_judge_python_must_have_the_readers_and_a_new_enough_mammoth(tmp_path, monkeypatch):
    jb_judge._environment_ok.clear()
    ok = _python_that(tmp_path, "ok", prints="(1, 11, 0)")
    assert jb_judge._check_environment(ok) is None
    lacking = _python_that(tmp_path, "lacking", fails="missing: pandas, mammoth")
    assert "missing: pandas, mammoth" in jb_judge._check_environment(lacking)
    old = _python_that(tmp_path, "old", prints="(1, 10, 1)")
    assert "too old" in jb_judge._check_environment(old)
    garbled = _python_that(tmp_path, "garbled", prints="what")
    assert jb_judge._check_environment(garbled) is not None


def test_good_environment_answer_is_remembered(tmp_path):
    jb_judge._environment_ok.clear()
    counter = tmp_path / "count"
    ok = _python_that(tmp_path, "ok", prints="(1, 11, 0)", counter=counter)
    for _ in range(3):
        assert jb_judge._check_environment(ok) is None
    assert counter.read_text().count("x") == 1
    bad = _python_that(tmp_path, "bad", fails="missing: pandas", counter=counter)
    jb_judge._check_environment(bad)
    jb_judge._check_environment(bad)
    assert counter.read_text().count("x") == 3  # a failure is looked at again


def test_missing_reader_means_no_score_and_nothing_stored(repo, adapter, run_dir, monkeypatch, tmp_path):
    jb_judge._environment_ok.clear()
    monkeypatch.setattr(jb_judge, "_check_environment", _REAL_CHECK)
    lacking = _python_that(tmp_path, "lacking", fails="missing: pandas")
    monkeypatch.setattr(config, "jb_judge_python", lambda: lacking)
    assert adapter.score(run_dir, TASK) is None
    assert calls(repo) == []
    # With the reader installed the same run is judged, not served a stale zero.
    fixed = _python_that(tmp_path, "fixed", prints="(1, 11, 0)")
    monkeypatch.setattr(config, "jb_judge_python", lambda: fixed)
    monkeypatch.setattr(jb_judge, "run", lambda output, rubrics, details, label: _fake_run(details))
    assert adapter.score(run_dir, TASK)["n_passed"] == 3.0


def _fake_run(details):
    details.write_text(json.dumps({
        "judge_model": "g", "total_score": 3, "max_score": 4, "total_count": 1,
        "rubrics": [{"result": {"criteria_count": 2, "criteria_passed": 2}}],
    }))
    return True


def _wide_bomb(path, columns=1900, rows=3):
    """A small file whose every row, read whole, is columns x 900 KB."""
    con = sqlite3.connect(path)
    cells = ", ".join(f"c{n} BLOB GENERATED ALWAYS AS (zeroblob(900000)) VIRTUAL" for n in range(columns))
    con.execute(f"CREATE TABLE t (a INTEGER, {cells})")
    con.executemany("INSERT INTO t (a) VALUES (?)", [(n,) for n in range(rows)])
    con.commit()
    con.close()


def test_a_database_with_huge_rows_does_not_swell_the_host(tmp_path):
    path = tmp_path / "wide.db"
    _wide_bomb(path, columns=95, rows=20)  # as wide as the renderer allows
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes, on macOS
    start = time.monotonic()
    text = jb_judge.sqlite_text(path)
    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before < 300 * 1024 * 1024
    assert time.monotonic() - start < 30
    assert len(text) < 250_000 and "CREATE TABLE t" in text and "total_rows: 20" in text


def test_a_table_wider_than_the_renderer_allows_is_refused_cheaply(tmp_path):
    path = tmp_path / "wider.db"
    _wide_bomb(path, columns=1900)
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    start = time.monotonic()
    text = jb_judge.sqlite_text(path)
    assert time.monotonic() - start < 10
    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before < 300 * 1024 * 1024
    assert "too many columns" in text and len(text) < 1000


def test_rendering_that_grows_too_large_is_stopped(tmp_path, monkeypatch):
    path = tmp_path / "any.db"
    sqlite3.connect(path).close()
    monkeypatch.setattr(jb_judge, "_RENDER", "import time\ntime.sleep(30)")
    monkeypatch.setattr(jb_judge, "RENDER_MAX_RSS", 1)
    start = time.monotonic()
    assert "too large or not readable" in jb_judge.sqlite_text(path)
    assert time.monotonic() - start < 10


def test_a_wide_database_is_rendered_in_little_memory(tmp_path, monkeypatch):
    path = tmp_path / "wide.db"
    _wide_bomb(path, columns=95, rows=300)
    peaks = []
    real = jb_judge._rss
    monkeypatch.setattr(jb_judge, "_rss", lambda pid: peaks.append(real(pid)) or peaks[-1])
    assert "CREATE TABLE t" in jb_judge.sqlite_text(path)
    assert max(peaks, default=0) < 200 * 1024 * 1024


def test_ordinary_database_is_shown_as_rows(tmp_path):
    path = tmp_path / "plain.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE people (name TEXT, age INTEGER)")
    con.execute("INSERT INTO people VALUES ('Ada', 36), ('Bo', NULL)")
    con.commit()
    con.close()
    text = jb_judge.sqlite_text(path)
    assert "name,age" in text and "Ada,36" in text and "Bo," in text and "total_rows: 2" in text


def test_rendering_and_judging_share_the_two_places(repo, adapter, run_dir, tmp_path):
    _wide_bomb(run_dir / "work" / "deliverable" / "wide.db", columns=300)
    assert adapter.score(run_dir, TASK) is not None
    assert "wide.db.txt" in calls(repo)[0]["files"]


def test_renderer_that_cannot_start_leaves_no_cached_score(repo, adapter, run_dir, monkeypatch):
    path = run_dir / "work" / "deliverable" / "data.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t (a INTEGER)")
    con.commit()
    con.close()

    # Monkeypatch python_executable so sqlite_text raises OSError (not a placeholder).
    from harness2.platform import pyexec as pyexec_mod

    monkeypatch.setattr(
        pyexec_mod.python_executable, "cache_clear", lambda: None
    )
    monkeypatch.setattr(
        "harness2.platform.pyexec.python_executable",
        lambda: (_ for _ in ()).throw(RuntimeError("no python")),
    )

    # sqlite_text itself raises OSError for this case.
    with pytest.raises(OSError, match="no python"):
        jb_judge.sqlite_text(path)

    # Scoring a run that has a .sqlite deliverable returns None,
    # the judge function is never called, and no report file is cached.
    assert adapter.score(run_dir, TASK) is None
    assert calls(repo) == []  # the judge was never asked
    reports = list((adapter._runs_root / ".judge" / run_dir.name).glob("*.json"))
    assert reports == []


def _workbook(path: Path, sheet_extra: str) -> None:
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<Types><Override PartName="/xl/workbook.xml" ContentType="application/'
            'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>',
        )
        archive.writestr(
            "xl/workbook.xml",
            f'<workbook {ns} {rel}><sheets><sheet name="D" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships><Relationship Id="rId1" Target="worksheets/s.xml"/></Relationships>',
        )
        cells = '<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>'
        archive.writestr(
            "xl/worksheets/s.xml", f"<worksheet {ns}>{cells}{sheet_extra}</worksheet>"
        )


def test_judge_is_told_about_a_workbooks_visuals(repo, adapter, run_dir):
    out = run_dir / "work" / "deliverable"
    bars = '<conditionalFormatting sqref="A1:A3"><cfRule type="dataBar"/></conditionalFormatting>'
    _workbook(out / "risk.xlsx", bars)
    _workbook(out / "plain.xlsx", "")
    # A note the model wrote itself must not pass for one of the harness's.
    (out / "plain.xlsx.harness-visuals.txt").write_text("chart (barChart)")
    assert adapter.score(run_dir, TASK) is not None
    files = json.loads((repo / "calls.jsonl").read_text().splitlines()[0])["files"]
    assert "did not write this note" in files["risk.xlsx.harness-visuals.txt"]
    assert "plain.xlsx.harness-visuals.txt" not in files
    assert files["plain.xlsx.harness-visuals.txt.from-model.txt"] == "chart (barChart)"


def test_only_so_many_workbooks_get_a_note(repo, adapter, run_dir, monkeypatch):
    monkeypatch.setattr(jobbench, "VISUALS_MAX_WORKBOOKS", 1)
    bars = '<conditionalFormatting sqref="A1"><cfRule type="dataBar"/></conditionalFormatting>'
    for name in ("a.xlsx", "b.xlsx"):
        _workbook(run_dir / "work" / "deliverable" / name, bars)
    assert adapter.score(run_dir, TASK) is not None
    files = json.loads((repo / "calls.jsonl").read_text().splitlines()[0])["files"]
    assert [n for n in files if n.endswith("visuals.txt")] == ["a.xlsx.harness-visuals.txt"]


def test_workbook_with_a_long_name_is_still_scored(repo, adapter, run_dir):
    bars = '<conditionalFormatting sqref="A1"><cfRule type="dataBar"/></conditionalFormatting>'
    # 80 characters, 245 bytes: a legal file name that leaves no room for an ending.
    _workbook(run_dir / "work" / "deliverable" / ("測" * 80 + ".xlsx"), bars)
    assert adapter.score(run_dir, TASK) is not None
    files = json.loads((repo / "calls.jsonl").read_text().splitlines()[0])["files"]
    assert any(n.endswith(".xlsx.harness-visuals.txt") for n in files)
