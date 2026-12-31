"""The oldest Python that pyproject.toml promises must be able to read every file. A newer one accepts f-strings that 3.11 refuses."""

import shutil
import subprocess
import sys

import pytest

from conftest import REPO

LOOK = """
import pathlib, sys
for p in sorted(q for d in sys.argv[2:] for q in pathlib.Path(sys.argv[1], d).rglob("*.py") if ".venv" not in q.parts):
    try:
        compile(p.read_text(encoding="utf-8"), str(p), "exec")
    except SyntaxError as e:
        print(f"{p}:{e.lineno}: {e.msg}")
"""


def oldest():
    if sys.version_info[:2] == (3, 11):
        return sys.executable
    if found := shutil.which("python3.11"):
        return found
    if uv := shutil.which("uv"):
        done = subprocess.run([uv, "python", "find", "--no-python-downloads", "3.11"], capture_output=True, text=True)
        return done.stdout.strip() if done.returncode == 0 else None
    return None


def test_every_file_can_be_read_by_the_oldest_python():
    python = oldest()
    if python is None:
        pytest.skip("no Python 3.11 on this computer; the public CI has one")
    done = subprocess.run([python, "-B", "-c", LOOK, str(REPO), "src", "tests", "tools"], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout == "", done.stdout + done.stderr
