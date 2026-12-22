from pathlib import Path
import subprocess

import pytest

ERRORS = Path(__file__).parent / "errors"


@pytest.mark.interpreter
@pytest.mark.parametrize("source", sorted(ERRORS.glob("*/*.sbpl")), ids=lambda p: p.stem)
def test_diagnostic(source, compiler, tmp_path):
    local = tmp_path / source.name
    local.write_bytes(source.read_bytes())
    result = subprocess.run([compiler, "--interpret", "--silent", local.name], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == local.name.encode() + b":" + source.with_suffix(".err").read_bytes()
    output = source.with_suffix(".txt")
    assert result.stdout == (output.read_bytes() if output.exists() else b"")


@pytest.mark.interpreter
def test_missing_input(compiler, tmp_path):
    result = subprocess.run([compiler, "--interpret", "--silent", "missing.sbpl"], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == b"missing.sbpl: error: cannot open input\n"
