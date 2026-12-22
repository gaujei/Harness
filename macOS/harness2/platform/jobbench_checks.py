"""Read-only readiness checks for an existing JobBench dataset."""

import os
from pathlib import Path

from .. import config
from ..benchmarks.tasks import discover_jb
from .deps import Check


def jobbench_checks(dataset: Path | None = None, *, judge: bool = False) -> list[Check]:
    root = dataset if dataset is not None else config.jb_repo() / "dataset" / "main"
    try:
        tasks = discover_jb(root)
    except OSError:
        tasks = {}
    checks = [Check("jobbench-dataset", bool(tasks),
                    f"{root}: {len(tasks)} task(s)" if tasks else
                    f"no JobBench tasks at {root}; pass --dataset to an existing dataset")]
    if tasks:
        missing = [task for task in tasks
                   if not (root / task / "task_folder" / "TASK_INSTRUCTIONS.txt").is_file()]
        checks.append(Check("jobbench-instructions", not missing,
                            "all task instructions present" if not missing else
                            f"{len(missing)} missing TASK_INSTRUCTIONS.txt: {', '.join(missing[:5])}"))
    if judge:
        python = config.jb_judge_python()
        checks.append(Check("jobbench-judge-python", python.is_file() and os.access(python, os.X_OK),
                            str(python)))
        checks.append(Check("judge-model", bool(config.JUDGE_MODEL),
                            "configured" if config.JUDGE_MODEL else "set HARNESS2_JUDGE_MODEL"))
    return checks
