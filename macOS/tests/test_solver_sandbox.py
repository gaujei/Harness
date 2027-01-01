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

"""Solver launches are wrapped in the OS-level write boundary (sandbox-exec)."""

from __future__ import annotations

import os
import pty
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from harness2.core import sandbox


def test_wrap_solver_prefixes_sandbox_exec(tmp_path):
    argv, env = sandbox.wrap_solver(["python3", "-c", "pass"], tmp_path)
    assert argv[0] == sandbox.SANDBOX_EXEC
    assert argv[1] == "-p"
    assert argv[3:] == ["python3", "-c", "pass"]
    assert env["TMPDIR"] == str(tmp_path / ".tmp")
    assert (tmp_path / ".tmp").is_dir()


def test_wrap_solver_refuses_without_sandbox_exec(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "SANDBOX_EXEC", str(tmp_path / "missing-sandbox-exec"))
    with pytest.raises(sandbox.SandboxUnavailable):
        sandbox.wrap_solver(["python3", "-c", "pass"], tmp_path)


def test_wrap_solver_scrubs_secrets_but_keeps_basics(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    monkeypatch.setenv("LC_ALL", "C")
    _, env = sandbox.wrap_solver(["python3"], tmp_path)
    assert "OPENAI_API_KEY" not in env
    assert "AWS_SECRET_ACCESS_KEY" not in env
    assert env["LC_ALL"] == "C"
    assert "PATH" in env


def test_wrap_solver_passes_explicit_extra_env(tmp_path):
    _, env = sandbox.wrap_solver(["python3"], tmp_path, {"OPENCODE_CONFIG_CONTENT": "{}"})
    assert env["OPENCODE_CONFIG_CONTENT"] == "{}"


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
@pytest.mark.parametrize(
    "command",
    [
        ["/usr/bin/security", "find-generic-password", "-s", "harness2-no-such-item"],
        ["/usr/bin/open", "-g", "-W", "{app}"],
    ],
    ids=["keychain", "open-app"],
)
def test_solver_cannot_use_system_services(tmp_path, command):
    app = tmp_path / "Probe.app" / "Contents"
    (app / "MacOS").mkdir(parents=True)
    launched = tmp_path / "launched"
    probe = app / "MacOS" / "probe"
    probe.write_text(f"#!/bin/sh\ntouch '{launched}'\n", encoding="utf-8")
    probe.chmod(0o755)
    (app / "Info.plist").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><plist version="1.0"><dict>'
        "<key>CFBundleExecutable</key><string>probe</string>"
        "<key>CFBundleIdentifier</key><string>local.harness2.probe</string>"
        "<key>LSBackgroundOnly</key><true/></dict></plist>",
        encoding="utf-8",
    )
    work = tmp_path / "work"
    work.mkdir()
    argv, env = sandbox.wrap_solver([a.format(app=app.parent) for a in command], work)
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
    assert done.returncode != 0
    assert not launched.exists()
    if "security" in command[0]:
        # Without the sandbox it is a plain "not found"; here the keychain is out of reach.
        assert "SecKeychainSearchCreateFromAttributes" in done.stderr


def test_profile_quotes_paths(tmp_path):
    odd = tmp_path / 'a"b'
    assert 'a\\"b' in sandbox.solver_profile(odd)


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_read_preferences(tmp_path):
    command = ["/usr/bin/defaults", "read", "-g", "AppleLocale"]
    if subprocess.run(command, capture_output=True, timeout=30).returncode != 0:
        pytest.skip("this account has no AppleLocale preference to try to read")
    argv, env = sandbox.wrap_solver(command, tmp_path)
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
    assert done.returncode != 0
    assert not done.stdout.strip()


def test_profile_denies_every_service_lookup(tmp_path):
    profile = sandbox.solver_profile(tmp_path)
    assert "(deny mach-lookup)\n" in profile
    # The one exception is the run's own mark, a name no service has.
    allowed = [line for line in profile.splitlines() if line.startswith("(allow mach-lookup")]
    assert allowed == [f'(allow mach-lookup (global-name "{sandbox._run_mark(tmp_path)}"))']
    assert sandbox._run_mark(tmp_path).startswith("harness2.run.")
    assert sandbox._run_mark(tmp_path) != sandbox._run_mark(tmp_path / "other")


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_read_the_clipboard(tmp_path):
    # The rarely used "font" pasteboard; nothing is written, so the user's clipboard is safe.
    command = ["/usr/bin/pbpaste", "-pboard", "font"]
    if subprocess.run(command, capture_output=True, timeout=30).returncode != 0:
        pytest.skip("no pasteboard service in this session")
    argv, env = sandbox.wrap_solver(command, tmp_path)
    done = subprocess.run(argv, env=env, capture_output=True, timeout=30)
    assert done.returncode != 0
    assert not done.stdout


# CTL_KERN, KERN_PROCARGS2: the arguments and environment of the process given in argv[1].
_READ_ENVIRONMENT = """
import ctypes, sys
libc = ctypes.CDLL(None)
mib = (ctypes.c_int * 3)(1, 49, int(sys.argv[1]))
size = ctypes.c_size_t(1 << 20)
buf = ctypes.create_string_buffer(size.value)
rc = libc.sysctl(mib, 3, buf, ctypes.byref(size), None, 0)
print("leaked" if rc == 0 and b"HARNESS2-PROBE" in buf.raw[: size.value] else "hidden")
"""


@pytest.fixture
def outsider():
    """A process outside the sandbox, like the host, with a secret in its environment.

    Not a system binary: macOS already hides the environment of those.
    """
    proc = subprocess.Popen(
        [sys.executable, "-I", "-c", "import time; print('ready', flush=True); time.sleep(60)"],
        env={"SECRET": "HARNESS2-PROBE"},
        stdout=subprocess.PIPE,
    )
    try:
        assert proc.stdout.readline() == b"ready\n"  # it has really started
        yield proc
    finally:
        proc.kill()
        proc.wait()
        proc.stdout.close()


def _solver(command, work):
    argv, env = sandbox.wrap_solver(command, work)
    return subprocess.run(argv, env=env, cwd=work, capture_output=True, text=True, timeout=30)


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_read_another_process_environment(tmp_path, outsider):
    command = [sys.executable, "-I", "-c", _READ_ENVIRONMENT, str(outsider.pid)]
    unconfined = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert unconfined.stdout.strip() == "leaked"  # otherwise the test proves nothing
    assert _solver(command, tmp_path).stdout.strip() == "hidden"


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_signal_other_processes(tmp_path, outsider):
    done = _solver(["/bin/kill", "-KILL", str(outsider.pid)], tmp_path)
    time.sleep(0.2)
    assert done.returncode != 0
    assert outsider.poll() is None


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_can_still_manage_its_own_children(tmp_path):
    code = (
        "import subprocess; p = subprocess.Popen(['/bin/sleep', '30']); "
        "p.terminate(); p.wait(timeout=5); print('ok')"
    )
    assert _solver([sys.executable, "-I", "-c", code], tmp_path).stdout.strip() == "ok"


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_may_listen_only_on_its_serve_port(tmp_path):
    ports = []
    for _ in range(2):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            ports.append(probe.getsockname()[1])
    allowed, other = ports
    code = """
import socket, sys
for port in map(int, sys.argv[1:]):
    try:
        server = socket.socket()
        server.bind(("127.0.0.1", port))
        server.listen(1)
        socket.create_connection(("127.0.0.1", port), 2).close()
        server.accept()[0].close()
        print("served")
    except OSError:
        print("blocked")
"""
    argv, env = sandbox.wrap_solver(
        [sys.executable, "-I", "-c", code, str(allowed), str(other)],
        tmp_path,
        serve_ports=[allowed],
    )
    done = subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert done.stdout.split() == ["served", "blocked"]


def _in_sandbox(work, code, *args):
    argv, env = sandbox.wrap_solver([sys.executable, "-I", "-c", code, *args], work)
    return subprocess.run(
        argv, env=env, cwd=work, capture_output=True, text=True, timeout=30,
        stdin=subprocess.DEVNULL,
    )


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_open_the_users_terminals(tmp_path):
    # A terminal of our own, standing in for one of the user's.
    ours, theirs = pty.openpty()
    try:
        code = (
            "import os, sys\n"
            "for flags in (os.O_RDONLY, os.O_WRONLY, os.O_RDWR):\n"
            "    try:\n"
            "        os.open(sys.argv[1], flags | os.O_NOCTTY | os.O_NONBLOCK)\n"
            "        print('opened', flags)\n"
            "    except PermissionError:\n"
            "        print('denied')\n"
        )
        done = _in_sandbox(tmp_path, code, os.ttyname(theirs))
        assert done.stdout.split() == ["denied"] * 3, done.stderr
    finally:
        os.close(ours)
        os.close(theirs)


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_can_use_the_devices_programs_need(tmp_path):
    code = (
        "import os, subprocess\n"
        "assert len(os.urandom(8)) == 8\n"
        "for name in ('/dev/null', '/dev/zero', '/dev/random', '/dev/urandom'):\n"
        "    with open(name, 'rb') as device:\n"
        "        device.read(1)\n"
        "open('/dev/null', 'w').write('x')\n"
        "subprocess.run(['/bin/bash', '-c', 'echo hi >/dev/null; cat <(echo through-fd)'],\n"
        "               check=True)\n"
    )
    done = _in_sandbox(tmp_path, code)
    assert (done.returncode, done.stdout.strip()) == (0, "through-fd"), done.stderr


# Opens a connection to a driver and closes it again; nothing is sent to it.
_OPEN_DRIVER = """
import ctypes, sys
io = ctypes.CDLL('/System/Library/Frameworks/IOKit.framework/IOKit')
io.IOServiceMatching.restype = ctypes.c_void_p
io.IOServiceMatching.argtypes = [ctypes.c_char_p]
io.IOServiceGetMatchingService.restype = ctypes.c_uint
io.IOServiceGetMatchingService.argtypes = [ctypes.c_uint, ctypes.c_void_p]
io.IOServiceOpen.argtypes = [ctypes.c_uint] * 3 + [ctypes.POINTER(ctypes.c_uint)]
me = ctypes.c_uint.in_dll(ctypes.CDLL(None), 'mach_task_self_').value
for name, kind in (('IOHIDSystem', 1), ('IOSurfaceRoot', 0)):
    service = io.IOServiceGetMatchingService(0, io.IOServiceMatching(name.encode()))
    connection = ctypes.c_uint(0)
    if not service:
        print(name, 'absent')
    elif io.IOServiceOpen(service, me, kind, ctypes.byref(connection)):
        print(name, 'refused')
    else:
        io.IOServiceClose(connection.value)
        print(name, 'opened')
"""


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_cannot_open_hardware_drivers(tmp_path):
    outside = subprocess.run(
        [sys.executable, "-I", "-c", _OPEN_DRIVER], capture_output=True, text=True, timeout=30
    )
    reachable = [line.split()[0] for line in outside.stdout.splitlines() if "opened" in line]
    if not reachable:
        pytest.skip(f"no driver can be opened here even without a sandbox: {outside.stdout!r}")
    done = _in_sandbox(tmp_path, _OPEN_DRIVER)
    assert done.returncode == 0, done.stderr
    results = dict(line.split() for line in done.stdout.splitlines())
    assert all(results[name] != "opened" for name in reachable), results


@pytest.mark.skipif(not Path(sandbox.SANDBOX_EXEC).is_file(), reason="needs sandbox-exec")
def test_solver_may_not_reach_drivers_by_any_route(tmp_path):
    # Asks the kernel what is allowed, so that nothing is sent to a real driver.
    code = (
        "import ctypes, os, sys\n"
        "check = ctypes.CDLL(None).sandbox_check\n"
        "check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]\n"
        "for operation in sys.argv[1:]:\n"
        "    print(operation, check(os.getpid(), operation.encode(), 0))\n"
    )
    operations = ["iokit-open-user-client", "iokit-open-service", "iokit-set-properties"]
    done = _in_sandbox(tmp_path, code, *operations)
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines() == [f"{operation} 1" for operation in operations]

