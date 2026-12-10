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

"""The built wheel carries the bundled third-party files (runner plan, T6).

Builds offline with a Python that already has setuptools; nothing is downloaded or installed.
Set HARNESS2_BUILD_PYTHON to choose it.
"""

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
THIRD_PARTY = ROOT / "harness2" / "third_party"
REQUIRED = {
    f"harness2/third_party/jb_runner/{name}"
    for name in ("LICENSE", "PROVENANCE.md", "harness_baseline_oc/systemprompt.md")
}


def _build_python() -> str | None:
    probe = (
        "import pip, setuptools; "
        "raise SystemExit(int(setuptools.__version__.split('.')[0]) < 77)"
    )
    for candidate in (
        os.environ.get("HARNESS2_BUILD_PYTHON"),
        sys.executable,
        shutil.which("python3.13"),
        shutil.which("python3.12"),
        "/opt/homebrew/bin/python3.13",
    ):
        if candidate and Path(candidate).is_file():
            if subprocess.run([candidate, "-c", probe], capture_output=True).returncode == 0:
                return candidate
    return None


def missing_from_wheel(names: list[str]) -> list[str]:
    """Required and bundled files that are not in the wheel."""
    bundled = {
        p.relative_to(ROOT).as_posix()
        for p in THIRD_PARTY.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"
    }
    return sorted((REQUIRED | bundled) - set(names))


@pytest.fixture(scope="module")
def wheel(tmp_path_factory) -> Path:
    python = _build_python()
    if python is None:
        pytest.skip("no Python with pip and setuptools>=77 to build a wheel offline")
    work = tmp_path_factory.mktemp("wheel")
    # Build from a copy so no build/ or egg-info lands in the source tree.
    source = work / "source"
    source.mkdir()
    shutil.copytree(
        ROOT / "harness2", source / "harness2",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for name in ("pyproject.toml", "README.md"):
        shutil.copy(ROOT / name, source / name)
    done = subprocess.run(
        [python, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-index",
         "--wheel-dir", str(work / "dist"), str(source)],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    (built,) = (work / "dist").glob("harness2-*.whl")
    return built


def test_wheel_contains_jb_runner_package_data(wheel):
    with zipfile.ZipFile(wheel) as archive:
        assert missing_from_wheel(archive.namelist()) == []


def test_wheel_check_rejects_missing_package_data():
    dropped = "harness2/third_party/jb_runner/LICENSE"
    assert dropped in missing_from_wheel(sorted(REQUIRED - {dropped}))


def test_installed_wheel_base_harness(wheel, tmp_path):
    site = tmp_path / "site"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(site)
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from harness2.benchmarks.jobbench import JobBenchAdapter; "
        "h = JobBenchAdapter().base_harness(); "
        "assert (h / 'systemprompt.md').is_file(); print(h)"
    )
    # -I -S: neither the source tree nor an installed harness2 can be picked up.
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, str(site)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert Path(done.stdout.strip()).is_relative_to(site.resolve())
