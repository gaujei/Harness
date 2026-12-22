import importlib

import pytest

check = importlib.import_module("harness2.cli.check")


@pytest.mark.parametrize("bench", ["demo", "jb"])
def test_subset_rejected_for_other_benchmarks(bench, capsys):
    assert check.main(["--bench", bench, "--subset", "office"]) == 2
    assert "--subset" in capsys.readouterr().err
