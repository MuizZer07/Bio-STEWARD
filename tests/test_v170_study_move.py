"""1.7.0: a study moves into its own repository, or closes (`steward study import-record`, `import-check`, `deletion-list`).

Every repository, name and setting here is made in a temporary folder; the real git and steward settings are never read."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from steward import study_move as sm

SRC = Path(sm.__file__).resolve().parents[1]
STUDY = "studies/alpha"
PROTOCOL, RESULT = f"{STUDY}/PROTOCOL.md", f"{STUDY}/RESULT.md"
RECORD = "development/imports/alpha.json"


def git(cwd, *args, code=0):
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert code is None or done.returncode == code, done.stderr
    return done.stdout


def commit(root, message="x"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", message)
    return git(root, "rev-parse", "HEAD").strip()


def write(root, rel, text):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_bytes(text if isinstance(text, bytes) else text.encode())


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """No setting of the person who runs the tests: a home, a git configuration and a steward configuration of our own."""
    h = tmp_path / "home"
    h.mkdir()
    (h / "gitconfig").write_text('[user]\n\tname = Test\n\temail = test@example.org\n[init]\n\tdefaultBranch = main\n')
    for key in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(key)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(h / "xdg"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(h / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(h / "steward"))
    return h


def personal_ignore(home, *rules):
    """What a global ignore file does: rules that no repository shows."""
    (home / "ignore").write_text("\n".join(rules) + "\n")
    with open(home / "gitconfig", "a") as f:
        f.write(f"[core]\n\texcludesFile = {home / 'ignore'}\n")


def project(cli, root, *tables):
    root.mkdir()
    git(root, "init", "-q")
    assert cli("init", "--repo", root)[0] == 0
    with open(root / "steward.toml", "a") as f:
        f.write("\n" + "\n".join(tables) + "\n")
    return root


@pytest.fixture(scope="session")
def made_once(tmp_path_factory):
    return tmp_path_factory.mktemp("study") / "old"


@pytest.fixture
def source(cli, tmp_path, made_once, monkeypatch):
    """The old repository: one study with an active freeze, a replaced one, a [[frozen]] set and a run."""
    if not made_once.exists():
        with monkeypatch.context() as m:
            make_source(cli, made_once, m)
    return Path(shutil.copytree(made_once, tmp_path / "old", symlinks=True))


def make_source(cli, at, monkeypatch):
    root = project(cli, at, "[integrity]", "[run]",
                   f'[[frozen]]\nname = "alpha-prompts"\nfiles = ["{STUDY}/prompts/*.md"]')
    write(root, PROTOCOL, "# Protocol\n")
    write(root, f"{STUDY}/draft.md", "# Draft\n")
    write(root, RESULT, "# Result\n\nNo effect.\n")
    write(root, f"{STUDY}/run.py", "print('ok')\n")
    write(root, f"{STUDY}/prompts/one.md", "one\n")
    write(root, f"{STUDY}/data/table 1 é.csv", b"a,b\r\n1,2\r\n")
    write(root, "studies/other/PROTOCOL.md", "other\n")
    assert cli("freeze", "draft-v0", "--repo", root, "--files", f"{STUDY}/draft.md")[0] == 0
    assert cli("freeze", "alpha-v1", "--repo", root, "--files", PROTOCOL, f"{STUDY}/run.py")[0] == 0
    assert cli("integrity", "replace", "draft-v0", "--by", "alpha-v1", "--repo", root)[0] == 0
    assert cli("freeze", "other-v1", "--repo", root, "--files", "studies/other/PROTOCOL.md")[0] == 0
    assert cli("frozen", "record", "alpha-prompts", "--repo", root)[0] == 0
    monkeypatch.chdir(root)
    code, out, err = cli("run", "--repo", root, "--label", "alpha main", "--", sys.executable, f"{STUDY}/run.py")
    assert code == 0, err
    backdate(root)
    commit(root)


def backdate(root):
    """Give the ledger an older date, with a sound chain, so an original date cannot be mistaken for today."""
    from steward.ledger import GENESIS, entry_hash

    for name in ("integrity", "runs"):
        path = root / f"development/{name}.jsonl"
        prev, hashes, lines = GENESIS, {}, []
        for line in path.read_text().splitlines():
            e = json.loads(line)
            old = e["hash"]
            e["time"], e["prev"] = "2024-03-05T10:00:00Z", prev
            if e["kind"] == "replace":
                from steward import integrity as ig

                e["closes"] = hashes[e["closes"]]
                e["object"] = ig.replace_object(e["name"], by_name[e["name"]], e["by"], by_name[e["by"]])
            e["hash"] = prev = entry_hash(e)
            hashes[old] = prev
            if name == "integrity" and "name" in e:
                by_name = {**(by_name if lines[1:] else {}), e["name"]: e}
            lines.append(json.dumps(e, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
        path.write_text("\n".join(lines) + "\n")


def copy(source, target, *paths, rev="HEAD"):
    data = subprocess.run(["git", "archive", rev, "--", *(paths or (STUDY,))], cwd=source, capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-f", "-", "-C", str(target)], input=data.stdout, check=True)


@pytest.fixture
def target(cli, tmp_path, source):
    root = project(cli, tmp_path / "new", "[integrity]")
    copy(source, root)
    return root


def record(cli, target, source, *extra, rev="HEAD", path=STUDY):
    return cli("study", "import-record", "alpha", "--repo", target, "--from", source, "--commit", rev, "--source", "OLD",
               "--path", path, *extra)


def check(cli, root, *args):
    return cli("study", "import-check", "--repo", root, *args)


def edit_record(target, change):
    doc = json.loads((target / RECORD).read_text())
    change(doc)
    (target / RECORD).write_text(json.dumps(doc))


# ---------------------------------------------------------------- the four Verify lines of the request
def test_verify_1_a_study_with_an_active_frozen_set_moves_and_a_fresh_clone_passes_the_check(cli, source, target, tmp_path):
    code, out, err = record(cli, target, source)
    assert code == 0, err
    commit(target)
    git(tmp_path, "clone", "-q", str(target), "clone")
    clone = tmp_path / "clone"
    code, out, err = check(cli, clone)
    assert code == 0, out + err
    assert "files: all 6 match" in out and "alpha-v1 (active): 2 file(s) as frozen" in out
    for rel in git(source, "ls-files", "-z", "--", STUDY).split("\0")[:-1]:
        assert (clone / rel).read_bytes() == (source / rel).read_bytes()


def test_verify_2_a_file_left_out_by_an_ignore_rule_is_reported_by_name_before_the_first_push(
        cli, source, target, tmp_path, home):
    record(cli, target, source)
    personal_ignore(home, "*.md")
    commit(target)
    assert PROTOCOL not in git(target, "ls-files")  # the silent loss
    code, out, _ = check(cli, target)
    assert code == 65
    for name in (PROTOCOL, RESULT, f"{STUDY}/draft.md", f"{STUDY}/prompts/one.md"):
        assert f"{name}: hidden by your own ignore rule *.md (~/ignore, line 1)" in out
    assert f"{STUDY}/run.py" not in out
    # and by the push itself, through the installed hook, before there is a remote branch
    git(tmp_path, "init", "-q", "--bare", "remote.git")
    git(target, "remote", "add", "origin", str(tmp_path / "remote.git"))
    hook = target / ".git/hooks/pre-push"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f'#!/bin/sh\nPYTHONPATH="{SRC}" exec "{sys.executable}" -m steward.cli hooks run pre-push "$@"\n')
    hook.chmod(0o755)
    done = subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=target, capture_output=True, text=True)
    assert "your own git ignore rule *.md" in done.stderr and f"    {PROTOCOL}\n" in done.stderr, done.stderr
    # what the warning says to do works
    git(target, "add", "-f", "--", STUDY)
    git(target, "commit", "-q", "-m", "all")
    assert check(cli, target)[0] == 0


def test_verify_3_imported_freezes_show_their_date_and_source_and_are_not_freezes_of_this_repository(cli, source, target):
    record(cli, target, source)
    commit(target)
    head = git(source, "rev-parse", "HEAD").strip()[:12]
    _, out, _ = check(cli, target)
    assert f"frozen 2024-03-05 at OLD at {head}  alpha-v1 (active)" in out
    assert f"frozen 2024-03-05 at OLD at {head}  draft-v0 (replaced)" in out
    assert "none is a freeze of this repository" in out and "other-v1" not in out
    assert "1 run(s) of OLD, 2024-03-05 to 2024-03-05" in out
    code, status, _ = cli("integrity", "status", "--repo", target, "--format", "json")
    assert code == 0 and json.loads(status)["frozen"] == []
    assert not (target / "development/integrity.jsonl").exists()
    assert "nothing frozen or sealed" in cli("integrity", "status", "--repo", target)[1]
    doc = json.loads((target / RECORD).read_text())
    by_name = {f["name"]: f for f in doc["freezes"]}
    assert set(by_name) == {"alpha-v1", "draft-v0", "alpha-prompts"}
    assert [e["kind"] for e in by_name["draft-v0"]["events"]] == ["freeze", "replace"]
    assert by_name["alpha-prompts"]["kind"] == "file_set" and by_name["alpha-prompts"]["events"][0]["entry"] == doc["source"]["commit"]
    assert [(r["label"], r["status"], r["started"]) for r in doc["runs"]] == [("alpha main", "finished", "2024-03-05T10:00:00Z")]


def test_verify_4_closing_a_study_leaves_its_result_readable_and_its_frozen_sets_intact(cli, source):
    with open(source / "steward.toml", "a") as f:
        f.write("\n[studies]\n")
    write(source, ".gitignore", ".steward/\n/studies/alpha/raw/\n")
    write(source, f"{STUDY}/raw/big one.bin", b"\0" * 5000)
    write(source, f"{STUDY}/raw/deep/two.csv", "1\n")
    cli("study", "new", "alpha", "--repo", source, "--title", "Alpha")
    assert cli("study", "add-input", "alpha", "--repo", source, "--source", "local", "--file", f"{STUDY}/raw/deep/two.csv")[0] == 0
    commit(source)
    before = cli("integrity", "status", "--repo", source, "--format", "json")[1]
    code, out, err = cli("study", "deletion-list", "alpha", f"{STUDY}/raw", "--repo", source)
    assert code == 0, err
    assert "Nothing was deleted" in out and (source / f"{STUDY}/raw/big one.bin").exists()
    assert 'set status = "retired"' in out
    doc = json.loads((source / "development/closings/alpha.json").read_text())
    assert doc["files"][0] == {"path": f"{STUDY}/raw/big one.bin", "size": 5000, "sha256": hashlib.sha256(b"\0" * 5000).hexdigest(), "in_git": False}
    for row in doc["files"]:
        (source / row["path"]).unlink()
    assert (source / RESULT).read_text().endswith("No effect.\n")
    assert cli("integrity", "status", "--repo", source, "--format", "json")[1] == before
    # the guide's last step: the study record keeps the input without its files, and is retired
    rec = source / "development/studies/alpha.toml"
    text = rec.read_text()
    lines = [line for line in text.splitlines() if "two.csv" not in line]
    rec.write_text("\n".join(lines).replace('status = "active"', 'status = "retired"') + "\n")
    _, report = cli.check(source)
    rows = {(r["rule"], r["subject"]): r["status"] for r in report["verdict"]["results"] if r["rule"] in ("R-35", "R-63", "R-75")}
    assert rows and {s for (_, name), s in rows.items() if name != "draft-v0"} == {"PASS"}, (rows, rec.read_text())


# ---------------------------------------------------------------- the import record
def test_uncommitted_changes_in_the_source_are_refused_by_name(cli, source, target, home):
    write(source, "studies/other/new.md", "not this study\n")
    assert record(cli, target, source)[0] == 0
    (target / RECORD).unlink()
    write(source, PROTOCOL, "# Changed\n")
    code, _, err = record(cli, target, source)
    assert code == 65 and "uncommitted" in err and PROTOCOL in err and not (target / RECORD).exists()
    git(source, "add", PROTOCOL)  # staged is not committed
    assert record(cli, target, source)[0] == 65
    git(source, "reset", "-q", "--hard")
    git(source, "update-index", "--assume-unchanged", PROTOCOL)  # git was told not to look
    write(source, PROTOCOL, "# Changed\n")
    assert PROTOCOL in record(cli, target, source)[2]


@pytest.mark.parametrize("how", ["global", "exclude", "default"])
def test_a_source_file_that_only_a_personal_rule_hides_is_an_uncommitted_change(cli, source, target, home, how):
    if how == "global":
        personal_ignore(home, "*.txt")
    elif how == "exclude":
        write(source, ".git/info/exclude", "*.txt\n")
    else:
        write(home, "xdg/git/ignore", "*.txt\n")
    write(source, f"{STUDY}/notes.txt", "never committed\n")
    assert git(source, "status", "--porcelain") == ""
    code, _, err = record(cli, target, source)
    assert code == 65 and f"{STUDY}/notes.txt" in err


def test_a_file_that_the_source_ignores_on_purpose_is_no_change(cli, source, target):
    write(source, ".gitignore", ".steward/\n*.bin\n")
    write(source, f"{STUDY}/large.bin", "x")
    commit(source)
    assert record(cli, target, source)[0] == 0


def test_a_named_commit_is_recorded_not_the_newest_one(cli, source, target):
    old = git(source, "rev-parse", "HEAD").strip()
    write(source, PROTOCOL, "# Later\n")
    commit(source)
    code, out, _ = record(cli, target, source, rev=old)
    assert code == 0 and "1 file(s) of the study differ" in out
    doc = json.loads((target / RECORD).read_text())
    assert doc["source"] == {"name": "OLD", "commit": old}
    assert doc["files"][PROTOCOL] == hashlib.sha256(b"# Protocol\n").hexdigest()


def test_an_amended_freeze_keeps_its_first_date(source):
    from types import SimpleNamespace

    from steward.ledger import GENESIS, entry_hash

    entries = [json.loads(line) for line in (source / "development/integrity.jsonl").read_text().splitlines()]
    first = next(e for e in entries if e.get("name") == "alpha-v1" and e["kind"] == "freeze")
    entries.append({**first, "kind": "amend", "seq": len(entries), "prev": entries[-1]["hash"], "time": "2025-01-01T00:00:00Z"})
    entries[-1]["hash"] = entry_hash(entries[-1])
    data = "".join(json.dumps(e) + "\n" for e in entries).encode()
    src = SimpleNamespace(root=source, read=lambda rel: data)
    row = next(f for f in sm._old_freezes(src, {}, lambda p: p.startswith(STUDY)) if f.name == "alpha-v1")
    assert row.frozen == "2024-03-05T10:00:00Z" and [e.kind for e in row.events] == ["freeze", "amend"]
    assert entries[0]["prev"] == GENESIS


def test_a_broken_source_ledger_is_not_quoted(cli, source, target):
    path = source / "development/integrity.jsonl"
    path.write_text(path.read_text().replace("alpha-v1", "alpha-v9"))
    commit(source)
    code, _, err = record(cli, target, source)
    assert code == 65 and "not intact" in err and not (target / RECORD).exists()


@pytest.mark.parametrize("path", ["../old", "/etc", ".git", "studies/../..", ".", "", "a//b", "studies/alpha/.GIT/config", "a\\b"])
def test_a_path_that_leaves_the_repository_is_refused(cli, source, target, path):
    code, _, err = record(cli, target, source, path=path)
    assert code == 65 and "not a plain path" in err


@pytest.mark.parametrize("rev", ["--all", "--output=x", "nope", "HEAD^{tree}", ""])
def test_a_commit_that_is_not_one_is_refused(cli, source, target, rev):
    code, _, err = cli("study", "import-record", "alpha", "--repo", target, "--from", source, f"--commit={rev}",
                       "--source", "OLD", "--path", STUDY)
    assert code == 65 and "has no commit" in err


def test_the_ledgers_and_configuration_of_the_source_are_never_imported(cli, source, target):
    code, _, err = record(cli, target, source, path="development")
    assert code == 65 and "development/integrity.jsonl" in err and "development/runs.jsonl" in err
    assert "steward.toml" in record(cli, target, source, path="steward.toml")[2]


def test_a_link_is_refused_by_name_and_can_be_left_out(cli, source, target, tmp_path):
    (source / STUDY / "outside").symlink_to(tmp_path)
    commit(source)
    code, _, err = record(cli, target, source)
    assert code == 65 and f"{STUDY}/outside (a link)" in err
    assert record(cli, target, source, "--leave-out", f"{STUDY}/outside")[0] == 0
    commit(target)
    code, out, _ = check(cli, target)
    assert code == 0 and f"left out on purpose: {STUDY}/outside" in out


@pytest.mark.parametrize("name", ["-rf.md", ":(top)x.md", "with space.md", "quote'\".md", "naïve*?.md", "line\nbreak.md", "[a].md"])
def test_unusual_file_names_are_recorded_checked_and_reported(cli, source, target, home, name):
    rel = f"{STUDY}/{name}"
    write(source, rel, "x\n")
    commit(source)
    copy(source, target)
    assert record(cli, target, source)[0] == 0
    personal_ignore(home, "*.md")
    git(target, "add", "-A")
    _, out, _ = check(cli, target)
    assert f"{sm.show(rel)}: hidden by your own ignore rule" in out
    git(target, "add", "-f", "--", STUDY)
    assert check(cli, target)[0] == 0


def test_a_top_level_name_that_looks_like_an_option_or_a_pathspec(cli, source, target):
    for name in ("--exec", ":!x"):
        write(source, f"{name}/a.md", "x\n")
    commit(source)
    code, _, err = cli("study", "import-record", "alpha", "--repo", target, "--from", source, "--commit", "HEAD",
                       "--source", "OLD", "--path=--exec", "--path", ":!x")
    assert code == 0, err
    assert set(json.loads((target / RECORD).read_text())["files"]) == {"--exec/a.md", ":!x/a.md"}


def test_missing_changed_renamed_and_linked_files_are_named(cli, source, target, tmp_path):
    record(cli, target, source)
    (target / PROTOCOL).rename(target / STUDY / "PROTOCOL-new.md")
    write(target, RESULT, "# Result\r\n")
    (tmp_path / "elsewhere.py").write_text("print('ok')\n")
    (target / STUDY / "run.py").unlink()
    (target / STUDY / "run.py").symlink_to(tmp_path / "elsewhere.py")
    git(target, "add", "-A")
    code, out, _ = check(cli, target)
    assert code == 65
    assert f"{PROTOCOL}: missing" in out and f"{RESULT}: changed" in out and f"{STUDY}/run.py: link" in out
    assert "files: 3 of 6" in out and "alpha-v1 (active): 0 file(s) as frozen, 2 missing, changed or not in git" in out


def test_a_folder_that_became_a_link_is_not_followed(cli, source, target, tmp_path):
    record(cli, target, source)
    (target / STUDY).rename(tmp_path / "moved")
    (target / STUDY).symlink_to(tmp_path / "moved")
    code, out, _ = check(cli, target)
    assert code == 65 and f"{PROTOCOL}: link" in out


def test_a_file_not_added_to_git_is_named(cli, source, target):
    record(cli, target, source)
    code, out, _ = check(cli, target)
    assert code == 65 and f"{PROTOCOL}: not added to git" in out and f"{RECORD}: not added to git" in out


@pytest.mark.parametrize("bad", ["../outside.md", "/etc/hosts", ".git/config", "a/../../b", "a/./b", "development/integrity.jsonl",
                                 "Development/Integrity.jsonl", "steward.toml", "x\0y"])
def test_a_record_with_a_bad_path_is_refused_whole(cli, source, target, tmp_path, bad):
    (tmp_path / "outside.md").write_text("secret")
    record(cli, target, source)
    edit_record(target, lambda d: d["files"].update({bad: hashlib.sha256(b"secret").hexdigest()}))
    code, out, err = check(cli, target)
    assert code == 65 and out == "" and "import record" in err or "ledger of this repository" in err
    assert "secret" not in err


def test_a_record_that_is_a_link_or_has_the_wrong_name_or_terminal_codes_is_refused(cli, source, target, tmp_path):
    record(cli, target, source)
    good = (target / RECORD).read_text()
    (target / "development/imports/beta.json").write_text(good)
    assert "file name must be its id" in check(cli, target, "beta")[2]
    (target / RECORD).write_text(good.replace('"alpha-v1"', '"a\\u001b[2Jb"'))
    code, out, err = check(cli, target, "alpha")
    assert code == 65 and "\x1b" not in out + err
    (tmp_path / "r.json").write_text(good)
    (target / RECORD).unlink()
    (target / RECORD).symlink_to(tmp_path / "r.json")
    assert check(cli, target, "alpha")[0] == 65


def test_no_record_is_not_a_pass_and_a_record_is_never_overwritten(cli, source, target):
    assert check(cli, target)[0] == 65
    record(cli, target, source)
    code, _, err = record(cli, target, source)
    assert code == 65 and "never overwritten" in err


def test_a_private_run_label_is_withheld_and_no_folder_of_the_computer_is_written(cli, source, target, monkeypatch):
    monkeypatch.chdir(source)
    label = "/" + "Users/someone/work"
    assert cli("run", "--repo", source, "--label", label, "--", sys.executable, f"{STUDY}/run.py")[0] == 0
    commit(source)
    code, out, _ = record(cli, target, source)
    assert code == 0 and "1 run(s) have no label" in out
    text = (target / RECORD).read_text()
    assert "someone" not in text and str(source) not in text and sys.executable not in text


def test_git_holding_other_bytes_than_the_folder_is_reported(cli, source, target, tmp_path, home):
    table = f"{STUDY}/data/table 1 é.csv"
    record(cli, target, source)
    with open(home / "gitconfig", "a") as f:
        f.write("[core]\n\tautocrlf = input\n")  # CRLF becomes LF on `git add`; the folder keeps CRLF
    commit(target)
    code, out, _ = check(cli, target)
    assert code == 65 and f"{table}: right here, but git holds other bytes" in out
    git(tmp_path, "clone", "-q", str(target), "clone")
    assert f"{table}: changed" in check(cli, tmp_path / "clone")[1]
    write(target, ".gitattributes", f"{STUDY}/** -text\n")
    git(target, "add", "--renormalize", ".")
    assert table not in check(cli, target)[1]


def test_a_file_replaced_after_git_add_is_reported(cli, source, target):
    record(cli, target, source)
    write(target, PROTOCOL, "wrong copy\n")
    git(target, "add", "-A")
    write(target, PROTOCOL, "# Protocol\n")
    code, out, _ = check(cli, target)
    assert code == 65 and f"{PROTOCOL}: right here, but git holds other bytes" in out
    git(target, "add", "-A")
    assert check(cli, target)[0] == 0


def test_freezes_with_typed_and_absolute_paths_are_quoted_and_protect(cli, source, target, tmp_path, monkeypatch):
    monkeypatch.chdir(source)
    far = tmp_path / "far.md"
    far.write_text("far\n")
    write(source, f"{STUDY}/ids.txt", "a\nb\n")
    write(source, f"{STUDY}/more.md", "more\n")
    assert cli("freeze", "typed", "--files", f"./{PROTOCOL}", str(source / STUDY / "more.md"), str(far),
               "--cohort", f"./{STUDY}/ids.txt")[0] == 0
    commit(source)
    copy(source, target)
    code, _, err = record(cli, target, source)
    assert code == 0, err
    row = next(f for f in json.loads((target / RECORD).read_text())["freezes"] if f["name"] == "typed")
    assert set(row["files"]) == {PROTOCOL, f"{STUDY}/more.md"} and row["also"] == [f"{STUDY}/ids.txt"] and row["outside"] == 1
    assert str(tmp_path) not in (target / RECORD).read_text()
    for name in ("more.md", "ids.txt"):
        assert "still named by the frozen set typed" in close(cli, source, f"{STUDY}/{name}")[2]


def test_a_source_without_steward_is_recorded_and_says_what_was_not_found(cli, tmp_path, target):
    plain = tmp_path / "plain"
    plain.mkdir()
    git(plain, "init", "-q")
    write(plain, "work/a.md", "a\n")
    commit(plain)
    code, out, err = record(cli, target, plain, path="work")
    assert code == 0 and "0 freeze(s), 0 run(s)" in out and "has no steward.toml" in out, err


# ---------------------------------------------------------------- ignore rules
def test_init_names_the_files_it_created_that_a_global_rule_hides(cli, tmp_path, home):
    personal_ignore(home, "*.md")
    root = tmp_path / "fresh"
    root.mkdir()
    git(root, "init", "-q")
    code, _, err = cli("init", "--repo", root, "--skills", root / ".agents/skills")
    assert code == 0
    for name in ("AGENTS.md", "development/DECISIONS.md", "development/templates/task.md", ".agents/skills/using-steward/SKILL.md"):
        assert f"    {name}\n" in err
    assert "steward.toml" not in err and str(home) not in err


def test_a_skill_folder_outside_the_repository_does_not_stop_init(cli, tmp_path, home):
    personal_ignore(home, "*.md")
    root = tmp_path / "fresh"
    root.mkdir()
    git(root, "init", "-q")
    code, out, err = cli("init", "--repo", root, "--skills", tmp_path / "skills")
    assert code == 0 and "Next:" in out and "    AGENTS.md\n" in err and "SKILL.md" not in err


def test_init_says_nothing_without_such_a_rule(cli, tmp_path):
    root = tmp_path / "fresh"
    root.mkdir()
    git(root, "init", "-q")
    assert "ignore" not in cli("init", "--repo", root)[2]


def test_every_hidden_file_of_a_frozen_set_is_named(cli, tmp_path, home):
    root = project(cli, tmp_path / "p", '[[frozen]]\nname = "prompts"\nfiles = ["prompts/**"]')
    names = [f"prompts/p{i:02}.md" for i in range(53)]
    for n in names:
        write(root, n, n)
    personal_ignore(home, "*.md")
    _, _, err = cli("frozen", "record", "prompts", "--repo", root)
    assert all(f"    {n}\n" in err for n in names)


def test_the_push_warning_covers_frozen_files_and_never_decides(cli, tmp_path, home, capsys):
    root = project(cli, tmp_path / "p", '[integrity]\n[[frozen]]\nname = "prompts"\nfiles = ["prompts/**"]')
    write(root, "prompts/a.md", "a")
    write(root, "design.md", "d")
    write(root, "kept.md", "k")
    cli("frozen", "record", "prompts", "--repo", root)
    cli("freeze", "design", "--repo", root, "--files", "design.md", "kept.md")
    git(root, "add", "-f", "kept.md")
    personal_ignore(home, "*.md")
    capsys.readouterr()
    sm.warn_before_push(root)
    err = capsys.readouterr().err
    assert "    prompts/a.md\n" in err and "    design.md\n" in err and "kept.md" not in err
    (root / "steward.toml").write_text("not toml [")
    sm.warn_before_push(root)
    assert capsys.readouterr().err == ""


def test_one_path_behind_a_link_or_in_a_submodule_does_not_silence_the_others(tmp_path, home):
    root = tmp_path / "p"
    root.mkdir()
    git(root, "init", "-q")
    personal_ignore(home, "*.md", "!keep.md")
    (tmp_path / "disk").mkdir()
    (root / "far").symlink_to(tmp_path / "disk")
    (root / "sub").mkdir()
    git(root / "sub", "init", "-q")
    write(root, "sub/x.md", "x")
    commit(root / "sub")
    git(root, "add", "sub", code=None)
    found = [h.path for h in sm.hidden(root, ["a.md", "far/b.md", "sub/x.md", "z.md", "keep.md", "../out.md", "b.txt"])]
    assert found == ["a.md", "z.md"]


# ---------------------------------------------------------------- closing
@pytest.fixture
def closing(cli, tmp_path):
    root = project(cli, tmp_path / "c", "[integrity]", "[studies]", '[[frozen]]\nname = "gold"\nfiles = ["gold/*.csv"]')
    write(root, "raw/a.csv", "1\n")
    write(root, "raw/b.csv", "2\n")
    write(root, "gold/g.csv", "3\n")
    write(root, RESULT, "# Result\n")
    commit(root)
    return root


def close(cli, root, *paths):
    return cli("study", "deletion-list", "alpha", *paths, "--repo", root)


def refused(cli, root, *paths, why):
    code, out, err = close(cli, root, *paths)
    assert code == 65 and why in err, err
    assert not (root / "development/closings").exists()
    return err


def test_a_path_that_another_study_names_is_refused(cli, closing):
    cli("study", "new", "beta", "--repo", closing, "--title", "Beta")
    cli("study", "add-input", "beta", "--repo", closing, "--source", "local", "--file", "raw/a.csv")
    err = refused(cli, closing, "raw", why="raw/a.csv: still named by the study beta")
    assert "raw/b.csv" not in err
    assert close(cli, closing, "raw/b.csv")[0] == 0


def test_a_path_that_a_frozen_set_names_is_refused(cli, closing):
    refused(cli, closing, "gold", why="gold/g.csv: still named by the frozen set gold")  # declared, not even recorded
    cli("freeze", "design", "--repo", closing, "--files", "raw/b.csv")
    refused(cli, closing, "raw", why="raw/b.csv: still named by the frozen set design")


@pytest.mark.parametrize("text", ["see raw/b.csv.", "[table](../../raw/b.csv)", "`raw/b.csv`", "in `raw/`", "RAW/B.CSV"])
def test_a_path_that_a_committed_result_names_is_refused(cli, closing, text):
    write(closing, RESULT, text + "\n")
    commit(closing)
    refused(cli, closing, "raw", why=f"still named by the committed result {RESULT}")


def test_a_longer_name_is_not_a_mention_and_other_files_are_a_note(cli, closing):
    write(closing, RESULT, "see raw/b.csv.gz and draw/b.csvs\n")
    write(closing, "load.py", "open('raw/b.csv')\n")
    commit(closing)
    code, out, err = close(cli, closing, "raw/b.csv")
    assert code == 0, err
    assert "look at them first: load.py" in out


def test_a_common_word_is_not_taken_for_a_folder(cli, closing):
    write(closing, "out/x.csv", "1\n")
    write(closing, RESULT, "It turned out fine.\n")
    commit(closing)
    assert close(cli, closing, "out")[0] == 0
    write(closing, RESULT, "See out/x.csv.\n")
    commit(closing)
    assert "still named by the committed result" in close(cli, closing, "out")[2]


def test_results_records_and_ledgers_stay(cli, closing):
    cli("freeze", "design", "--repo", closing, "--files", "raw/b.csv")
    err = refused(cli, closing, "studies", "development", "steward.toml", why=f"{RESULT}: a committed result")
    assert "development/integrity.jsonl: the configuration or a ledger" in err and "steward.toml: the configuration" in err


def test_an_imported_file_stays(cli, source, target):
    record(cli, target, source)
    commit(target)
    data = f"{STUDY}/data"
    code, _, err = cli("study", "deletion-list", "beta", data, "--repo", target)
    assert code == 65 and "still named by the import record alpha" in err
    assert "still named by the frozen set alpha-v1 of OLD" in close(cli, target, f"{STUDY}/run.py")[2]
    code, out, _ = close(cli, target, data)  # the study's own data may go, and it is said what that means
    assert code == 0 and "import-check reports them as missing" in out and "whether another study uses" in out


def test_sealed_data_stays(cli, closing):
    write(closing, "development/datasets.toml", 'schema = "steward.datasets/0.1"\n[datasets.held]\nrole = "sealed"\n'
          'paths = ["raw/a.csv"]\nidentifier = "local:held"\n')
    code, _, err = close(cli, closing, "raw")
    assert code == 65 and ("sealed" in err), err


@pytest.mark.parametrize("path", ["../old", "/etc/hosts", ".git", ".", "absent", "raw/../..", "Raw"])
def test_a_deletion_path_outside_or_absent_is_refused(cli, closing, path):
    assert close(cli, closing, path)[0] == 65
    assert not (closing / "development/closings").exists()


def test_a_link_is_never_followed_onto_the_list(cli, closing, tmp_path):
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared/x.csv").write_text("x")
    (closing / "raw/shared").symlink_to(tmp_path / "shared")
    refused(cli, closing, "raw", why="raw/shared")
    refused(cli, closing, "raw/shared", why="link")
    refused(cli, closing, "raw/shared/x.csv", why="link")


def test_an_unreadable_record_refuses_the_list(cli, closing):
    write(closing, "development/studies/beta.toml", "not toml [")
    refused(cli, closing, "raw", why="development/studies/beta.toml")
    (closing / "development/studies/beta.toml").unlink()
    write(closing, "development/integrity.jsonl", "broken\n")
    refused(cli, closing, "raw", why="not intact")


def test_a_second_list_never_replaces_the_first(cli, closing):
    assert close(cli, closing, "raw/a.csv")[0] == close(cli, closing, "raw/b.csv")[0] == 0
    assert sorted(p.name for p in (closing / "development/closings").iterdir()) == ["alpha-2.json", "alpha.json"]


# ---------------------------------------------------------------- the independent reading of 2026-12-27
def test_a_result_that_git_does_not_hold_is_never_listed(cli, closing, home):
    personal_ignore(home, "*.md")
    write(closing, "raw/RESULT.md", "the only copy\n")
    commit(closing)
    refused(cli, closing, "raw", why="raw/RESULT.md: a result that git does not hold, so this may be the only copy")
    write(closing, "raw/finalResults.csv", "1\n")
    assert "raw/finalResults.csv: a result" in close(cli, closing, "raw")[2]


def test_the_list_says_which_files_git_does_not_hold(cli, closing):
    write(closing, "raw/new.csv", "3\n")
    write(closing, "raw/b.csv", "edited\n")
    code, out, err = close(cli, closing, "raw")
    rows = {r["path"]: r["in_git"] for r in json.loads((closing / "development/closings/alpha.json").read_text())["files"]}
    assert code == 0 and rows == {"raw/a.csv": True, "raw/b.csv": False, "raw/new.csv": False}, err
    assert "does not hold 2 of these files" in out and "raw/b.csv, raw/new.csv" in out


@pytest.mark.parametrize("how", ["folder", "untracked", "jsonl", "utf-16", "link"])
def test_every_way_a_result_can_name_a_file_counts(cli, closing, home, how):
    if how == "folder":
        write(closing, RESULT, "The data are in `raw/`.\n")
    elif how == "untracked":
        personal_ignore(home, "*.txt")
        write(closing, "notes/result.txt", "see raw/a.csv\n")
    elif how == "jsonl":
        write(closing, "out/results.jsonl", '{"from": "raw/a.csv"}\n')
    elif how == "utf-16":
        (closing / "result-table.csv").write_bytes("raw/a.csv;1\n".encode("utf-16"))
    else:
        (closing / "result.csv").symlink_to("raw/a.csv")
    commit(closing)
    refused(cli, closing, "raw/a.csv", "raw/b.csv", why="raw/a.csv: ")


def test_a_result_that_names_only_a_folder_that_stays_is_a_note(cli, closing):
    write(closing, RESULT, "The data are in `raw/`.\n")
    write(closing, "figures/result.png", "\0\1\2")
    commit(closing)
    code, out, err = close(cli, closing, "raw/a.csv")
    assert code == 0 and f"{RESULT} (raw/)" in out and "not fully searched: figures/result.png" in out, err


def test_an_earlier_list_stays(cli, closing):
    assert close(cli, closing, "raw/a.csv")[0] == 0
    code, _, err = close(cli, closing, "development/closings")
    assert code == 65 and "an earlier deletion list" in err


def _private(source, term):
    with open(source / "steward.toml", "a") as f:
        f.write('\n[privacy]\ndenylist_file = "development/private.txt"\n')
    write(source, "development/private.txt", term + "\n")


def test_private_terms_of_the_source_do_not_reach_the_record(cli, source, target):
    _private(source, "SecretPartner")
    write(source, f"{STUDY}/to-SecretPartner.md", "x\n")
    commit(source)
    code, out, err = record(cli, target, source)
    assert code == 65 and "private term of the source" in err and "SecretPartner" not in err + out
    assert not (target / "development/imports/alpha.json").exists()
    (source / "development/private.txt").unlink()
    code, _, err = record(cli, target, source)
    assert code == 65 and "cannot be read" in err


def test_frozen_files_outside_the_study_are_counted_not_named(cli, source, target):
    write(source, "letters/to-partner.md", "x\n")
    commit(source)
    assert cli("freeze", "wide", "--repo", source, "--files", "letters/to-partner.md", f"{STUDY}/run.py")[0] == 0
    commit(source)
    copy(source, target, STUDY)
    code, _, err = record(cli, target, source)
    text = (target / "development/imports/alpha.json").read_text()
    assert code == 0 and "letters" not in text, err
    wide = next(f for f in json.loads(text)["freezes"] if f["name"] == "wide")
    assert wide["elsewhere"] == 1 and list(wide["files"]) == [f"{STUDY}/run.py"]
    commit(target)
    assert "1 not imported" in check(cli, target)[1]


def test_history_that_the_commit_does_not_hold_is_said(cli, source, target):
    with open(source / "development/runs.jsonl", "a") as f:
        f.write("{}\n")
    code, _, err = record(cli, target, source)
    assert code == 65 and "development/runs.jsonl" in err
    git(source, "checkout", "-q", "--", "development/runs.jsonl")
    write(source, ".gitignore", ".steward/\n/development/runs.jsonl\n")
    git(source, "rm", "-q", "--cached", "development/runs.jsonl")
    commit(source)
    code, out, err = record(cli, target, source)
    assert code == 0 and "development/runs.jsonl is in its folder but not in this commit" in out, err


def test_the_guide_is_linked_and_says_what_is_deferred():
    top = Path(__file__).resolve().parents[1]
    assert "guides/move-or-close-a-study.md" in (top / "mkdocs.yml").read_text()
    text = (top / "docs/guides/move-or-close-a-study.md").read_text()
    assert "```mermaid" in text and "Not built yet" in text
    for command in sm.COMMANDS:
        assert f"steward study {command}" in text
