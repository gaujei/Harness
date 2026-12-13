# Copyright 2026 Google LLC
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

"""JobBench adapter: tasks, splits, prompts, launcher bodies, deliverables and scores.

macOS port (BENCH-B): needs the upstream `dataset/` tree, which is not in this repo. Rollouts
run through `jb_opencode_runner`. The core sweep can drive this adapter (rollouts and
selection), and `score` grades a run with JobBench's judge (see `jb_judge`). `harness2 run|judge|report
--bench jb` drive it from the command line.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import io
import json
import logging
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Mapping

from .. import config
from ..core import runmark
from ..core.spec import BenchPrompts, BenchSpec, ChannelSpec, resolve_channel_model
from ..substrate.base import Install, Launcher, RunRequest
from ..substrate.opencode import OpencodeSubstrate, render_events
from . import jb_judge, office_text
from .jb_prompts import jobbench_prompts
from .tasks import discover_jb

log = logging.getLogger(__name__)

TRAJECTORY_MAX_CHARS = 200_000
DELIVERABLE_MAX_FILES = 200
DELIVERABLE_MAX_BYTES = 200_000
OFFICE_MAX_BYTES = 20 * 1024 * 1024  # an Office file must be read whole to be unpacked
DELIVERABLE_MAX_ENTRIES = 10_000
DELIVERABLE_MAX_DEPTH = 32
# Core turns a deliverable name into a file name, which the file system limits to 255 bytes.
DELIVERABLE_MAX_NAME = 200


def _run_dir_name(run_id: str) -> str:
    """One flat directory name per run_id (core ids look like "<namespace>/<task>/<label>").

    Flat, so that no run directory can sit inside another; the digest keeps names unique.
    """
    parts = run_id.split("/")
    if any(not p or p.startswith(".") or "\\" in p or "\0" in p for p in parts):
        raise ValueError(f"unsafe run id: {run_id!r}")
    digest = hashlib.sha1(run_id.encode("utf-8")).hexdigest()[:10]
    return "__".join(parts).encode("utf-8")[:120].decode("utf-8", "ignore") + "-" + digest


def _open_in_run(run_dir: Path, parts: tuple[str, ...], flags: int) -> int:
    """Open run_dir/<parts>, following no link at any step.

    The solver can write everything below `work/`, and a process it left behind may still be
    changing it. Checking a path and then opening it by name would let a directory be swapped
    for a link in between, and the host, which no sandbox confines, would read wherever it
    points: the grading criteria, for one. So each directory is opened from the one before.
    """
    fd = os.open(run_dir, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in parts[:-1]:
            below = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = below
        return os.open(parts[-1], flags | os.O_NOFOLLOW, dir_fd=fd)
    finally:
        os.close(fd)


def _deliverables(run_dir: Path, *, strict: bool = False) -> list[Path]:
    """Non-empty regular files under work/deliverable/. Symlinks are never followed.

    The solver controls this tree: what cannot be examined is left out, the walk stops after
    DELIVERABLE_MAX_ENTRIES entries of any kind, and it goes DELIVERABLE_MAX_DEPTH directories
    down at most (each is opened from the top). With `strict`, an error that is not the
    solver's doing (see `_SOLVER_ERRORS`) is raised, not taken to mean nothing is there.
    """
    run_dir = Path(run_dir)
    found: list[Path] = []
    pending = [("work", "deliverable")]
    seen = 0
    while pending and seen < DELIVERABLE_MAX_ENTRIES:
        parts = pending.pop()
        try:
            fd = _open_in_run(run_dir, parts, os.O_RDONLY | os.O_DIRECTORY)
        except OSError as exc:
            if strict and exc.errno not in _SOLVER_ERRORS:
                raise
            continue
        try:
            # scandir yields entries as they are read, so a huge directory is not listed whole.
            with os.scandir(fd) as entries:
                for entry in entries:
                    seen += 1
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        info = None
                    if info is None:
                        pass
                    elif stat.S_ISDIR(info.st_mode):
                        if len(parts) - 2 < DELIVERABLE_MAX_DEPTH:
                            pending.append((*parts, entry.name))
                    elif stat.S_ISREG(info.st_mode) and info.st_size > 0:
                        found.append(run_dir.joinpath(*parts, entry.name))
                    if seen >= DELIVERABLE_MAX_ENTRIES:
                        break
        except OSError as exc:
            if strict and exc.errno not in _SOLVER_ERRORS:
                raise
            continue
        finally:
            os.close(fd)
    return sorted(found)


def _read_deliverable(run_dir: Path, path: Path) -> str:
    """The file as text, or a description of why it is not shown."""
    try:
        # NONBLOCK and the fstat check: the path may have become a pipe.
        parts = path.relative_to(run_dir).parts
        fd = _open_in_run(run_dir, parts, os.O_RDONLY | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                return "(unreadable file: not a regular file)"
            office = path.suffix.lower() in office_text.SUFFIXES
            data = stream.read((OFFICE_MAX_BYTES if office else DELIVERABLE_MAX_BYTES) + 1)
    except OSError as exc:
        return f"(unreadable file: {exc.strerror})"
    if office:
        if len(data) > OFFICE_MAX_BYTES:
            return f"(file too large to read, {info.st_size} bytes)"
        try:
            text, truncated = office_text.office_text(data, path.suffix, DELIVERABLE_MAX_BYTES)
        except ValueError:
            return f"(unreadable {path.suffix.lower()} file, {info.st_size} bytes)"
        return text + ("\n(truncated)" if truncated else "")
    if b"\0" in data:
        return f"(binary file, {info.st_size} bytes)"
    text = data[:DELIVERABLE_MAX_BYTES].decode("utf-8", errors="replace")
    if len(data) > DELIVERABLE_MAX_BYTES:
        text += f"\n(truncated; {info.st_size} bytes in total)"
    return text


# Errors that mean the solver left a file unreadable (counted as not delivered); any other,
# such as running out of file descriptors, is ours and must not turn into a lower score.
_SOLVER_ERRORS = {
    errno.EACCES, errno.EPERM, errno.ENOENT, errno.ELOOP, errno.ENOTDIR, errno.ENXIO,
    errno.EISDIR, errno.ENAMETOOLONG,
}
STAGE_MAX_FILES = 1000
STAGE_MAX_BYTES = 300 * 1024 * 1024
ZIP_MAX_BYTES = 500 * 1024 * 1024  # unpacked, for the Word, Excel and PowerPoint files
SQLITE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
VISUALS_SUFFIX = ".harness-visuals.txt"
# The notes are made in this process, so all the workbooks of one run share these.
VISUALS_MAX_WORKBOOKS = 20
VISUALS_MAX_XML_BYTES = 40 * 1024 * 1024


def _too_big_when_unpacked(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return sum(info.file_size for info in archive.infolist()) > ZIP_MAX_BYTES
    except (zipfile.BadZipFile, OSError):
        return False  # not an archive: the judge says so itself


def _copy_deliverables(run_dir: Path, destination: Path) -> str:
    """Copy the deliverables into `destination`, following no link; return their digest.

    The judge runs outside the sandbox on what the solver wrote, so nothing reaches it that
    could make it use unbounded memory or read elsewhere: a file that is too big, or
    unpacks to too much, is replaced by a note, and SQLite files by a bounded rendering.
    A file the solver left unreadable counts as not delivered. Raises OSError for an
    error of ours.
    """
    root = run_dir / "work" / "deliverable"
    digest = hashlib.sha256()
    # Names the solver hid come last, so that a flood of them cannot push the answer out.
    paths = sorted(
        _deliverables(run_dir, strict=True),
        key=lambda p: (any(part.startswith(".") for part in p.relative_to(root).parts), p),
    )
    used = 0
    workbooks: list[Path] = []
    for path in paths[:STAGE_MAX_FILES]:
        try:
            fd = _open_in_run(run_dir, path.relative_to(run_dir).parts, os.O_RDONLY | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    continue
                data = stream.read(OFFICE_MAX_BYTES + 1)
        except OSError as exc:
            if exc.errno in _SOLVER_ERRORS:
                continue
            raise
        name = Path(_short_name(path.relative_to(root).as_posix()))
        suffix = path.suffix.lower()
        used += len(data)
        if len(data) > OFFICE_MAX_BYTES or used > STAGE_MAX_BYTES:
            reason = "over the size limit"
        elif suffix in office_text.SUFFIXES and _too_big_when_unpacked(data):
            reason = "unpacks to too much"
        else:
            reason = None
        # Only the harness writes notes with this ending.
        if name.name.lower().endswith(VISUALS_SUFFIX):
            name = name.with_name(name.name[:150] + ".from-model.txt")
        if reason:
            name = name.with_name(name.name[:100] + ".too-large.txt")
            data = f"(file {reason}, not shown)".encode()
        elif suffix in SQLITE_SUFFIXES:
            holder = destination.parent / "sqlite"
            holder.mkdir(exist_ok=True)
            source = holder / "input.db"
            source.write_bytes(data)
            name = name.with_name(name.name + ".txt")
            data = jb_judge.sqlite_text(source).encode("utf-8", "replace")
            source.unlink()
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        digest.update(os.fsencode(name) + b"\0" + hashlib.sha256(data).digest())
        if not reason and suffix in (".xlsx", ".xlsm"):
            workbooks.append(name)
    # Last, so that no deliverable can be written over one of these notes.
    allowance = office_text.Allowance(VISUALS_MAX_XML_BYTES)
    for name in workbooks[:VISUALS_MAX_WORKBOOKS]:
        _write_visuals(destination, name, allowance, digest)
    return digest.hexdigest()


def _write_visuals(destination: Path, name: Path, allowance, digest) -> None:
    """A note beside a workbook on what the judge's text of it leaves out."""
    try:
        found = office_text.workbook_visuals((destination / name).read_bytes(), allowance)
    except ValueError:
        return  # unreadable, or over the allowance: the judge has the file itself, without a note
    if not found:
        return
    note = (
        "(Added by the grading harness from the structure of the workbook beside this file; "
        "the evaluated model did not write this note. It lists charts, pictures and "
        "conditional formats, which the cell text does not show. It is read from the file's "
        "structure and does not prove that they look right, or show at all, on screen.)\n" + found
    ).encode("utf-8", "replace")
    for number in range(STAGE_MAX_FILES + 1):
        extra = f".{number}" if number else ""
        target = destination / name.with_name(f"{name.name[:150]}{extra}{VISUALS_SUFFIX}")
        try:
            with open(target, "xb") as stream:
                stream.write(note)
        except FileExistsError:
            continue
        digest.update(os.fsencode(target.name) + b"\0" + hashlib.sha256(note).digest())
        return


def _short_name(name: str) -> str:
    """Keep the end of an over-long relative name, with a digest so names stay distinct."""
    if len(name.replace("/", "__").encode("utf-8", "replace")) <= DELIVERABLE_MAX_NAME:
        return name
    digest = hashlib.sha1(name.encode("utf-8", "replace")).hexdigest()[:10]
    tail = name.rsplit("/", 1)[-1].encode("utf-8", "replace")[-150:]
    return f"{digest}-{tail.decode('utf-8', 'ignore')}"


def _write_record(record: Path, value: dict) -> None:
    tmp = record.with_suffix(".tmp")
    tmp.write_text(json.dumps(value), encoding="utf-8")
    os.replace(tmp, record)


@contextlib.contextmanager
def _owned(lock: Path, run_id: str):
    """Hold the run id while looking at or changing its run. Released if the process dies."""
    with open(lock, "a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise FileExistsError(f"run {run_id!r} is in use by another caller") from None
        yield


def make_spec(runs_root: Path) -> BenchSpec:
    """The upstream JobBench cell on OpenCode, with a local model for proposer and selector."""
    # The solver takes `lmstudio/<id>`; the proposer takes the bare LM Studio id, which need
    # not contain a slash, and adds that prefix itself.
    model = config.IMPROVER_MODEL.removeprefix("lmstudio/")
    channel = (
        ChannelSpec("opencode", model, effort="high")
        if model
        else resolve_channel_model(None, None, effort="high")
    )
    return BenchSpec(
        name="jb",
        runs_root=runs_root,
        install_mode="workspace_agents_md",
        prompts=jobbench_prompts(),
        channels={"proposer": channel, "selector": channel},
        domain_word="profession",
        leak_globs=("RUBRICS.json", "eval_result/**", "expected/**", "reference/**"),
        allow_subagents=True,
        proposer_deliverables="contents",
    )


class JobBenchAdapter:
    """Adapter for JobBench benchmark tasks."""

    def __init__(
        self,
        dataset_root: Path | None = None,
        *,
        runs_root: Path | None = None,
        model: str | None = None,
    ) -> None:
        self._dataset_root = dataset_root or (config.jb_repo() / "dataset" / "main")
        self._runs_root = Path(runs_root or (config.ROOT / "runs" / "jobbench"))
        self._model = config.SOLVER_MODEL_OC if model is None else model
        self.substrate = OpencodeSubstrate()
        self.spec = make_spec(self._runs_root)

    def private_dirs(self) -> list[Path]:
        """What a solver must not read: the dataset (with its rubrics) and other runs."""
        return [Path(self._dataset_root), self._runs_root]

    def tasks(self, split: str = "all") -> list[str]:
        """Task ids as "<profession>/<taskN>" (upstream format), from the dataset on disk."""
        return list(discover_jb(self._dataset_root))

    def domain_of(self, task_id: str) -> str:
        """The profession directory is the domain."""
        return task_id.split("/", 1)[0]

    def prompts_for(self, task_id: str) -> BenchPrompts:
        profession = self.domain_of(task_id)
        return jobbench_prompts(domain=profession, profession=profession)

    def task_prompt(self, task_id: str) -> str:
        """The upstream prompt is the task folder's TASK_INSTRUCTIONS.txt."""
        path = self._task_folder(task_id) / "TASK_INSTRUCTIONS.txt"
        return path.read_text(encoding="utf-8")

    def task_files(self, task_id: str) -> Path:
        """The task's input directory (copied into each rollout workspace)."""
        return self._task_folder(task_id)

    def reference_files(self, task_id: str) -> Path | None:
        """Outside sources the dataset ships, copied into each rollout as `reference/`."""
        from .jb_opencode_runner import reference_dir

        return reference_dir(self._task_folder(task_id))

    def _task_folder(self, task_id: str) -> Path:
        prof, _, task = task_id.partition("/")
        if not prof or not task or "/" in task or ".." in (prof, task):
            raise ValueError(f"not a JobBench task id: {task_id!r}")
        folder = self._dataset_root / prof / task / "task_folder"
        if not folder.is_dir():
            raise FileNotFoundError(f"no task_folder for {task_id!r} under {self._dataset_root}")
        return folder

    def base_harness(self) -> Path:
        from .jb_opencode_runner import BASE_HARNESS

        return BASE_HARNESS

    def validate_tree(self, tree: dict[str, str]) -> None:
        if not tree.get("systemprompt.md", "").strip():
            raise ValueError("a JobBench harness needs a non-empty systemprompt.md")

    def execute(
        self, task_id: str, harness_dir: Path | None, run_id: str, *, timeout: int | None = None
    ) -> Path:
        """Run one rollout and return its run directory.

        Idempotent by run_id: a successful run with the same task, task files, harness and
        model is returned as is. An unsuccessful or interrupted one with the same inputs is
        moved to `<runs_root>/.failed/` and run again. Different inputs under a used id raise,
        and so does an id another caller is working on. Nothing is overwritten.

        If this process is killed outright, its solver may outlive it; stop it before
        retrying the same id, because the retry uses the same paths.

        Raises RuntimeError when the solver could not be launched or its output is incomplete.
        """
        from . import jb_opencode_runner as runner

        task_folder = self._task_folder(task_id)
        harness = Path(harness_dir) if harness_dir is not None else self.base_harness()
        name = _run_dir_name(run_id)
        run_dir = self._runs_root / name
        # The record sits outside the work directory, where the solver cannot write.
        record = self._runs_root / ".meta" / f"{name}.json"
        wanted = {
            "run_id": run_id,
            "task_id": task_id,
            "inputs": runmark.task_inputs(self, task_id),
            "harness": runmark.fingerprint(harness),
            "model": self._model,
        }
        record.parent.mkdir(parents=True, exist_ok=True)
        with _owned(record.with_suffix(".lock"), run_id):
            return self._run_or_reuse(
                runner, wanted, name, run_dir, record, task_folder, harness, timeout
            )

    def _run_or_reuse(
        self, runner, wanted, name, run_dir, record, task_folder, harness, timeout
    ) -> Path:
        """The body of `execute`; the caller holds the run id's lock."""
        run_id = wanted["run_id"]
        if record.exists():
            try:
                found = json.loads(record.read_text(encoding="utf-8"))
                # No outcome: whoever held the lock stopped before recording one.
                outcome = found.pop("outcome", None)
            except (ValueError, AttributeError):
                found, outcome = None, None
            if found != wanted:
                raise FileExistsError(
                    f"run {run_id!r} already exists with different inputs: {run_dir}"
                )
            if outcome == {"status": "success", "output_complete": True}:
                if not (run_dir / "marker.json").is_file():
                    raise FileExistsError(f"run {run_id!r} has lost its marker: {run_dir}")
                return run_dir
            self._set_aside(name, run_dir, record)
        if run_dir.exists():
            raise FileExistsError(f"run directory already exists: {run_dir}")
        _write_record(record, wanted)
        try:
            result = runner.run_rollout(
                task_folder,
                run_dir,
                model=self._model,
                base_harness=harness,
                timeout=timeout or runner.DEFAULT_TIMEOUT,
                drain_grace=runner.DEFAULT_DRAIN_GRACE,
                max_bytes=runner.DEFAULT_MAX_BYTES,
                private=self.private_dirs(),
            )
        except BaseException:
            if (run_dir / "stream.jsonl").exists():
                # The solver was started: keep what it left, and let a later call retry.
                _write_record(
                    record,
                    {**wanted, "outcome": {"status": "error", "output_complete": False}},
                )
            else:
                # We created both just now; remove them so the id can be retried.
                shutil.rmtree(run_dir, ignore_errors=True)
                record.unlink(missing_ok=True)
            raise
        outcome = {k: result[k] for k in ("status", "output_complete")}
        _write_record(record, {**wanted, "outcome": outcome})
        if result["status"] == "launch_error" or not result["output_complete"]:
            raise RuntimeError(
                f"run {run_id!r} did not complete: {result['incomplete_reason']} ({run_dir})"
            )
        return run_dir

    def _set_aside(self, name: str, run_dir: Path, record: Path) -> None:
        """Move an unsuccessful run out of the way, keeping it for inspection.

        The record is copied before the run moves and removed last: an archived run always has
        its record beside it, and if this stops halfway the next call can finish the job.
        """
        base = self._runs_root / ".failed" / name
        base.mkdir(parents=True, exist_ok=True)
        slot = Path(tempfile.mkdtemp(prefix="attempt-", dir=base))
        shutil.copyfile(record, slot / "record.json")
        if run_dir.exists():
            os.rename(run_dir, slot / "run")
        record.unlink()

    def delivered(self, run_dir: Path) -> bool:
        return bool(_deliverables(run_dir))

    def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
        stream = Path(run_dir) / "stream.jsonl"
        if stream.is_symlink() or not stream.is_file():
            return "(no trajectory)"
        return render_events(stream, obs_trunc=obs_trunc, max_chars=TRAJECTORY_MAX_CHARS)

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        """Relative name -> text. Word, Excel and PowerPoint files are converted; other binary
        files are only described."""
        run_dir = Path(run_dir)
        root = run_dir / "work" / "deliverable"
        out = {}
        for path in _deliverables(run_dir)[:DELIVERABLE_MAX_FILES]:
            name = _short_name(path.relative_to(root).as_posix())
            out[name] = _read_deliverable(run_dir, path)
        return out

    def deliverable_text(self, run_dir: Path) -> str:
        files = self.deliverable_files(run_dir)
        return "\n\n".join(f"### {name}\n{text}" for name, text in files.items())

    def score(self, run_dir: Path, task_id: str) -> dict | None:
        """Judge one run. None means there is no score, which is not a zero: the judge
        failed, could not run, or the run never happened.

        The judge's report is kept under the runs directory and reused as long as the
        deliverables, the rubrics and the judge itself stay the same.
        """
        run_dir = Path(run_dir)
        rubrics = self._task_folder(task_id).parent / "RUBRICS.json"
        if not rubrics.is_file():
            log.warning("no rubrics for %s: %s", task_id, rubrics)
            return None
        if not (run_dir / "work").is_dir() or (run_dir / "work").is_symlink():
            return None  # nothing ran here, as when the launch itself failed
        try:
            delivered = bool(_deliverables(run_dir, strict=True))
        except OSError as exc:
            log.warning("could not look at the deliverables of %s: %s", run_dir, exc)
            return None
        if not delivered:
            # A real zero, but only for a run that got as far as the solver.
            try:
                outcome = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            if not isinstance(outcome, dict) or outcome.get("status") == "launch_error":
                return None
            return jb_judge.no_output_score(rubrics)
        reports = self._runs_root.resolve() / ".judge"
        reports.mkdir(parents=True, exist_ok=True)
        # Out of the reach of solvers, unlike the system's temporary directory.
        with tempfile.TemporaryDirectory(prefix="work-", dir=reports) as scratch:
            output = Path(scratch).resolve() / "output"
            output.mkdir()
            try:
                copied = _copy_deliverables(run_dir, output)
            except OSError as exc:
                log.warning("could not read the deliverables of %s: %s", run_dir, exc)
                return None
            inputs = hashlib.sha256()
            for part in (copied, jb_judge.cache_part()):
                inputs.update(part.encode() + b"\0")
            inputs.update(rubrics.read_bytes())
            folder = reports / run_dir.name
            folder.mkdir(exist_ok=True)
            details = folder / f"{inputs.hexdigest()[:32]}.json"
            # Several selections may have chosen this run: judge it once.
            with open(details.with_suffix(".owner"), "w", encoding="utf-8") as owner:
                fcntl.flock(owner, fcntl.LOCK_EX)
                got = jb_judge.read_details(details)
                if got is None:
                    reason = jb_judge.unavailable()
                    if reason:
                        log.warning("not judged: %s", reason)
                        return None
                    if not jb_judge.run(output, rubrics.resolve(), details, run_dir.name):
                        return None
                    got = jb_judge.read_details(details)
        return jb_judge.parse_details(got) if got is not None else None

    def create_launcher(self, install: Install) -> Launcher:
        """Create a launcher for JobBench."""
        return _JobBenchLauncher(self)

    def compute_score(
        self, task_id: str, result: Mapping[str, Any]
    ) -> float:
        """Compute a score for a task result."""
        # Default scoring: based on completion status
        status = result.get("status", "unknown")
        if status == "success":
            return 1.0
        elif status == "timeout":
            return 0.5
        return 0.0


class _JobBenchLauncher:
    """Internal launcher for JobBench rollouts."""

    def __init__(self, adapter: JobBenchAdapter) -> None:
        self._adapter = adapter

    def __call__(self, request: RunRequest, install: Install) -> list[Path]:
        """One run directory per run_id, in order.

        Bad ids raise before anything runs. A rollout that cannot start does not stop the
        others; its entry is a path that does not exist, which core records as a dead run.
        """
        self._adapter.task_files(request.task_ref)
        names = [_run_dir_name(run_id) for run_id in request.run_ids]
        if len(set(names)) != len(names):
            raise ValueError("duplicate run ids")
        dirs = []
        for run_id, name in zip(request.run_ids, names):
            try:
                run_dir = self._adapter.execute(
                    request.task_ref, install.staging_dir, run_id, timeout=request.timeout
                )
            except Exception as exc:
                log.warning("JobBench run %s did not start: %s", run_id, exc)
                run_dir = self._adapter._runs_root / ".missing" / name
            dirs.append(run_dir)
        return dirs
