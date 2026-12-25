from pathlib import Path
import subprocess

import pytest

ERRORS = Path(__file__).parent / "errors"
BINDING_CASES = [
    "binding_branch", "binding_loop", "binding_fallback", "let_unbound",
    "local_alias", "local_return", "local_store", "local_loop",
    "continue_binding", "break_local",
]


def check_diagnostic(source, compiler, tmp_path, *flags):
    local = tmp_path / source.name
    local.write_bytes(source.read_bytes())
    result = subprocess.run([compiler, *flags, "--silent", local.name], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == local.name.encode() + b":" + source.with_suffix(".err").read_bytes()
    output = source.with_suffix(".txt")
    assert result.stdout == (output.read_bytes() if output.exists() else b"")


@pytest.mark.interpreter
@pytest.mark.parametrize("source", sorted(ERRORS.glob("*/*.sbpl")), ids=lambda p: p.stem)
def test_diagnostic(source, compiler, tmp_path):
    check_diagnostic(source, compiler, tmp_path, "--interpret")


@pytest.mark.parametrize("target", [
    pytest.param("x86_64", marks=pytest.mark.native),
    pytest.param("wasm", marks=pytest.mark.wasm),
])
def test_binding_diagnostics(target, compiler, tmp_path):
    for name in BINDING_CASES:
        source = ERRORS / "typecheck" / f"{name}.sbpl"
        check_diagnostic(source, compiler, tmp_path, "--target", target, "-o", "program")
        assert not (tmp_path / "program").exists()


@pytest.mark.interpreter
def test_missing_input(compiler, tmp_path):
    result = subprocess.run([compiler, "--interpret", "--silent", "missing.sbpl"], cwd=tmp_path,
                            capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr == b"missing.sbpl: error: cannot open input\n"


@pytest.mark.native
@pytest.mark.parametrize("name", [
    "float_arithmetic", "function_arguments", "return_types", "let_underflow",
    "struct_owner", "bad_branch", "bad_loop", "syscall_number",
    "break_stack", "continue_stack", "functype_mismatch", "functype_arguments",
    *BINDING_CASES,
])
def test_unsafe_skips_validation(name, compiler, tmp_path):
    source = ERRORS / "typecheck" / f"{name}.sbpl"
    subprocess.run([compiler, "-s", "--unsafe", "-o", "program", source],
                   cwd=tmp_path, check=True, timeout=10)


@pytest.mark.native
@pytest.mark.parametrize("name", [
    "undefined", "opaque_read", "struct_unknown_field", "zero_size", "break_outside", "continue_outside",
    "call_opaque", "functype_arithmetic",
])
def test_unsafe_requires_lowering(name, compiler, tmp_path):
    source = ERRORS / "typecheck" / f"{name}.sbpl"
    result = subprocess.run([compiler, "-s", "--unsafe", "-o", "program", source],
                            cwd=tmp_path, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stderr == str(source).encode() + b":" + source.with_suffix(".err").read_bytes()
    assert not list(tmp_path.iterdir())


@pytest.mark.native
def test_first_error_before_unresolved_name(compiler, tmp_path):
    source = tmp_path / "errors.sbpl"
    source.write_text("1 2.0 + missing\n")
    for flags, error in [
        ([], b"1:7: type error: arithmetic operator + type mismatch"),
        (["--unsafe"], b"1:9: type error: undefined symbol or function: missing"),
    ]:
        result = subprocess.run([compiler, "-s", *flags, source.name], cwd=tmp_path,
                                capture_output=True, timeout=10)
        assert result.returncode == 1
        assert result.stderr.startswith(b"errors.sbpl:" + error)
