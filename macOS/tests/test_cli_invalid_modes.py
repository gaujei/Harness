import pytest

from harness2.cli import judge, report, run_sweep


@pytest.mark.parametrize("cli", [run_sweep, judge, report])
@pytest.mark.parametrize("modes", ["", "parallel,unknown"])
def test_invalid_modes_rejected_before_io(cli, modes, tmp_path, capsys):
    out = tmp_path / "missing"
    assert cli.main(["--bench", "demo", "--modes", modes, "--output", str(out)]) == 2
    assert "--modes" in capsys.readouterr().err
    assert not out.exists()
