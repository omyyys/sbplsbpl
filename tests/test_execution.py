from pathlib import Path
import shutil
import subprocess

import pytest

SHARED = Path(__file__).parent / "shared"


@pytest.fixture(params=[
    pytest.param(["--interpret"], marks=pytest.mark.interpreter, id="interpreter"),
    pytest.param(["--run", "--no-asm"], marks=pytest.mark.native, id="native"),
])
def backend(request):
    return request.param


@pytest.mark.parametrize("source", sorted(SHARED.glob("*.sbpl")), ids=lambda p: p.stem)
def test_execution(source, compiler, tmp_path, pytestconfig, backend):
    local = tmp_path / source.name
    shutil.copy(source, local)
    shutil.copytree(SHARED / "includes", tmp_path / "includes")
    result = subprocess.run([compiler, "--silent", *backend, local], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stderr == b""

    if "--run" in backend:
        assert local.with_suffix("").is_file()
        assert not local.with_suffix(".asm").exists()

    golden = source.with_suffix(".txt")
    if pytestconfig.getoption("--update-golden") and "--interpret" in backend:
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


def test_rule110(compiler, tmp_path, backend):
    source = compiler.parent.parent / "hssbpl" / "examples" / "rule110.sbpl"
    reference = compiler.parent / "build" / "hssbpl"
    args = ["--silent", "--interpret", source]
    expected = subprocess.run([reference, *args], cwd=tmp_path, capture_output=True,
                              timeout=10, check=True)
    local = shutil.copy(source, tmp_path)
    actual = subprocess.run([compiler, "--silent", *backend, local], cwd=tmp_path, capture_output=True,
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


@pytest.mark.native
def test_native_driver(compiler, tmp_path):
    source = tmp_path / "test 1.2.sbpl"
    source.write_text('include "linux.sbpl"\nvar c char\nc 321 !!\nc ?? int64 sys_exit drop\n')
    args = [compiler, "--unsafe", "-s", source.name]
    subprocess.run(args, cwd=tmp_path, timeout=10, check=True)
    binary = source.with_suffix("")
    asm = source.with_suffix(".asm")
    assert asm.read_bytes()
    assert subprocess.run([binary], timeout=10).returncode == 65
    assert subprocess.run([*args, "-r"], cwd=tmp_path, timeout=10).returncode == 65

    failed = subprocess.run(args, cwd=tmp_path, env={"PATH": str(tmp_path)},
                            capture_output=True, timeout=10)
    assert failed.returncode != 0
    assert set(tmp_path.iterdir()) == {source, binary, asm}
    assert subprocess.run([binary], timeout=10).returncode == 65


@pytest.mark.native
def test_bootstrap(compiler, tmp_path):
    shutil.copytree(compiler.parent / "src", tmp_path / "src")
    (tmp_path / "std").symlink_to(compiler.parent / "std", target_is_directory=True)
    args = ["-s", "src/main.sbpl"]
    subprocess.run([compiler, *args], cwd=tmp_path, timeout=30, check=True)
    assembly = tmp_path / "src/main.asm"
    expected = assembly.read_bytes()
    stage2 = (tmp_path / "src/main").rename(tmp_path / "stage2")
    assembly.unlink()
    subprocess.run([stage2, *args], cwd=tmp_path, timeout=30, check=True)
    assert assembly.read_bytes() == expected
