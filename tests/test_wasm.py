from pathlib import Path
import shutil
import subprocess

import pytest

SHARED = Path(__file__).parent / "shared"
pytestmark = pytest.mark.wasm


@pytest.fixture
def wasm(compiler, tmp_path, monkeypatch):
    if not shutil.which("wat2wasm") or not shutil.which("wasmtime"):
        pytest.skip("Wasm execution requires wat2wasm and wasmtime")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))

    def run(*args):
        return subprocess.run([compiler, "-s", "--target", "wasm", *args], cwd=tmp_path,
                              capture_output=True, check=True, timeout=10)

    return run


@pytest.mark.parametrize("source", sorted(SHARED.glob("*.sbpl")), ids=lambda p: p.stem)
def test_wasm_execution(source, wasm, tmp_path):
    result = wasm("--run", "-o", "my program", source)
    assert result.stdout == source.with_suffix(".txt").read_bytes()
    assert result.stderr == b""
    assert (tmp_path / "my program").is_file()
    assert not (tmp_path / "my program.wat").exists()


def test_playground_square(wasm, tmp_path):
    source = tmp_path / "square.sbpl"
    source.write_text('''include "stdio.sbpl"

func square int64 : int64 in
    dup *
end

5 square puti64
''')
    wasm("--keep-asm", source.name)
    binary = source.with_suffix(".wasm")
    assert binary.read_bytes().startswith(b"\0asm")
    assert b"wasi_snapshot_preview1" in source.with_suffix(".wat").read_bytes()
    assert subprocess.check_output(["wasmtime", binary], timeout=10) == b"25\n"

    source.write_text(source.read_text() + '''
func unused : in argc print end
-42 puti64 0 print -9223372036854775808 print 9223372036854775807 print
"error" eprints
''')
    result = wasm("--keep-asm", "--output", "custom.wasm", "-r", source.name)
    assert result.stdout == b"25\n-42\n0\n-9223372036854775808\n9223372036854775807\n"
    assert result.stderr == b"error"
    assert b"args_sizes_get" not in (tmp_path / "custom.wat").read_bytes()


def test_wasm_inputs(wasm, tmp_path):
    source = tmp_path / "inputs.sbpl"
    source.write_text('''include "stdio.sbpl"
argc print
1 let i
while i argc < do
    argv i + ?? puts
    i 1 + let i
end
argv argc + ?? NULL = print
0 let j
while envp j + ?? NULL != do
    envp j + ?? puts
    j 1 + let j
end
j print
''')
    assert wasm("-r", source.name).stdout == b"1\n1\n0\n"
    result = subprocess.run(["wasmtime", "run", "--env", "EXAMPLE=hello",
                             "inputs.wasm", "two words", "é"], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert result.stdout == "3\ntwo words\né\n1\nEXAMPLE=hello\n1\n".encode()


def test_wasm_dynamic_stack(wasm, tmp_path):
    source = tmp_path / "stack.sbpl"
    program = '''include "stdio.sbpl"
func order int64 int64 int64 : int64 int64 in reach drop swap end
100 1 2 3 order - +
0 while dup 5 < do
    1 +
    if dup 3 = then break end
end
+ print
[ 7 8 9 ] 1 - int64?? print
STDOUT "ok\\n" 3 sys_write print
functype Order int64 int64 int64 : int64 int64 end
100 1 2 3 Order.order () - + print
'''
    source.write_text(program)
    expected = b"104\n9\nok\n3\n101\n"
    assert wasm("-r", "--keep-asm", source.name).stdout == expected
    assert b"$push" not in source.with_suffix(".wat").read_bytes()

    source.write_text(program + '''
func count int64 : in
    let n
    while n do
        n
        n 1 - let n
    end
end
4 count + + + print
''')
    assert wasm("--unsafe", "-r", source.name).stdout == expected + b"10\n"


def test_wasm_frame_growth(wasm, tmp_path):
    source = tmp_path / "frames.sbpl"
    source.write_text('''func descend int64 : int64 in
    let n
    declare buf int64 10000
    buf 9999 + ?? print
    buf 9999 + n !!
    if n 0 = then 0 return end
    n 1 - descend buf 9999 + ?? +
end
4 descend print
2 descend print
''')
    assert wasm("-r", source.name).stdout == b"0\n0\n0\n0\n0\n10\n0\n0\n0\n3\n"


@pytest.mark.parametrize("operation", ["0 ptr@int64 ?? print", "64 ptr@char 'x' !!"])
def test_wasm_reserved_memory(operation, wasm, tmp_path):
    source = tmp_path / "reserved.sbpl"
    source.write_text(operation + "\n")
    wasm(source.name)
    result = subprocess.run(["wasmtime", "reserved.wasm"], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert b"unreachable" in result.stderr


@pytest.mark.parametrize("pointer, error", [
    ("0", b"uninitialized element"),
    ("Unary.same", b"indirect call type mismatch"),
])
def test_wasm_function_pointer_traps(pointer, error, wasm, tmp_path):
    source = tmp_path / "pointer.sbpl"
    source.write_text(f'''functype Unary int64 : int64 end
functype Action : end
func same int64 : int64 in end
{pointer} ptr@Action ()
''')
    wasm(source.name)
    result = subprocess.run(["wasmtime", "pointer.wasm"], cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert error in result.stderr


def test_target_errors(compiler, tmp_path):
    source = tmp_path / "demo.sbpl"
    source.write_text("".join(f"declare a{i} char 1073741824\n" for i in range(4)))
    for flags, expected in [
        (["--target"], b"--target requires a target"),
        (["--target", "unknown"], b"unknown target"),
        (["--target", "wasm", "--target", "wasm"], b"target specified more than once"),
        (["--target", "wasm", "--interpret"], b"cannot be combined"),
        (["--target", "wasm"], b"WebAssembly data exceeds 4 GiB"),
    ]:
        result = subprocess.run([compiler, "-s", source.name, *flags], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert expected in result.stderr
    assert set(tmp_path.iterdir()) == {source}


def test_wasm_syscalls(wasm, tmp_path):
    source = tmp_path / "io.sbpl"
    source.write_text('''include "stdio.sbpl"
var t int64
t sys_time t ?? = print
time 0 > print
1 ptr@any sys_time print
NULL sys_brk let base
base 70000 + sys_brk base - print
base ptr@int64 42 !!
base sys_brk base = print
base 8 + sys_brk drop
base ptr@int64 ?? print
base 1073741824 + sys_brk base - print
declare buf char 8
STDIN buf 8 sys_read let n
STDOUT buf n sys_write print
STDIN buf 8 sys_read print
STDOUT NULL 0 sys_write print
STDOUT NULL 1 sys_write print
STDIN buf n sys_write print
sys_fork print
"error" eprints
263 exit
''')
    wasm(source.name)
    result = subprocess.run(["wasmtime", "io.wasm"], cwd=tmp_path, input=b"A\0B",
                            capture_output=True, timeout=10)
    assert result.returncode == 7
    assert result.stdout == b"1\n1\n-14\n70000\n1\n0\n8\nA\0B3\n0\n0\n-14\n-9\n-38\n"
    assert result.stderr == b"error"


def test_wasm_files(wasm, tmp_path):
    source = tmp_path / "files.sbpl"
    source.write_text('''include "stdio.sbpl"
"output" fopenw let fd
fd "hello" 5 sys_write print
fd sys_close print
"output" fopenr let input
declare buf char 5
input buf 5 sys_read print
input sys_close print
STDOUT buf 5 sys_write drop
"absent" fopenr print
''')
    (tmp_path / "output").write_text("truncate this")
    wasm(source.name)
    result = subprocess.run(["wasmtime", "run", "--dir=.", "files.wasm"], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert result.stdout == b"5\n0\n5\n0\nhello-2\n"
    assert (tmp_path / "output").read_bytes() == b"hello"


def test_wasm_heap_and_frames(wasm, tmp_path):
    source = tmp_path / "heap.sbpl"
    source.write_text('''include "malloc.sbpl"
func big : in
    declare bytes char 17000000
    bytes 16999999 + 'x' !!
    bytes 16999999 + ?? int64 print
end
64 1 calloc ptr@int64 let old
old 42 !!
8 malloc let small
8 malloc ptr@int64 let guard
guard 99 !!
small free
old 8 realloc ptr@int64 let p
big
p ?? print
guard ?? print
''')
    assert wasm("-r", source.name).stdout == b"120\n42\n99\n"


@pytest.mark.parametrize("entry", ["web_main", "sbpl"])
def test_wasm_interpreter(entry, wasm, tmp_path):
    root = SHARED.parents[1]
    shutil.copytree(root / "std", tmp_path / "std")
    wasm("--output", "sbpl.wasm", root / "src" / f"{entry}.sbpl")
    args = ["wasmtime", "run", "--dir=.", "sbpl.wasm"]
    if entry == "sbpl":
        args += ["-s", "--interpret", "main.sbpl", "--"]
    else:
        args += ["main.sbpl"]

    source = tmp_path / "main.sbpl"
    source.write_text('''include "stdio.sbpl"
include "malloc.sbpl"
include "./std/stdio.sbpl"
argc print argv 1 + ?? puts
getchar putchar
"main.sbpl" fopenr print
sys_fork print
3 NULL 0 sys_read print
time 0 > print
2 8 calloc ptr@int64 let p
p 1 + 42 !!
p 70000 realloc ptr@int64 let q
q 1 + ?? print
q free
"error" eprints 7 exit
''')
    result = subprocess.run([*args, "two words"], cwd=tmp_path, input=b"Z",
                            capture_output=True, timeout=15)
    assert result.returncode == 7
    assert result.stdout == b"2\ntwo words\nZ-38\n-38\n-9\n1\n42\n"
    assert result.stderr == b"error"

    source.write_text("42 print 1 0 / print\n")
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stdout == b"42\n"
    assert result.stderr == b"main.sbpl:1:14: runtime error: division by zero\n"
