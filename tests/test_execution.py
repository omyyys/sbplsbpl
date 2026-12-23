import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "tests" / "shared"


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
    source = ROOT.parent / "hssbpl" / "examples" / "rule110.sbpl"
    reference = ROOT / "build" / "hssbpl"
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
    shutil.copytree(ROOT / "src", tmp_path / "src")
    (tmp_path / "std").symlink_to(ROOT / "std", target_is_directory=True)
    args = ["-s", "src/main.sbpl"]
    subprocess.run([compiler, *args], cwd=tmp_path, timeout=30, check=True)
    assembly = tmp_path / "src/main.asm"
    expected = assembly.read_bytes()
    stage2 = (tmp_path / "src/main").rename(tmp_path / "stage2")
    assembly.unlink()
    subprocess.run([stage2, *args], cwd=tmp_path, timeout=30, check=True)
    assert assembly.read_bytes() == expected


@pytest.mark.interpreter
@pytest.mark.parametrize("program", [
    pytest.param("""
        NULL sys_brk ptr@char let base
        base int64 print
        base 8192 + sys_brk drop
        base 1 + 'A' !!
        base 2 + 'B' !!
        base 4096 + 'C' !!
        base 2 + sys_brk drop
        base 8192 + sys_brk drop
        base 1 + ?? int64 print
        base 2 + ?? int64 print
        base 4096 + ?? int64 print
        base 268435457 + sys_brk base - print
    """, id="heap"),
    pytest.param("""
        declare buf char 4
        STDIN buf 5 sys_read print
        STDIN buf 4 sys_read print
        "file" fopenw let fd
        fd buf 4 sys_write print
        fd sys_close print
        fd buf 1 sys_read print
        "file" fopenr let input
        input buf 4 sys_read print
        STDOUT buf 4 sys_write print
        input sys_close print
        99 "file" 0 0 sys_openat print
        var c char
        c 'X' !!
        c fopenr print
        STDOUT sys_close drop
        123 print
    """, id="descriptors"),
    pytest.param("""
        var stamp int64
        stamp sys_time stamp ?? = print
        var delay Timespec
        delay Timespec.tv_nsec -1 !!
        delay NULL sys_nanosleep print
        1 ptr@any sys_time print
        NULL NULL sys_nanosleep print
        -1 1 ptr@int64 0 NULL sys_wait4 print
        "/bin/echo" 1 ptr@ptr@char envp sys_execve print
        sys_fork let pid
        if pid 0 = then
            "/bin/echo" argv envp sys_execve drop
            99 exit
        end
        var status int64
        status -1 !!
        declare usage char 144
        pid status 0 usage sys_wait4 pid = print
        status ?? print
        279 exit
    """, id="process"),
    pytest.param("""
        struct Item in value int64 end
        var item Item
        while 1 do
            if 0 then 1 drop
            elif 1 then item 0 + Item.value ?? drop end
        end
    """, id="steps"),
])
def test_interpreter_parity(program, compiler, tmp_path):
    source = tmp_path / "guest.sbpl"
    source.write_text('include "stdio.sbpl"\n' + program)

    def run(binary):
        result = subprocess.run([binary, "--silent", "--interpret", source.name, "--", "two words"],
                                cwd=tmp_path, env={"EXAMPLE": "value"}, input=b"a\0bc",
                                capture_output=True, timeout=30)
        return result.returncode, result.stdout, result.stderr

    expected = run(ROOT / "build" / "hssbpl")
    assert b"type error" not in expected[2]
    assert run(compiler) == expected


@pytest.mark.interpreter
def test_interpreter_messages(compiler, tmp_path):
    (tmp_path / "demo.sbpl").write_text("2 print\n")
    args = [compiler, "--interpret", "demo.sbpl"]
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, timeout=10, check=True)
    assert result.stdout == (b"sbpl: demo.sbpl: checking types\n"
                             b"sbpl: demo.sbpl: running in interpreter mode\n2\n")
    assert result.stderr == b""

    invalid = subprocess.run([*args, "--run"], cwd=tmp_path, capture_output=True, timeout=10)
    assert invalid.returncode == 1
    assert invalid.stderr == b"sbpl: --interpret cannot be combined with --run (-r) or --unsafe\n"


@pytest.mark.interpreter
def test_broken_pipe(compiler, tmp_path):
    source = tmp_path / "pipe.sbpl"
    source.write_text('include "stdio.sbpl"\nSTDOUT "test" 4 sys_write exit\n')
    reader, writer = os.pipe()
    os.close(reader)
    with os.fdopen(writer, "wb") as output:
        result = subprocess.run([compiler, "--interpret", "-s", source], stdout=output,
                                stderr=subprocess.PIPE, timeout=10)
    assert result.returncode == (-32 & 255)
    assert result.stderr == b""
