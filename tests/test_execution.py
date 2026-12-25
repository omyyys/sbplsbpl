import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "tests" / "shared"


@pytest.fixture(params=[
    pytest.param(["--interpret"], marks=pytest.mark.interpreter, id="interpreter"),
    pytest.param(["--run", "-o", "program"], marks=pytest.mark.native, id="native"),
])
def backend(request):
    return request.param


@pytest.mark.parametrize("source", sorted(SHARED.glob("*.sbpl")), ids=lambda p: p.stem)
def test_execution(source, compiler, tmp_path, pytestconfig, backend):
    result = subprocess.run([compiler, "--silent", *backend, source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stderr == b""

    if "--run" in backend:
        assert (tmp_path / "program").is_file()
        assert not (tmp_path / "program.asm").exists()

    golden = source.with_suffix(".txt")
    if pytestconfig.getoption("--update-golden") and "--interpret" in backend:
        golden.write_bytes(result.stdout)
    else:
        assert result.stdout == golden.read_bytes()


def test_stdio_input(compiler, tmp_path, backend):
    (tmp_path / "input").write_bytes(b"Axy\nwide\nz")
    source = tmp_path / "read.sbpl"
    source.write_text('''include "stdio.sbpl"
declare raw char 6
raw 'L' !!
raw 5 + 'R' !!
raw 1 + let buf

"input" fopenr let fd
fd getc putchar
getchar putchar getchar putchar
fd buf 4 fgets print buf puts
fd buf 4 fgets print buf puts
fd buf 4 fgets print buf puts
fd buf 4 fgets print buf puts
fd getc int64 print
fd sys_close drop
fd buf 4 fgets print buf puts

buf 'T' !!
buf 0 gets buf ?? putchar
buf 1 gets buf puts
buf 4 gets buf puts
buf 4 gets buf puts
buf 4 gets buf puts
buf 4 gets buf puts
buf 4 gets buf puts
raw ?? putchar raw 5 + ?? putchar
''')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            input=b"XY\nabcdef\nend\nok", capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == b"AXY2\nxy\n3\nwid\n1\ne\n1\nz\n0\n-9\n\nT\n\nabc\nend\nok\n\nLR"
    assert result.stderr == b""


def test_system_status(compiler, tmp_path, backend):
    source = tmp_path / "status.sbpl"
    source.write_text('include "prelude.sbpl"\n"exit 42" system print\n"kill -TERM $$" system print\n')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, check=True, timeout=10)
    assert result.stdout == b"42\n143\n"
    assert result.stderr == b""


@pytest.mark.parametrize("library,expression,error", [
    ("assert", "false assert", b"assertion failed"),
    ("assert", 'false "bad size" assert_msg', b"assertion failed: bad size"),
    ("buffer", "var b Buffer b NULL -1 bufappend", b"assertion failed: bufappend: invalid size"),
    ("array", "var a Array a 8 arrayinit a 0 array& drop", b"assertion failed: array: index out of bounds"),
    ("array", "var a Array a 8 arrayinit a NULL 2305843009213693953 arrayappend",
     b"assertion failed: arrayappend: invalid count"),
    ("math", "0.0 ln drop", b"ln requires a positive number"),
    ("math", "-1.0 ln drop", b"ln requires a positive number"),
    ("string", '"bad" stoi drop', b"stoi: invalid or out-of-range int64"),
    ("string", '"9223372036854775808" stoi drop', b"stoi: invalid or out-of-range int64"),
    ("extras/bigint", 'var n BigInt "12x" n bigint_parse', b"assertion failed: bigint: expected decimal digits"),
    ("extras/bigint", "var n BigInt n n n b/", b"assertion failed: bigint: division by zero"),
    ("extras/linalg", "0 3 matrix drop", b"assertion failed: matrix: dimensions must be positive"),
    ("extras/linalg", "4294967296 4294967296 matrix drop", b"assertion failed: matrix: dimensions too large"),
    ("extras/linalg", "[ 1.0 2.0 3.0 ] 2 2 mat drop",
     b"assertion failed: mat: number of entries must equal rows * cols"),
    ("extras/linalg", "2 3 matrix 0 3 mat?? drop", b"assertion failed: matrix: column out of bounds"),
    ("extras/linalg", "2 3 matrix 3 2 matrix matadd_new drop", b"assertion failed: matadd: incompatible shapes"),
    ("extras/linalg", "2 3 matrix dup matmul_new drop", b"assertion failed: matmul: incompatible shapes"),
    ("extras/linalg", "2 matident dup dup matmul", b"assertion failed: matmul: result cannot be an operand"),
    ("extras/linalg", "2 2 matrix matinv_new drop", b"assertion failed: matinv: matrix is singular"),
    ("extras/linalg", "2 3 matrix matdet drop", b"assertion failed: matdet: matrix must be square"),
    ("extras/linalg", "[ 1.0 2.0 3.0 4.0 ] 2 2 mat mateig_new drop drop",
     b"assertion failed: mateig: matrix must be symmetric"),
])
def test_stdlib_error(library, expression, error, compiler, tmp_path, backend):
    source = tmp_path / "error.sbpl"
    source.write_text(f'include "{library}.sbpl"\n{expression}\n')
    result = subprocess.run([compiler, "-s", *backend, source], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == b"error: " + error + b"\n"
    assert result.stdout == b""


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
def test_guest_write(compiler, tmp_path):
    source = tmp_path / "write.sbpl"
    source.write_text(r'''
include "stdio.sbpl"

func expired : int64 in
    var c char
    c int64
end

STDOUT "A\0B" 3 sys_write print
STDERR "error" 5 sys_write print
STDOUT NULL 0 sys_write print
STDOUT NULL 1 sys_write print
STDOUT "abc" 5 sys_write print
STDOUT expired ptr@char 1 sys_write print
STDOUT "abc" -1 sys_write print
99 NULL 1 sys_write print
SYS_WRITE __syscall0__ print
''')
    result = subprocess.run([compiler, "--silent", "--interpret", source], cwd=tmp_path,
                            capture_output=True, timeout=10, check=True)
    assert result.stdout == b"A\x00B3\n5\n0\n-14\n-14\n-14\n-14\n-9\n-38\n"
    assert result.stderr == b"error"


@pytest.mark.native
def test_linux_syscalls(compiler, tmp_path):
    (tmp_path / "input").write_bytes(b"\0" * 4096 + b"abcd")
    source = tmp_path / "linux_calls.sbpl"
    source.write_text('''include "assert.sbpl"

sys_gettid sys_getpid = assert
var now Timespec
1 now sys_clock_gettime 0 = assert
now Timespec.tv_nsec ?? 1000000000 < assert

struct PollFd in fd int32 events int16 revents int16 end
var watch PollFd
declare fds int32 2
fds 0 sys_pipe2 0 = assert
watch PollFd.fd fds ?? !!
watch PollFd.events 1 int16 !!
watch 1 0 sys_poll 0 = assert
fds 1 + ?? int64 "x" 1 sys_write 1 = assert
watch 1 0 sys_poll 1 = assert
watch PollFd.revents ?? 1 int16 = assert
fds ?? int64 sys_close 0 = assert
fds 1 + ?? int64 sys_close 0 = assert

"missing" O_RDONLY 0 sys_open -2 = assert
"input" O_RDONLY 0 sys_open let fd
fd 0 >= assert
fd sys_dup let copy
copy 0 >= assert
fd sys_close 0 = assert

declare buf char 4
copy buf 2 4097 sys_pread64 2 = assert
buf "bc" 2 memeq? assert
copy 0 1 sys_lseek 0 = assert

[ buf int64 2 buf 2 + int64 2 ] drop let iov
copy iov 2 4096 0 sys_preadv 4 = assert
buf "abcd" 4 memeq? assert

NULL 4096 1 2 copy 4096 sys_mmap let page
page int64 0 > assert
copy sys_close 0 = assert
page "abcd" 4 memeq? assert
page 4096 sys_munmap 0 = assert
''')
    subprocess.run([compiler, "-s", "--run", source.name], cwd=tmp_path,
                   check=True, timeout=10)


@pytest.mark.native
def test_network_loopback(compiler, tmp_path):
    source = tmp_path / "loopback.sbpl"
    source.write_text(r'''include "net.sbpl"
include "assert.sbpl"

var addr IPv4Addr
var local IPv4Addr
var peer IPv4Addr
declare buf char 4

"127.0.0.1" argv 1 + ?? stoi addr ipv4_addr assert
addr 1 tcp_listen -98 = "address already in use" assert_msg

"127.0.0.1" 0 addr ipv4_addr assert
addr 1 tcp_listen let listener
listener 0 >= "listen" assert_msg
listener local net_local_addr 0 = local ipv4_port 0 > && assert
local tcp_connect let client
client 0 >= "connect" assert_msg
listener peer tcp_accept let server
server 0 >= "accept" assert_msg
client local net_local_addr 0 = assert
peer local sizeof@IPv4Addr memeq? "accepted peer" assert_msg
listener sys_close 0 = assert

client "A\0BC" 4 tcp_send_all 4 = assert
client SHUT_WR sys_shutdown 0 = assert
client "x" 1 tcp_send -32 = "broken pipe" assert_msg
0 let i
while i 4 < do
    server buf i + 1 tcp_recv 1 = assert
    i 1 + let i
end
buf "A\0BC" 4 memeq? assert
server buf 4 tcp_recv 0 = "end of stream" assert_msg
client sys_close 0 = assert
server sys_close 0 = assert

addr udp_bind let receiver
receiver 0 >= "bind" assert_msg
receiver local net_local_addr 0 = assert
udp_socket let sender
sender 0 >= "udp socket" assert_msg
sender NULL 0 local udp_sendto 0 = assert
sender "D\0EF" 4 local udp_sendto 4 = assert
receiver buf 4 NULL udp_recvfrom 0 = "empty datagram" assert_msg
receiver buf 4 peer udp_recvfrom 4 = assert
buf "D\0EF" 4 memeq? assert
receiver "ok" 2 peer udp_sendto 2 = assert
sender buf 4 NULL udp_recvfrom 2 = assert
buf "ok" 2 memeq? assert
receiver sys_close 0 = assert
sender sys_close 0 = assert
''')
    subprocess.run([compiler, "-s", source.name], cwd=tmp_path, check=True, timeout=10)
    try:
        occupied = socket.socket()
    except PermissionError:
        pytest.skip("IPv4 sockets are disabled")
    with occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        subprocess.run([source.with_suffix(""), str(occupied.getsockname()[1])],
                       cwd=tmp_path, check=True, timeout=10)


@pytest.mark.native
def test_native_driver(compiler, tmp_path):
    source = tmp_path / "test 1.2.sbpl"
    source.write_text('include "linux.sbpl"\nvar c char\nc 321 !!\nc ?? int64 sys_exit drop\n')
    args = [compiler, "--unsafe", "--keep-asm", "-s", source.name]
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
@pytest.mark.parametrize("expression", ["1 0 /", "1 0 %", "-9223372036854775808 -1 /"])
def test_constant_division_faults(expression, compiler, tmp_path):
    source = tmp_path / "fault.sbpl"
    source.write_text(f"{expression} print\n")
    subprocess.run([compiler, "-s", source.name], cwd=tmp_path, check=True, timeout=10)
    result = subprocess.run([source.with_suffix("")], capture_output=True, timeout=10)
    assert result.returncode == -signal.SIGFPE
    assert result.stdout == b""


@pytest.mark.native
def test_output_path(compiler, tmp_path):
    source = tmp_path / "demo.sbpl"
    source.write_text("42 print\n")
    dest = tmp_path / "bin"
    dest.mkdir()

    def run(*args):
        return subprocess.run([compiler, "-s", *args], cwd=tmp_path, capture_output=True,
                              timeout=10, check=True)

    binary = dest / "my program.v1"
    run("--keep-asm", "-o", binary.relative_to(tmp_path), source.name)
    assert (dest / "my program.v1.asm").is_file()
    assert subprocess.check_output([binary], timeout=10) == b"42\n"

    other = dest / "second"
    assert run(source.name, "--output", other, "--run").stdout == b"42\n"
    assert other.is_file()
    assert not other.with_suffix(".asm").exists()
    assert set(tmp_path.iterdir()) == {source, dest}


@pytest.mark.native
def test_invalid_output(compiler, tmp_path):
    source = tmp_path / "demo.sbpl"
    source.write_text('include "data.asm"\n')
    included = tmp_path / "data.asm"
    included.write_text("42 print\n")

    for args, message in [
        (["-o"], b"sbpl: -o requires an output filename"),
        (["--output", ""], b"sbpl: --output requires an output filename"),
        (["--output", "--run"], b"sbpl: --output requires an output filename"),
        (["-o", "a", "--output", "b"], b"output filename specified more than once"),
        (["--interpret", "-o", "a"], b"cannot be combined"),
        (["-o", "./"], b"output is a directory"),
        (["-o", source], b"output would overwrite the input file"),
        (["--keep-asm", "--output", "data"], b"output would overwrite the input file"),
    ]:
        result = subprocess.run([compiler, "-s", source.name, *args], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert message in result.stderr
    assert source.read_text() == 'include "data.asm"\n'
    assert included.read_text() == "42 print\n"
    assert set(tmp_path.iterdir()) == {source, included}


@pytest.mark.native
def test_bootstrap(compiler, tmp_path):
    (tmp_path / "std").symlink_to(ROOT / "std", target_is_directory=True)
    source = ROOT / "src" / "sbpl.sbpl"
    stage2 = tmp_path / "stage2"
    stage3 = tmp_path / "stage3"
    for driver, output in [(compiler, stage2), (stage2, stage3)]:
        subprocess.run([driver, "-s", "--keep-asm", "-o", output, source],
                       cwd=tmp_path, timeout=30, check=True)
    assert stage2.with_suffix(".asm").read_bytes() == stage3.with_suffix(".asm").read_bytes()


@pytest.mark.interpreter
@pytest.mark.parametrize("program, status, stdout, stderr", [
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
    """, 0, b"1073741824\n65\n0\n0\n8192\n", b"", id="heap"),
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
    """, 0, b"-14\n4\n4\n0\n-9\n4\na\0bc4\n0\n-9\n-14\n", b"", id="descriptors"),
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
    """, 23, b"1\n-22\n-14\n-14\n-14\n-14\ntwo words\n1\n-4294967296\n", b"", id="process"),
    pytest.param("""
        struct Item in value int64 end
        var item Item
        while 1 do
            if 0 then 1 drop
            elif 1 then item 0 + Item.value ?? drop end
        end
    """, 1, b"", b"guest.sbpl:7:13: runtime error: step limit exceeded\n", id="steps"),
])
def test_interpreter_runtime(program, status, stdout, stderr, compiler, tmp_path):
    source = tmp_path / "guest.sbpl"
    source.write_text('include "stdio.sbpl"\n' + program)

    result = subprocess.run([compiler, "--silent", "--interpret", source.name, "--", "two words"],
                            cwd=tmp_path, env={"EXAMPLE": "value"}, input=b"a\0bc",
                            capture_output=True, timeout=30)
    assert result.returncode == status
    assert result.stdout == stdout
    assert result.stderr == stderr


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


@pytest.mark.native
@pytest.mark.parametrize("name", ["float", "struct_pointers", "function_pointers"])
def test_validation_preserves_assembly(name, compiler, tmp_path):
    source = SHARED / f"{name}.sbpl"
    for output, flags in [("checked", []), ("unsafe", ["--unsafe"])]:
        subprocess.run([compiler, "-s", "--keep-asm", *flags, "-o", output, source], cwd=tmp_path,
                       check=True, timeout=10)
    assert (tmp_path / "checked.asm").read_bytes() == (tmp_path / "unsafe.asm").read_bytes()


@pytest.mark.native
def test_null_function_pointer(compiler, tmp_path):
    source = tmp_path / "null.sbpl"
    source.write_text("functype Action : end\n0 ptr@Action ()\n")
    subprocess.run([compiler, "-s", source.name], cwd=tmp_path, check=True, timeout=10)
    result = subprocess.run([tmp_path / "null"], capture_output=True, timeout=10)
    assert result.returncode == -signal.SIGSEGV


@pytest.mark.native
def test_dead_code_elimination(compiler, tmp_path):
    source = tmp_path / "demo.sbpl"
    main = '''include "stdio.sbpl"
if 0 then "wrong" puts end
func greet : in "hello" puts end
greet
'''
    unused = '''
func first : in
    "unreachable" puts
    argc print
    second
end
func second : in first end
'''

    def compile_and_run(program):
        source.write_text(program)
        result = subprocess.run([compiler, "-s", "--keep-asm", "--run", source.name], cwd=tmp_path,
                                timeout=10, check=True, capture_output=True)
        assert result.stdout == b"hello\n"
        return source.with_suffix(".asm").read_bytes()

    assembly = compile_and_run(main)
    assert b"__print_int__" not in assembly
    assert b"__argc__" not in assembly
    assert compile_and_run(main + unused) == assembly
