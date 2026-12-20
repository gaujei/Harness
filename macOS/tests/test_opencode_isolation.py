"""No OpenCode run may reach the owner's own settings, logins, or another provider."""

import http.server
import json
import os
import stat
import subprocess
import sys
import threading

import pytest

from harness2.benchmarks import jb_opencode_runner as runner
from harness2.core import proposer as P
from harness2.core import sandbox
from harness2.substrate.opencode import OpencodeSubstrate

URL = "http://127.0.0.1:1234/v1"
STATE = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")


def _inside(env, root):
    for name in STATE:
        assert env[name].startswith(str(root) + "/"), (name, env.get(name))


def _proposer():
    proposer = P.Proposer.__new__(P.Proposer)
    return proposer


def test_proposer_config_allows_only_the_local_provider(tmp_path):
    cfg = json.loads(sandbox.sandbox_config(tmp_path, URL, ["org/a", "org/b"], model="org/b"))
    assert cfg["enabled_providers"] == ["lmstudio"]
    assert cfg["model"] == cfg["small_model"] == "lmstudio/org/b"


def test_a_config_without_a_chosen_model_still_locks_the_provider(tmp_path):
    cfg = json.loads(sandbox.sandbox_config(tmp_path, URL, ["org/a"]))
    assert cfg["enabled_providers"] == ["lmstudio"]
    assert "model" not in cfg and "small_model" not in cfg


def test_proposer_env_keeps_every_opencode_folder_in_the_run(tmp_path, monkeypatch):
    for name in ("OPENCODE_CONFIG", "OPENCODE_CONFIG_DIR", "OPENCODE_PERMISSION", "OPENCODE_AUTH_CONTENT"):
        monkeypatch.setenv(name, "/from/the/host")
    env = _proposer()._opencode_env(tmp_path, "{}")
    _inside(env, tmp_path)
    assert sorted(k for k in env if k.startswith("OPENCODE_")) == [
        "OPENCODE_CONFIG_CONTENT", "OPENCODE_DISABLE_PROJECT_CONFIG"
    ]


@pytest.mark.parametrize("model", ["lmstudio/org/model", "ollama/llama3"])
def test_jobbench_config_allows_only_the_provider_of_the_model(tmp_path, model):
    value = json.loads(runner._opencode_config(tmp_path, model))
    assert value["enabled_providers"] == [model.split("/")[0]]
    assert value["model"] == value["small_model"] == model


def test_jobbench_config_with_the_paid_relay_locks_to_it(tmp_path):
    relay = type("R", (), {"port": 1, "token": "t"})()
    value = json.loads(runner._opencode_config(tmp_path, "openai/some-model", relay))
    assert value["enabled_providers"] == ["openai"]


def test_reference_env_is_isolated_and_locked(tmp_path):
    base = {"PATH": "/bin", "HOME": "/Users/someone", "OPENAI_API_KEY": "k"}
    env = OpencodeSubstrate().run_env(base, tmp_path, model="lmstudio/org/model")
    _inside(env, tmp_path)
    assert "OPENAI_API_KEY" not in env
    cfg = json.loads(env["OPENCODE_CONFIG_CONTENT"])
    assert cfg["enabled_providers"] == ["lmstudio"]
    assert cfg["model"] == cfg["small_model"] == "lmstudio/org/model"


def test_reference_env_without_any_model_allows_no_provider(tmp_path, monkeypatch):
    from harness2.substrate import opencode

    monkeypatch.setattr(opencode, "_SOLVER_MODEL_OC_DEFAULT", "")
    env = OpencodeSubstrate().run_env({"PATH": "/bin"}, tmp_path)
    assert json.loads(env["OPENCODE_CONFIG_CONTENT"])["enabled_providers"] == []


def test_proposer_env_passes_no_key_of_any_provider(tmp_path, monkeypatch):
    for name in ("OPENROUTER_API_KEY", "AWS_SECRET_ACCESS_KEY", "DEEPSEEK_API_KEY", "SOME_TOKEN"):
        monkeypatch.setenv(name, "not-a-real-key")
    env = _proposer()._opencode_env(tmp_path, "{}")
    assert "not-a-real-key" not in env.values()
    assert env["PATH"]


@pytest.mark.skipif(sys.platform != "darwin", reason="sandbox-exec is macOS only")
def test_the_sandbox_keeps_settings_locked_and_the_owner_logins_unreadable(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    theirs = tmp_path / "owner-opencode"  # stands in for the owner's real folder
    theirs.mkdir()
    (theirs / "login").write_text("secret-marker", encoding="utf-8")
    monkeypatch.setattr(sandbox, "_owner_opencode_dirs", lambda: [theirs])
    sandbox.private_dirs(work)

    def run(script):
        argv = sandbox.os_wrap_argv(["/bin/sh", "-c", script], work)
        return subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=30)

    if subprocess.run(
        ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"]
    ).returncode != 0:
        pytest.skip("sandbox-exec cannot be nested here")
    assert run("true").returncode == 0
    assert run("echo ok > allowed.txt").returncode == 0
    assert run("echo ok > .ocdata/state").returncode == 0  # OpenCode's own data stays writable
    for target in (".occonfig/opencode/opencode.json", ".home/.opencode.json"):
        assert run(f"echo x > {target}").returncode != 0
        assert not (work / target).exists()
    assert run("mv .occonfig elsewhere").returncode != 0
    read = run(f"cat {theirs / 'login'}")
    assert read.returncode != 0 and "secret-marker" not in read.stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="sandbox-exec is macOS only")
def test_the_sandbox_hides_the_home_folder_but_not_the_run_or_its_program(tmp_path, monkeypatch):
    home = tmp_path / "home"  # stands in for /Users/<owner>
    work = home / "work"
    work.mkdir(parents=True)
    (home / "login").write_text("secret-marker", encoding="utf-8")
    (work / "mine").write_text("own-marker", encoding="utf-8")
    program = home / "tool.sh"  # like an OpenCode installed under the home folder
    program.write_text('#!/bin/sh\nexec /bin/sh -c "$1"\n', encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setattr(sandbox, "private_roots", lambda: [home.resolve()])
    sandbox.private_dirs(work)

    def run(script):
        argv = sandbox.os_wrap_argv([str(program), script], work)
        return subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=30)

    if subprocess.run(
        ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"]
    ).returncode != 0:
        pytest.skip("sandbox-exec cannot be nested here")
    assert run("cat mine").stdout == "own-marker"
    read = run(f"cat {home / 'login'}")
    assert read.returncode != 0 and "secret-marker" not in read.stdout


def test_the_proposer_sandbox_hides_every_home_folder(tmp_path):
    profile = sandbox.os_wrap_argv(["/bin/true"], tmp_path)[2]
    assert '(deny file-read-data (subpath ' in profile and '(subpath "/Users")' in profile


def test_the_proposer_sandbox_has_the_solver_limits(tmp_path):
    profile = sandbox.os_wrap_argv(
        ["/bin/true"], tmp_path, local_ports=[1234], serve_ports=[47800]
    )[2]
    for rule in (
        "(deny network*)", '(allow network-outbound (remote ip "localhost:1234"))',
        "(deny appleevent-send)", "(deny lsopen)", "(deny job-creation)", "(deny mach-lookup)",
        "(deny user-preference-read)", '(deny sysctl-read (sysctl-name-prefix "kern.proc"))',
        "(deny process-info*)",
    ):
        assert rule in profile, rule


def test_a_model_server_elsewhere_is_refused():
    from harness2.core import opencode_server

    assert opencode_server.local_port("http://127.0.0.1:1234/v1") == 1234
    with pytest.raises(ValueError):
        opencode_server.local_port("http://192.0.2.1:1234/v1")


@pytest.mark.parametrize("url", ["file://127.0.0.1/x", "ftp://127.0.0.1/x"])
def test_a_model_server_with_a_non_http_scheme_is_refused(url):
    from harness2.core import opencode_server

    with pytest.raises(ValueError):
        opencode_server.local_port(url)


def test_read_answer_symlinked_answer_md(tmp_path):
    """A symlinked answer.md must not be read."""
    output = tmp_path / "output"
    output.mkdir()
    real = tmp_path / "real.md"
    real.write_text("secret", encoding="utf-8")
    (output / "answer.md").symlink_to(real)
    assert P._read_answer(tmp_path) == ""


def test_read_answer_symlinked_output_dir(tmp_path):
    """A symlinked output/ directory must not be read."""
    real_output = tmp_path / "real_output"
    real_output.mkdir()
    (real_output / "answer.md").write_text("secret", encoding="utf-8")
    (tmp_path / "output").symlink_to(real_output)
    assert P._read_answer(tmp_path) == ""


def test_read_answer_normal_file(tmp_path):
    """A normal answer.md must be read."""
    output = tmp_path / "output"
    output.mkdir()
    (output / "answer.md").write_text("hello world", encoding="utf-8")
    assert P._read_answer(tmp_path) == "hello world"


def test_harvest_skips_symlinked_file_and_folder(tmp_path):
    """_harvest must skip symlinked files and symlinked folders inside the harvested tree."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "real.txt").write_text("keep me", encoding="utf-8")
    (src / "link_file").symlink_to(src / "real.txt")
    real_sub = tmp_path / "real_sub"
    real_sub.mkdir()
    (real_sub / "nested.txt").write_text("nested", encoding="utf-8")
    (src / "link_dir").symlink_to(real_sub)

    dest = tmp_path / "dest"
    result = P._copytree_safe(src, dest)
    assert result is True
    assert (dest / "real.txt").read_text(encoding="utf-8") == "keep me"
    assert not (dest / "link_file").exists()
    assert not (dest / "link_dir").exists()


def test_harvest_returns_none_when_folder_is_symlink(tmp_path):
    """_harvest must return None when the source folder itself is a symlink."""
    real = tmp_path / "real"
    real.mkdir()
    (real / "file.txt").write_text("data", encoding="utf-8")
    link = tmp_path / "link"
    link.symlink_to(real)

    dest = tmp_path / "dest"
    result = P._copytree_safe(link, dest)
    assert result is False
    assert not dest.exists()

    p = P.Proposer.__new__(P.Proposer)
    p.audit_dir = str(tmp_path / "audit")
    assert p._harvest(tmp_path, "link", "label") is None


def test_harvest_copies_nested_normal_file(tmp_path):
    """_harvest must still copy a nested normal file inside real subdirectories."""
    src = tmp_path / "src"
    src.mkdir()
    deep = src / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "file.txt").write_text("deep content", encoding="utf-8")

    dest = tmp_path / "dest"
    result = P._copytree_safe(src, dest)
    assert result is True
    assert (dest / "a" / "b" / "c" / "file.txt").read_text(encoding="utf-8") == "deep content"


def test_copytree_safe_refuses_a_symlinked_subpath_component(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    (outside / "harness").mkdir(parents=True)
    (root / "context").symlink_to(outside)
    dest = tmp_path / "dest"

    assert P._copytree_safe(root, dest, "context/harness") is False
    assert not dest.exists()


def test_copytree_safe_copies_a_real_subpath(tmp_path):
    root = tmp_path / "root"
    source = root / "context" / "harness"
    source.mkdir(parents=True)
    (source / "file.txt").write_text("data", encoding="utf-8")
    dest = tmp_path / "dest"

    assert P._copytree_safe(root, dest, "context/harness") is True
    assert (dest / "file.txt").read_text(encoding="utf-8") == "data"


def test_copytree_safe_preserves_executable_bits(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    script = src / "script.sh"
    script.write_text("#!/bin/sh\n", encoding="utf-8")
    script.chmod(0o755)
    plain = src / "plain.txt"
    plain.write_text("data", encoding="utf-8")
    plain.chmod(0o644)
    dest = tmp_path / "dest"

    assert P._copytree_safe(src, dest) is True
    assert stat.S_IMODE((dest / script.name).stat().st_mode) == 0o755
    assert stat.S_IMODE((dest / plain.name).stat().st_mode) == 0o644


def test_copytree_safe_removes_the_destination_when_a_file_is_unreadable(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    unreadable = root / "unreadable.txt"
    unreadable.write_text("data", encoding="utf-8")
    mode = stat.S_IMODE(unreadable.stat().st_mode)
    dest = tmp_path / "dest"

    unreadable.chmod(0)
    try:
        if os.access(unreadable, os.R_OK):
            pytest.skip("the current user can read a file with mode 0")
        assert P._copytree_safe(root, dest) is False
        assert not dest.exists()
    finally:
        unreadable.chmod(mode)


def test_list_model_ids_returns_empty_on_redirect():
    """list_model_ids must return [] when the server answers with a redirect."""
    from harness2.platform import lmstudio

    requests = []

    class TargetHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            requests.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data": [{"id": "redirected"}]}')

        def log_message(self, format, *args):  # noqa: A002
            pass

    class RedirectHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_address[1]}/")
            self.end_headers()

        def log_message(self, format, *args):  # noqa: A002
            pass

    with (
        http.server.HTTPServer(("127.0.0.1", 0), TargetHandler) as target,
        http.server.HTTPServer(("127.0.0.1", 0), RedirectHandler) as server,
    ):
        running = []
        try:
            for httpd in (target, server):
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                running.append((httpd, thread))

            port = server.server_address[1]
            result = lmstudio.list_model_ids(base_url=f"http://127.0.0.1:{port}/v1", timeout=5)
            assert result == []
            assert requests == []
        finally:
            for httpd, thread in running:
                httpd.shutdown()
                thread.join()
