"""A reusable fake `BenchmarkAdapter` for core tests. It never runs a real CLI or benchmark.

Build one with `FakeAdapter(spec, root)`: `spec` is a `BenchSpec` (use the `make_bench_spec`
fixture from conftest) and `root` is a `tmp_path`. Every answer is configurable:

    adapter.prompts = {"t1": "the task"}                 # task_prompt; default "prompt for <task>"
    adapter.task_files_map = {"t1": src_dir}             # task_files; missing key -> None
    adapter.trajectory_map = {"r1": "...", "r2": RuntimeError("x")}   # keyed by run_dir name
    adapter.deliverable_map = {"r1": {"a.txt": "body"}}  # deliverable_files; {} -> text path
    adapter.deliverable_text_map = {"r1": "text"}        # deliverable_text
    adapter.listing_map = {"r1": ["a.txt"]}              # deliverable_listing (names mode)
    adapter.delivered_map = {"r1": False}                # delivered; default True
    adapter.execute_errors = {"run-id": RuntimeError()}  # execute raises for these run ids
    adapter.validate_error = ValueError("bad tree")      # validate_tree raises this
    adapter.score_result = {"n_passed": 1, "n_criteria": 2}   # score; None -> None

A map value that is an exception instance is raised instead of returned. `execute` creates
and returns `root/runs/<run_id>`; `base_harness()` returns an empty `root/base`. The run ids
`execute` was called with are recorded in `adapter.executed`.

Typical use in a test:

    adapter = FakeAdapter(make_bench_spec(leak_globs=("answers/*",)), tmp_path)
    adapter.trajectory_map = {"r1": RuntimeError("unreadable")}
"""

from __future__ import annotations

from pathlib import Path

from harness2.core.spec import BenchSpec, SurfaceSpec


def _surface() -> SurfaceSpec:
    """A minimal editable surface: AGENTS.md always on, skills under skills/."""
    return SurfaceSpec(
        name="fake",
        always_on=("AGENTS.md",),
        always_on_max=8000,
        always_on_cap_reason="fake",
        skill_dir="skills",
        skill_name_rule="overrides_dir",
        trigger_hint="fake",
        autotrigger_file="AGENTS.md",
        trigger_line="- When fake, read skills/{name}/SKILL.md and follow it.\n",
        subagent_requires_mode=False,
        plugin_dir=None,
        hooks_file=None,
        hook_events=frozenset(),
        compile_skill_scripts=False,
        reject_empty_always_on=False,
        stubs=(),
    )


class _FakeSubstrate:
    """Stands in for a substrate: only `name` and `surface()` are used by core."""

    name = "fake"

    def surface(self) -> SurfaceSpec:
        return _surface()


def _pick(mapping: dict, run_dir, default):
    """Return the mapped value for a run dir (by its name), raising it if it is an exception."""
    key = Path(run_dir).name
    if key not in mapping:
        return default
    value = mapping[key]
    if isinstance(value, BaseException):
        raise value
    return value


class FakeAdapter:
    """Configurable `BenchmarkAdapter`; see the module docstring for the knobs."""

    def __init__(
        self,
        spec: BenchSpec,
        root: Path | str,
        *,
        tasks: tuple[str, ...] = ("t1",),
        domain: str = "dom",
        substrate=None,
    ) -> None:
        self.spec = spec
        self.substrate = substrate if substrate is not None else _FakeSubstrate()
        self.root = Path(root)
        self._tasks = list(tasks)
        self._domain = domain

        self.prompts: dict[str, str] = {}
        self.task_files_map: dict[str, Path | None] = {}
        self.trajectory_map: dict[str, object] = {}
        self.deliverable_map: dict[str, object] = {}
        self.deliverable_text_map: dict[str, object] = {}
        self.listing_map: dict[str, object] = {}
        self.delivered_map: dict[str, bool] = {}
        self.execute_errors: dict[str, BaseException] = {}
        self.validate_error: BaseException | None = None
        self.score_result: object = {"n_passed": 0, "n_criteria": 1}
        self.executed: list[str] = []

    # --- task identity -------------------------------------------------------------------
    def tasks(self, split: str = "all") -> list[str]:
        return list(self._tasks)

    def domain_of(self, task_id: str) -> str:
        return self._domain

    def task_prompt(self, task_id: str) -> str:
        return self.prompts.get(task_id, f"prompt for {task_id}")

    def task_files(self, task_id: str) -> Path | None:
        return self.task_files_map.get(task_id)

    # --- rollouts ------------------------------------------------------------------------
    def execute(self, task_id, harness_dir, run_id, *, timeout=None) -> Path:
        self.executed.append(run_id)
        if run_id in self.execute_errors:
            raise self.execute_errors[run_id]
        run_dir = self.root / "runs" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        return run_dir

    def delivered(self, run_dir) -> bool:
        return self.delivered_map.get(Path(run_dir).name, True)

    def trajectory(self, run_dir, *, obs_trunc: int) -> str:
        name = Path(run_dir).name
        return _pick(self.trajectory_map, run_dir, f"[ACTION] ran {name}")

    def deliverable_files(self, run_dir) -> dict[str, str]:
        return _pick(self.deliverable_map, run_dir, {})

    def deliverable_text(self, run_dir) -> str:
        name = Path(run_dir).name
        return _pick(self.deliverable_text_map, run_dir, f"deliverable text for {name}")

    def deliverable_listing(self, run_dir) -> list[str]:
        return _pick(self.listing_map, run_dir, [])

    # --- harness -------------------------------------------------------------------------
    def base_harness(self) -> Path:
        base = self.root / "base"
        base.mkdir(parents=True, exist_ok=True)
        return base

    def validate_tree(self, tree: dict[str, str]) -> None:
        if self.validate_error is not None:
            raise self.validate_error

    def score(self, run_dir, task_id: str):
        if isinstance(self.score_result, BaseException):
            raise self.score_result
        return self.score_result
