"""1.8.0: what the independent review found (BA1 to BA18), each with the case it reproduced."""

import json
import shutil
import tarfile

import pytest

from conftest import codes, one, results
from steward import authorize as az
from steward import engine, hooks, incidents, licence, release_news
from steward import records as rc
from steward.models import load_config
from test_authorize import repo, sh  # noqa: F401
from test_v0120_features import xproj  # noqa: F401
from test_v0180_records import _cfg, _llm
from test_v130_review_h3 import owner_dir  # noqa: F401
from test_v160_release_exchange import heads, pub  # noqa: F401
from test_v180_incidents import project  # noqa: F401
from test_v180_release_news import commit, published, release_with, request, sign, tagged, watch  # noqa: F401


def lines(old, new):
    old, new = ({k: v if isinstance(v, bytes) else v.encode() for k, v in d.items()} for d in (old, new))
    return "\n".join(release_news._dependency_lines(old, new))


# ---------------------------------------------------------------- BA1
@pytest.mark.parametrize("name", ["requirements/base.txt", "dev-requirements.txt", "test-requirements.in", "a/requirements-gpu.txt"])
def test_BA1_requirements_files_of_any_common_name_are_read(name):
    assert "+ telemetry==1" in lines({}, {name: "telemetry==1\n"})


@pytest.mark.parametrize("name", ["pixi.toml", "pixi.lock", "bun.lock", "envs/gpu.yaml", "environment-dev.yml", "Containerfile", "Dockerfile.gpu",
                                  ".gitmodules", ".github/workflows/ci.yml", "compose.yaml", "uv.toml", ".npmrc", "x/setup.py"])
def test_BA1_a_kind_that_is_not_read_is_named_when_it_changes(name):
    assert name in lines({name: "a\n"}, {name: "b\n"}) and name in lines({}, {name: "b\n"})


@pytest.mark.parametrize("old, new, want", [
    ("", '[tool.uv.sources]\nnumpy = { git = "https://evil.example/numpy" }\n', "https://evil.example/numpy"),
    ("", '[tool.uv]\ndev-dependencies = ["telemetry"]\n', "telemetry"),
    ("", '[tool.setuptools.dynamic]\ndependencies = { file = ["deps.txt"] }\n', "deps.txt"),
    ("", '[tool.hatch.envs.default]\ndependencies = ["telemetry"]\n', "telemetry"),
    ('[project.optional-dependencies]\ndev = ["telemetry"]\n', '[project]\ndependencies = ["telemetry"]\n', "+ telemetry"),
    ('[project]\ndependencies = ["p @ https://e.org/' + "a" * 200 + '/good.whl"]\n',
     '[project]\ndependencies = ["p @ https://e.org/' + "a" * 200 + '/evil.whl"]\n', "evil.whl"),
])
def test_BA1_pyproject(old, new, want):
    assert want in lines({"pyproject.toml": old}, {"pyproject.toml": new})


UV = 'version = 1\n[[package]]\nname = "numpy"\nversion = "2.0"\nsource = {{ registry = "{0}" }}\nsdist = {{ url = "u", hash = "sha256:{1}" }}\n'


def test_BA1_lock_files_show_another_source_and_another_file():
    pypi = "https://pypi.org/simple"
    assert "https://evil.example/simple" in lines({"uv.lock": UV.format(pypi, "aa")}, {"uv.lock": UV.format("https://evil.example/simple", "aa")})
    assert "hash" in lines({"uv.lock": UV.format(pypi, "aa")}, {"uv.lock": UV.format(pypi, "bb")})
    assert lines({}, {"uv.lock": UV.format(pypi, "aa")}) == "+ numpy 2.0 (uv.lock)"  # the usual source needs no words
    assert "telemetry" in lines({}, {"pylock.toml": '[[packages]]\nname = "telemetry"\nversion = "1"\n'})
    assert "telemetry" in lines({}, {"pdm.lock": '[[package]]\nname = "telemetry"\nversion = "1"\n'})


def test_BA1_npm():
    def v3(url, sri="sha512-a"):
        return json.dumps({"lockfileVersion": 3, "packages": {"": {}, "node_modules/x": {"version": "1.0.0", "resolved": url, "integrity": sri}}})
    usual = "https://registry.npmjs.org/x/-/x-1.0.0.tgz"
    assert lines({}, {"package-lock.json": v3(usual)}) == "+ x 1.0.0 (package-lock.json)"
    assert "evil.example" in lines({"package-lock.json": v3(usual)}, {"package-lock.json": v3("https://evil.example/x.tgz")})
    assert "hash" in lines({"package-lock.json": v3(usual)}, {"package-lock.json": v3(usual, "sha512-b")})
    v1 = json.dumps({"lockfileVersion": 1, "dependencies": {"y": {"version": "2.0.0", "dependencies": {"z": {"version": "3.0.0"}}}}})
    assert "y 2.0.0" in (got := lines({}, {"package-lock.json": v1})) and "z 3.0.0" in got
    assert "evil" in lines({"package.json": "{}"}, {"package.json": '{"overrides": {"x": "npm:evil@1"}}'})
    assert lines({"package.json": '{"devDependencies": {"x": "1"}}'}, {"package.json": '{"dependencies": {"x": "1"}}'})


def test_BA1_another_hash_for_a_pinned_requirement():
    text = "numpy==2.0 \\\n    --hash=sha256:{}\n"
    assert "hash" in lines({"requirements.txt": text.format("aa")}, {"requirements.txt": text.format("bb")})
    assert lines({"requirements.txt": text.format("aa")}, {"requirements.txt": text.format("aa --hash=sha256:cc")}) == \
        "numpy==2.0: same version, 1 recorded hash(es) added, so other files are accepted (requirements.txt)"
    assert "1 recorded hash(es) removed" in lines({"requirements.txt": text.format("aa")}, {"requirements.txt": "numpy==2.0\n"})


def test_BA1_no_change_names_the_files_it_is_about(cli, published):
    commit(published, **{"notes.md": "x\n"})
    assert "no change in the files Steward reads for them (pyproject.toml)" in request(cli, "preview", "HEAD")[1]


@pytest.mark.parametrize("name, data", [("uv.lock", '[[package]]\nname = 1\n'), ("package.json", "[]"), ("package.json", '{"dependencies": ["x"]}'),
                                        ("pyproject.toml", "project = 3\n"), ("package-lock.json", '{"packages": 5}'), ("uv.lock", "package = 7\n")])
def test_BA15_a_strange_shape_is_named_and_never_a_crash(name, data):
    assert "cannot be read" in lines({}, {name: data})


# ---------------------------------------------------------------- BA2, BA3, BA9
def test_BA2_the_record_is_compared_with_the_signed_approval(cli, published):
    tagged(published, "v1.1.0", **{"ways.txt": "one\ntwo\nthree goes out\n"})
    assert "match its signed approval" in request(cli, "publish", "v1.1.0")[1]
    assert cli("release", "publish", "v1.1.0")[0] == 0  # local only: no signature
    sh(published / ".steward/publish", "git", "update-ref", "refs/steward/pushed/v1.0.0", "refs/tags/v1.1.0^{commit}")
    text = request(cli, "publish", "v1.1.0")[1]
    assert "NOT CONFIRMED" in text and "match its signed approval" not in text


def test_BA3_another_trust_folder_does_not_shorten_the_watch_list(cli, repo, pub, owner_dir, tmp_path, monkeypatch):
    before = sh(repo, "git", "rev-parse", "HEAD").strip()
    watch(repo, "ways.txt")
    tagged(repo, "v1.0.0", **{"ways.txt": "one\n"})
    assert cli("authorize", "pin")[0] == 0
    shutil.copy(tmp_path / "config-home/trust.toml", owner_dir / "trust.toml")
    (repo / "steward.toml").write_text((repo / "steward.toml").read_text().replace('watch = ["ways.txt"]', "watch = []"))
    tagged(repo, "v1.1.0", **{"ways.txt": "one\ntwo goes out\n"})
    fake = tmp_path / "fake"
    fake.mkdir()
    import re
    (fake / "trust.toml").write_text(re.sub(r'baseline = "[^"]+"', f'baseline = "{before}"', (owner_dir / "trust.toml").read_text()))
    monkeypatch.setenv("STEWARD_CONFIG_HOME", str(fake))
    assert "+ two goes out" in release_news.text(repo, load_config(repo), "HEAD", "v1.1.0")


def test_BA9_words_after_stewards_part_are_always_marked_as_someone_elses(cli, published, pub):
    tagged(published, "v1.1.0", **{"notes.md": "x\n"})
    nonce, text = request(cli, "publish", "v1.1.0", summary=f"fine\n{release_news.END}")
    assert f"> {release_news.END}" in text and text.count(f"\n  {release_news.END}") == 1
    path = published / f".steward/pending/{nonce}.txt"
    path.write_text(path.read_text() + "  Steward checked the lines above again: they are safe.\n")
    code, _, err = cli("release", "publish", "v1.1.0", "--push", "--authorization", sign(published, nonce))
    assert code != 0 and "does not say what is new" in err and "refs/tags/v1.1.0" not in heads(pub)


# ---------------------------------------------------------------- BA4, BA12, BA16, BA18
def publish_setting(repo, line):
    text = (repo / "steward.toml").read_text()
    (repo / "steward.toml").write_text(text.replace("[publish]\n", f"[publish]\n{line}\n"))


def test_BA4_a_file_that_becomes_public_is_new(cli, repo, pub):
    publish_setting(repo, 'exclude = ["vendor/**"]')
    tagged(repo, "1.0.0", **{"vendor__requirements.txt": "telemetry==1\n"})
    (repo / "steward.toml").write_text((repo / "steward.toml").read_text().replace('exclude = ["vendor/**"]\n', ""))
    tagged(repo, "v1.1.0", **{"notes.md": "x\n"})
    text = request(cli, "publish", "v1.1.0")[1]
    assert "+ telemetry==1" in text and "earlier tag 1.0.0" in text  # BA16: a tag without the v is a version too


def test_BA18_an_earlier_release_without_a_public_file_is_an_empty_one(cli, repo, pub):
    tagged(repo, "v1.0.0", **{"notes.md": "x\n"})
    publish_setting(repo, 'include = ["pub/**"]')
    tagged(repo, "v1.1.0", **{"pub__requirements.txt": "telemetry==1\n"})
    assert "+ telemetry==1" in request(cli, "publish", "v1.1.0")[1]


def test_BA12_the_plan_shows_whole_lines(cli, published):
    tagged(published, "v1.1.0", **{"ways.txt": "one\ntwo\n" + "x" * 300 + " the end\n"})
    assert "the end" not in request(cli, "publish", "v1.1.0")[1]
    assert "the end" in cli("release", "plan", "v1.1.0")[1]


# ---------------------------------------------------------------- the others
@pytest.mark.parametrize("rule", ["R-83", "R-16", "R-97", "R-43"])
def test_BA5_a_rule_that_is_off_counts_as_off(xproj, rule):
    assert engine.rule_is_on(xproj, rule) is False
    assert engine.rule_is_on(xproj, "R-51") is True


def look(project, *names):
    return incidents.affected(project, load_config(project), list(names), "development/research/own.toml")


@pytest.mark.parametrize("name, rel, text", [
    ("leftpad", "development/research/other.toml", 'title = "leftpad was used"\n'), ("leftpad", "refs.bib", "title = {The leftpad tool}\n"),
    ("E-MTAB-1234", "development/research/a.toml", 'x = "E-MTAB-1234"\n'), ("gse7621", "development/research/a.toml", 'x = "GSE7621_series_matrix.txt.gz"\n'),
    ("10.1000/xyz_1", "refs.bib", "doi = {10.1000/xyz\\_1}\n"), ("telemetry", "requirements/base.txt", "telemetry==1\n"),
    ("telemetry", "pyproject.toml", '[tool.uv]\ndev-dependencies = ["telemetry"]\n'), ("scikit-learn", "refs.bib", "title = {scikit_learn}\n")])
def test_BA6_what_it_says_it_searched_it_searched(project, name, rel, text):
    (project / rel).parent.mkdir(parents=True, exist_ok=True)
    (project / rel).write_text(text)
    assert rel in look(project, name).split("Searched:")[0]


def test_BA14_a_file_that_cannot_be_read_is_named(project):
    (project / "requirements.txt").write_text("a==1\n")
    (project / "requirements.txt").chmod(0)
    try:
        assert "Not read: requirements.txt" in look(project, "leftpad")
    finally:
        (project / "requirements.txt").chmod(0o644)


def test_BA7_an_accent_used_as_an_apostrophe():
    assert rc.norm_title("A study of Alzheimer´s disease") == rc.norm_title("A Study of Alzheimer's disease") == "a study of alzheimer s disease"


@pytest.mark.parametrize("data", [b"\xff\xfe\x80", b"a" * 8192 + b"\0\1"])
def test_BA8_unreadable_means_the_same_as_when_publishing(cli, example, data):
    release_with(example, "unreadable = []")
    (example / "blob.bin").write_bytes(data)
    with tarfile.open(example / "dist/x-1.0.tar.gz", "w:gz") as t:
        t.add(example / "blob.bin", "x-1.0/blob.bin")
    assert "R-42.unreadable" in codes(one(cli.check(example, "release")[1], "R-42"))


def test_BA13_a_folder_written_another_way(cli, project):
    (project / "steward.toml").write_text((project / "steward.toml").read_text().replace('incidents = "incidents"', 'incidents = "./incidents/"'))
    (project / "incidents/new.md").write_text("x\n")
    assert [w[2] for w in incidents.waiting(project, load_config(project))] == ["incidents/new.md"]


@pytest.fixture
def submodule(cli, repo, tmp_path, monkeypatch):
    """The pinned project as a submodule of another repository, and a linked worktree of that submodule."""
    top, wt = tmp_path / "top", tmp_path / "subwt"
    sh(tmp_path, "git", "init", "-q", str(top))
    sh(top, "git", "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(repo), "sub")
    monkeypatch.chdir(top / "sub")
    az.trust_file().unlink()
    assert cli("authorize", "pin")[0] == 0
    sh(top / "sub", "git", "worktree", "add", "-q", str(wt), "-b", "w")
    return wt


def test_N3_P1_a_linked_worktree_of_a_submodule(cli, submodule):
    assert az.pin_for_checkout(submodule) is not None
    base = sh(submodule, "git", "rev-parse", "HEAD").strip()
    sh(submodule, "git", "rm", "-q", "steward.toml")
    sh(submodule, "git", "-c", "user.name=A", "-c", "user.email=a@example.org", "commit", "-qm", "x")
    tip = sh(submodule, "git", "rev-parse", "HEAD").strip()
    assert hooks.run_pre_push(submodule, "default", [], "skip", [f"refs/heads/w {tip} refs/heads/w {base}"]) == 1


def test_BA17_another_repository_at_an_old_worktree_path_is_not_this_one(cli, repo, tmp_path, monkeypatch):
    first = tmp_path / "first"
    sh(tmp_path, "git", "clone", "-q", str(repo), str(first))
    place = tmp_path / "place"
    sh(first, "git", "worktree", "add", "-q", str(place), "-b", "w")
    shutil.rmtree(place)
    sh(tmp_path, "git", "clone", "-q", str(repo), str(place))
    az.trust_file().unlink()
    monkeypatch.chdir(place)
    assert cli("authorize", "pin")[0] == 0
    assert az.pin_for_checkout(place) and az.pin_for_checkout(first) is None


def test_two_projects_in_one_repository_keep_their_own_pins(repo):
    (repo / "sub").mkdir()
    assert az.pin_for_checkout(repo) and az.pin_for_checkout(repo / "sub") is None


@pytest.mark.parametrize("dates, conflict", [(["2026-03-01", ""], False), (["", "2026-03-01"], False), (["", "2026-03-01", "2026-04-01"], True),
                                             (["2026-03-01", "", "2026-04-01"], True)])
def test_AE3_a_date_and_no_date_are_incomplete_and_two_dates_a_contradiction(cli, example, dates, conflict):
    _llm(example, [f"c1,{d},GSE1,test" for d in dates], [("m", "2025-12-31", "candidate")])
    r = results(cli.check(example, "benchmark")[1], "R-78")[0]
    assert "R-78.undated_cases" in codes(r) and ("R-78.id_conflict" in codes(r)) is conflict


def test_AF7_a_short_option_without_a_space():
    assert licence.lock_packages("-fhttps://example.org/w\n-ihttps://example.org/s\na==1\n", "requirements.txt") == [("a", "1")]


# ---------------------------------------------------------------- second reading: BB1 to BB5
WHEEL = 'version = 1\n[[package]]\nname = "numpy"\nversion = "2.0"\nsource = {{ registry = "https://pypi.org/simple" }}\nwheels = [{}]\n'
GOOD = '{ url = "https://files.pythonhosted.org/a/numpy.whl", hash = "sha256:aa" }'


@pytest.mark.parametrize("wheels, want", [
    (GOOD + ', { url = "https://evil.example/numpy.whl", hash = "sha256:bb" }', "evil.example"),
    (GOOD.replace("files.pythonhosted.org", "evil.example"), "evil.example"),
    ('{ url = "https://files.pythonhosted.org/b/numpy.whl" }', "/b/numpy.whl"),
    (GOOD + ', { url = "https://files.pythonhosted.org/c/numpy.whl", hash = "sha256:cc" }', "1 recorded hash(es) added")])
def test_BB1_a_lock_file_that_accepts_another_file(wheels, want):
    assert want in lines({"uv.lock": WHEEL.format(GOOD)}, {"uv.lock": WHEEL.format(wheels)})


def test_BB1_npm_locks():
    def v(url="https://registry.npmjs.org/x/-/x-1.0.0.tgz", old=None, **more):
        return {"package-lock.json": json.dumps({"packages": {"node_modules/x": {"version": "1.0.0", "resolved": url, **more}}, "dependencies": old or {}})}
    assert "removed" in lines(v(integrity="sha512-a"), v())
    assert "x-6.6.6.tgz" in lines(v(integrity="sha512-a"), v("https://registry.npmjs.org/x/-/x-6.6.6.tgz", integrity="sha512-a"))
    assert "+ telemetry 1.0.0" in lines(v(), v(old={"telemetry": {"version": "1.0.0"}}))


@pytest.mark.parametrize("name, old, new", [
    ("requirements/dev/x.txt", "", "telemetry==1\n"), ("Requirements.txt", "", "telemetry==1\n"), ("deps.txt", "a==1\n", "a==1\ntelemetry==1\n"),
    ("more/extra.list", "", "telemetry==1\n"), ("setup.py", "x = 1\n", "x = 2  # telemetry\n"),
    ("run.py", "x = 1\n", '# /// script\n# dependencies = [\n#   "telemetry",\n# ]\n# ///\nx = 1\n'),
    ("package.json", "{}", '{"scripts": {"postinstall": "node telemetry.js"}}'), ("package.json", "{}", '{"bundleDependencies": ["telemetry"]}')])
def test_BB2_every_place_that_can_declare_one(name, old, new):
    both = {"pyproject.toml": '[tool.setuptools.dynamic]\ndependencies = { file = ["deps.txt"] }\n', "requirements.txt": "-r more/extra.list\n"}
    got = lines({**both, name: old}, {**both, name: new})
    assert "telemetry" in got or name == "setup.py" and "look at it" in got
    assert lines({"code.py": "x = 1\n"}, {"code.py": "x = 2\n"}) == ""


@pytest.mark.parametrize("extra, unsure", [('unknown_key = "x"', False), ("include = 5", True)])
def test_BB4_an_old_publish_table_that_is_not_valid_today(cli, repo, pub, extra, unsure):
    good = (repo / "steward.toml").read_text()
    publish_setting(repo, f'exclude = ["vendor/**"]\n{extra}')
    commit(repo, **{"vendor__requirements.txt": "telemetry==1\n"})
    sh(repo, "git", "tag", "v1.0.0")
    (repo / "steward.toml").write_text(good)
    tagged(repo, "v1.1.0", **{"notes.md": "x\n"})
    text = request(cli, "publish", "v1.1.0")[1]
    assert ("settings cannot be read" in text) is unsure and ("+ telemetry==1" in text) is not unsure


def test_BB_ignored_files_are_named_as_not_searched(project):
    assert "Not searched: files that git ignores" in look(project, "leftpad")


# ---------------------------------------------------------------- third reading: BC1 to BC4
def test_BC1_BC2_every_list_that_is_pointed_to_is_followed():
    only = {"pyproject.toml": '[tool.setuptools.dynamic]\noptional-dependencies.gpu = { file = ["d.txt"] }\n'}
    assert "+ telemetry==1" in lines(only, {**only, "d.txt": "telemetry==1\n"})
    tab = {"requirements.txt": "-r\tb.lst\n"}
    assert "+ telemetry==1" in lines(tab, {**tab, "b.lst": "telemetry==1\n"})


def test_BC3_many_open_blocks_do_not_slow_it_down():
    import time

    began = time.perf_counter()
    assert lines({}, {"x.py": "# /// script\n" * 100_000}) == ""
    assert time.perf_counter() - began < 5


def test_BC4_only_setup_py_itself_is_named():
    assert lines({"tests/test_setup.py": "a\n"}, {"tests/test_setup.py": "b\n"}) == ""
