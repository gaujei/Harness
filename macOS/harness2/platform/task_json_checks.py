"""Utility to inspect *.json files in a directory without reading subdirectories."""

import json
import pathlib


def inspect_task_json(root: pathlib.Path) -> dict:
    """Inspect *.json files directly under *root*.

    Returns
    -------
    dict
        {"present": bool, "task_count": int, "invalid_count": int}
        * present   – True when *root* is an existing directory.
        * task_count – Total number of *.json files found at the top level.
        * invalid_count – Files that could not be read, decoded, parsed,
                          or whose top-level value is not a dict.
    """

    if not root.is_dir():
        return {"present": False, "task_count": 0, "invalid_count": 0}

    json_files = sorted(path for path in root.glob("*.json") if path.is_file())

    task_count = len(json_files)
    invalid_count = 0

    for path in json_files:
        try:
            text = path.read_text(encoding="utf-8")
            parsed = json.loads(text)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            invalid_count += 1
        else:
            if not isinstance(parsed, dict):
                invalid_count += 1

    return {"present": True, "task_count": task_count, "invalid_count": invalid_count}
