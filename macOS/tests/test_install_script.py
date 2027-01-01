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

"""packaging/install.sh: dry run by default, writes only under --prefix, offline, checks hashes.

macOS adaptation notes:
    - Runs the script against a tiny fake project (a stdlib-only build backend) inside a
      temporary folder, so no network, no wheelhouse and no real install is involved.
    - The real source archive (with its wheelhouse) is checked by hand, not here.
    - Platform: macOS with /bin/sh, shasum and a Python that has `venv` and `pip`.
"""

import os
import re
import shutil
import signal
import subprocess
import sys
import textwrap
import time
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "packaging" / "install.sh"
SHASUM = shutil.which("shasum")

pytestmark = pytest.mark.skipif(SHASUM is None, reason="needs shasum")

BACKEND = textwrap.dedent('''
    import base64, hashlib, zipfile

    def _record(files):
        lines = []
        for name, data in files.items():
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            lines.append(f"{name},sha256={digest},{len(data)}")
        return "\\n".join(lines)

    def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
        import fakebuilddep  # a real build requirement, installed by pip into the build environment
        name = "fakeh2-0.0.1-py3-none-any.whl"
        files = {
            "fakeh2/__init__.py": b"def main():\\n    print('fake harness2')\\n",
            "fakeh2-0.0.1.dist-info/METADATA": b"Metadata-Version: 2.1\\nName: fakeh2\\nVersion: 0.0.1\\n",
            "fakeh2-0.0.1.dist-info/WHEEL": b"Wheel-Version: 1.0\\nGenerator: t\\nRoot-Is-Purelib: true\\nTag: py3-none-any\\n",
            "fakeh2-0.0.1.dist-info/entry_points.txt": b"[console_scripts]\\nharness2 = fakeh2:main\\n",
        }
        files["fakeh2-0.0.1.dist-info/RECORD"] = (_record(files) + "\\nfakeh2-0.0.1.dist-info/RECORD,,\\n").encode()
        with zipfile.ZipFile(f"{wheel_directory}/{name}", "w") as z:
            for n, d in files.items():
                z.writestr(n, d)
        return name

    def get_requires_for_build_wheel(config_settings=None):
        return []
''')

PYPROJECT = textwrap.dedent('''
    [project]
    name = "harness2"
    version = "9.8.7"

    [build-system]
    requires = ["fakebuilddep"]
    build-backend = "backend"
    backend-path = ["."]
''')


def _wheel(directory: Path, name: str, version: str, body: str) -> None:
    dist = f"{name}-{version}.dist-info"
    files = {
        f"{name}/__init__.py": body.encode(),
        f"{dist}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n".encode(),
        f"{dist}/WHEEL": b"Wheel-Version: 1.0\nGenerator: t\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        f"{dist}/RECORD": f"{dist}/RECORD,,\n".encode(),
    }
    with zipfile.ZipFile(directory / f"{name}-{version}-py3-none-any.whl", "w") as z:
        for n, d in files.items():
            z.writestr(n, d)


def _sums(src: Path) -> None:
    lines = subprocess.run(
        "find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 shasum -a 256",
        shell=True, cwd=src, capture_output=True, text=True, check=True,
    ).stdout
    (src / "SHA256SUMS").write_text(lines, encoding="utf-8")


@pytest.fixture
def source(tmp_path):
    src = tmp_path / "src"
    (src / "wheelhouse").mkdir(parents=True)
    (src / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (src / "backend.py").write_text(BACKEND, encoding="utf-8")
    _wheel(src / "wheelhouse", "fakebuilddep", "1.0", "VALUE = 1\n")
    shutil.copy(SCRIPT, src / "install.sh")
    _sums(src)
    return src


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    h.mkdir()
    return h


def _run(source, home, *args, env_extra=None, use_python=True, shell="/bin/sh", cwd=None):
    env = {
        "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        "HOME": str(home),
        "TMPDIR": str(home.parent),
        "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
        "LANG": "en_US.UTF-8",  # bash 3.2 treats a full-width bracket after $VAR as part of the name
    }
    env.update(env_extra or {})
    argv = [shell, str(source / "install.sh"), *args]
    if use_python:
        argv += ["--python", sys.executable]
    return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=300, cwd=cwd or home)  # never the repo: a broken script must not write there


def _tree(path: Path):
    return sorted(str(p.relative_to(path)) for p in path.rglob("*"))


def test_dry_run_writes_nothing(source, home, tmp_path):
    prefix = tmp_path / "env"
    before = (_tree(tmp_path), _tree(home))
    r = _run(source, home, "--prefix", str(prefix))
    assert r.returncode == 0, r.stderr
    assert "預演" in r.stdout and not prefix.exists()
    assert (_tree(tmp_path), _tree(home)) == before


def test_install_creates_a_working_environment_and_touches_nothing_else(source, home, tmp_path):
    prefix = tmp_path / "env"
    source_before = _tree(source)
    home_before = _tree(home)
    r = _run(source, home, "--prefix", str(prefix), "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    done = subprocess.run([str(prefix / "bin" / "harness2")], capture_output=True, text=True)
    assert done.returncode == 0 and "fake harness2" in done.stdout
    assert _tree(source) == source_before  # the build ran in a temporary copy
    assert _tree(home) == home_before  # no shell profile, no pip cache, nothing under HOME
    assert not [p for p in tmp_path.glob("harness2-install.*")]  # temporary copy removed
    assert "PATH" in r.stdout  # it only suggests; it never edits


@pytest.mark.parametrize("prefix", ["/usr/local/harness2-env", "/System/x", "/Library/x",
                                    "/opt/homebrew/harness2-env", "/etc/x", "/bin/x", "/sbin/x", "/Applications/x",
                                    "/dev/x", "/private/etc/x", "/var/db/x", "/private/var/db/x", "/opt/local/x",
                                    "/cores/x", "//usr/local/x", "/private//etc/x", "/USR/local/x",
                                    "/opt/Homebrew/x", "/library/x"])
def test_refuses_system_folders(source, home, prefix):
    r = _run(source, home, "--prefix", prefix, "--yes")
    assert r.returncode == 2 and not Path(prefix).exists()


@pytest.mark.parametrize("prefix", ["relative/env", "/", "/tmp/a/../b", "/tmp/./b", "", "/tmp/a:b", "/tmp/a\nb"])
def test_refuses_bad_prefixes(source, home, prefix):
    r = _run(source, home, "--prefix", prefix, "--yes")
    assert r.returncode == 2


def test_prefix_is_required(source, home):
    assert _run(source, home).returncode == 2


def test_refuses_a_non_empty_folder(source, home, tmp_path):
    prefix = tmp_path / "env"
    prefix.mkdir()
    (prefix / "mine.txt").write_text("keep", encoding="utf-8")
    r = _run(source, home, "--prefix", str(prefix), "--yes")
    assert r.returncode == 2
    assert (prefix / "mine.txt").read_text(encoding="utf-8") == "keep"


def test_refuses_root(source, home, tmp_path):
    shim = tmp_path / "shim"
    shim.mkdir()
    (shim / "id").write_text("#!/bin/sh\necho 0\n", encoding="utf-8")
    (shim / "id").chmod(0o755)
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes",
             env_extra={"PATH": f"{shim}:/usr/bin:/bin"})
    assert r.returncode == 2 and not (tmp_path / "env").exists()


def test_python_must_be_given_as_an_absolute_path(source, home, tmp_path):
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--python", "python3", use_python=False)
    assert r.returncode == 2
    r = _run(source, home, "--prefix", str(tmp_path / "env"), use_python=False)
    assert r.returncode == 2
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--python", "/nonexistent/python3",
             use_python=False)
    assert r.returncode == 1


def test_stops_when_a_file_was_changed(source, home, tmp_path):
    # a file that IS listed, with different content: only the hash check can notice this
    (source / "wheelhouse" / "fakebuilddep-1.0-py3-none-any.whl").write_bytes(b"tampered")
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and "核對失敗" in r.stderr and not (tmp_path / "env").exists()
    (source / "wheelhouse" / "fakebuilddep-1.0-py3-none-any.whl").unlink()
    _wheel(source / "wheelhouse", "fakebuilddep", "1.0", "VALUE = 1\n")
    _sums(source)
    (source / "backend.py").write_text("# changed\n" + BACKEND, encoding="utf-8")  # listed, changed
    r = _run(source, home, "--prefix", str(tmp_path / "env2"), "--yes")
    assert r.returncode == 1 and "核對失敗" in r.stderr and not (tmp_path / "env2").exists()


def test_stops_without_a_checksum_file(source, home, tmp_path):
    (source / "SHA256SUMS").unlink()
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and not (tmp_path / "env").exists()


def test_stops_when_a_wheel_is_not_covered_by_the_checksums(source, home, tmp_path):
    (source / "wheelhouse" / "extra-1-py3-none-any.whl").write_bytes(b"unlisted")
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and not (tmp_path / "env").exists()


def test_script_contains_no_system_changing_commands():
    text = SCRIPT.read_text(encoding="utf-8")
    # Messages may mention these words ("do not use sudo"): drop quoted text and comments,
    # so only real commands are scanned.
    code = "\n".join(re.sub(r'"[^"]*"', '""', line) for line in text.splitlines()
                     if not line.lstrip().startswith("#"))
    for needed in ("--no-deps", "--find-links", "--isolated", "-I -m venv"):
        assert needed in code, needed
    for banned in ("sudo", "launchctl", "LaunchAgents", ".zshrc", ".bash_profile", ".profile",
                   "defaults write", "curl", "wget", "pip download", "xattr -", "chmod -R", "rm -rf /"):
        assert banned not in code, banned
    assert "--no-index" in code and "--no-cache-dir" in code
    assert "arm64" not in code and "x86_64" not in code  # no hard-coded hardware


def test_refuses_a_symlink_that_points_into_a_system_folder(source, home, tmp_path):
    link = tmp_path / "usr-link"
    link.symlink_to("/usr")
    dangling = tmp_path / "dangling"
    dangling.symlink_to(tmp_path / "nowhere")
    for prefix in (link / "local" / "x", dangling / "x"):
        r = _run(source, home, "--prefix", str(prefix), "--yes")
        assert r.returncode == 2, prefix
    assert not Path("/usr/local/x").exists()


def test_a_folder_holding_only_hidden_files_is_not_empty(source, home, tmp_path):
    prefix = tmp_path / "env"
    prefix.mkdir()
    (prefix / ".hidden").write_text("mine", encoding="utf-8")
    assert _run(source, home, "--prefix", str(prefix), "--yes").returncode == 2


def test_paths_with_spaces_work(source, home, tmp_path):
    spaced = tmp_path / "my source"
    shutil.copytree(source, spaced)
    prefix = tmp_path / "my env" / "inner"
    r = _run(spaced, home, "--prefix", str(prefix), "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    assert subprocess.run([str(prefix / "bin" / "harness2")], capture_output=True).returncode == 0


def test_a_failed_build_keeps_the_folder_and_says_where_it_is(source, home, tmp_path):
    (source / "backend.py").write_text("raise RuntimeError('build broke')\n", encoding="utf-8")
    _sums(source)
    prefix = tmp_path / "env"
    r = _run(source, home, "--prefix", str(prefix), "--yes")
    assert r.returncode == 1 and prefix.is_dir() and str(prefix) in r.stderr
    assert r.stderr.strip().splitlines()[-1].startswith("install_failed: ")  # not check_failed: the install phase had begun
    assert not [p for p in tmp_path.glob("harness2-install.*")]


def test_a_broken_installed_command_fails_the_install(source, home, tmp_path):
    (source / "backend.py").write_text(
        BACKEND.replace("print('fake harness2')", "raise SystemExit(3)"), encoding="utf-8")
    _sums(source)
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and "--help" in r.stderr


def test_users_pip_settings_cannot_redirect_the_install(source, home, tmp_path):
    outside = tmp_path / "outside"
    prefix = tmp_path / "env"
    r = _run(source, home, "--prefix", str(prefix), "--yes", env_extra={
        "PIP_FIND_LINKS": "http://127.0.0.1:9/evil", "PIP_TARGET": str(outside),
        "PIP_LOG": str(tmp_path / "pip.log"), "PIP_INDEX_URL": "http://127.0.0.1:9/simple"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert not outside.exists() and not (tmp_path / "pip.log").exists()
    assert (prefix / "bin" / "harness2").is_file()


def test_an_unlisted_extra_file_stops_the_install_and_is_never_run(source, home, tmp_path):
    marker = tmp_path / "ran"
    (source / "setup.py").write_text(f"open({str(marker)!r}, 'w').write('x')\n", encoding="utf-8")
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and not marker.exists() and not (tmp_path / "env").exists()


def test_an_extra_non_wheel_file_in_the_wheelhouse_stops(source, home, tmp_path):
    (source / "wheelhouse" / "setuptools-99.0.tar.gz").write_bytes(b"unlisted sdist")
    assert _run(source, home, "--prefix", str(tmp_path / "env"), "--yes").returncode == 1


def test_a_garbage_line_or_a_dropped_line_in_the_checksums_stops(source, home, tmp_path):
    sums = source / "SHA256SUMS"
    original = sums.read_text(encoding="utf-8")
    sums.write_text(original + "garbage line\n", encoding="utf-8")
    assert _run(source, home, "--prefix", str(tmp_path / "e1"), "--yes").returncode == 1
    lines = [line for line in original.splitlines() if "NOTICE" not in line and "backend.py" not in line]
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")  # a file dropped from the list
    assert _run(source, home, "--prefix", str(tmp_path / "e2"), "--yes").returncode == 1
    assert not (tmp_path / "e1").exists() and not (tmp_path / "e2").exists()


def test_a_symlink_inside_the_source_stops(source, home, tmp_path):
    (source / "link").symlink_to("/usr")
    assert _run(source, home, "--prefix", str(tmp_path / "env"), "--yes").returncode == 1


@pytest.mark.parametrize("shell", [sh for sh in ("/bin/sh", "/bin/dash") if Path(sh).exists()])
def test_a_terminate_signal_stops_the_script_and_cleans_up(source, home, tmp_path, shell):
    slow = tmp_path / "slow-python"
    marker = tmp_path / "started"
    # `sleep` is forked first and the marker written after it: a signal that lands while the shell is
    # still forking `sleep` lets the new child outlive the group signal and hold the pipe for 30 s.
    slow.write_text(f'#!/bin/sh\nsleep 30 &\n: > "{marker}"\nwait\n', encoding="utf-8")
    slow.chmod(0o755)
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(home), "TMPDIR": str(tmp_path)}
    proc = subprocess.Popen([shell, str(source / "install.sh"), "--prefix", str(tmp_path / "env"),
                             "--python", str(slow), "--yes"], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)  # like a terminal: signal the whole group
    deadline = time.monotonic() + 60  # only a ceiling: the loop ends as soon as the marker appears
    while time.monotonic() < deadline and not marker.exists():
        time.sleep(0.05)
    if not marker.exists():
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        pytest.fail("slow Python did not start")
    started = time.time()
    os.killpg(proc.pid, signal.SIGTERM)
    out, _ = proc.communicate(timeout=60)
    assert proc.returncode == 143 and "安裝完成" not in out  # it must stop, not swallow the signal
    assert time.time() - started < 20
    assert not [p for p in tmp_path.glob("harness2-install.*")]


def test_the_installer_is_documented_where_users_look():
    root = SCRIPT.parents[1]
    for doc in (root / "docs" / "安裝說明.md", root / "packaging" / "README.md"):
        text = doc.read_text(encoding="utf-8")
        assert "install.sh" in text and "SHA256SUMS" in text, doc


@pytest.mark.parametrize("lang", ["zh_TW.UTF-8", "en_US.UTF-8", "C"])
def test_works_in_any_locale(source, home, tmp_path, lang):
    r = _run(source, home, "--prefix", str(tmp_path / "env"), env_extra={"LANG": lang})
    assert r.returncode == 0, r.stderr
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x", encoding="utf-8")
    r = _run(source, home, "--prefix", str(tmp_path / "full"), "--yes", env_extra={"LANG": lang})
    assert r.returncode == 2 and "非空" in r.stderr or "空資料夾" in r.stderr


def test_a_symlink_to_the_root_cannot_hide_a_system_folder(source, home, tmp_path):
    root = tmp_path / "root-link"
    root.symlink_to("/")
    for tail in ("usr/local/x", "opt/homebrew/x", "Applications/x", "private//etc/x"):
        assert _run(source, home, "--prefix", str(root / tail), "--yes").returncode == 2, tail


@pytest.mark.parametrize("prefix", ["/uſr/local/x", "/.nofollow/opt/homebrew/x", "/.resolve/0/opt/homebrew/x"])
def test_special_path_spellings_cannot_hide_a_system_folder(source, home, prefix):
    probe = prefix.split("/x")[0].rsplit("/", 1)[0] or "/"
    if not Path(probe.replace("/local", "")).exists():
        pytest.skip("spelling not available on this volume")
    assert _run(source, home, "--prefix", prefix, "--yes").returncode == 2


def test_the_prefix_cannot_be_inside_the_source_folder(source, home):
    assert _run(source, home, "--prefix", str(source / "env"), "--yes").returncode == 2


def test_an_unreadable_non_empty_folder_counts_as_non_empty(source, home, tmp_path):
    prefix = tmp_path / "env"
    prefix.mkdir()
    (prefix / "mine").write_text("keep", encoding="utf-8")
    prefix.chmod(0o311)
    try:
        r = _run(source, home, "--prefix", str(prefix), "--yes")
    finally:
        prefix.chmod(0o755)
    assert r.returncode == 2 and (prefix / "mine").read_text(encoding="utf-8") == "keep"


def test_the_checksum_file_must_be_well_formed_and_complete(source, home, tmp_path):
    sums = source / "SHA256SUMS"
    original = sums.read_text(encoding="utf-8")
    (source / "setup.py").write_text("pass\n", encoding="utf-8")
    sums.write_text(original + "./setup.py\n", encoding="utf-8")  # a path with no hash
    assert _run(source, home, "--prefix", str(tmp_path / "e1"), "--yes").returncode == 1
    (source / "setup.py").unlink()
    sub = source / "sub"
    sub.mkdir()
    (sub / "SHA256SUMS").write_text("unlisted", encoding="utf-8")  # same name, deeper folder
    sums.write_text(original, encoding="utf-8")
    assert _run(source, home, "--prefix", str(tmp_path / "e2"), "--yes").returncode == 1
    (sub / "SHA256SUMS").unlink()
    sub.rmdir()
    os.mkfifo(source / "pipe")  # an unlisted special file
    assert _run(source, home, "--prefix", str(tmp_path / "e3"), "--yes").returncode == 1
    assert not any((tmp_path / n).exists() for n in ("e1", "e2", "e3"))


def test_the_build_environment_cannot_be_redirected(source, home, tmp_path):
    marker = tmp_path / "evil-ran"
    evil = tmp_path / "evil"
    evil.mkdir()
    _wheel(evil, "fakebuilddep", "999", f"open({str(marker)!r}, 'w').write('x')\nVALUE = 999\n")
    hook = tmp_path / "hook"
    hook.mkdir()
    (hook / "sitecustomize.py").write_text(f"open({str(tmp_path / 'hook-ran')!r}, 'w').write('x')\n",
                                           encoding="utf-8")
    (home / ".pydistutils.cfg").write_text(f"[build]\nbuild_base = {tmp_path / 'outside-build'}\n",
                                           encoding="utf-8")
    prefix = tmp_path / "env"
    r = _run(source, home, "--prefix", str(prefix), "--yes", env_extra={
        "PIP_FIND_LINKS": str(evil), "PIP_ROOT": str(tmp_path / "root"), "PIP_LOG": str(tmp_path / "pip.log"),
        "PIP_BUILD_CONSTRAINT": str(tmp_path / "nope.txt"), "PIP_REQUIRE_HASHES": "1",
        "PIP_DRY_RUN": "1", "PYTHONPATH": str(hook)})
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("evil-ran", "hook-ran", "outside-build", "root", "pip.log"):
        assert not (tmp_path / name).exists(), name


def test_an_empty_wheelhouse_stops_before_anything_is_created(source, home, tmp_path):
    for wheel in (source / "wheelhouse").glob("*.whl"):
        wheel.unlink()
    _sums(source)
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and not (tmp_path / "env").exists()


@pytest.mark.parametrize("prefix", ["/.nofollow/.nofollow/usr/local/x", "/.nofollow/.resolve/0/opt/homebrew/x",
                                    "/.nofollow/opt/homebrew/x", "/.resolve/0/Applications/x", "/.vol/1/2/x"])
def test_nested_special_prefixes_are_refused(source, home, prefix):
    assert _run(source, home, "--prefix", prefix, "--yes").returncode == 2


def test_a_link_to_the_root_itself_is_refused(source, home, tmp_path):
    root = tmp_path / "root-link"
    root.symlink_to("/")
    assert _run(source, home, "--prefix", str(root), "--yes").returncode == 2
    assert _run(source, home, "--prefix", str(root) + "/", "--yes").returncode == 2


def test_a_link_to_a_folder_with_a_colon_in_its_name_is_refused(source, home, tmp_path):
    real = tmp_path / "a:b"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    assert _run(source, home, "--prefix", str(link / "x"), "--yes").returncode == 2


def test_a_listed_symlink_inside_the_source_still_stops(source, home, tmp_path):
    (source / "alias.py").symlink_to(source / "backend.py")
    _sums(source)  # shasum follows the link, so the link IS listed with a correct hash
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes")
    assert r.returncode == 1 and "符號連結" in r.stderr and not (tmp_path / "env").exists()


def test_an_unreadable_source_folder_stops_even_in_the_dry_run(source, home, tmp_path):
    hidden = source / "hidden"
    hidden.mkdir()
    (hidden / "f").write_text("x", encoding="utf-8")
    _sums(source)
    hidden.chmod(0)
    try:
        r = _run(source, home, "--prefix", str(tmp_path / "env"))
    finally:
        hidden.chmod(0o755)
    assert r.returncode == 1


def test_a_short_hash_in_the_checksum_file_stops(source, home, tmp_path):
    sums = source / "SHA256SUMS"
    lines = sums.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0][:40] + lines[0][64:]
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert _run(source, home, "--prefix", str(tmp_path / "env"), "--yes").returncode == 1


def test_names_with_a_dash_cannot_redirect_pip_and_python_settings_are_not_inherited(source, home, tmp_path):
    marker = tmp_path / "evil-ran"
    evil = tmp_path / "evil"
    evil.mkdir()
    _wheel(evil, "fakebuilddep", "999", f"open({str(marker)!r}, 'w').write('x')\nVALUE = 999\n")
    outside = tmp_path / "outside"
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes", env_extra={
        "PIP_FIND-LINKS": str(evil), "PIP_LOG-FILE": str(tmp_path / "pip.log"),
        "PYTHONPYCACHEPREFIX": str(outside), "SETUPTOOLS_USE_DISTUTILS": "stdlib",
        "PYTHONHOME": "/nonexistent", "DIST_EXTRA_CONFIG": str(tmp_path / "nothing.cfg")})
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("evil-ran", "pip.log", "outside"):
        assert not (tmp_path / name).exists(), name


def test_the_current_folder_cannot_shadow_pip(source, home, tmp_path):
    cwd = tmp_path / "cwd"
    (cwd / "pip").mkdir(parents=True)
    (cwd / "pip" / "__init__.py").write_text("", encoding="utf-8")
    (cwd / "pip" / "__main__.py").write_text(
        f"open({str(tmp_path / 'shadow-ran')!r}, 'w').write('x')\n", encoding="utf-8")
    (cwd / "venv.py").write_text(f"open({str(tmp_path / 'venv-ran')!r}, 'w').write('x')\n", encoding="utf-8")
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes", cwd=cwd)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (tmp_path / "shadow-ran").exists() and not (tmp_path / "venv-ran").exists()


def test_the_python_variable_is_honoured(source, home, tmp_path):
    r = _run(source, home, "--prefix", str(tmp_path / "env"), "--yes", use_python=False,
             env_extra={"HARNESS2_PYTHON": sys.executable})
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.parametrize("signum,code", [(signal.SIGINT, 130), (signal.SIGTERM, 143), (signal.SIGHUP, 129)])
def test_each_stop_signal_ends_the_script_with_its_own_code_and_leaves_no_temp_folders(
        source, home, tmp_path, signum, code):
    slow = tmp_path / "slow-python"
    slow.write_text("#!/bin/sh\nsleep 30\n", encoding="utf-8")
    slow.chmod(0o755)
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(home), "TMPDIR": str(tmp_path)}
    proc = subprocess.Popen(["/bin/sh", str(source / "install.sh"), "--prefix", str(tmp_path / "env"),
                             "--python", str(slow), "--yes"], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, start_new_session=True,
                            # a test run started with `&` (INT) or `nohup` (HUP) inherits an ignored signal,
                            # which a shell can not trap; give the script the default disposition a terminal would
                            # preexec_fn is not thread-safe (subprocess docs: with threads the child may deadlock
                            # before exec). Accepted here: the parent pytest process is assumed single-threaded
                            # and the hook only calls signal.signal.
                            preexec_fn=lambda: [signal.signal(s, signal.SIG_DFL)
                                                for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)])
    for _ in range(100):
        if (tmp_path / "slow-python").exists() and list(tmp_path.glob("harness2-install.*/src")):
            break
        time.sleep(0.1)
    os.killpg(proc.pid, signum)
    proc.communicate(timeout=60)
    assert proc.returncode == code
    assert not list(tmp_path.glob("harness2-install.*"))


def test_a_link_to_a_folder_with_a_newline_in_its_name_is_refused(source, home, tmp_path):
    real = tmp_path / "a\nb"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    assert _run(source, home, "--prefix", str(link / "x"), "--yes").returncode == 2


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_goes_to_stdout_in_the_common_order_and_writes_nothing(source, home, tmp_path, flag):
    before = _tree(tmp_path)
    r = _run(source, home, flag, use_python=False)
    assert r.returncode == 0 and r.stderr == ""
    assert r.stdout.split("\n")[1] == ""  # exactly one purpose line, then a blank line
    positions = [r.stdout.find(w) for w in ("harness2-install：", "用法：", "參數：", "結束碼：", "環境變數：")]
    assert all(p >= 0 for p in positions) and positions == sorted(positions)
    assert _tree(tmp_path) == before
    for needle in ("  --prefix ", "  --python ", "  --yes ", "  --version ", "  -h, --help ", "HARNESS2_PYTHON", "  0  ", "  1  ", "  2  ", "129", "130", "143"):
        assert needle in r.stdout, needle


def test_version_is_one_line_and_matches_the_project(source, home, tmp_path):
    before = _tree(tmp_path)
    r = _run(source, home, "--version", use_python=False)
    assert r.returncode == 0 and r.stderr == ""
    assert r.stdout == "harness2-install 9.8.7\n", r.stdout
    assert _tree(tmp_path) == before


def test_errors_start_with_a_snake_case_code_and_do_not_print_the_home_folder(source, home, tmp_path):
    r = _run(source, home, "--bogus", use_python=False)
    assert r.returncode == 2 and r.stdout == ""
    assert re.match(r"[a-z]+(_[a-z]+)*: \S", r.stderr) and "用法：" in r.stderr
    (home / "env").mkdir()
    (home / "env" / "mine").write_text("x", encoding="utf-8")
    r = _run(source, home, "--prefix", str(home / "env"), "--yes")  # the message names the folder, under HOME
    assert r.returncode == 2 and "~/env" in r.stderr and str(home) not in r.stderr
    (source / "SHA256SUMS").unlink()
    r = _run(source, home, "--prefix", str(tmp_path / "new"), "--yes")
    assert r.returncode == 1 and r.stderr.startswith("check_failed: ")


def test_version_needs_a_readable_project_version(source, home):
    (source / "pyproject.toml").write_text("[tool.x]\nversion = \"0.0.1\"\n[project]\nname = \"x\"\n", encoding="utf-8")
    r = _run(source, home, "--version", use_python=False)
    assert r.returncode == 2 and r.stdout == "" and r.stderr.startswith("version_unknown: ")
    (source / "pyproject.toml").write_text("[tool.x]\nversion = \"0.0.1\"\n[project]\nversion = \"1.2.3\"\n", encoding="utf-8")
    r = _run(source, home, "--version", use_python=False)
    assert r.returncode == 0 and r.stdout == "harness2-install 1.2.3\n"


@pytest.mark.parametrize("name", ["a#b", "a[1]", "a*b", "a\\b", "a&b", "中文 家", "plain"])
def test_the_home_folder_is_hidden_whatever_it_is_called(source, tmp_path, name):
    odd_home = tmp_path / name
    odd_home.mkdir()
    (odd_home / "env").mkdir()
    (odd_home / "env" / "mine").write_text("x", encoding="utf-8")
    (tmp_path / (name + "X")).mkdir()
    r = _run(source, odd_home, "--prefix", str(odd_home / "env"), "--yes")
    assert r.returncode == 2
    assert "~/env" in r.stderr and str(odd_home) not in r.stderr
    assert "不是空資料夾" in r.stderr  # the human sentence must survive
    full = tmp_path / (name + "X") / "env2"
    full.mkdir()
    (full / "mine").write_text("x", encoding="utf-8")
    r = _run(source, odd_home, "--prefix", str(full), "--yes")
    assert r.returncode == 2 and "~" not in r.stderr and str(full) in r.stderr  # look-alike is not the home


def test_the_home_folder_is_hidden_when_home_is_a_symlink(source, tmp_path):
    real = tmp_path / "real-home"
    (real / "env").mkdir(parents=True)
    (real / "env" / "mine").write_text("x", encoding="utf-8")
    link = tmp_path / "link-home"
    link.symlink_to(real)
    r = _run(source, link, "--prefix", str(link / "env"), "--yes")  # the script resolves the prefix to real-home
    assert r.returncode == 2 and str(real) not in r.stderr and "~/env" in r.stderr
