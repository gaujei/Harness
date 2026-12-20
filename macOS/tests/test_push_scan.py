import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, check=True,
    ).stdout.strip()


def commit(repo):
    git(repo, "add", "--all")
    git(repo, "commit", "--allow-empty", "-qm", "test snapshot")
    return git(repo, "rev-parse", "HEAD")


def write(repo, path, content):
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repo"
    folder.mkdir()
    git(folder, "init", "-q")
    git(folder, "config", "user.name", "Scanner Tests")
    git(folder, "config", "user.email", "scanner@example.test")
    git(folder, "config", "commit.gpgsign", "false")
    return folder


def run_scan(repo, *args, script=SCRIPTS / "push_scan.py", cwd=None):
    return subprocess.run(
        [sys.executable, str(script), *args, "--repo", str(repo)],
        cwd=cwd or repo, capture_output=True, text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )


def test_reports_only_masked_added_matches(repo):
    write(repo, "sample.txt", "unchanged@example.test\nremoved@example.test\nplain text\n")
    base = commit(repo)
    samples = [
        ("sk-fake1234567890example", "api-token", "sk-"),
        ("pk-fake1234567890example", "api-token", "pk-"),
        ("rk-fake1234567890example", "api-token", "rk-"),
        ("ghp_fake1234567890example", "api-token", "ghp"),
        ("glpat-fake1234567890", "api-token", "glp"),
        ("AKIA0123456789ABCDEF", "api-token", "AKI"),
        ("xoxb-fake-example", "api-token", "xox"),
        ("Bearer fakeBearer1234567890.abc", "api-token", "fak"),
        ("person@example.test", "email", "per"),
        ("/Users/example", "home-path", "/Us"),
        ("/home/example", "home-path", "/ho"),
        (r"C:\Users\example", "home-path", "C:\\"),
        ("-----BEGIN PRIVATE KEY-----", "private-key", "BEG"),
        ("-----BEGIN RSA PRIVATE KEY-----", "private-key", "BEG"),
        ("10.0.0.1", "private-ip", "10."),
        ("192.168.1.2", "private-ip", "192"),
        ("172.31.2.3", "private-ip", "172"),
        ('"api_key": "fake value"', "secret-assignment", "fak"),
        ("password=example-password", "secret-assignment", "exa"),
    ]
    write(repo, "sample.txt", "unchanged@example.test\n" + "\n".join(
        sample for sample, _, _ in samples
    ) + "\nplain text\n")
    head = commit(repo)
    write(repo, "uncommitted.txt", "uncommitted@example.test\n")

    result = run_scan(repo, base, head)

    assert result.returncode == 1
    assert not result.stderr
    assert result.stdout.splitlines() == [
        f"sample.txt:{number} {rule} {prefix}*** (unallowed)"
        for number, (_, rule, prefix) in enumerate(samples, 2)
    ] + [f"Push scan: {len(samples)} unallowed, 0 allowed ({len(samples)} total)"]


def test_allowlist_requires_matching_rule_and_path(repo, tmp_path):
    script = tmp_path / "push_scan.py"
    shutil.copyfile(SCRIPTS / script.name, script)
    write(tmp_path, "push_scan_allow.txt", "# Examples\n\nemail\tfixtures/*.txt\tFake email\n")
    base = commit(repo)
    write(repo, "fixtures/sample.txt", "one@example.test\n")
    commit(repo)

    result = run_scan(repo, base, script=script, cwd=tmp_path)

    assert result.returncode == 0
    assert result.stdout.splitlines() == [
        "fixtures/sample.txt:1 email one*** (allowed)",
        "Push scan: 0 unallowed, 1 allowed (1 total)",
    ]

    write(repo, "fixtures/sample.txt", "one@example.test\n192.168.0.1\n")
    write(repo, "live.txt", "two@example.test\n")
    commit(repo)

    result = run_scan(repo, base, script=script)

    assert result.returncode == 1
    assert "fixtures/sample.txt:2 private-ip 192*** (unallowed)" in result.stdout
    assert "live.txt:1 email two*** (unallowed)" in result.stdout
    assert "2 unallowed, 1 allowed (3 total)" in result.stdout


def test_allowlist_matches_repository_relative_glob(repo, tmp_path):
    script = tmp_path / "push_scan.py"
    shutil.copyfile(SCRIPTS / script.name, script)
    write(tmp_path, "push_scan_allow.txt", "email\tmacOS/tests/*.py\tFake email\n")
    base = commit(repo)
    write(repo, "macOS/tests/example.py", '# one@example.test\n')
    commit(repo)

    result = run_scan(repo, base, script=script)

    assert result.returncode == 0
    assert result.stdout.splitlines() == [
        "macOS/tests/example.py:1 email one*** (allowed)",
        "Push scan: 0 unallowed, 1 allowed (1 total)",
    ]


def test_clean_diff(repo):
    write(repo, "sample.txt", "removed@example.test\n")
    base = commit(repo)
    write(repo, "sample.txt", "changed text\n172.32.2.3\n192.168.0.999\n")
    commit(repo)

    result = run_scan(repo, base)

    assert result.returncode == 0
    assert result.stdout == "Push scan: 0 unallowed, 0 allowed (0 total)\n"


def test_excludes_named_directories_only(repo):
    base = commit(repo)
    for path in (
        "win/sample.txt", "nested/win/sample.txt", "vendor/sample.txt", "other/win",
        "windows/sample.txt",
    ):
        write(repo, path, "hidden@example.test\n")
    commit(repo)

    result = run_scan(repo, base, "--exclude-dir", "win", "--exclude-dir", "vendor")

    assert result.returncode == 1
    assert result.stdout.splitlines() == [
        "other/win:1 email hid*** (unallowed)",
        "windows/sample.txt:1 email hid*** (unallowed)",
        "Push scan: 2 unallowed, 0 allowed (2 total)",
    ]


def test_binary_files_are_skipped(repo):
    base = commit(repo)
    (repo / "binary.dat").write_bytes(b"\x00hidden@example.test\n")
    commit(repo)

    result = run_scan(repo, base)

    assert result.returncode == 0
    assert result.stdout == "Push scan: 0 unallowed, 0 allowed (0 total)\n"


@pytest.mark.parametrize("path", ["nested/file with spaces.txt", "nested/naïve\tfile.txt"])
def test_path_and_line_numbers_across_hunks(repo, path):
    write(repo, path, "first\n" + "middle\n" * 10 + "last\n")
    base = commit(repo)
    write(repo, path, "++ first@example.test\n" + "middle\n" * 10 + "last@example.test")
    commit(repo)

    result = run_scan(repo, base, cwd=repo / "nested")

    assert result.returncode == 1
    display = path if path.isprintable() else ascii(path)[1:-1]
    assert result.stdout.splitlines()[:2] == [
        f"{display}:1 email fir*** (unallowed)",
        f"{display}:12 email las*** (unallowed)",
    ]


def test_git_failure_is_exit_two(repo):
    commit(repo)

    result = run_scan(repo, "missing-ref")

    assert result.returncode == 2
    assert not result.stdout
    assert "Git" in result.stderr
