"""Windows AppContainer launcher for proposer child processes (WIN-SYNC-08, D1–D4).

Scope of this module (signed work order draft, 2026-12-26):
- D1: run a child process inside an AppContainer, so it cannot read the user's home folder.
- D3: scrub proxy variables from the child environment.
- D4: refuse a working directory that contains reparse points (symlink / junction) pointing
  outside it.

Not done here: wiring into proposer.py (opt-in only, see work order A4 — local model reachability
under AppContainer is not yet verified). Non-Windows platforms: every entry point raises
SandboxUnavailable.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from ctypes import wintypes as W
from pathlib import Path

PROFILE_NAME = "Harness2Sandbox"
PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES = 0x00020009  # NOT 11 (that is ProtectionLevel)
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_NO_WINDOW = 0x08000000
CREATE_UNICODE_ENVIRONMENT = 0x00000400
STARTF_USESTDHANDLES = 0x00000100
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
ERROR_ALREADY_EXISTS_HR = 0x800700B7
WAIT_TIMEOUT = 0x102

_PROXY_NAMES = frozenset({"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "FTP_PROXY", "SOCKS_PROXY"})


class SandboxUnavailable(RuntimeError):
    """The sandbox cannot be used here. Callers must not fall back to an unsandboxed run."""


class SandboxViolation(RuntimeError):
    """A path or setting breaks the sandbox rules (D4)."""


def _require_windows() -> None:
    if sys.platform != "win32":
        raise SandboxUnavailable("AppContainer sandbox is Windows-only")


class _SIDANDATTR(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", W.DWORD)]


class _SECURITY_CAPABILITIES(ctypes.Structure):
    _fields_ = [
        ("AppContainerSid", ctypes.c_void_p),
        ("Capabilities", ctypes.c_void_p),
        ("CapabilityCount", W.DWORD),
        ("Reserved", W.DWORD),
    ]


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", W.DWORD), ("lpReserved", W.LPWSTR), ("lpDesktop", W.LPWSTR), ("lpTitle", W.LPWSTR),
        ("dwX", W.DWORD), ("dwY", W.DWORD), ("dwXSize", W.DWORD), ("dwYSize", W.DWORD),
        ("dwXCountChars", W.DWORD), ("dwYCountChars", W.DWORD), ("dwFillAttribute", W.DWORD),
        ("dwFlags", W.DWORD), ("wShowWindow", W.WORD), ("cbReserved2", W.WORD),
        ("lpReserved2", ctypes.c_void_p), ("hStdInput", W.HANDLE), ("hStdOutput", W.HANDLE),
        ("hStdError", W.HANDLE),
    ]


class _STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [("StartupInfo", _STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", W.HANDLE), ("hThread", W.HANDLE), ("dwProcessId", W.DWORD), ("dwThreadId", W.DWORD)]


def _dlls():
    _require_windows()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv")
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    k32.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.POINTER(ctypes.c_size_t)]
    k32.InitializeProcThreadAttributeList.restype = W.BOOL
    k32.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p, W.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p,
    ]
    k32.UpdateProcThreadAttribute.restype = W.BOOL
    k32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    k32.CreateProcessW.argtypes = [
        W.LPCWSTR, W.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, W.BOOL, W.DWORD, ctypes.c_void_p,
        W.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
    ]
    k32.CreateProcessW.restype = W.BOOL
    return k32, userenv, advapi


def ensure_profile() -> str:
    """Create (or reuse) the AppContainer profile and return its SID string (S-1-15-2-…)."""
    k32, userenv, advapi = _dlls()
    sid = ctypes.c_void_p()
    hr = userenv.CreateAppContainerProfile(
        PROFILE_NAME, PROFILE_NAME, "Harness2 proposer sandbox", None, 0, ctypes.byref(sid)
    )
    if (hr & 0xFFFFFFFF) == ERROR_ALREADY_EXISTS_HR:
        hr = userenv.DeriveAppContainerSidFromAppContainerName(PROFILE_NAME, ctypes.byref(sid))
    if (hr & 0xFFFFFFFF) != 0:
        raise SandboxUnavailable(f"AppContainer profile unavailable (hr=0x{hr & 0xFFFFFFFF:08X})")
    out = ctypes.c_wchar_p()
    advapi.ConvertSidToStringSidW(sid, ctypes.byref(out))
    try:
        return out.value
    finally:
        ctypes.WinDLL("kernel32").LocalFree(out)


def check_workdir(root: Path) -> None:
    """D4: refuse a working directory holding a symlink/junction that points outside it."""
    root = Path(root).resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            try:
                st = os.lstat(p)
            except OSError as exc:
                raise SandboxViolation(f"cannot inspect {p}: {exc}") from exc
            is_link = p.is_symlink() or bool(getattr(st, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)
            if is_link:
                target = p.resolve()
                if root not in target.parents and target != root:
                    raise SandboxViolation(f"reparse point {p} points outside the work directory")


def scrub_env(env: dict[str, str]) -> dict[str, str]:
    """D3: drop proxy variables (any case) so the child cannot route through an external proxy."""
    return {k: v for k, v in env.items() if k.upper() not in _PROXY_NAMES}


def _env_block(env: dict[str, str]) -> ctypes.Array:
    text = "".join(f"{k}={v}\0" for k, v in env.items()) + "\0"
    return ctypes.create_unicode_buffer(text, len(text))


def run_sandboxed(
    argv: list[str], cwd: Path, env: dict[str, str], timeout: float, stdin_text: str = ""
) -> tuple[int, str, str]:
    """Run argv inside the AppContainer with cwd as its only writable folder.

    Returns (exit_code, stdout, stderr). Raises SandboxUnavailable / SandboxViolation /
    subprocess.TimeoutExpired; never runs the command unsandboxed. stdin is stdin_text (UTF-8).
    Output goes through files inside cwd.
    """
    cwd = Path(cwd).resolve()
    check_workdir(cwd)
    sid_str = ensure_profile()
    k32, _userenv, _advapi = _dlls()
    _grant_workdir(cwd, sid_str)

    out_p, err_p, in_p = cwd / ".sb_stdout", cwd / ".sb_stderr", cwd / ".sb_stdin"
    in_p.write_bytes(stdin_text.encode("utf-8"))
    so = open(out_p, "wb"); os.set_inheritable(so.fileno(), True)
    se = open(err_p, "wb"); os.set_inheritable(se.fileno(), True)
    si_in = open(in_p, "rb"); os.set_inheritable(si_in.fileno(), True)
    try:
        sid = ctypes.c_void_p()
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        advapi.ConvertStringSidToSidW(sid_str, ctypes.byref(sid))
        caps = _SECURITY_CAPABILITIES(sid.value, None, 0, 0)
        size = ctypes.c_size_t(0)
        k32.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
        attr_buf = ctypes.create_string_buffer(size.value)
        if not k32.InitializeProcThreadAttributeList(attr_buf, 1, 0, ctypes.byref(size)):
            raise SandboxUnavailable(f"InitializeProcThreadAttributeList err={ctypes.get_last_error()}")
        if not k32.UpdateProcThreadAttribute(
            attr_buf, 0, PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES,
            ctypes.addressof(caps), ctypes.sizeof(caps), None, None,
        ):
            raise SandboxUnavailable(f"UpdateProcThreadAttribute err={ctypes.get_last_error()}")
        si = _STARTUPINFOEXW()
        si.StartupInfo.cb = ctypes.sizeof(si)
        si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        si.StartupInfo.hStdInput = W.HANDLE(msvcrt_get(si_in))
        si.StartupInfo.hStdOutput = W.HANDLE(msvcrt_get(so))
        si.StartupInfo.hStdError = W.HANDLE(msvcrt_get(se))
        si.lpAttributeList = ctypes.cast(attr_buf, ctypes.c_void_p)
        pi = _PROCESS_INFORMATION()
        cmdline = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
        flags = EXTENDED_STARTUPINFO_PRESENT | CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT
        ok = k32.CreateProcessW(
            None, cmdline, None, None, True, flags, _env_block(scrub_env(env)), str(cwd),
            ctypes.byref(si), ctypes.byref(pi),
        )
        k32.DeleteProcThreadAttributeList(attr_buf)
        if not ok:
            raise SandboxUnavailable(f"CreateProcessW err={ctypes.get_last_error()}")
        try:
            if k32.WaitForSingleObject(pi.hProcess, int(timeout * 1000)) == WAIT_TIMEOUT:
                k32.TerminateProcess(pi.hProcess, 1)
                raise subprocess.TimeoutExpired(argv, timeout)
            code = W.DWORD()
            k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
            return int(code.value), _read(out_p), _read(err_p)
        finally:
            k32.CloseHandle(pi.hProcess)
            k32.CloseHandle(pi.hThread)
    finally:
        so.close(); se.close(); si_in.close()
        for p in (out_p, err_p, in_p):
            try:
                p.unlink()
            except OSError:
                pass


def msvcrt_get(f) -> int:
    import msvcrt

    return msvcrt.get_osfhandle(f.fileno())


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def _grant_workdir(cwd: Path, sid_str: str) -> None:
    """Give the AppContainer SID modify rights on cwd only (icacls, inheritable to children)."""
    r = subprocess.run(
        ["icacls", str(cwd), "/grant", f"*{sid_str}:(OI)(CI)(M)", "/C"],
        capture_output=True, text=True, timeout=60,
    )
    if r.returncode != 0:
        raise SandboxUnavailable(f"icacls grant failed: {r.stderr.strip() or r.stdout.strip()}")
