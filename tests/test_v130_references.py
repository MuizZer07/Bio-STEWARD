"""1.3, H1 and H2: shared reference snapshots (DESIGN_reference_snapshots, slices A and B; consumer request Verify
1-4 as V1-V4). Two temporary consumer projects and a temporary registry; the store is always a temporary folder."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import zipfile

import pytest

from conftest import codes, results

git_needed = pytest.mark.skipif(not shutil.which("git"), reason="needs git")

OLD, NEW = "pathways-2026-05", "pathways-2026-11"
OLD_FILES = {"gene_sets.gmt": "SET_A\tdesc\tG1\tG2\nSET_B\tdesc\tG3\n", "README.txt": "pathways, May release\n"}
NEW_FILES = {"gene_sets.gmt": "SET_A\tdesc\tG1\tG2\tG9\nSET_C\tdesc\tG4\n", "README.txt": "pathways, November release\n"}


def sh(cwd, *a):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _project(cli, path, code, extra=""):
    path.mkdir()
    sh(path, "git", "init", "-q", "-b", "main")
    sh(path, "git", "config", "user.name", "T")
    sh(path, "git", "config", "user.email", "t@example.org")
    cli("init", "--repo", path)
    with open(path / "steward.toml", "a") as f:
        f.write(f'\n[exchange]\ncode = "{code}"\n{extra}')
    code_, _, err = cli("exchange", "init", "--repo", path)
    assert code_ == 0, err
    sh(path, "git", "add", "-A")
    sh(path, "git", "commit", "-qm", "init")
    return path


def _folder(base, files):
    base.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (base / name).write_text(text)
    return base


def _snapshot(cli, reg, src, sid, store, *extra):
    code, out, err = cli("references", "snapshot", src, "--id", sid, "--reference", "pathways", "--store", store,
                         "--source", "pathway database", "--licence", "CC-BY-4.0", *extra, "--repo", reg)
    assert code == 0, err
    return out


def _pin(cli, proj, reg, sid, role_dir, files, uses=None, paths=None, frozen=None):
    """Copy the record from the registry, put the files in the role's folder and write [references]."""
    code, _, err = cli("references", "pin", sid, "--from", reg / f"references/{sid}.toml", "--repo", proj)
    assert code == 0, err
    if files is not None:
        _folder(proj / role_dir, files)
    _references(proj, uses or f'{{ pathways = "{sid}" }}', paths or f'{{ pathways = "{role_dir}" }}', frozen)


def _references(proj, uses, paths, frozen=None):
    toml = (proj / "steward.toml").read_text()
    toml = toml.split("\n[references]\n")[0]
    toml += f"\n[references]\nuses = {uses}\npaths = {paths}\n" + (f"frozen = {frozen}\n" if frozen else "")
    (proj / "steward.toml").write_text(toml)


def _flip(p):
    data = bytearray(p.read_bytes())
    data[0] ^= 0x01
    p.write_bytes(bytes(data))


@pytest.fixture
def world(cli, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    store = tmp_path / "store"
    reg = _project(cli, tmp_path / "reg", "REG")
    src = _folder(tmp_path / "fetched-may", OLD_FILES)
    _snapshot(cli, reg, src, OLD, store, "--redistribute", "yes")
    a = _project(cli, tmp_path / "proj-a", "PRA")
    b = _project(cli, tmp_path / "proj-b", "PRB")
    return {"tmp": tmp_path, "store": store, "reg": reg, "a": a, "b": b}


# ---------------------------------------------------------------- the record and the store
def test_references_snapshot_writes_record_and_store_and_refuses_reuse(cli, world):
    from steward import references as rf

    reg, store = world["reg"], world["store"]
    snap, errors = rf.parse((reg / f"references/{OLD}.toml").read_bytes())
    assert snap is not None and not errors and snap.computed_id() == snap.content_id
    assert snap.location[0].kind == "path" and len(snap.file) == 2
    for f in snap.file:
        assert rf.store_file(snap.location[0].where, f.sha256).is_file()
    # the store answer is recorded: a second snapshot needs no --store
    src = _folder(world["tmp"] / "fetched-nov", NEW_FILES)
    code, out, err = cli("references", "snapshot", src, "--id", NEW, "--reference", "pathways", "--repo", reg)
    assert code == 0, err
    # an existing ID with other bytes is refused; the same bytes under a new ID are named
    code, _, err = cli("references", "snapshot", src, "--id", OLD, "--reference", "pathways", "--repo", reg)
    assert code == 1 and "another content ID" in err
    code, out, _ = cli("references", "snapshot", src, "--id", "pathways-copy", "--reference", "pathways", "--repo", reg)
    assert code == 0 and f"same content as: {NEW}" in out
    code, out, _ = cli("references", "verify", OLD, "--repo", reg)
    assert code == 0 and "verified" in out
    (rf.store_file(str(store), snap.file[0].sha256)).write_text("damaged\n")
    code, out, _ = cli("references", "verify", OLD, "--repo", reg)
    assert code == 1 and "does not match" in out


def test_references_snapshot_needs_a_store_off_a_terminal_and_outside_the_project(cli, world, monkeypatch):
    other = _project(cli, world["tmp"] / "other-reg", "ORG")
    src = world["tmp"] / "fetched-may"
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    code, _, err = cli("references", "snapshot", src, "--id", OLD, "--reference", "pathways", "--repo", other)
    assert code != 0 and "--store" in err and not (other / f"references/{OLD}.toml").exists()
    code, _, err = cli("references", "snapshot", src, "--id", OLD, "--reference", "pathways", "--store",
                       other / "store", "--repo", other)
    assert code != 0 and "outside the project" in err


# ---------------------------------------------------------------- V1
def test_references_one_byte_changed_fails_only_that_project(cli, world):
    reg, a, b = world["reg"], world["a"], world["b"]
    _pin(cli, a, reg, OLD, "data/ref/pathways", OLD_FILES)
    _pin(cli, b, reg, OLD, "data/ref/pathways", OLD_FILES)
    for proj in (a, b):
        _, rep = cli.check(proj, "references")
        r = results(rep, "R-92")
        assert [x["status"] for x in r] == ["PASS"], r
        assert OLD in r[0]["reason"]
    target = a / "data/ref/pathways/gene_sets.gmt"
    recorded = __import__("hashlib").sha256(target.read_bytes()).hexdigest()
    _flip(target)
    _, rep = cli.check(a, "references")
    r = results(rep, "R-92")[0]
    assert r["status"] == "FAIL"
    d = next(x for x in r["details"] if x["code"] == "R-92.mismatch")
    assert d["file"] == "gene_sets.gmt" and d["recorded"] == recorded and d["actual"] != recorded
    assert d["value"] == OLD
    _, rep = cli.check(b, "references")
    assert results(rep, "R-92")[0]["status"] == "PASS"


def test_references_missing_and_extra_files_and_tampered_record(cli, world):
    reg, a = world["reg"], world["a"]
    _pin(cli, a, reg, OLD, "data/ref/pathways", OLD_FILES)
    (a / "data/ref/pathways/README.txt").unlink()
    _, rep = cli.check(a, "references")
    r = results(rep, "R-92")[0]
    assert r["status"] == "INCOMPLETE" and "R-92.missing" in codes(r)
    (a / "data/ref/pathways/README.txt").write_text(OLD_FILES["README.txt"])
    (a / "data/ref/pathways/stray.gmt").write_text("SET_Z\n")
    (a / "data/ref/pathways/.DS_Store").write_text("x")  # OS metadata is not a stray file
    _, rep = cli.check(a, "references")
    r = results(rep, "R-92")[0]
    assert r["status"] == "FAIL" and [d["file"] for d in r["details"] if d["code"] == "R-92.extra"] == ["stray.gmt"]
    (a / "data/ref/pathways/stray.gmt").unlink()
    rec = a / f"development/references/{OLD}.toml"
    rec.write_text(rec.read_text().replace("bytes = ", "bytes = 1", 1))
    _, rep = cli.check(a, "references")
    r = results(rep, "R-92")[0]
    assert r["status"] == "FAIL" and "R-92.content_id" in codes(r)
    rec.unlink()
    _, rep = cli.check(a, "references")
    assert "R-92.record_missing" in codes(results(rep, "R-92")[0])


def test_references_config_errors(cli, world):
    a = world["a"]
    _references(a, f'{{ pathways = "{OLD}" }}', "{}")
    _, rep = cli.check(a, "config")
    assert results(rep, "R-01")[0]["status"] == "FAIL"
    _references(a, f'{{ pathways = "{OLD}" }}', '{ pathways = "data/ref" }', '["pathways.previous"]')
    _, rep = cli.check(a, "config")
    assert results(rep, "R-01")[0]["status"] == "FAIL"


def test_references_not_applicable_without_a_pin(cli, world):
    _, rep = cli.check(world["a"], "references")
    assert {r["status"] for r in results(rep, "R-92") + results(rep, "R-93")} == {"NOT_APPLICABLE"}


# ---------------------------------------------------------------- V2 (record part)
def test_references_superseded_record_reports_behind(cli, world):
    reg, a = world["reg"], world["a"]
    _pin(cli, a, reg, OLD, "data/ref/pathways", OLD_FILES)
    _, rep = cli.check(a, "references")
    assert results(rep, "R-93")[0]["status"] == "PASS"
    _snapshot(cli, reg, _folder(world["tmp"] / "fetched-nov", NEW_FILES), NEW, world["store"], "--redistribute", "yes")
    code, out, err = cli("references", "supersede", OLD, NEW, "--repo", reg)
    assert code == 0 and f"{OLD}: superseded by {NEW}" in out, err
    assert "no notice filed" in out  # the registry declares no consumers here
    # the project takes the registry's updated record copy (same content ID, superseded_by now set)
    code, _, err = cli("references", "pin", OLD, "--from", reg / f"references/{OLD}.toml", "--repo", a)
    assert code == 0, err
    _, rep = cli.check(a, "references")
    r = results(rep, "R-93")[0]
    assert r["status"] == "INCOMPLETE" and f"pinned to {OLD}, superseded by {NEW}" in r["reason"]
    assert results(rep, "R-92")[0]["status"] == "PASS"  # behind is not a byte mismatch
    default = next(g for g in rep["verdict"]["gates"] if g["name"] == "default")
    assert "R-93" not in json.dumps(default.get("blocking", []))  # advisory unless a gate requires it
    shutil.rmtree(a / "data/ref/pathways")
    _pin(cli, a, reg, NEW, "data/ref/pathways", NEW_FILES)
    _, rep = cli.check(a, "references")
    assert results(rep, "R-93")[0]["status"] == "PASS" and results(rep, "R-92")[0]["status"] == "PASS"
    code, out, _ = cli("references", "status", "--repo", reg)
    assert code == 0 and f"superseded by {NEW}" in out


# ---------------------------------------------------------------- V3
def test_references_two_roles_each_checked(cli, world):
    reg, a = world["reg"], world["a"]
    _snapshot(cli, reg, _folder(world["tmp"] / "fetched-nov", NEW_FILES), NEW, world["store"], "--redistribute", "yes")
    cli("references", "pin", OLD, "--from", reg / f"references/{OLD}.toml", "--repo", a)
    cli("references", "pin", NEW, "--from", reg / f"references/{NEW}.toml", "--repo", a)
    _folder(a / "data/ref/pw-current", NEW_FILES)
    _folder(a / "data/ref/pw-previous", OLD_FILES)
    uses = f'{{ pathways = {{ current = "{NEW}", previous = "{OLD}" }} }}'
    paths = '{ "pathways.current" = "data/ref/pw-current", "pathways.previous" = "data/ref/pw-previous" }'
    _references(a, uses, paths)
    _, rep = cli.check(a, "references")
    r92 = {r["subject"]: r for r in results(rep, "R-92")}
    assert {s: r["status"] for s, r in r92.items()} == {"data/ref/pw-current": "PASS", "data/ref/pw-previous": "PASS"}
    _flip(a / "data/ref/pw-previous/README.txt")
    _, rep = cli.check(a, "references")
    r92 = {r["subject"]: r for r in results(rep, "R-92")}
    assert r92["data/ref/pw-current"]["status"] == "PASS" and r92["data/ref/pw-previous"]["status"] == "FAIL"
    assert "pathways.previous" in r92["data/ref/pw-previous"]["reason"]
    # the previous snapshot is superseded; a frozen role is never behind
    cli("references", "supersede", OLD, NEW, "--repo", reg)
    cli("references", "pin", OLD, "--from", reg / f"references/{OLD}.toml", "--repo", a)
    _, rep = cli.check(a, "references")
    assert "INCOMPLETE" in {r["status"] for r in results(rep, "R-93")}
    _references(a, uses, paths, '["pathways.previous"]')
    _, rep = cli.check(a, "references")
    r93 = results(rep, "R-93")
    assert [r["status"] for r in r93] == ["PASS", "PASS"], r93
    assert any("frozen" in r["reason"] for r in r93)


# ---------------------------------------------------------------- V4
@pytest.mark.parametrize("redistribute", ["no", "unknown"])
def test_release_audit_refuses_non_redistributable_reference(cli, world, redistribute):
    reg, a = world["reg"], world["a"]
    sid = "restricted-2026-11"
    files = {"terms_limited.tsv": "id\tvalue\nA\t1\n" * 50}
    src = _folder(world["tmp"] / f"fetched-{redistribute}", files)
    code, _, err = cli("references", "snapshot", src, "--id", sid, "--reference", "restricted", "--store",
                       world["store"], "--source", "licensed database", "--redistribute", redistribute, "--repo", reg)
    assert code == 0, err
    code, _, err = cli("references", "pin", sid, "--from", reg / f"references/{sid}.toml", "--repo", a)
    assert code == 0, err
    _folder(a / "data/ref/restricted", files)
    _references(a, f'{{ restricted = "{sid}" }}', '{ restricted = "data/ref/restricted" }')
    with open(a / "steward.toml", "a") as f:
        f.write("\n[release]\n")
    dist = a / "dist"
    dist.mkdir()
    payload = files["terms_limited.tsv"].encode()
    (dist / "loose.tsv").write_bytes(payload)
    code, out, err = cli("release", "audit", "--repo", a)
    assert code == 1 and "reference_not_redistributable" in out, (out, err)
    _, rep = cli.check(a, "release")
    assert "R-42.reference_not_redistributable" in codes(results(rep, "R-42")[0])
    (dist / "loose.tsv").unlink()
    with zipfile.ZipFile(dist / "toolpkg-1.0.0-py3-none-any.whl", "w") as z:  # a clean wheel
        z.writestr("toolpkg/__init__.py", "")
    code, out, err = cli("release", "audit", "--repo", a)
    assert code == 0, out + err
    cases = {
        "plain": lambda: (dist / "terms_limited.tsv").write_bytes(payload),
        "renamed": lambda: (dist / "table.dat").write_bytes(payload),
        "zip": lambda: _zip(dist / "data-1.0.0.zip", "data/inside.tsv", payload),
        "wheel": lambda: _zip(dist / "toolpkg-1.0.0-py3-none-any.whl", "toolpkg/data/x.tsv", payload),
    }
    for name, put in cases.items():
        put()
        code, out, err = cli("release", "audit", "--repo", a)
        assert code == 1 and "reference_not_redistributable" in out, (name, out, err)
        assert sid in out and redistribute in out
        _, rep = cli.check(a, "release")
        r42 = results(rep, "R-42")[0]
        assert r42["status"] == "FAIL" and "R-42.reference_not_redistributable" in codes(r42), name
        for p in list(dist.iterdir()):
            if p.name != "toolpkg-1.0.0-py3-none-any.whl":
                p.unlink()
        with zipfile.ZipFile(dist / "toolpkg-1.0.0-py3-none-any.whl", "w") as z:
            z.writestr("toolpkg/__init__.py", "")


def _zip(path, member, data):
    with zipfile.ZipFile(path, "a" if path.exists() else "w") as z:
        z.writestr(member, data)


def test_release_audit_allows_a_redistributable_reference(cli, world):
    reg, a = world["reg"], world["a"]
    _pin(cli, a, reg, OLD, "data/ref/pathways", OLD_FILES)
    with open(a / "steward.toml", "a") as f:
        f.write("\n[release]\n")
    (a / "dist").mkdir()
    _zip(a / "dist/toolpkg-1.0.0-py3-none-any.whl", "toolpkg/gene_sets.gmt", OLD_FILES["gene_sets.gmt"].encode())
    code, out, err = cli("release", "audit", "--repo", a)
    assert code == 0 and "reference_not_redistributable" not in out, out + err


# ---------------------------------------------------------------- slice B: the reference notice
@pytest.fixture
def linked(cli, tmp_path, monkeypatch):
    """A registry with two consumers that pull from it, each pinned to the old snapshot."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    store = tmp_path / "store"
    reg = _project(cli, tmp_path / "reg", "REG", 'consumers = ["PRA", "PRB"]\n'
                   'peers = { PRA = "../proj-a", PRB = "../proj-b" }\n')
    a = _project(cli, tmp_path / "proj-a", "PRA", 'peers = { REG = "../reg" }\n')
    b = _project(cli, tmp_path / "proj-b", "PRB", 'peers = { REG = "../reg" }\n')
    _snapshot(cli, reg, _folder(tmp_path / "fetched-may", OLD_FILES), OLD, store, "--redistribute", "yes")
    _snapshot(cli, reg, _folder(tmp_path / "fetched-nov", NEW_FILES), NEW, store, "--redistribute", "yes")
    for proj in (a, b):
        _pin(cli, proj, reg, OLD, "data/ref/pathways", OLD_FILES)
        sh(proj, "git", "add", "-A")
        sh(proj, "git", "commit", "-qm", "pin")
    code, out, err = cli("references", "supersede", OLD, NEW, "--repo", reg)
    assert code == 0, err
    sh(reg, "git", "add", "-A")
    sh(reg, "git", "commit", "-qm", "supersede")
    return {"tmp": tmp_path, "reg": reg, "a": a, "b": b, "out": out}


def _notice(proj):
    return next(p.stem for p in (proj / "exchange/inbox").glob("REG-REF-*.md"))


@git_needed
def test_references_supersede_files_notice_per_consumer(cli, linked):
    reg, a, b = linked["reg"], linked["a"], linked["b"]
    notices = sorted(p.name for p in (reg / "exchange/outbox").glob("REG-REF-*.md"))
    assert notices == ["REG-REF-001.md", "REG-REF-002.md"], linked["out"]
    heads = [(reg / "exchange/outbox" / n).read_text() for n in notices]
    assert {next(l for l in h.splitlines() if l.startswith("to = ")) for h in heads} == {'to = "PRA"', 'to = "PRB"'}
    for h in heads:
        assert f'snapshot = "{NEW}"' in h and f'supersedes = "{OLD}"' in h and 'content_id = "sha256:' in h
        assert "## Record\n```toml\n" in h
    log = [json.loads(l) for l in (reg / "exchange/log.jsonl").read_text().splitlines()]
    assert {e["item"]: e["state"] for e in log if e.get("item", "").startswith("REG-REF")} == \
        {"REG-REF-001": "filed", "REG-REF-002": "filed"}
    code, out, _ = cli("references", "supersede", OLD, NEW, "--repo", reg)  # again: nothing filed twice
    assert code == 0 and "already filed" in out
    assert len(list((reg / "exchange/outbox").glob("REG-REF-*.md"))) == 2
    for proj in (a, b):
        code, _, err = cli("exchange", "pull", "REG", "--repo", proj)
        assert code == 0, err
        iid = _notice(proj)
        _, rep = cli.check(proj, "references")
        r = results(rep, "R-93")[0]
        assert r["status"] == "INCOMPLETE" and NEW in r["reason"] and iid in json.dumps(r["details"])
        code, out, _ = cli("next", "--repo", proj, "--format", "json")
        doc = json.loads(out)
        row = next(x for x in doc["waiting_on_human"] if x["id"] == iid)
        assert row["kind"] == "exchange" and "references pin" in row["command"]
        code, out, _ = cli("notifications", "--repo", proj, "--format", "json")
        assert any(i["id"] == f"exchange:{iid}" for i in json.loads(out)["items"])
    # older items keep validating: a request filed before this kind existed
    from steward import exchange as xc

    old_item = ('+++\nschema = "steward.exchange/1"\nid = "ABC-REQ-001"\nkind = "request"\nfrom = "ABC"\nto = "XYZ"\n'
                'title = "t"\nfiled = 2026-11-01\n+++\nbody\n')
    assert xc.Item.model_validate(xc.parse(old_item)[0]).kind == "request"
    with pytest.raises(Exception):
        xc.Item.model_validate(xc.parse(old_item.replace("REQ-001", "REF-001").replace('"request"', '"reference"'))[0])


@git_needed
def test_references_adopt_requires_repin_and_r92_pass(cli, linked):
    reg, a = linked["reg"], linked["a"]
    cli("exchange", "pull", "REG", "--repo", a)
    iid = _notice(a)
    code, _, err = cli("exchange", "respond", iid, "adopted", "--note", "re-pinned", "--repo", a)
    assert code != 0 and "does not name" in err
    assert not list((a / "exchange/responses").glob("*.md"))
    # re-pin from the notice itself, but the files are still the old ones: R-92 fails, adoption refused
    code, _, err = cli("references", "pin", NEW, "--from", iid, "--repo", a)
    assert code == 0, err
    _references(a, f'{{ pathways = "{NEW}" }}', '{ pathways = "data/ref/pathways" }')
    code, _, err = cli("exchange", "respond", iid, "adopted", "--note", "re-pinned", "--repo", a)
    assert code != 0 and "R-92" in err
    code, _, err = cli("exchange", "state", iid, "adopted", "--note", "re-pinned", "--repo", a)
    assert code != 0 and "R-92" in err  # the state command has the same gate
    shutil.rmtree(a / "data/ref/pathways")
    _folder(a / "data/ref/pathways", NEW_FILES)
    code, out, err = cli("exchange", "respond", iid, "adopted", "--note", "re-pinned", "--repo", a)
    assert code == 0, err
    log = [json.loads(l) for l in (a / "exchange/log.jsonl").read_text().splitlines()]
    last = [e for e in log if e.get("item") == iid][-1]
    assert last["state"] == "adopted" and last["content_id"].startswith("sha256:")
    _, rep = cli.check(a, "references")
    assert results(rep, "R-93")[0]["status"] == "PASS" and results(rep, "R-92")[0]["status"] == "PASS"
    code, out, _ = cli("next", "--repo", a, "--format", "json")
    assert not any(x["id"] == iid for x in json.loads(out)["waiting_on_human"])


@git_needed
def test_references_decline_clears_behind_with_reason(cli, linked):
    b = linked["b"]
    cli("exchange", "pull", "REG", "--repo", b)
    iid = _notice(b)
    _, rep = cli.check(b, "references")
    assert results(rep, "R-93")[0]["status"] == "INCOMPLETE"
    reason = "the paper is frozen on the old snapshot"
    code, _, err = cli("exchange", "respond", iid, "declined", "--note", reason, "--repo", b)
    assert code == 0, err
    _, rep = cli.check(b, "references")
    r = results(rep, "R-93")[0]
    assert r["status"] == "PASS" and reason in r["reason"] and NEW in r["reason"]
    assert "R-93.declined" in codes(r)
    code, out, _ = cli("next", "--repo", b, "--format", "json")
    assert not any(x["id"] == iid for x in json.loads(out)["waiting_on_human"])


def test_registry_next_tracks_consumers_behind(cli, linked):
    reg = linked['reg']
    code, out, err = cli('next', '--repo', reg, '--format', 'json')
    assert code == 0, err
    rows = __import__('json').loads(out)['waiting_on_agents']
    assert any(row['id'].startswith('REG-REF-') and 'waiting for' in row['title'] for row in rows)
