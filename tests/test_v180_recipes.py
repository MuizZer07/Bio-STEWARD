"""1.8.0 (STW-097): the recipes, their environment and `steward study go`. No network and no package: a stand-in plays the recipe's
Python. The real environment is used only by the last test, where it is installed already."""

import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from conftest import codes, one
from steward import recipes_run as rr
from steward import study_go
from steward import study_paper as sp
from test_v0120_features import gsh, xproj  # noqa: F401

TEXT = "We found 40 genes up and 10 down (p<0.05, fold change>1.5). Defence response was higher."
STAND_IN = '''
import json, sys
job = json.load(open(sys.argv[-2]))
values = []
for run in job["runs"]:
    if "gene_sets" in job["inputs"]:
        values.append({"drug.DEFENCE": "up" if run["weight"] == "1" else "none"})
    else:
        values.append({"drug.up": 20 if run["model"] == "one" else 41, "drug.down": 10})
doc = {"program": "Stand-in " + ("B" if "gene_sets" in job["inputs"] else "A"), "values": values, "control": [0, CONTROL, CONTROL], "notes": ["made up"],
       "tables": {} if "gene_sets" in job["inputs"] else {"drug.csv": [{"gene": "g1", "statistic": 2.0}]}}
json.dump(doc, open(sys.argv[-1], "w"))
'''


def setting(name, main, options=None, quote=None):
    return (f'[[settings]]\nid = "{name}"\ntext = "{name}"\nmain = "{main}"\noptions = {json.dumps(options or [main])}\nstated = {str(bool(quote)).lower()}\n'
            + (f'quote = "{quote}"\n' if quote else ""))


def claim(name, measure, quote, kind, value):
    return (f'[[claims]]\nid = "{name}"\ntext = "{name}"\nmeasure = "{measure}"\nquote = "{quote}"\nwhere = "Results"\nkind = "{kind}"\n'
            + (f'number = "{value}"\nunit = "genes"\n' if kind == "count" else f'direction = "{value}"\n'))


@pytest.fixture
def stand_in(tmp_path, monkeypatch):
    """An environment whose Python runs the stand-in instead of the recipe."""
    env = tmp_path / "env"
    (env / "bin").mkdir(parents=True)
    (tmp_path / "stand_in.py").write_text(STAND_IN.replace("CONTROL", "0"))
    python = env / "bin/python"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{tmp_path / "stand_in.py"}" "$@"\n')
    python.chmod(0o755)
    (env / "steward-recipe.json").write_text("{}")
    monkeypatch.setattr(rr, "environment", lambda recipe: env)
    monkeypatch.setattr(rr, "weak", lambda recipe: None)
    monkeypatch.setenv("PYTHONPATH", str(Path(rr.__file__).parents[1]))
    return tmp_path / "stand_in.py"


@pytest.fixture
def study(cli, xproj, stand_in):
    with open(xproj / "steward.toml", "a") as f:
        f.write('\n[studies]\ndir = "studies"\n')
    (xproj / "paper.txt").write_text(TEXT)
    (xproj / "counts.tsv").write_text("gene\ta\tb\tc\td\ng1\t1\t2\t3\t4\n")
    (xproj / "sets.gmt").write_text("DEFENCE\tx\tg1\n")
    assert cli("study", "from-paper", "s", "--title", "T", "--text", "paper.txt")[0] == 0
    p = xproj / "studies/s/claims.toml"
    sha = {n: hashlib.sha256((xproj / n).read_bytes()).hexdigest() for n in ("counts.tsv", "sets.gmt")}
    head = p.read_text().split("# conclusion")[0]
    p.write_text(head + '[control]\ntext = "x"\nmost = 5\n' + setting("model", "one", ["one", "two"]) + setting("alpha", "0.1", ["0.1", "0.05"]) + setting("filter", "no", ["no", "yes"])
                 + setting("shrink", "no", ["no", "yes"]) + setting("genes-fdr", "0.05", quote="p<0.05") + setting("sets-fdr", "0.05") + setting("fold", "1.5", quote="fold change>1.5")
                 + setting("weight", "1", ["1", "0"]) + setting("min-size", "15") + setting("max-size", "500")
                 + claim("up", "genes:drug.up", "40 genes up", "count", 40) + claim("down", "genes:drug.down", "40 genes up and 10 down", "count", 10)
                 + claim("defence", "sets:drug.DEFENCE", "Defence response was higher", "direction", "up")
                 + f'''[[steps]]
id = "genes"
recipe = "rnaseq-counts"
inputs.table = {{ path = "counts.tsv", sha256 = "{sha['counts.tsv']}" }}
groups.vehicle = ["a", "b"]
groups.treated = ["c", "d"]
comparisons = [{{ id = "drug", case = "treated", control = "vehicle" }}]
[[steps]]
id = "sets"
recipe = "pathways"
inputs.gene_sets = {{ path = "sets.gmt", sha256 = "{sha['sets.gmt']}" }}
lists.drug = "genes:drug.csv"
''')
    return xproj


def fixed(cli):
    code, _, err = cli("study", "plan", "s", "--fix")
    assert code == 0, err


# ---------------------------------------------------------------- the recipes themselves
def test_every_recipe_is_complete():
    assert rr.names() == ["array-two-groups", "pathways", "rnaseq-counts"]
    for name in rr.names():
        r = rr.load(name)
        assert r.id == name and r.cannot and r.licences and r.control and r.control_runs >= 5 and r.download_mb < rr.MOST_MB
        job = json.loads((rr.HOME / name / "example/job.json").read_text())
        assert {s.id for s in r.settings} == {k for run in job["runs"] for k in run} and all(k in {s.id for s in r.settings} for s in r.settings for k in s.only)
        assert len(job["known"]["values"]) == len(job["runs"]) and job["known"]["about"]
        for run in job["runs"]:
            assert all(run[s.id] in s.options for s in r.settings if s.options and s.id in run) and all(s.id in run for s in r.settings if not s.only)
        compile((rr.HOME / name / "recipe.py").read_text(), name, "exec")


def test_lock_files_hold_exact_versions_with_hashes():
    for lock in (rr.HOME / "env").glob("*.lock"):
        packages = [line for line in lock.read_text().splitlines() if line and line[0] not in " #"]
        assert packages and all("==" in line for line in packages) and lock.read_text().count("--hash=sha256:") >= len(packages)
        assert "/Users/" not in lock.read_text() and "/private/" not in lock.read_text()


def test_steward_needs_nothing_new_and_never_imports_a_recipe():
    root = Path(__file__).resolve().parents[1]
    assert [d.split(">")[0].split("[")[0] for d in tomllib.loads((root / "pyproject.toml").read_text())["project"]["dependencies"]] == ["pydantic", "psutil"]
    done = subprocess.run([sys.executable, "-c", "import sys, steward.cli, steward.study_go; print([m for m in ('numpy', 'pandas', 'pydeseq2', 'gseapy') if m in sys.modules])"],
                          capture_output=True, text=True, env={"PYTHONPATH": str(root / "src"), "PATH": "/usr/bin:/bin"})
    assert done.stdout.strip() == "[]", done.stderr


# ---------------------------------------------------------------- the environment
@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    return tmp_path / "cache"


def test_nothing_is_downloaded_without_a_yes(cli, cache, monkeypatch):
    monkeypatch.setattr(rr, "_uv", lambda *a: pytest.fail("a download"))
    code, out, _ = cli("recipes", "install", "rnaseq-counts")
    assert code == 0 and "270 MB on disk" in out and "Nothing was downloaded" in out and not cache.exists()
    assert "not" in cli("recipes", "test", "pathways")[2] + "not" and cli("recipes", "test", "pathways")[0] != 0


def test_an_environment_is_built_from_the_lock_and_removed(cli, cache, monkeypatch):
    asked = []

    def uv(*args):
        asked.append(args)
        if args[0] == "venv":
            (Path(args[-1]) / "bin").mkdir(parents=True)
            (Path(args[-1]) / "bin/python").write_text("")
    monkeypatch.setattr(rr, "_uv", uv)
    assert cli("recipes", "install", "pathways", "--yes")[0] == 0
    assert "--require-hashes" in asked[1] and "--no-config" in asked[1] and ":all:" in asked[1] and asked[1][-1].endswith("expression.lock")
    assert "is installed" in cli("recipes", "list")[1]
    assert cli("recipes", "install", "rnaseq-counts", "--yes")[0] == 0 and len(asked) == 2  # the two share one
    code, out, _ = cli("recipes", "remove", "pathways")
    assert code == 0 and "also used by rnaseq-counts" in out and not rr.is_ready(rr.environment(rr.load("pathways")))
    assert cli("recipes", "remove", "pathways")[0] != 0


def test_a_build_that_stops_leaves_nothing(cli, cache, monkeypatch):
    def uv(*args):
        if args[0] == "venv":
            (Path(args[-1]) / "bin").mkdir(parents=True)
        else:
            raise rr.RecipeError("no network")
    monkeypatch.setattr(rr, "_uv", uv)
    code, _, err = cli("recipes", "install", "pathways", "--yes")
    assert code != 0 and "no network" in err and not rr.environment(rr.load("pathways")).exists()


def test_without_uv_the_message_says_what_to_do(cli, cache, monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")
    code, _, err = cli("recipes", "install", "pathways", "--yes")
    assert code != 0 and rr.UV_HELP in err and "Traceback" not in err


def test_the_persons_own_uv_and_pip_settings_do_not_count(monkeypatch):
    for k in ("UV_INDEX_URL", "PIP_INDEX_URL", "PYTHONPATH", "VIRTUAL_ENV"):
        monkeypatch.setenv(k, "x")
    assert not {"UV_INDEX_URL", "PIP_INDEX_URL", "PYTHONPATH", "VIRTUAL_ENV"} & set(rr._uv_env())


# ---------------------------------------------------------------- the plan of a run
@pytest.mark.parametrize("old, new, want", [
    ('id = "shrink"', 'id = "other"', "nothing that the recipe leaves open may be left out"),
    ('options = ["no", "yes"]', 'options = ["no"]', "every option is run"),
    ('options = ["one", "two"]', 'options = ["one", "three"]', "three is not an option"),
    ('groups.vehicle = ["a", "b"]', 'groups.vehicle = ["a"]', "two samples or more"),
    ('groups.vehicle = ["a", "b"]', 'groups.vehicle = ["a", "c"]', "a sample is there twice"),
    ('control = "vehicle"', 'control = "treated"', "two of its groups"),
    ('recipe = "rnaseq-counts"', 'recipe = "make-it-up"', "no recipe"),
    ('measure = "genes:drug.up"', 'measure = "genes:drug.upp"', "is not a number of step genes"),
    ('measure = "genes:drug.up"\n', "", "say which number"),
    ('sets:drug.DEFENCE', 'sets:drug.OTHER', "is not LIST.GENE_SET"),
    ('lists.drug = "genes:drug.csv"', 'lists.drug = "later:drug.csv"', "EARLIER-STEP"),
    ('path = "counts.tsv"', 'path = "../counts.tsv"', "outside the project"),
    ('"15"', '"15.5"', "needs a whole number"),
    # the review of STW-097: a cut-off that nobody reads, or that means two things, or is in the wrong unit
    ('id = "sets-fdr"\ntext = "sets-fdr"\nmain = "0.05"\noptions = ["0.05"]', 'id = "sets-fdr"\ntext = "x"\nmain = "5"\noptions = ["5"]', "a share, such as 0.05 or 5%"),
    ('main = "1.5"\noptions = ["1.5"]\nstated = true\nquote = "fold change>1.5"', 'main = "0"\noptions = ["0"]\nstated = false', "a fold change of 1 or more"),
])
def test_a_plan_that_cannot_be_run_is_refused_before_it_is_fixed(cli, study, old, new, want):
    p = study / "studies/s/claims.toml"
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new))
    code, out, err = cli("study", "claims", "s")
    assert code != 0 and want in out + err
    assert cli("study", "plan", "s", "--fix")[0] != 0


def test_an_unknown_fingerprint_is_told(cli, study):
    p, sha = study / "studies/s/claims.toml", hashlib.sha256((study / "counts.tsv").read_bytes()).hexdigest()
    p.write_text(p.read_text().replace(sha, "?"))
    code, out, _ = cli("study", "claims", "s")
    assert code != 0 and sha in out


def test_changed_data_is_not_run(cli, study):
    fixed(cli)
    (study / "counts.tsv").write_text("gene\ta\n")
    assert cli("study", "go", "s", "--yes", "me")[0] != 0


# ---------------------------------------------------------------- the run
def test_go_says_the_cost_and_does_nothing_without_a_yes(cli, study):
    assert "fix the plan first" in cli("study", "go", "s")[2]
    fixed(cli)
    code, out, _ = cli("study", "go", "s")
    assert code == 0 and "32 settings and a control" in out and "Nothing was downloaded or run" in out and "about 7 minutes" in out and "counts.tsv (0.0 MB)" in out
    assert not (study / ".steward/studies").exists() and not json.loads((study / "studies/s/plan.json").read_text())["yes"]


def test_go_runs_every_setting_and_the_page_says_who_ran_it(cli, study):
    fixed(cli)
    code, out, err = cli("study", "go", "s", "--yes", "Ada: yes, go")
    assert code == 0, err
    res = json.loads(next((study / "studies/s/results").iterdir()).read_text())
    assert res["by"] == "steward" and res["program"] == "Stand-in A and Stand-in B" and len(res["runs"]) == 32
    # the gene sets were tested on the planned gene list only: null, not a miss, for the other settings of that step
    assert sum(r["values"].get("defence") is not None for r in res["runs"]) == 2
    assert json.loads((study / ".steward/studies/s" / res["plan"][:8] / "genes/job.json").read_text())["runs"][0]["model"] == "one"
    # a count reaches the recipe as a count: "15.0" stopped the pathway step of a real paper after ten minutes
    assert {(r["min_size"], r["max_size"]) for r in json.loads((study / ".steward/studies/s" / res["plan"][:8] / "sets/job.json").read_text())["runs"]} == {("15", "500")}
    assert len([line for line in (study / "development/runs.jsonl").read_text().splitlines() if "study s: genes" in line]) >= 1
    assert cli("study", "page", "s")[0] == 0
    md = (study / "studies/s/page.md").read_text()
    assert "Run by Steward with its recipe rnaseq-counts 0.2" in md and "“Ada: yes, go”" in md and "not signed" in md
    assert "only with an unstated setting: 8 of 16 settings match" in md and "half of each group" in md and "gene names shuffled" in md
    assert "already run" in cli("study", "go", "s", "--yes", "again")[2]
    assert "R-75.results_changed" not in codes(one(cli.check(study, "studies")[1], "R-75"))
    assert ".steward/studies" not in gsh(study, "git", "status", "--short", "-uall")


def test_a_control_of_any_step_that_finds_something_takes_the_verdict_away(cli, study, stand_in):
    stand_in.write_text(STAND_IN.replace("CONTROL", '(30 if "gene_sets" in job["inputs"] else 0)'))
    fixed(cli)
    assert cli("study", "go", "s", "--yes", "me")[0] == 0 and cli("study", "page", "s")[0] == 0
    assert "The control found too much" in (study / "studies/s/page.md").read_text()


@pytest.mark.parametrize("stand", ["raise SystemExit('broken')", "import sys; open(sys.argv[-1], 'w').write('{}')", "pass"])
def test_a_run_that_fails_records_no_numbers(cli, study, stand_in, stand):
    stand_in.write_text(stand)
    fixed(cli)
    code, _, err = cli("study", "go", "s", "--yes", "me")
    assert code != 0 and "Traceback" not in err and not (study / "studies/s/results").exists()


def test_a_file_cannot_pose_as_a_run_by_steward(cli, study):
    fixed(cli)
    claims = sp.parse_claims((study / "studies/s/claims.toml").read_bytes())
    doc = {"schema": "steward.study_results/0.1", "program": "X", "source": "rnaseq-counts", "by": "steward", "control": [0],
           "runs": [{"settings": r, "values": {"up": 40, "down": 10, "defence": "up"}} for r in claims.runs()]}
    (study / "r.json").write_text(json.dumps(doc))
    assert cli("study", "results", "s", "r.json")[0] == 0 and cli("study", "page", "s")[0] == 0
    assert "Taken in from a file, not run by Steward" in (study / "studies/s/page.md").read_text()


def test_a_computer_that_is_too_small_is_told_first(cli, study, monkeypatch):
    monkeypatch.setattr(rr, "weak", lambda recipe: "this computer has 2 GB of memory and the recipe can need 4 GB")
    fixed(cli)
    code, _, err = cli("study", "go", "s", "--yes", "me")
    assert code != 0 and "2 GB of memory" in err and not (study / ".steward/studies").exists()


# ---------------------------------------------------------------- the open full text
class Answer:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self.data


@pytest.mark.parametrize("ids, body, want", [(["7"], b"<article>10.1/x</article>", "10.1000/x is not"), ([], b"", "does not have this paper"), (["7"], b"<article>10.1000/x</article>", "may not give the full text"),
                                             (["7"], b"<article>10.1000/x <body><p>We found 4 genes</p></body></article>", None)])
def test_the_full_text_is_fetched_on_request_only(cli, study, monkeypatch, ids, body, want):
    from steward import biodata

    asked = []

    def urlopen(req, timeout=60):
        asked.append(req.full_url)
        return Answer(json.dumps({"esearchresult": {"idlist": ids}}).encode() if "esearch" in req.full_url else body)
    monkeypatch.setattr(biodata, "_urlopen", urlopen)
    doi = "10.1/x" if want and want.startswith("10") else "https://doi.org/10.1000/x"
    code, _, err = cli("study", "from-paper", "new", "--title", "T", "--doi", doi, "--fetch")
    if want is None:
        assert code == 0 and "We found 4 genes" in (study / ".steward/papers/new.txt").read_text()
        assert all(u.startswith("https://eutils.ncbi.nlm.nih.gov/") for u in asked)
    else:
        assert code != 0 and ("is not a DOI" if want.startswith("10") else want) in err and not (study / "studies/new").exists()


def test_from_paper_needs_one_source(cli, study):
    assert cli("study", "from-paper", "n", "--title", "T")[0] == 64 and cli("study", "from-paper", "n", "--title", "T", "--fetch")[0] == 64


# ---------------------------------------------------------------- the real thing, where it is installed
@pytest.mark.parametrize("name", ["array-two-groups", "pathways", "rnaseq-counts"])
def test_the_example_gives_its_known_answer(name):
    if not rr.is_ready(rr.environment(rr.load(name))):
        pytest.skip("the recipe's environment is not installed (steward recipes install)")
    ok, said = rr.test(name)
    assert ok, said



# ---------------------------------------------------------------- the review of STW-097
def test_every_lock_file_is_there_and_git_takes_it():
    root = Path(__file__).resolve().parents[1]
    for name in rr.names():
        path = rr.load(name).lock_path
        assert path.is_file()
        if (root / ".git").exists():
            assert subprocess.run(["git", "check-ignore", "-q", "--no-index", str(path)], cwd=root).returncode == 1


@pytest.mark.parametrize("kind, text, want", [
    ("share", "5%", 0.05), ("share", "0.05", 0.05), ("share", "5", None), ("share", "0", None), ("share", "150%", None),
    ("fold", "log2 1", 2.0), ("fold", "log2(1)", None), ("fold", "1.5", 1.5), ("fold", "0", None), ("fold", "log2 0.585", 2**0.585), ("fold", "log2 900", None),
    ("whole", "15", 15.0), ("whole", "15.5", None), ("number", "x", None),
])
def test_a_number_reaches_a_recipe_in_its_own_unit(kind, text, want):
    assert study_go.value(kind, text) == want


@pytest.mark.parametrize("sentence, main, ok", [
    ("|log2 fold change|>1.5", "1.5", False), ("|log2 fold change|>1.5", "log2 1.5", True), ("log2FC>1.5", "1.5", False), ("|log\u2082(fold change)|>1.5", "1.5", False),
    ("log2 values were used, fold change>1.5", "1.5", True),
    ("log2 fold change > log2(1.5)", "1.5", True), ("log2 fold change > log2(1.5)", "log2 1.5", False), ("|log2FC| > 0.58 (1.5-fold)", "1.5", True), ("|log2FC| > 0.58 (1.5-fold)", "log2 0.58", True),
    ("LFC > 1.5", "1.5", False), ("lfcThreshold of 1.5", "1.5", False), ("log2 ratio > 1.5", "1.5", False), ("log2(tumour/normal) > 1.5", "1.5", False), ("fold change>1.5", "1.5", True),
])
def test_a_log2_cut_off_is_not_taken_for_a_plain_one(cli, study, sentence, main, ok):
    p = study / "studies/s/claims.toml"
    (study / "paper2.txt").write_text(TEXT.replace("fold change>1.5", sentence))
    assert cli("study", "from-paper", "t", "--title", "T", "--text", "paper2.txt")[0] == 0
    sha = [line for line in (study / "studies/t/claims.toml").read_text().splitlines() if "text_sha256" in line][0]
    text = [sha if "text_sha256" in line else line for line in p.read_text().splitlines()]
    (study / "studies/t/claims.toml").write_text("\n".join(text).replace('quote = "fold change>1.5"', f'quote = "{sentence}"').replace('"1.5"', f'"{main}"'))
    code, out, err = cli("study", "claims", "t")
    assert (code == 0) is ok, out + err
    assert ok or "log2" in out + err


def test_a_plan_changed_while_it_runs_gets_no_numbers(cli, study, stand_in):
    """The run made for one plan was recorded under the next."""
    fixed(cli)
    claims = study / "studies/s/claims.toml"
    stand_in.write_text(STAND_IN.replace("CONTROL", "0") + f'''
import subprocess, pathlib
p = pathlib.Path({str(claims)!r})
t = p.read_text()
if 'case = "treated"' in t:
    p.write_text(t.replace('case = "treated", control = "vehicle"', 'case = "vehicle", control = "treated"'))
    subprocess.run([sys.executable, "-P", "-m", "steward.cli", "study", "plan", "s", "--fix", "--reason", "x"], cwd={str(study)!r}, check=True)
''')
    code, _, err = cli("study", "go", "s", "--yes", "me")
    assert code != 0 and "another plan" in err and not (study / "studies/s/results").exists()


def test_a_file_of_the_project_is_not_run_as_python(cli, study):
    (study / "queue.py").write_text("raise SystemExit('MY PROJECT FILE RAN')")
    (study / "statistics.py").write_text("raise SystemExit('MY PROJECT FILE RAN')")
    fixed(cli)
    assert cli("study", "go", "s", "--yes", "me")[0] == 0


def test_a_yes_needs_words_and_a_study_runs_once_at_a_time(cli, study):
    fixed(cli)
    code, _, err = cli("study", "go", "s", "--yes", " ")
    assert code != 0 and "who agreed" in err and "internal" not in err
    with study_go._alone(study, "s"):
        assert "running already" in cli("study", "go", "s", "--yes", "me")[2]


def test_numbers_from_a_file_do_not_stop_a_run_of_the_same_program(cli, study):
    fixed(cli)
    runs = sp.load(study, type("C", (), {"studies": type("S", (), {"dir": "studies"})})(), "s").runs()
    doc = {"schema": "steward.study_results/0.1", "program": "Stand-in A and Stand-in B", "source": "by hand", "control": [0],
           "runs": [{"settings": r, "values": {"up": 1, "down": 1, "defence": None}} for r in runs]}
    (study / "r.json").write_text(json.dumps(doc))
    assert cli("study", "results", "s", "r.json")[0] == 0
    code, _, err = cli("study", "go", "s", "--yes", "me")
    assert code == 0, err
    assert len(list((study / "studies/s/results").iterdir())) == 2


def test_a_larger_table_takes_longer(study):
    claims = sp.parse_claims((study / "studies/s/claims.toml").read_bytes())
    step, recipe = claims.steps[0], rr.load("rnaseq-counts")
    (study / "counts.tsv").write_text("g\t1\t2\t3\t4\n" * 600_000)
    assert study_go.minutes_for(study, claims, step, recipe) > 3 * recipe.minutes


# The recipes' own arithmetic, in the recipe's own environment; skipped where it is not installed.
def in_recipe(name, code):
    env = rr.environment(rr.load(name))
    if not rr.is_ready(env):
        pytest.skip("the recipe's environment is not installed")
    head = f"import importlib.util as u, json, sys; s = u.spec_from_file_location('r', {str(rr.HOME / name / 'recipe.py')!r}); r = u.module_from_spec(s); s.loader.exec_module(r)\n"
    done = subprocess.run([str(rr.python_of(env)), "-I", "-B", "-c", head + code], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def test_rows_that_never_change_do_not_decide_a_test(tmp_path):
    got = in_recipe("array-two-groups", f"""
import numpy as np
rng = np.random.default_rng(3); x = rng.normal(8, .3, (900, 10)); x[:60, 7:] += 2; x[60:90, 7:] -= 2
def job(rows):
    p = {str(tmp_path / 't.tsv')!r}; open(p, 'w').write('id\\t' + '\\t'.join(map(str, range(10))) + '\\n' + ''.join(f'g{{i}}\\t' + '\\t'.join(map(repr, map(float, v))) + '\\n' for i, v in enumerate(rows)))
    run = dict(test='sam', per_sample='no', least='0', constant='zero', false_calls='mean', fold_change='log', fdr='0.05', fold='1.5')
    return r.main(dict(inputs=dict(table=p), groups=dict(control=[str(i) for i in range(7)], case=['7', '8', '9']), runs=[run], seed=1, control_runs=5))
a, b = job(x), job(np.vstack([x, np.full((600, 10), 3.3219280948873626)]))
print(json.dumps([a['values'], b['values'], b['notes']]))""")
    assert got[0] == got[1] and got[0][0]["up"] > 50 and "600 because all samples are the same" in got[2][0]


def test_a_shuffled_control_is_never_the_true_grouping():
    got = in_recipe("array-two-groups", """
import numpy as np
print(json.dumps([[s.tolist() for s in r.shuffled(np.array(l), np.random.default_rng(1), 20)] for l in ([0, 0, 1, 1], [0] * 5 + [1] * 7)]))""")
    assert len(got[0]) == 2 and all(s not in ([0, 0, 1, 1], [1, 1, 0, 0]) for s in got[0]) and len(got[1]) == 20


def test_a_gene_set_that_was_not_tested_is_not_a_miss(tmp_path):
    (tmp_path / "l.csv").write_text("gene,statistic\n" + "".join(f"g{i},{500 - i + i / 1000}\n" for i in range(1000)))
    (tmp_path / "s.gmt").write_text("TOP\tx\t" + "\t".join(f"g{i}" for i in range(40)) + "\nTINY\tx\tg1\tg2\n")
    got = in_recipe("pathways", f"""
run = dict(weight='1', min_size='15', max_size='500', fdr='0.05')
print(json.dumps(r.main(dict(inputs=dict(gene_sets={str(tmp_path / 's.gmt')!r}, a={str(tmp_path / 'l.csv')!r}), runs=[run], seed=1, control_runs=1))))""")
    assert got["values"] == [{"a.TOP": "up", "a.TINY": None}]


def test_a_misspelt_setting_is_not_replaced_by_another_steps(cli, study):
    p = study / "studies/s/claims.toml"
    p.write_text(p.read_text().replace('id = "genes-fdr"', 'id = "fdr"').replace('id = "sets-fdr"', 'id = "set-fdr"'))
    out = cli("study", "claims", "s")[1]
    assert "setting set-fdr: no step reads it" in out and "pathways and rnaseq-counts both read it" in out


# ---------------------------------------------------------------- arrays: settings that belong to one test
ARRAY = """schema = "steward.study_claims/0.1"
[paper]
title = "T"
[control]
text = "shuffled"
most = 5
""" + claim("n", "g:changed", "40 genes up", "count", 40) + "".join(
    setting(k, v, o) for k, v, o in (("per_sample", "no", ["no", "yes"]), ("least", "0", None), ("fold_change", "log", ["log", "raw"]), ("fold", "1", None)))
STEP = """[[steps]]
id = "g"
recipe = "array-two-groups"
inputs.table = { path = "counts.tsv", sha256 = "SHA" }
groups.case = ["a", "b"]
groups.control = ["c", "d"]
"""


def array_problems(study, more):
    sha = hashlib.sha256((study / "counts.tsv").read_bytes()).hexdigest()
    return study_go.problems(study, sp.parse_claims((ARRAY + more + STEP.replace("SHA", sha)).encode()))


def test_a_setting_of_one_test_is_asked_only_with_that_test(study):
    rank = setting("test", "mann-whitney", quote="the Mann-Whitney test was used")
    assert array_problems(study, rank + setting("cutoff", "fdr", quote="a false discovery rate") + setting("fdr", "0.01")) == []
    assert array_problems(study, rank + setting("cutoff", "expected", quote="NFD") + setting("expected_false", "1")) == []
    assert array_problems(study, setting("test", "sam", quote="SAM") + setting("constant", "zero", ["tusher", "zero", "median"]) + setting("false_calls", "mean", ["mean", "median"]) + setting("fdr", "5%")) == []
    assert "no setting cutoff" in " ".join(array_problems(study, rank + setting("fdr", "0.01")))
    assert "no setting constant" in " ".join(array_problems(study, setting("test", "sam", quote="SAM") + setting("fdr", "5%")))
    assert "constant: no step reads it" in " ".join(array_problems(study, rank + setting("cutoff", "fdr", quote="x") + setting("fdr", "0.01") + setting("constant", "zero")))
    every = " ".join(array_problems(study, setting("test", "sam", ["sam", "mann-whitney", "z"])))
    assert all(f"no setting {k} " in every for k in ("constant", "false_calls", "cutoff", "fdr"))


def test_a_sign_that_the_pdf_lost_is_named():
    claims = sp.parse_claims((ARRAY.replace('"40 genes up"', '"fold changes of z40"') + setting("test", "sam", quote="SAM")).encode())
    assert "'z40' may be a sign" in sp.own_problems(claims)[0]


def test_the_rank_test_and_the_adjusted_p_values_agree_with_scipy(tmp_path):
    env = rr.environment(rr.load("rnaseq-counts"))                      # it holds SciPy
    if not rr.is_ready(env):
        pytest.skip("the environment is not installed")
    code = f"""
import importlib.util, numpy as np
from scipy import stats
s = importlib.util.spec_from_file_location("r", {str(rr.HOME / 'array-two-groups/recipe.py')!r}); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
r = np.random.default_rng(3); side = np.array([0] * 14 + [1] * 11); x = np.round(r.normal(7, 1, (500, 25)), 1); x[:50, 14:] += 1.5; x[5] = np.round(x[5])
a, b = x[:, side == 1], x[:, side == 0]
sign, p = m.mann_whitney(x, side); q = stats.mannwhitneyu(a, b, axis=1, method="asymptotic").pvalue
z, pz = m.plain_z(x, side); w = stats.ttest_ind(a, b, axis=1, equal_var=False).statistic
assert np.allclose(p, q, atol=1e-12) and np.allclose(pz, 2 * stats.norm.sf(abs(w)), atol=1e-12) and (z == np.sign(w)).all() and np.allclose(m.false_share(p), stats.false_discovery_control(p))
"""
    subprocess.run([str(rr.python_of(env)), "-I", "-c", code], check=True)


def test_few_samples_and_odd_values_are_refused_by_the_array_recipe(tmp_path):
    env = rr.environment(rr.load("array-two-groups"))
    if not rr.is_ready(env):
        pytest.skip("the environment is not installed")
    folder = rr.HOME / "array-two-groups/example"
    doc = json.loads((folder / "job.json").read_text())
    text = (folder / "table.tsv").read_text()

    def run(change=lambda d: None, table=text):
        d = json.loads(json.dumps(doc))
        change(d)
        (tmp_path / "t.tsv").write_text(table)
        d["inputs"]["table"] = str(tmp_path / "t.tsv")
        (tmp_path / "j.json").write_text(json.dumps(d))
        done = subprocess.run(rr.command_line(rr.load("array-two-groups"), env, tmp_path / "j.json", tmp_path / "o.json"), capture_output=True, text=True)
        return done.stderr if done.returncode else json.loads((tmp_path / "o.json").read_text())
    assert "ten samples or more" in run(lambda d: d["groups"].update(case=d["groups"]["case"][:9]))
    rows = [line.split("\t") for line in text.splitlines()]
    plain = "\n".join("\t".join(r if n == 0 else [r[0], *(f"{2 ** float(v):.6f}" for v in r[1:])]) for n, r in enumerate(rows))
    out, same = run(table=plain), run()
    assert out["values"] == same["values"] and "plain values" in out["notes"][0] and "plain values" not in same["notes"][0]
    assert "neither log2 values nor plain" in run(table=plain.replace(plain.split("\t")[25], "-5", 1))
