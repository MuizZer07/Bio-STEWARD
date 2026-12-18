"""1.3.0 (T2): `steward outline PATH...`, a file's symbols or sections with line ranges.

Q6 (design §5): Python ranges equal `ast` across the toolkit's own source; Markdown headings inside fenced code are not
sections; approximate types are labelled. Q7: the module imports nothing networked. §6.1: an outline of a file over 300
lines is at most 10 % of the file's words.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import REPO
from steward import outline

SRC = REPO / "src" / "steward"


def _doc(rel: str, text: str | bytes) -> dict:
    return outline.outline_bytes(rel, text.encode("utf-8") if isinstance(text, str) else text)


def _spans(doc: dict) -> list[tuple]:
    return [(i["kind"], i["name"], i["start"], i["end"], i["depth"]) for i in doc["items"]]


def _json(cli, *argv) -> tuple[int, dict]:
    code, out, err = cli("outline", *argv, "--format", "json")
    assert out, err
    return code, json.loads(out)


# ---------------------------------------------------------------- Q6: Python is exact
@pytest.mark.parametrize("path", sorted(SRC.glob("*.py")), ids=lambda p: p.name)
def test_python_ranges_equal_ast(path):
    data = path.read_bytes()
    tree = ast.parse(data)
    defs = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    want = []
    for node in tree.body:
        if isinstance(node, defs):
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            want.append((node.name, start, node.end_lineno, 0))
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, defs):
                        start = min([child.lineno, *(d.lineno for d in child.decorator_list)])
                        want.append((child.name, start, child.end_lineno, 1))
    doc = _doc(f"src/steward/{path.name}", data)
    assert (doc["kind"], doc["exactness"], doc["status"]) == ("python", "exact", "parsed")
    assert [(n, s, e, d) for _, n, s, e, d in _spans(doc)] == want
    assert doc["lines"] == len(data.splitlines())


def test_python_decorators_start_the_range_and_methods_nest():
    text = "import x\n\n@decorate\n@other(1)\nclass A:\n    @property\n    def b(self):\n        return 1\n\n\nasync def c():\n    pass\n"
    assert _spans(_doc("m.py", text)) == [("class", "A", 3, 8, 0), ("def", "b", 6, 8, 1), ("async def", "c", 11, 12, 0)]


def test_python_that_does_not_parse_is_approximate():
    doc = _doc("bad.py", "def a(:\n    pass\n\nclass B:\n    x = 1\n")
    assert (doc["status"], doc["exactness"]) == ("unparsed", "approximate")
    assert _spans(doc) == [("def", "a", 1, 3, 0), ("class", "B", 4, 5, 0)]


# ---------------------------------------------------------------- Markdown
MARKDOWN = """---
title: x
# not a heading: front matter
---
# Title

Intro words here.

```bash
# not a heading: a shell comment
echo hi
```

## First

one two three

~~~~
## not a heading either
```
still fenced
~~~~

### Sub

four five

## Second ##

six
#hashtag is not a heading
    # indented code is not a heading
"""


def test_markdown_headings_skip_fences_and_front_matter():
    doc = _doc("guide.md", MARKDOWN)
    assert (doc["kind"], doc["exactness"]) == ("markdown", "exact")
    assert _spans(doc) == [
        ("h1", "Title", 5, 32, 0), ("h2", "First", 14, 27, 1), ("h3", "Sub", 24, 27, 2), ("h2", "Second", 28, 32, 1),
    ]
    words = {i["name"]: i["words"] for i in doc["items"]}
    assert words["Sub"] == 2 and words["Second"] == 13


@pytest.mark.parametrize("suffix", [".markdown", ".qmd", ".Rmd"])
def test_markdown_suffixes(suffix):
    assert _doc("page" + suffix, "# A\n\ntext\n")["kind"] == "markdown"


# ---------------------------------------------------------------- TOML
TOML = '''title = "x"
notes = """
[not.a.table]
"""
list = [
  ["a", "b"],
  [1, 2]
]

[project]
name = "p"

[[pin]]
name = "a"

[[pin]]
name = "b"

[tool."odd.key"]
x = 1
'''


def test_toml_tables_and_arrays_of_tables():
    doc = _doc("steward.toml", TOML)
    assert (doc["status"], doc["exactness"]) == ("parsed", "exact")
    assert _spans(doc) == [("table", "project", 10, 12, 0), ("array table", "pin", 13, 15, 0),
                           ("array table", "pin", 16, 18, 0), ("table", 'tool."odd.key"', 19, 20, 0)]


def test_toml_that_does_not_parse_falls_back_to_the_header_scan():
    doc = _doc("bad.toml", "[a]\nx = \n[b]\ny = 1\n")
    assert (doc["status"], doc["exactness"]) == ("unparsed", "approximate")
    assert _spans(doc) == [("table", "a", 1, 2, 0), ("table", "b", 3, 4, 0)]


# ---------------------------------------------------------------- JSON
def test_json_pretty_printed_keys_have_exact_ranges():
    value = {"a": 1, "b": {"c": [1, 2, {"d": "}{,\"x"}]}, "e": "text with , and }", "f": []}
    doc = _doc("x.json", json.dumps(value, indent=2) + "\n")
    assert (doc["status"], doc["exactness"]) == ("parsed", "exact")
    assert _spans(doc) == [("key", "a", 2, 2, 0), ("key", "b", 3, 11, 0), ("key", "e", 12, 12, 0),
                           ("key", "f", 13, 13, 0)]


def test_json_minified_keys_are_one_line():
    doc = _doc("x.json", '{"a":1,"b":{"c":[1,2]},"é":"x"}')
    assert _spans(doc) == [("key", "a", 1, 1, 0), ("key", "b", 1, 1, 0), ("key", "é", 1, 1, 0)]


def test_json_invalid_or_not_an_object():
    assert _doc("x.json", "{oops")["status"] == "unparsed"
    assert _doc("x.json", "[1, 2]\n")["items"] == []


# ---------------------------------------------------------------- approximate kinds
def test_yaml_and_scripts_are_labelled_approximate(cli, tmp_path):
    (tmp_path / "c.yml").write_text("# comment\nname: x\non:\n  push: {}\n'quoted key': 1\n- not a key\n")
    (tmp_path / "m.ts").write_text(
        "import x from 'y'\nexport class A {\n  m() {}\n}\n\nexport const f = async (a: number) => {\n  return a\n}\n"
        "export function g() {}\ninterface I { a: 1 }\nexport default A\n")
    (tmp_path / "s.sh").write_text("#!/bin/sh\nset -e\nfunction a {\n  :\n}\nb() {\n  :\n}\nb\n")
    (tmp_path / "f.R").write_text("library(x)\nfit <- function(d) {\n  d\n}\nplot.fit = function(x) NULL\n")
    code, doc = _json(cli, "--repo", tmp_path, *(tmp_path / n for n in ("c.yml", "m.ts", "s.sh", "f.R")))
    assert code == 0 and doc["schema"] == "steward.outline/0.1"
    files = {f["path"]: f for f in doc["files"]}
    assert {p: f["exactness"] for p, f in files.items()} == dict.fromkeys(files, "approximate")
    assert _spans(files["c.yml"]) == [("key", "name", 2, 2, 0), ("key", "on", 3, 4, 0), ("key", "quoted key", 5, 6, 0)]
    assert _spans(files["m.ts"]) == [("class", "A", 2, 5, 0), ("const", "f", 6, 8, 0), ("function", "g", 9, 9, 0),
                                     ("interface", "I", 10, 10, 0), ("export", "default", 11, 11, 0)]
    assert _spans(files["s.sh"]) == [("function", "a", 3, 5, 0), ("function", "b", 6, 9, 0)]
    assert _spans(files["f.R"]) == [("function", "fit", 2, 4, 0), ("function", "plot.fit", 5, 5, 0)]
    _, text, _ = cli("outline", "--repo", tmp_path, tmp_path / "m.ts")
    assert text.splitlines()[0] == "m.ts  11 lines  (approximate)"


def test_other_and_binary_files(cli, tmp_path):
    (tmp_path / "notes.txt").write_text("a\nb\nc")
    (tmp_path / "blob.bin").write_bytes(b"\x89PNG\0\0\x01")
    code, doc = _json(cli, "--repo", tmp_path, tmp_path / "notes.txt", tmp_path / "blob.bin")
    assert code == 0
    assert [(f["path"], f["lines"], f["kind"], f["exactness"], f["status"]) for f in doc["files"]] == [
        ("notes.txt", 3, "text", "none", "plain"), ("blob.bin", None, "binary", "none", "binary")]
    _, text, _ = cli("outline", "--repo", tmp_path, tmp_path / "notes.txt", tmp_path / "blob.bin")
    assert text == "notes.txt  3 lines  (no outline for this type: read it whole)\nblob.bin  binary: no lines to outline\n"


# ---------------------------------------------------------------- paths
def test_links_out_of_the_repository_are_refused(cli, tmp_path):
    root, outside = tmp_path / "repo", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (outside / "secret.py").write_text("def secret():\n    pass\n")
    (root / "a.py").write_text("def a():\n    pass\n")
    os.symlink(outside / "secret.py", root / "leak.py")
    os.symlink(root / "a.py", root / "inner.py")
    code, doc = _json(cli, "--repo", root, root / "leak.py", outside / "secret.py", root / "inner.py", root / "missing")
    assert code == 65
    assert doc["refused"] == [
        {"path": str(root / "leak.py"), "reason": "a link that leads outside the repository"},
        {"path": str(outside / "secret.py"), "reason": "outside the repository"},
        {"path": str(root / "missing"), "reason": "not found"},
    ]
    assert [f["path"] for f in doc["files"]] == ["a.py"]  # a link inside the repository is read at its target
    assert "secret" not in json.dumps(doc["files"])


def test_a_directory_lists_its_files_with_line_counts(cli, tmp_path):
    (tmp_path / "d" / "e").mkdir(parents=True)
    (tmp_path / "d" / "b.md").write_text("# B\n")
    (tmp_path / "d" / "e" / "a.py").write_text("x = 1\ny = 2\n")
    (tmp_path / "d" / "z.bin").write_bytes(b"\0")
    code, doc = _json(cli, "--repo", tmp_path, tmp_path / "d")
    assert code == 0 and doc["files"] == []
    assert doc["directories"] == [{"path": "d", "files": 3, "listed": True, "entries": [
        {"path": "d/b.md", "lines": 1, "kind": "text"}, {"path": "d/e/a.py", "lines": 2, "kind": "text"},
        {"path": "d/z.bin", "lines": None, "kind": "binary"}]}]


def test_a_large_directory_is_counted_not_listed(cli, tmp_path):
    (tmp_path / "many").mkdir()
    for n in range(outline.DIRECTORY_LIMIT + 1):
        (tmp_path / "many" / f"{n:03}.txt").write_text("x\n")
    code, out, _ = cli("outline", "--repo", tmp_path, tmp_path / "many")
    assert code == 0 and out == "many/  201 files: more than 200; name a narrower path\n"


def test_usage(cli):
    code, out, err = cli("outline")
    assert code == 64 and not out and "--find" in err


# ---------------------------------------------------------------- --find
def test_find_lists_definitions_in_tracked_files(cli):
    tree = ast.parse((SRC / "outline.py").read_bytes())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "outline_bytes")
    code, doc = _json(cli, "--repo", REPO, "--find", "outline_bytes")
    assert code == 0 and doc["files"] == [] and doc["find"] == "outline_bytes"
    assert {"path": "src/steward/outline.py", "kind": "def", "name": "outline_bytes", "start": node.lineno,
            "end": node.end_lineno, "depth": 0, "exactness": "exact"} in doc["matches"]
    assert all(m["name"] == "outline_bytes" for m in doc["matches"])
    code, out, _ = cli("outline", "--repo", REPO, "--find", "Refused.__init__", SRC / "outline.py")
    assert code == 1  # Refused defines no __init__ of its own
    code, out, _ = cli("outline", "--repo", REPO, "--find", "Cli.check", REPO / "tests" / "conftest.py")
    assert code == 0 and out.startswith("tests/conftest.py:") and out.rstrip().endswith("def check")


def test_find_marks_approximate_matches_and_reports_none(cli, tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "a.sh").write_text("helper() {\n  :\n}\n")
    (tmp_path / "b.py").write_text("def helper():\n    pass\n")
    (tmp_path / "untracked.py").write_text("def helper():\n    pass\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "a.sh", "b.py"], check=True)
    code, out, _ = cli("outline", "--repo", tmp_path, "--find", "helper")
    assert code == 0
    assert out == "a.sh:1-3  function helper  (approximate)\nb.py:1-2  def helper\n"
    code, out, _ = cli("outline", "--repo", tmp_path, "--find", "nothing_here")
    assert code == 1 and "no definition named nothing_here" in out


# ---------------------------------------------------------------- the document and its size
def test_json_validates_against_the_published_schema(cli, tmp_path):
    from jsonschema import Draft202012Validator

    from steward.resources import schemas_dir

    (tmp_path / "g.md").write_text(MARKDOWN)
    (tmp_path / "t.toml").write_text(TOML)
    code, doc = _json(cli, "--repo", tmp_path, tmp_path / "g.md", tmp_path / "t.toml", tmp_path, tmp_path / "nope")
    assert code == 65
    _, interface, _ = cli("interface", "--format", "json")
    entry = json.loads(interface)["commands"]["outline"]
    assert entry == {"argv": ["PATH", "--format", "json"], "schema": "steward.outline/0.1"}
    schema = json.loads((schemas_dir() / "steward.outline-0.1.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(doc)
    code, found = _json(cli, "--repo", REPO, "--find", "outline_bytes")
    Draft202012Validator(schema).validate(found)


def _large_files():
    files = [*sorted(SRC.glob("*.py")), *sorted((REPO / "docs").rglob("*.md"))]
    return [p for p in files if len(p.read_bytes().splitlines()) > 300]


@pytest.mark.parametrize("path", _large_files(), ids=lambda p: p.relative_to(REPO).as_posix())
def test_an_outline_is_at_most_a_tenth_of_a_large_file(cli, path):
    code, out, _ = cli("outline", "--repo", REPO, path)
    assert code == 0
    assert len(out.split()) <= 0.10 * len(path.read_text(encoding="utf-8").split())


def test_deterministic(cli):
    first = cli("outline", "--repo", REPO, SRC / "outline.py", REPO / "pyproject.toml", "--format", "json")
    assert first == cli("outline", "--repo", REPO, SRC / "outline.py", REPO / "pyproject.toml", "--format", "json")


# ---------------------------------------------------------------- Q7: nothing networked
NETWORK = ("socket", "ssl", "http", "urllib", "requests", "httpx", "aiohttp", "ftplib", "smtplib")


def test_the_module_imports_nothing_networked():
    tree = ast.parse((SRC / "outline.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    assert not names & set(NETWORK), names & set(NETWORK)
    probe = ("import sys, steward.outline; "
             "print(sorted(m for m in sys.modules if m in ('socket', 'ssl', 'http.client', 'urllib.request', "
             "'requests', 'httpx')))")
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[]"


def test_reading_writes_nothing(cli, tmp_path):
    (tmp_path / "a.py").write_text("def a():\n    pass\n")
    before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    cli("outline", "--repo", tmp_path, tmp_path / "a.py", tmp_path, "--find", "a")
    cli("outline", "--repo", tmp_path, tmp_path / "a.py", tmp_path)
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == before


def test_kind_follows_the_suffix_case_blind():
    assert outline.kind_of("x.YAML") == "yaml" and outline.kind_of("a/b.R") == "r"
    assert outline.kind_of("Makefile") == "text" and outline.kind_of(Path("c.mjs").name) == "javascript"
