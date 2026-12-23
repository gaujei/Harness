"""Read-only task stream preview for local LAB and WorkBuddy datasets."""

from pathlib import Path

from ..benchmarks.tasks import load_splits


class JsonPreview:
    def __init__(self, root: Path, bench: str, subset: str | None, split_file: Path | None):
        self._bench = bench
        self._root = root / subset if subset else root
        if not self._root.is_dir():
            raise FileNotFoundError(f"Directory not found: {self._root}")
        self._task_ids = sorted(f.stem for f in self._root.glob("*.json") if f.is_file())
        if split_file is not None:
            self._splits = load_splits({tid: bench for tid in self._task_ids}, split_file, benchmark=bench)
        else:
            self._splits = {"all": self._task_ids}

    def tasks(self, split: str = "all"):
        if split not in self._splits:
            raise ValueError(f"Split '{split}' unavailable")
        return self._splits[split]

    def domain_of(self, task_id):
        return self._bench
