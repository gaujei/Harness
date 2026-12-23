import importlib

import pytest

check = importlib.import_module("harness2.cli.check")


@pytest.mark.parametrize("bench", ["demo", "jb"])
def test_subset_rejected_for_other_benchmarks(bench, capsys):
    assert check.main(["--bench", bench, "--subset", "office"]) == 2
    assert "--subset" in capsys.readouterr().err


def test_judge_rejected_for_demo_without_running_checks(monkeypatch, capsys):
    def unexpected_checks(**kwargs):
        pytest.fail("dependency checks should not run for invalid arguments")

    monkeypatch.setattr(check.deps, "local_checks", unexpected_checks)
    assert check.main(["--bench", "demo", "--judge"]) == 2
    assert "--judge" in capsys.readouterr().err


@pytest.mark.parametrize("bench", ["demo", "jb", "lab", "wb"])
def test_unsupported_substrate_rejected_before_checks(bench, monkeypatch, capsys):
    def unexpected_checks(**kwargs):
        pytest.fail("dependency checks should not run for invalid arguments")

    monkeypatch.setattr(check.deps, "local_checks", unexpected_checks)
    assert check.main(["--bench", bench, "--substrate", "cx"]) == 2
    assert "--substrate cx" in capsys.readouterr().err
