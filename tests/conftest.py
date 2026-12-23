from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true",
                     help="Refresh expected stdout from the interpreter")


@pytest.fixture(scope="session")
def compiler():
    subprocess.run(["make", "all", "build/hssbpl"], cwd=ROOT, check=True, timeout=120)
    return ROOT / "build" / "stage2"
