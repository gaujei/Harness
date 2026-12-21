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

"""Tests for ``harness2.platform.pyexec``."""

import os
import sys
import types
from unittest import mock

import pytest


@pytest.fixture(autouse=True)
def _clear_cache(monkeypatch):
    """Clear the lru_cache before and after each test."""
    from harness2.platform import pyexec

    monkeypatch.delenv("HARNESS2_PYTHON", raising=False)
    original_search_dirs = pyexec._SEARCH_DIRS[:]
    pyexec.python_executable.cache_clear()
    yield
    pyexec.python_executable.cache_clear()


# ---- Not-frozen tests -------------------------------------------------


def test_not_frozen_returns_sys_executable(monkeypatch):
    """When not frozen, python_executable returns sys.executable unchanged."""
    monkeypatch.delattr(sys, "frozen", raising=False)
    from harness2.platform.pyexec import python_executable

    assert python_executable() == sys.executable


def test_not_frozen_is_not_cached(monkeypatch, tmp_path):
    """Non-frozen calls must not be cached; each call returns the current sys.executable."""
    monkeypatch.delattr(sys, "frozen", raising=False)
    from harness2.platform import pyexec

    from harness2.platform.pyexec import python_executable  # <-- fix: was missing

    first_val = sys.executable
    assert python_executable() == first_val

    monkeypatch.setattr(sys, "executable", "/usr/bin/alternate-python")
    from harness2.platform.pyexec import python_executable as pe2

    assert pe2() == "/usr/bin/alternate-python"


# ---- Frozen helpers ---------------------------------------------------


def _make_executable(dir_path, name):
    """Create a real file with mode 0o755 in *dir_path*/."""
    p = dir_path / name
    p.write_text("")
    os.chmod(p, 0o755)
    return p


def _probe_mock(major, minor):
    """Return a subprocess.run result reporting *major*.*minor*."""
    return types.SimpleNamespace(returncode=0, stdout=f"{major} {minor}\n".encode("ascii"))


# ---- Frozen tests -----------------------------------------------------


def test_frozen_picks_python313_first(monkeypatch, tmp_path):
    """When frozen, python_executable prefers python3.13 over 3.12."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_executable(bin_dir, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])

    def mock_run(argv, **kwargs):
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run) as run_mock:
        result = pyexec.python_executable()

    assert result == str(bin_dir / "python3.13")
    assert "-I" in run_mock.call_args.args[0]
    assert "-S" in run_mock.call_args.args[0]
    assert run_mock.call_args.kwargs["env"] == {"PATH": "/usr/bin:/bin"}


def test_frozen_realpath_equals_frozen_executable_rejected(monkeypatch, tmp_path):
    """A candidate whose resolved realpath is the frozen executable is skipped."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()

    # Create a real file that serves as the "frozen executable"
    frozen_file = tmp_path / "frozen_executable"
    frozen_file.write_text("")
    os.chmod(frozen_file, 0o755)

    # Create python3.13 as a symlink pointing to the frozen executable
    link = bin_dir / "python3.13"
    link.symlink_to(frozen_file)

    frozen_rp = str(frozen_file.resolve())
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])
    monkeypatch.setattr(pyexec, "_frozen_executable_realpath", lambda: frozen_rp)

    def mock_run(argv, **kwargs):
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        with pytest.raises(RuntimeError, match="this single-file build needs"):
            pyexec.python_executable()


def test_frozen_incompatible_rejected_then_later_directory_chosen(monkeypatch, tmp_path):
    """An incompatible version (3 11) is probed and rejected, then a later
    compatible candidate in a second directory is chosen."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    dir1 = tmp_path / "dir1"
    dir2 = tmp_path / "dir2"
    dir1.mkdir()
    dir2.mkdir()

    # dir1 has ONLY python3 (no python3.12 / python3.13 so the search reaches python3)
    _make_executable(dir1, "python3")
    # dir2 has python3.13 (compatible)
    _make_executable(dir2, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(dir1), str(dir2)])

    probe_order = []

    def mock_run(argv, **kwargs):
        candidate = os.path.basename(argv[0])
        probe_order.append(candidate)
        if candidate == "python3":
            return _probe_mock(3, 11)  # incompatible
        return _probe_mock(3, 13)     # compatible

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        result = pyexec.python_executable()

    assert "python3.13" in probe_order
    assert "python3" in probe_order
    # python3 was probed first (rejected), then python3.13 accepted
    assert result == str(dir2 / "python3.13")


def test_frozen_garbage_output_rejected(monkeypatch, tmp_path):
    """Garbage stdout like '(3, 13)' must cause the candidate to be rejected."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_executable(bin_dir, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])

    def mock_run(argv, **kwargs):
        return types.SimpleNamespace(returncode=0, stdout=b"(3, 13)\n")

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        with pytest.raises(RuntimeError, match="this single-file build needs"):
            pyexec.python_executable()


def test_frozen_malformed_stdout_rejected_then_second_chosen(monkeypatch, tmp_path):
    """First candidate exits 0 with b'abc\\n', second with b'3 13\\n'. Malformed
    stdout causes rejection; the next candidate is chosen. Verify probe kwargs."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    dir1 = tmp_path / "dir1"
    dir2 = tmp_path / "dir2"
    dir1.mkdir()
    dir2.mkdir()

    _make_executable(dir1, "python3.13")
    _make_executable(dir2, "python3")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(dir1), str(dir2)])

    probe_kwargs_list = []

    def mock_run(argv, **kwargs):
        probe_kwargs_list.append(kwargs)
        if len(probe_kwargs_list) == 1:
            return types.SimpleNamespace(returncode=0, stdout=b"abc\n")
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        result = pyexec.python_executable()

    assert result == str(dir2 / "python3")
    # Verify probe kwargs: text is not truthy and capture_output is True.
    for kwargs in probe_kwargs_list:
        assert not kwargs.get("text")
        assert kwargs.get("capture_output") is True


def test_frozen_no_candidate_raises(monkeypatch, tmp_path):
    """When no candidate is found, RuntimeError is raised with the expected message."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    bin_dir = tmp_path / "empty_bin"
    bin_dir.mkdir()
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])

    with pytest.raises(RuntimeError, match="this single-file build needs"):
        pyexec.python_executable()


def test_frozen_result_cached(monkeypatch, tmp_path):
    """The lru_cache is effective: the same candidate is reused on repeated calls."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_executable(bin_dir, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])

    probe_count = 0

    def mock_run(argv, **kwargs):
        nonlocal probe_count
        probe_count += 1
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        r1 = pyexec.python_executable()
        r2 = pyexec.python_executable()

    assert r1 == str(bin_dir / "python3.13")
    assert r1 == r2
    assert probe_count == 1  # cached, no second probe


def test_harness2_python_override_valid(monkeypatch, tmp_path):
    """HARNESS2_PYTHON override is used when it points to a valid executable."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    # Use Path objects (tmp_path / name returns a Path)
    candidate_path = tmp_path / "custom_python"
    candidate_path.write_text("# fake python")
    os.chmod(candidate_path, 0o755)
    candidate = str(candidate_path)

    monkeypatch.setenv("HARNESS2_PYTHON", candidate)
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [])  # no dirs needed

    def mock_run(argv, **kwargs):
        return _probe_mock(3, 12)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run) as run_mock:
        result = pyexec.python_executable()

    assert result == candidate
    assert "-I" in run_mock.call_args.args[0]
    assert "-S" in run_mock.call_args.args[0]
    assert run_mock.call_args.kwargs["env"] == {"PATH": "/usr/bin:/bin"}


def test_harness2_python_override_invalid(monkeypatch, tmp_path):
    """HARNESS2_PYTHON set to an invalid path raises RuntimeError."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [])

    monkeypatch.setenv("HARNESS2_PYTHON", "/nonexistent/path/python3")

    with pytest.raises(RuntimeError, match="HARNESS2_PYTHON"):
        pyexec.python_executable()


def test_harness2_python_symlink_to_frozen_realpath_raises(monkeypatch, tmp_path):
    """HARNESS2_PYTHON pointing to a symlink of the frozen executable raises RuntimeError."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    # Create a file that serves as the frozen executable
    frozen_file = tmp_path / "frozen_binary"
    frozen_file.write_text("")
    os.chmod(frozen_file, 0o755)

    # HARNESS2_PYTHON is a symlink to the frozen executable
    link = tmp_path / "link_python"
    link.symlink_to(frozen_file)

    monkeypatch.setenv("HARNESS2_PYTHON", str(link))
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [])
    monkeypatch.setattr(pyexec, "_frozen_executable_realpath", lambda: str(frozen_file.resolve()))

    with pytest.raises(RuntimeError, match="resolves to the frozen executable"):
        pyexec.python_executable()


def test_harness2_python_symlink_to_frozen_realpath_no_subprocess_call(monkeypatch, tmp_path):
    """HARNESS2_PYTHON pointing to a symlink of the frozen executable raises RuntimeError
    and subprocess.run is never called."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    frozen_file = tmp_path / "frozen_binary"
    frozen_file.write_text("")
    os.chmod(frozen_file, 0o755)

    link = tmp_path / "link_python"
    link.symlink_to(frozen_file)

    monkeypatch.setenv("HARNESS2_PYTHON", str(link))
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [])
    monkeypatch.setattr(pyexec, "_frozen_executable_realpath", lambda: str(frozen_file.resolve()))

    with mock.patch.object(pyexec.subprocess, "run") as run_mock:
        with pytest.raises(RuntimeError, match="resolves to the frozen executable"):
            pyexec.python_executable()

    assert not run_mock.called


def test_frozen_probe_command_structure(monkeypatch, tmp_path):
    """Assert the probe command includes -I and -S and env passed has only PATH."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_executable(bin_dir, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])

    captured_argv = None
    captured_env = None

    def mock_run(argv, **kwargs):
        nonlocal captured_argv, captured_env
        captured_argv = argv
        captured_env = kwargs.get("env")
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        pyexec.python_executable()

    assert captured_argv is not None
    assert "-I" in captured_argv
    assert "-S" in captured_argv

    assert "PATH" in captured_env
    assert len(captured_env) == 1


def test_probe_version_garbage_bytes_rejected_then_second_chosen(monkeypatch, tmp_path):
    """First candidate fails with returncode 1 and b'\\xff\\xfe', second reports b'3 13\\n'."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    dir1 = tmp_path / "dir1"
    dir2 = tmp_path / "dir2"
    dir1.mkdir()
    dir2.mkdir()

    _make_executable(dir1, "python3")
    _make_executable(dir2, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(dir1), str(dir2)])

    call_count = [0]

    def mock_run(argv, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            # First candidate fails with bad bytes on stderr, empty stdout
            return types.SimpleNamespace(
                returncode=1, stdout=b"", stderr=b"\xff\xfe"
            )
        # Second candidate succeeds
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        result = pyexec.python_executable()

    assert result == str(dir2 / "python3.13")


def test_probe_sqlite3_failure_first_candidate_rejected(monkeypatch, tmp_path):
    """First candidate's probe returns returncode 1 with sqlite3 error;
    second directory's candidate reports b'3 13\\n'. Second is chosen and
    the probe argv's code string contains 'sqlite3'."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    dir1 = tmp_path / "dir1"
    dir2 = tmp_path / "dir2"
    dir1.mkdir()
    dir2.mkdir()

    _make_executable(dir1, "python3")
    _make_executable(dir2, "python3.13")

    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(dir1), str(dir2)])

    call_count = [0]
    captured_argv = [None]

    def mock_run(argv, **kwargs):
        call_count[0] += 1
        captured_argv[0] = argv
        if call_count[0] == 1:
            # First candidate fails – no sqlite3 module
            return types.SimpleNamespace(
                returncode=1, stdout=b"",
                stderr=b"ModuleNotFoundError: No module named '_sqlite3'",
            )
        # Second candidate succeeds
        return _probe_mock(3, 13)

    with mock.patch.object(pyexec.subprocess, "run", side_effect=mock_run):
        result = pyexec.python_executable()

    assert result == str(dir2 / "python3.13")
    assert captured_argv[0] is not None
    code_arg = " ".join(captured_argv[0])
    assert "sqlite3" in code_arg


def test_frozen_hardlink_only_candidate_rejected(monkeypatch, tmp_path):
    """A hard link is the only candidate; samefile catches it against sys.executable
    so it is skipped, leaving no candidate and raising RuntimeError."""
    from harness2.platform import pyexec

    monkeypatch.setattr(sys, "frozen", True, raising=False)

    # Create a real file that we treat as the "frozen executable"
    original = tmp_path / "original_python"
    original.write_text("")
    os.chmod(original, 0o755)

    # Create the only candidate as a hard link to the original
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    link = bin_dir / "python3.13"
    os.link(str(original), str(link))

    # sys.executable = original (so samefile(candidate, sys.executable) → True)
    # _frozen_executable_realpath returns a different path (so realpath check does not catch)
    monkeypatch.setattr(sys, "executable", str(original))
    fake_frozen = tmp_path / "fake_frozen"
    monkeypatch.setattr(
        pyexec, "_frozen_executable_realpath",
        lambda: str(fake_frozen),
    )
    monkeypatch.setattr(pyexec, "_SEARCH_DIRS", [str(bin_dir)])

    with pytest.raises(RuntimeError, match="this single-file build needs"):
        pyexec.python_executable()
