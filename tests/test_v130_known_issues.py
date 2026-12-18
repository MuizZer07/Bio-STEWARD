"""1.3 sprint 6: the known issues of RELEASE_v1.3.0_SPEC §1.8, one regression each."""
import ast
import json
import re
import collections
from pathlib import Path

from conftest import one

TESTS = Path(__file__).parent


def _collected_test_names(path: Path):
    """Module-level test functions and Test* class methods: what pytest collects by name."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
            yield node.name
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                    yield f"{node.name}::{item.name}"


def test_v130_ki_ah_dup_no_two_test_functions_share_a_name():
    seen = collections.defaultdict(list)
    for path in sorted(TESTS.rglob("test_*.py")):
        for name in _collected_test_names(path):
            seen[name].append(path.relative_to(TESTS).as_posix())
    dups = {name: files for name, files in seen.items() if len(files) > 1}
    assert not dups, f"test names must be unique under tests/: {dups}"
    # the 0.19 review's own AH1-AH3 regressions no longer share the R1 1.0.0 AH series' names
    assert not [n for n in seen if n.startswith(("test_AH1_a_", "test_AH2_numbering", "test_AH2_a_pull",
                                                 "test_AH2_an_unverifiable", "test_AH3_a_merge"))]


def test_v130_ki_ai15_controlled_access_matches_every_ega_accession_prefix():
    from steward.privacy import CONTROLLED_ACCESS
    for prefix in "CDEFNPRSXZ":
        assert CONTROLLED_ACCESS.search(f"see EGA{prefix}00001234567 here"), prefix
    for kind in ("EGAE", "EGAX", "EGAZ"):
        assert CONTROLLED_ACCESS.fullmatch(f"{kind}00000000001")
        assert not CONTROLLED_ACCESS.search(f"{kind}0000000001")  # ten digits: not an accession
    assert not CONTROLLED_ACCESS.search("EGAQ00001234567")


def _git_repo(tmp_path: Path, name: str = "proj") -> Path:
    import subprocess

    d = tmp_path / name
    d.mkdir(parents=True)
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    return d


def test_v130_ki_ai14_scoped_check_says_not_applicable_and_r28_names_the_contrast_ratio(cli, tmp_path):
    d = _git_repo(tmp_path)
    for extra in ((), ("--for", "reanalysis"), ("--for", "paper"), ("--talk", "lab-update")):
        assert cli("init", "--repo", d, *extra)[0] == 0
    code, out, err = cli("check", "paper", "--repo", d, "--summary")
    line = next(x for x in out.splitlines() if x.startswith("Checked in scope:"))
    # [studies] is configured; R-85 (shared by paper and studies) had nothing to check in this scope
    assert "not applicable in scope: studies" in line and "not configured" not in line, line
    _, rep = cli.check(d, "talk")
    detail = next(x for r in rep["verdict"]["results"] if r["rule"] == "R-28" for x in r["details"]
                  if x.get("code") == "R-28.contrast")
    assert detail["message"].startswith("contrast ratio, minimum "), detail


ROOT = TESTS.parent


def test_v130_ki_ai11_research_records_brief_example_writes_and_reads_the_same_file(cli, tmp_path, monkeypatch):
    import re
    import shlex

    text = (ROOT / "docs/guides/research-records.md").read_text(encoding="utf-8")
    section = text.split("## Hand the work to another agent: briefs", 1)[1]
    block = re.search(r"```bash\n(.*?)```", section, re.S).group(1)
    d = _git_repo(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    (d / "development/tasks").mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(d)  # the guide's lines run from the repository root
    lines = [ln.split("#", 1)[0].strip() for ln in block.splitlines() if ln.strip()]
    assert len(lines) == 2 and all(ln.startswith("steward ") for ln in lines), lines
    for ln in lines:
        argv, _, redirect = shlex.split(ln)[1:], None, None
        if ">" in argv:
            i = argv.index(">")
            argv, redirect = argv[:i], argv[i + 1]
        code, out, err = cli(*argv)
        assert code == 0, (ln, err)
        if redirect:
            (d / redirect).write_text(out, encoding="utf-8")
    assert (d / "development/tasks/AR-001.md").is_file()
    assert (d / "brief.md").read_text(encoding="utf-8").strip()


def test_v130_ki_ai16_broken_config_is_one_fix_and_ids_say_lower_case(cli, tmp_path):
    d = _git_repo(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    cfg = d / "steward.toml"
    good = cfg.read_text(encoding="utf-8")
    cfg.write_text(good + "\n[broken\n", encoding="utf-8")
    code, out, _ = cli("check", "--repo", d, "--summary")
    gate = next(x for x in out.splitlines() if x.startswith("Gate default:"))
    assert code == 1 and "fix R-01 first" in gate and "not evaluated until it passes" in gate, gate
    assert not re.search(r"\b8[0-9] blocking", gate), gate
    cfg.write_text(good + '\n[research]\ndir = "development/research"\n', encoding="utf-8")
    code, _, err = cli("research", "new", "review", "RV001", "--title", "t", "--repo", d)
    assert code == 64 and "lower case" in err and "rv001" in err, err
    code, _, err = cli("research", "new", "review", "rv001", "--title", "t", "--repo", d)
    assert code == 0, err


def test_v130_ki_ai10_benchmark_splits_and_validation_show_print_a_tagged_json_error(cli, tmp_path):
    import json

    d = _git_repo(tmp_path)
    for extra in ((), ("--for", "benchmark"), ("--for", "reanalysis")):
        assert cli("init", "--repo", d, *extra)[0] == 0
    with open(d / "steward.toml", "a", encoding="utf-8") as f:
        f.write('\n[validation]\n')
    cases = [(("benchmark", "splits", "benchmarks/no-such.contract.toml"), 64),
             (("validation", "show", "val-999"), 65)]
    for argv, want in cases:
        code, out, err = cli(*argv, "--repo", d, "--format", "json")
        assert code == want, (argv, err)
        doc = json.loads(out)
        assert doc["schema"] == "steward.error/0.1" and doc["code"] == "invalid_input" and doc["exit"] == want, doc
        assert doc["message"] in err  # the same reason on stderr
        code, out, _ = cli(*argv, "--repo", d)  # text output keeps an empty stdout
        assert code == want and out == ""


def test_v130_ki_ai4_release_audit_and_r42_withhold_names_with_a_private_term(cli, example):
    import zipfile

    from conftest import append

    term = "zq" + "secretcohort"  # a synthetic private term, split so no scan of this file meets it whole
    (example / "development/private").mkdir(parents=True)
    (example / "development/private/terms.txt").write_text(term + "\n", encoding="utf-8")
    append(example, "steward.toml", '\n[privacy]\ndenylist_file = "development/private/terms.txt"\n\n[release]\n')
    dist = example / "dist"
    dist.mkdir()
    with zipfile.ZipFile(dist / f"{term}-1.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr("fixture/notes.txt", "Plain text")
    with zipfile.ZipFile(dist / "fixture-1.0-py3-none-any.whl", "w") as wheel:
        wheel.writestr(f"fixture/{term}.txt", "Plain text")
    code, out, err = cli("release", "audit", "--repo", example, "--dist", dist)
    assert code == 1 and "private_term_in_name" in out, out + err
    assert term not in out + err
    assert "(member name withheld, sha256 " in out and "(artifact name withheld, sha256 " in out, out
    _, rep = cli.check(example, "release")
    r42 = json.dumps(one(rep, "R-42"))
    assert "R-42.private_term_in_name" in r42 and term not in r42 and "name withheld, sha256 " in r42


def test_v130_ki_ra2_a_full_check_walks_the_tree_once(cli, example, monkeypatch):
    import os

    walks = []
    real = os.walk

    def counting(top, *a, **k):
        walks.append(os.path.abspath(top))
        return real(top, *a, **k)

    monkeypatch.setattr(os, "walk", counting)
    code, rep = cli.check(example)
    assert rep["verdict"]["scope"]["full"]
    assert walks.count(os.path.abspath(example)) == 1, walks
    # the cache lives for one run only: a second check walks again and sees a file added since
    (example / "added.txt").write_text("x\n", encoding="utf-8")
    _, again = cli.check(example)
    assert walks.count(os.path.abspath(example)) == 2
    assert again["verdict"]["tree_digest"] != rep["verdict"]["tree_digest"]


def test_v130_ki_ai7_a_config_only_check_never_reads_an_ignored_tree(cli, tmp_path, monkeypatch):
    import os

    d = _git_repo(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    (d / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    deep = d / "node_modules/pkg/lib"
    deep.mkdir(parents=True)
    for i in range(5):
        (deep / f"f{i}.js").write_text("x\n", encoding="utf-8")
    ignored = os.path.abspath(d / "node_modules")
    read = []
    real_scandir, real_listdir = os.scandir, os.listdir

    def scandir(path="."):
        read.append(os.path.abspath(os.fspath(path)))
        return real_scandir(path)

    def listdir(path="."):
        read.append(os.path.abspath(os.fspath(path)))
        return real_listdir(path)

    monkeypatch.setattr(os, "scandir", scandir)
    monkeypatch.setattr(os, "listdir", listdir)
    report = d / "config-report.json"
    code, out, err = cli("check", "config", "--repo", d, "--format", "json", "--output", report)
    assert code == 0, err
    assert read and not [p for p in read if p == ignored or p.startswith(ignored + os.sep)], read
    monkeypatch.setattr(os, "scandir", real_scandir)
    monkeypatch.setattr(os, "listdir", real_listdir)
    # a file added in the ignored tree leaves the scoped report current; the full check still lists it
    code, rep_full = cli.check(d)
    (deep / "new.js").write_text("x\n", encoding="utf-8")
    code, out, err = cli("check", "--repo", d, "--digest-only", "--against", report)
    assert out.startswith("current"), out + err
    _, rep_full2 = cli.check(d)
    assert rep_full2["verdict"]["tree_digest"] != rep_full["verdict"]["tree_digest"]


def test_v130_ki_aj7_where_things_stand_keeps_underscores_and_whole_words():
    from steward.exchange import plain_markdown
    from steward.session import handoff_summary

    assert plain_markdown("ran `tools/ci_local.sh` and ci_local again; _emphasis_ and __strong__") == \
        "ran tools/ci_local.sh and ci_local again; emphasis and strong"
    step = "Run the release_gate checks " + " ".join(f"word{i}" for i in range(60))
    text = handoff_summary("all green on ci_local and test_v130", step, dirty=False)
    assert "ci_local" in text and "test_v130" in text and "release_gate" in text, text
    last = text.rsplit(" ", 1)[1]
    assert last.endswith("…") and last[:-1] in step.split(), text  # cut after a whole word, and marked
    assert "…." not in text


def test_v130_ki_ra3_prune_logs_lists_by_default_and_never_deletes_new_or_tracked_logs(cli, tmp_path):
    import os
    import subprocess
    import time

    d = _git_repo(tmp_path)
    assert cli("init", "--repo", d)[0] == 0
    old = time.time() - 40 * 86400
    files = {
        ".steward/runs/old.log": old, ".steward/runs/new.log": None, ".steward/runs/old.txt": old,
        ".steward/sprints/s1/E01.log": old, ".steward/sprints/s1/E02.log": None,
        ".steward/sprints/s1/serial.lock": old, ".steward/sprints/s1/E01/worktree.log": old,  # inside a worktree
        ".steward/sprints/s1/tracked.log": old,
    }
    for rel, mtime in files.items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("log\n", encoding="utf-8")
        if mtime is not None:
            os.utime(p, (mtime, mtime))
    subprocess.run(["git", "add", "-f", ".steward/sprints/s1/tracked.log"], cwd=d, check=True)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "linked.log").write_text("x\n", encoding="utf-8")
    os.utime(outside / "linked.log", (old, old))
    (d / ".steward/sprints/s2").symlink_to(outside, target_is_directory=True)  # a folder reached through a link

    code, out, err = cli("storage", "prune-logs", "--repo", d)
    assert code == 0, err
    assert "would delete .steward/runs/old.log" in out and "would delete .steward/sprints/s1/E01.log" in out, out
    assert "Nothing was deleted" in out and "tracked by git" in out and "newer than 30 days" in out
    assert all((d / rel).exists() for rel in files)  # the default is a dry run

    code, out, err = cli("storage", "prune-logs", "--repo", d, "--apply")
    assert code == 0, err
    gone = {rel for rel in files if not (d / rel).exists()}
    assert gone == {".steward/runs/old.log", ".steward/sprints/s1/E01.log"}, (gone, out)
    assert (outside / "linked.log").exists()
    assert cli("storage", "prune-logs", "--repo", d, "--days", "0")[0] == 64

    # a recorded run whose log was pruned leaves the run rules as they were
    import sys

    assert cli("run", "--repo", d, "--", sys.executable, "-c", "print(1)")[0] == 0
    _, before = cli.check(d)
    logs = list((d / ".steward/runs").glob("*.log"))
    assert logs and (d / "development/runs.jsonl").is_file()
    for log in logs:
        os.utime(log, (old, old))
    assert cli("storage", "prune-logs", "--repo", d, "--apply")[0] == 0
    assert not list((d / ".steward/runs").glob("*.log"))
    _, after = cli.check(d)
    status = {r["rule"]: r["status"] for r in before["verdict"]["results"]}
    assert {r["rule"]: r["status"] for r in after["verdict"]["results"]} == status


def test_v130_ki_ai13_panel_help_sections_sit_under_their_group():
    text = (ROOT / "editors/vscode/media/help/panels.md").read_text(encoding="utf-8")
    group, groups, bodies, cur = None, {}, {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            group, cur = line[3:].strip(), None
        elif line.startswith("### "):
            cur = line[4:].strip()
            groups[cur] = group
            bodies[cur] = ""
        elif cur:
            bodies[cur] += line + "\n"
    # the Papers & Talks view shows papers, the publication path, review rounds and talks (extension.ts sections)
    sections = re.findall(r"section\('publication/(\w+)'", (ROOT / "editors/vscode/src/extension.ts").read_text())
    assert {"papers", "path", "reviews", "talks"} <= set(sections), sections
    for name in ("Papers & Talks", "Papers", "Path", "Review Rounds", "Talks"):
        assert groups.get(name) == "Publication", (name, groups.get(name))
    # any help section that is a part of Papers & Talks sits in the Publication group
    for name, body in bodies.items():
        if "in **Papers & Talks**" in body:
            assert groups[name] == "Publication", name
