"""1.8.0 B1, B2 (STW-092): each way out of the computer is on one page, and a new one is noticed."""

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ways_out", ROOT / "tools/ways_out.py")
ways = importlib.util.module_from_spec(spec)
sys.modules["ways_out"] = ways
spec.loader.exec_module(ways)


def test_every_place_in_our_source_is_in_the_list_and_the_page_is_built_from_it():
    assert ways.problems() == []
    assert (ROOT / ways.PAGE).read_text(encoding="utf-8") == ways.page(ways.load())


@pytest.fixture
def copy(tmp_path):
    shutil.copytree(ROOT / "src/steward", tmp_path / "src/steward", ignore=shutil.ignore_patterns("__pycache__", "_bundled"))
    shutil.copytree(ROOT / "steward-cuts/src", tmp_path / "steward-cuts/src", ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / "tools").mkdir()
    shutil.copy(ROOT / ways.LIST, tmp_path / ways.LIST)
    return tmp_path


@pytest.mark.parametrize("code, kind", [
    ("import urllib.request\n", "import urllib.request"),
    ("def f():\n    from urllib import request\n", "import urllib.request"),
    ("def f():\n    import requests as r\n    r.get('https://example.org')\n", "import requests"),
    ("import importlib\ndef f():\n    importlib.import_module('http.client')\n", "import http.client"),
    ("import importlib\ndef f(name):\n    importlib.import_module(name)\n", "import by a computed name"),
    ("def f():\n    _git(stage, 'push', 'origin')\n", "git push"),
    ("def f():\n    subprocess.run(['git', '-C', 'x', 'push'])\n", "git push"),
    ("def f():\n    subprocess.run('git push origin', shell=True)\n", "git push"),
    ("def f():\n    _git(stage, *words, network=True)\n", "git with network=True"),
    ("def f():\n    argv = ['gh', 'release', 'create']\n", "program gh"),
    ("def f():\n    argv = [sys.executable, '-m', 'pip', 'install', 'x']\n", "program pip"),
    ("def f():\n    shutil.which('rclone')\n", "program rclone"),
    ("def f(cmd):\n    subprocess.Popen(cmd)\n", "starts a program"),
    ("from subprocess import run as go\ndef f(cmd):\n    go(cmd)\n", "starts a program"),
    ("import subprocess as sp\ndef f(cmd):\n    sp.run(cmd)\n", "starts a program"),
    ("def f(cmd):\n    os.system(cmd)\n", "starts a program"),
])
def test_a_new_way_out_in_a_new_file_is_named_with_its_line(copy, code, kind):
    (copy / "src/steward/new.py").write_text(code)
    found = ways.problems(copy)
    line = next(n for n, text in enumerate(code.splitlines(), 1) if n == len(code.splitlines()) or "import" in text and "import" in kind and kind.split()[-1].split(".")[0] in text)
    assert any(p.startswith("src/steward/new.py:") and kind in p for p in found), found
    assert any(str(n) in found[0].split(":")[1] for n in range(1, line + 1))


def test_a_second_push_in_a_function_that_has_one_is_noticed_too(copy):
    p = copy / "src/steward/publish.py"
    text = p.read_text()
    old = '    _record_sent(stage, pub, tag, commit, branch=True)\n'
    assert text.count(old) == 1
    p.write_text(text.replace(old, old + '    _git(stage, "push", "elsewhere", network=True)\n'))
    line = p.read_text().splitlines().index('    _git(stage, "push", "elsewhere", network=True)') + 1
    found = ways.problems(copy)
    assert len(found) == 1 and "git push in _push: 3 found, 2 in" in found[0] and str(line) in found[0]


def test_a_place_that_is_gone_leaves_the_list(copy):
    p = copy / "src/steward/upgrade.py"
    p.write_text(p.read_text().replace("urlopen(PYPI_URL, timeout=5)", "open(PYPI_URL)"))
    assert any("take it out of the list" in x and "uses urlopen" in x for x in ways.problems(copy))


def test_BB5_a_stage_runs_the_owners_command():
    row = next(r for r in ways.load()["local"] if "src/steward/cli.py::cmd_stage::starts a program" in r["sites"])
    assert "you or your project wrote" in row["why"] and "`steward stage`" in (ROOT / ways.PAGE).read_text(encoding="utf-8")


def test_names_of_programs_and_types_are_not_reported():
    text = ("AGENTS = ('claude', 'codex')\n"
            "def f(p: subprocess.Popen, x: 'str') -> subprocess.Popen:\n    status = ['open', 'closed']\n    return p\n")
    assert ways.search(text, "x.py") == []


def test_the_page_says_that_project_text_goes_to_the_agents_company():
    text = (ROOT / ways.PAGE).read_text(encoding="utf-8")
    assert "`steward task dispatch` and `steward sprint` give your project's text to the company" in " ".join(text.split())
    for way in ways.load()["way"]:
        assert all(way[k].strip() for k in ("what", "to", "when", "off")), way
