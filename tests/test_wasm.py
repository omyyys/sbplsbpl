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


@pytest.mark.parametrize("name", [
    "arithmetic", "branches", "functions", "let", "literal_types", "literals",
    "loops", "operators", "preprocess", "recursion", "returns", "stack",
])
def test_wasm_execution(name, wasm, tmp_path):
    result = wasm("--run", "-o", "my program", SHARED / f"{name}.sbpl")
    assert result.stdout == (SHARED / f"{name}.txt").read_bytes()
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
    assert (tmp_path / "custom.wat").is_file()


def test_target_errors(compiler, tmp_path):
    source = tmp_path / "demo.sbpl"
    source.write_text("argc print\n")
    for flags, expected in [
        (["--target"], b"--target requires a target"),
        (["--target", "unknown"], b"unknown target"),
        (["--target", "wasm", "--target", "wasm"], b"target specified more than once"),
        (["--target", "wasm", "--interpret"], b"cannot be combined"),
        (["--target", "wasm"], b"unsupported WebAssembly operation: argc"),
    ]:
        result = subprocess.run([compiler, "-s", source.name, *flags], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert expected in result.stderr
    assert set(tmp_path.iterdir()) == {source}
