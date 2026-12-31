"""`steward ... | head -1`: the reader goes away. That is no crash of Steward, and no success either."""

import os
import subprocess
import sys

import pytest


@pytest.mark.skipif(os.name == "nt", reason="pipes end in another way on Windows")
@pytest.mark.parametrize("more", [["-u"], []])
def test_a_reader_that_goes_away_is_no_crash_and_no_success(tmp_path, more):
    read, write = os.pipe()
    os.close(read)
    p = subprocess.run([sys.executable, *more, "-m", "steward.cli", "constitution"], cwd=tmp_path, stdout=write, stderr=subprocess.PIPE, text=True, timeout=60)
    os.close(write)
    if more:
        assert p.returncode == 141 and p.stderr == ""
    else:                                              # a short text is written only when Python itself ends: 120 is Python's own word for it
        assert p.returncode in (120, 141) and "internal error" not in p.stderr
    assert not (tmp_path / ".steward/last-error.json").exists()


def test_a_broken_pipe_somewhere_else_is_still_a_crash(monkeypatch, capsys):
    from steward import cli

    assert cli._reader_gone() is False
