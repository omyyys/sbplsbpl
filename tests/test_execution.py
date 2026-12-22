from pathlib import Path
import subprocess

import pytest

SHARED = Path(__file__).parent / "shared"


@pytest.mark.interpreter
@pytest.mark.parametrize("source", sorted(SHARED.glob("*.sbpl")), ids=lambda p: p.stem)
def test_execution(source, compiler, tmp_path, pytestconfig):
    result = subprocess.run([compiler, "--interpret", "--silent", source.resolve()], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stderr == b""

    golden = source.with_suffix(".txt")
    if pytestconfig.getoption("--update-golden"):
        golden.write_bytes(result.stdout)
    else:
        assert result.stdout == golden.read_bytes()
