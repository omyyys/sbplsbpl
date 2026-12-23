from pathlib import Path
import shutil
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


@pytest.mark.interpreter
def test_include_search(compiler, tmp_path):
    binary = shutil.copy(compiler, tmp_path)
    std = tmp_path / "std"
    local = tmp_path / "project"
    std.mkdir()
    local.mkdir()
    (std / "value.sbpl").write_text("1 print\n")
    (local / "value.sbpl").write_text("2 print\n")
    (std / "extra.sbpl").write_text("3 print\n")
    (local / "extra.sbpl").mkdir()
    (local / "alias.sbpl").symlink_to(std / "extra.sbpl")
    (local / "main.sbpl").write_text(
        'include "value.sbpl"\ninclude "extra.sbpl"\ninclude "alias.sbpl"\n'
    )

    result = subprocess.run([binary, "--interpret", "--silent", "project/main.sbpl"],
                            cwd=tmp_path, capture_output=True, timeout=10, check=True)
    assert result.stdout == b"2\n3\n"
    assert result.stderr == b""


@pytest.mark.interpreter
def test_rule110(compiler, tmp_path):
    source = compiler.parent.parent / "hssbpl" / "examples" / "rule110.sbpl"
    reference = compiler.parent / "build" / "hssbpl"
    args = ["--silent", "--interpret", source]
    expected = subprocess.run([reference, *args], cwd=tmp_path, capture_output=True,
                              timeout=10, check=True)
    actual = subprocess.run([compiler, *args], cwd=tmp_path, capture_output=True,
                            timeout=10, check=True)
    assert actual.stdout == expected.stdout
    assert actual.stderr == expected.stderr == b""


@pytest.mark.interpreter
def test_guest_write(compiler, tmp_path):
    source = tmp_path / "write.sbpl"
    source.write_text(r'''
include "stdio.sbpl"

func expired : ptr@char in
    var c char
    c
end

STDOUT "A\0B" 3 sys_write print
STDERR "error" 5 sys_write print
STDOUT NULL 0 sys_write print
STDOUT NULL 1 sys_write print
STDOUT "abc" 5 sys_write print
STDOUT expired 1 sys_write print
STDOUT "abc" -1 sys_write print
99 NULL 1 sys_write print
SYS_WRITE __syscall0__ print
''')
    result = subprocess.run([compiler, "--silent", "--interpret", source], cwd=tmp_path,
                            capture_output=True, timeout=10, check=True)
    assert result.stdout == b"A\x00B3\n5\n0\n-14\n-14\n-14\n-14\n-9\n-38\n"
    assert result.stderr == b"error"
