"""1.8.0 (STW-098): DESeq2 in R as a second check: three ways, none chosen for the person. A stand-in plays R; the real one is used only
where it is installed already. Colab is played by the fake of test_v170_compute_run, whose machine really runs the job."""

import csv
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from steward import recipes_r as rx
from steward import recipes_run as rr
from steward import rtc, study_go
from steward import study_paper
from test_v0120_features import gsh, xproj  # noqa: F401
from test_v170_compute_run import colab, install, outcome  # noqa: F401
from test_v180_recipes import fixed, stand_in, study  # noqa: F401

STAND_IN_R = '''#!{python}
import csv, sys, pathlib
if "-e" in sys.argv:
    print("\\n".join("\\x01" + x for x in {says!r})); raise SystemExit
d = pathlib.Path(sys.argv[-1])
runs = list(csv.DictReader(open(d / "runs.tsv"), delimiter="\\t")); comps = list(csv.DictReader(open(d / "comparisons.tsv"), delimiter="\\t"))
assert pathlib.Path((d / "table.txt").read_text().strip()).is_file()
rows = ["run\\tmeasure\\tvalue"]
for k, r in enumerate(runs, 1):
    for c in comps:
        rows += [f"{{k}}\\t{{c['id']}}.up\\t{{40 if r['model'] == 'one' else 60}}", f"{{k}}\\t{{c['id']}}.down\\t10"]
        (d / (c["id"] + ".csv")).write_text("gene,log2_fold_change,statistic,p,adjusted_p\\ng1,2,5,0.001,0.01\\n")
(d / "values.tsv").write_text("\\n".join(rows) + "\\n"); (d / "control_found.txt").write_text("0\\n1\\n")
(d / "done.txt").write_text("1.40.2\\n4.3.3\\n1 genes, 4 samples\\n")
'''


def put_r(folder, says=("4.4.1", "1.44.0", "/own/library")):
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / "Rscript"
    p.write_text(STAND_IN_R.format(python=sys.executable, says=list(says)))
    p.chmod(0o755)
    return p


@pytest.fixture
def path(tmp_path, monkeypatch):
    """A PATH that starts with our own folder, so that no real R of this computer is asked."""
    folder = tmp_path / "rbin"
    folder.mkdir()
    monkeypatch.setenv("PATH", f"{folder}:/usr/bin:/bin")
    return folder


@pytest.fixture
def installed(tmp_path, monkeypatch):
    env = tmp_path / "renv"
    put_r(env / "bin")
    (env / "steward-recipe.json").write_text("{}")
    monkeypatch.setattr(rx, "environment", lambda: env)
    return env


# ---------------------------------------------------------------- the choice
def test_r_alone_shows_three_ways_and_chooses_none(cli, study, path, cache, monkeypatch):
    monkeypatch.setattr(rx, "build", lambda: pytest.fail("a download"))
    fixed(cli)
    code, out, _ = cli("study", "go", "s", "--r")
    assert code == 0 and [w for w in ("--r here  ", "--r install", "--r colab") if w not in out] == []
    assert "no R was found here" in out and "MB from conda-forge" in out and "leave this computer" in out and "Nothing was started" in out
    assert not (study / ".steward/studies/s").exists()


@pytest.mark.parametrize("says, want", [
    (("4.2.1", "-", "/own/library"), "R 4.2.1 is here without DESeq2; looked in /own/library"),
    (("4.4.1", "1.44.0", "/own/library"), "R 4.4.1 with DESeq2 1.44.0; ours is 1.40.2"),
    (("4.3.3", "1.40.2", "/own/library"), "R 4.3.3 with DESeq2 1.40.2. Nothing is downloaded"),
])
def test_the_r_that_is_here_is_named_with_its_version(cli, study, path, says, want):
    put_r(path, says)
    fixed(cli)
    assert want in cli("study", "go", "s", "--r")[1]


def test_without_deseq2_the_own_r_is_refused_and_left_alone(cli, study, path):
    put_r(path, ("4.2.1", "-", "/own/library"))
    fixed(cli)
    code, _, err = cli("study", "go", "s", "--r", "here", "--yes", "me")
    assert code != 0 and "without DESeq2" in err and "installs nothing into your own R" in err


def test_a_plan_without_counts_has_no_check_in_r(cli, study, path):
    claims = study_paper.parse_claims((study / "studies/s/claims.toml").read_bytes())
    claims.steps = claims.steps[1:]
    with pytest.raises(study_paper.StudyPaperError, match="only the recipe rnaseq-counts"):
        study_go.summary(study, claims, "here")


# ---------------------------------------------------------------- the run
def test_both_programs_stand_side_by_side(cli, study, installed):
    fixed(cli)
    assert cli("study", "go", "s", "--yes", "me")[0] == 0
    code, out, err = cli("study", "go", "s", "--r", "install", "--yes", "Ada: yes, in R")
    assert code == 0, err
    results = sorted((study / "studies/s/results").iterdir())
    assert len(results) == 2
    res = next(d for d in map(json.loads, (p.read_text() for p in results)) if d.get("r"))
    assert res["r"] == "install" and res["program"].startswith("DESeq2 1.40.2 in R 4.3.3 and Stand-in B") and "installed by Steward" in res["source"]
    assert cli("study", "page", "s")[0] == 0
    md = (study / "studies/s/page.md").read_text()
    assert "With Stand-in A and Stand-in B" in md and "With DESeq2 1.40.2 in R 4.3.3" in md
    assert "already run in R" in cli("study", "go", "s", "--r", "install", "--yes", "me")[2]
    assert "already run" not in cli("study", "go", "s", "--r", "here")[2]                   # another R is another check


def test_r_can_run_first_or_alone(cli, study, installed):
    fixed(cli)
    assert cli("study", "go", "s", "--r", "install", "--yes", "me")[0] == 0
    assert cli("study", "go", "s", "--yes", "me")[0] == 0


def test_a_number_that_does_not_come_back_names_the_second_check(cli, study, installed):
    fixed(cli)
    out = cli("study", "go", "s", "--yes", "me")[1]                       # the stand-in gives 20, the paper 40
    assert "steward study go s --r" in out and "Not the same as in the paper: up" in out


def test_settings_of_the_persons_r_do_not_reach_our_r(monkeypatch):
    for k in ("RHOME", "BIOCONDUCTOR_MIRROR", "R_ARCH", "R_LIBS", "R_LIBS_USER", "R_HOME", "R_PROFILE_USER", "R_ENVIRON", "CONDA_PREFIX", "MAMBARC", "DYLD_LIBRARY_PATH"):
        monkeypatch.setenv(k, "x")
    assert not [k for k in rx.clean_env() if k.startswith(("R_", "RHOME", "BIOC", "CONDA", "MAMBA", "DYLD"))]


def test_the_own_r_keeps_its_own_library_folders(path, monkeypatch):
    put_r(path, ("4.4.1", "1.44.0", "/own/library", "/site/library"))
    command, env = rx.program("here")
    assert command[1:] == ["--vanilla"] and env["R_LIBS"] == "/own/library:/site/library"


@pytest.mark.parametrize("break_it", ["values.tsv", "done.txt", "control_found.txt", "drug.csv"])
def test_an_incomplete_answer_of_r_is_no_answer(cli, study, installed, break_it):
    p = installed / "bin/Rscript"
    p.write_text(p.read_text() + f"\n(d / {break_it!r}).unlink()\n")
    fixed(cli)
    code, _, err = cli("study", "go", "s", "--r", "install", "--yes", "me")
    assert code != 0 and "without a complete answer" in err and not (study / "studies/s/results").exists()


def test_a_file_cannot_pose_as_a_run_in_r(cli, study):
    fixed(cli)
    claims = study_paper.parse_claims((study / "studies/s/claims.toml").read_bytes())
    doc = {"schema": "steward.study_results/0.1", "program": "X", "source": "by hand", "control": [0], "r": "install", "by": "steward",
           "runs": [{"settings": r, "values": {"up": 1, "down": 1, "defence": None}} for r in claims.runs()]}
    (study / "r.json").write_text(json.dumps(doc))
    assert cli("study", "results", "s", "r.json")[0] == 0
    kept = json.loads(next((study / "studies/s/results").iterdir()).read_text())
    assert kept["by"] == "file" and "r" not in kept


# ---------------------------------------------------------------- the packages
def test_the_package_lists_name_every_file_by_hash():
    for which in ("osx-64", "linux-64"):
        text = rx.lock(which).read_text()
        assert text.count("@EXPLICIT") == 1 and "bioconductor-genomeinfodbdata" not in text and "bioconductor-deseq2-1.40.2-" in text and "r-base-4.3.3-" in text
        lines = [x for x in text.splitlines() if x.startswith("http")]
        assert len(lines) > 150 and all(re.fullmatch(r"https://conda\.anaconda\.org/(conda-forge|bioconda)/(noarch|" + which + r")/[^/#]+#sha256:[0-9a-f]{64}", x) for x in lines)
        assert not [x for x in text.splitlines() if x and x[0] not in "#@h"] and "/Users/" not in text


def test_r_is_not_in_the_package_of_steward():
    ours = [p for p in rr.HOME.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    assert sum(p.stat().st_size for p in ours) < 500_000 and {p.suffix for p in ours} <= {".py", ".R", ".toml", ".json", ".lock", ".tsv", ".csv", ".gmt"}


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(rx, "system", lambda: "linux-64")
    monkeypatch.setattr(rx, "rosetta_missing", lambda: False)
    return tmp_path / "cache/bio-steward/recipes"


def program(tmp_path, monkeypatch, body):
    """A stand-in for micromamba: what it would do is `body`."""
    def fetch(folder):
        p = folder / "micromamba"
        p.write_text(f"#!{sys.executable}\nimport os, pathlib, sys\nenv = pathlib.Path(sys.argv[sys.argv.index('--prefix') + 1])\n{body}")
        p.chmod(0o755)
        return p
    monkeypatch.setattr(rx, "_micromamba", fetch)
    monkeypatch.setattr(rx, "_fetch", lambda url, sha: b"the data")


GOOD = '''
assert "--no-rc" in sys.argv and os.environ["HOME"] != {home!r} and pathlib.Path(sys.argv[sys.argv.index("--file") + 1]).name == "deseq2-linux-64.lock"
(env / "bin").mkdir(parents=True); p = env / "bin/Rscript"; p.write_text("#!/bin/sh\\necho {version} 4.3.3\\n"); p.chmod(0o755)
p = env / "bin/R"; p.write_text("#!/bin/sh\\nfor x; do :; done; test -f $x\\n"); p.chmod(0o755)
'''


def test_install_asks_first_and_leaves_only_the_environment(cli, cache, tmp_path, monkeypatch):
    program(tmp_path, monkeypatch, GOOD.format(home=str(Path.home()), version="1.40.2"))
    code, out, _ = cli("recipes", "install", "rnaseq-counts", "--r")
    assert code == 0 and "710 MB" in out and "Nothing was downloaded" in out and not cache.exists()
    code, out, err = cli("recipes", "install", "rnaseq-counts", "--r", "--yes")
    assert code == 0, err
    assert rx.is_ready(rx.environment()) and [p.name for p in cache.iterdir() if p.is_dir()] == [rx.environment().name]
    assert "MB removed" in cli("recipes", "remove", "rnaseq-counts", "--r")[1] and not rx.environment().exists()


@pytest.mark.parametrize("body", ["raise SystemExit('no network')", GOOD.format(home="", version="1.99.9"), "(env / 'bin').mkdir(parents=True); raise SystemExit(1)"])
def test_an_installation_that_fails_leaves_nothing(cli, cache, tmp_path, monkeypatch, body):
    program(tmp_path, monkeypatch, body)
    code, _, err = cli("recipes", "install", "rnaseq-counts", "--r", "--yes")
    assert code != 0 and "Traceback" not in err and not [p for p in cache.iterdir() if p.is_dir()]


@pytest.mark.parametrize("how", ["SIGTERM", "SIGHUP"])
def test_a_polite_stop_leaves_nothing_and_ends_the_child(cache, tmp_path, monkeypatch, how):
    import os
    import signal
    import threading
    import time

    program(tmp_path, monkeypatch, f"(env / 'bin').mkdir(parents=True); open({str(tmp_path / 'pid')!r}, 'w').write(str(os.getpid())); import time; time.sleep(60)")

    def stop():
        while not (tmp_path / "pid").exists() or not (tmp_path / "pid").read_text():
            time.sleep(0.02)
        os.kill(os.getpid(), getattr(signal, how))
    threading.Thread(target=stop, daemon=True).start()
    with pytest.raises(SystemExit):
        rx.build()
    assert not [p for p in cache.iterdir() if p.is_dir()]
    with pytest.raises(ProcessLookupError):
        os.kill(int((tmp_path / "pid").read_text()), 0)


def test_remove_takes_what_a_killed_installation_left(cli, cache):
    left = rx._work(rx.environment())
    left.mkdir(parents=True)
    (left / "pkgs.tar").write_bytes(b"x" * 1000)
    assert "MB removed" in cli("recipes", "remove", "rnaseq-counts", "--r")[1] and not left.exists()


def test_a_changed_micromamba_is_not_started(tmp_path, monkeypatch):
    import io
    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"something else"))
    with pytest.raises(rr.RecipeError, match="not the file it should be"):
        rx._micromamba(tmp_path)
    assert not list(tmp_path.iterdir())


def test_a_computer_without_a_package_list_is_told(cli, monkeypatch, tmp_path):
    monkeypatch.setattr(rx, "system", lambda: None)
    assert "no package list" in rx.cost() and rx.environment() is None
    code, _, err = cli("recipes", "install", "rnaseq-counts", "--r", "--yes")
    assert code != 0 and "Google Colab" in err


def test_without_a_package_list_no_yes_is_written(cli, study, monkeypatch):
    monkeypatch.setattr(rx, "system", lambda: None)
    fixed(cli)
    assert "no package list" in cli("study", "go", "s", "--r", "install", "--yes", "me")[2]
    assert not json.loads((study / "studies/s/plan.json").read_text())["yes"]


def test_the_list_of_recipes_names_the_installed_r(cli, installed):
    assert "second check in R, if you choose it: it is installed" in cli("recipes", "list")[1]


def test_another_r_does_not_pose_as_ours(cli, study, installed):
    p = installed / "bin/Rscript"
    p.write_text(p.read_text().replace("1.40.2", "1.44.0"))
    fixed(cli)
    assert "another R answered" in cli("study", "go", "s", "--r", "install", "--yes", "me")[2]


def test_when_r_stops_its_reason_is_said(cli, study, installed):
    p = installed / "bin/Rscript"
    p.write_text(f"#!{sys.executable}\nimport sys; print('working'); sys.exit('Error: every gene has a zero\\nExecution halted')\n")
    fixed(cli)
    err = cli("study", "go", "s", "--r", "install", "--yes", "me")[2]
    assert "Error: every gene has a zero" in err and ".steward/runs/" in err


def test_after_a_new_plan_the_hint_looks_at_its_own_results(cli, study, installed):
    fixed(cli)
    assert cli("study", "go", "s", "--yes", "me")[0] == 0
    p = study / "studies/s/claims.toml"
    p.write_text(p.read_text().replace('options = ["0.1", "0.05"]', 'options = ["0.05", "0.1"]').replace('main = "0.1"', 'main = "0.05"'))
    assert cli("study", "plan", "s", "--fix", "--reason", "another alpha")[0] == 0
    code, out, err = cli("study", "go", "s", "--yes", "me")
    assert code == 0 and "Not the same as in the paper: up" in out, err


def test_a_weak_computer_may_use_colab(study, monkeypatch):
    claims = study_paper.parse_claims((study / "studies/s/claims.toml").read_bytes())
    claims.steps = claims.steps[:1]
    monkeypatch.setattr(rr, "weak", lambda recipe: "too small")
    assert "too small" in study_go.summary(study, claims, "install")[1] and "too small" not in study_go.summary(study, claims, "colab")[1]


def test_only_one_recipe_has_a_check_in_r(cli):
    assert "only rnaseq-counts" in cli("recipes", "install", "pathways", "--r", "--yes")[2]


# ---------------------------------------------------------------- Colab
@pytest.fixture
def rented(study, colab, monkeypatch, tmp_path):
    """The study with Colab set up; the machine runs the stand-in for R instead of installing it."""
    with open(study / "steward.toml", "a") as f:
        f.write(("" if "[run]" in (study / "steward.toml").read_text() else "\n[run]\n") + '\n[compute.colab]\nupload = ["studies/s/r-colab/**", "counts.tsv"]\n')
    r = put_r(tmp_path / "there")
    monkeypatch.setattr(rx, "there_script", lambda folder: f"exec {r} --vanilla {folder}/recipe.R {folder}\n")
    monkeypatch.setattr(rtc, "is_human", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")
    return study


GO = ("study", "go", "s", "--r", "colab", "--yes", "me")


def test_colab_waits_for_the_signature_and_then_gives_the_numbers(cli, rented, colab):
    fixed(cli)
    code, out, err = cli(*GO)
    assert code == 0 and "RUN-001" in out and "nothing has left this computer yet" in out and "steward runs approve RUN-001" in out, err
    assert not colab.calls and not (rented / "studies/s/results").exists()
    assert cli(*GO)[0] == 0 and len(cli("runs", "list")[1].split("RUN-")) == 2                # asked twice, added once
    code, _, err = cli("runs", "approve", "RUN-001")
    assert code == 0, err
    code, _, err = cli("run", "--queue", "RUN-001")
    assert code == 0, err
    code, out, err = cli(*GO)
    assert code == 0 and "recorded" in out, err
    res = json.loads(next((rented / "studies/s/results").iterdir()).read_text())
    assert res["r"] == "colab" and "on a Colab machine" in res["source"] and outcome(rented)["run"] in res["source"]
    assert "studies/s/r-colab" not in gsh(rented, "git", "status", "--short", "-uall")


def test_only_the_table_and_the_job_leave(cli, rented):
    fixed(cli)
    assert cli(*GO)[0] == 0
    entry = [json.loads(x) for x in (rented / "development/run-queue.jsonl").read_text().splitlines()][-1]
    names = {Path(x).name for x in entry["remote"]["upload"]}
    assert names == {"counts.tsv", "table.txt", "control.txt", "samples.tsv", "comparisons.tsv", "runs.tsv", "recipe.R", "packages.lock", "there.sh"}
    text = "".join((p.read_text() for p in (rented / "studies/s/r-colab").rglob("*.t*")))
    assert str(rented) not in text and "/Users/" not in text


def test_without_colab_the_message_says_what_is_missing(cli, study):
    fixed(cli)
    code, _, err = cli(*GO)
    assert code != 0 and "colab" in err.lower() and "Traceback" not in err


@pytest.mark.parametrize("what", ["values.tsv", "drug.csv", "samples.tsv", "recipe.R"])
def test_an_answer_changed_afterwards_is_refused(cli, rented, colab, what):
    fixed(cli)
    assert cli(*GO)[0] == 0 and cli("runs", "approve", "RUN-001")[0] == 0 and cli("run", "--queue", "RUN-001")[0] == 0
    p = next((rented / "studies/s/r-colab").rglob(what))
    p.write_text(p.read_text() + "\n")
    code, _, err = cli(*GO)
    assert code != 0 and "is not what" in err and not (rented / "studies/s/results").exists()


def test_a_failed_machine_is_said_and_gives_nothing(cli, rented, colab, monkeypatch):
    monkeypatch.setattr(rx, "there_script", lambda folder: "exit 3\n")
    fixed(cli)
    assert cli(*GO)[0] == 0 and cli("runs", "approve", "RUN-001")[0] == 0 and cli("run", "--queue", "RUN-001")[0] != 0
    code, out, _ = cli(*GO)
    assert code == 0 and "ended as failed" in out and not (rented / "studies/s/results").exists()
    said = re.search(r"steward (runs drop RUN-001 --reason \"[^\"]+\")", out)[1]
    assert cli(*shlex.split(said))[0] == 0 and "RUN-002" in cli(*GO)[1]                     # the printed command works


@pytest.mark.parametrize("what", ["counts.tsv", "samples.tsv"])
def test_a_run_made_from_other_files_is_refused_when_they_are_put_back(cli, rented, colab, what):
    fixed(cli)
    assert cli(*GO)[0] == 0
    p = next(rented.rglob(what))
    ours = p.read_bytes()
    p.write_bytes(ours.replace(b"\t4\n", b"\t9\n") if what == "counts.tsv" else b"sample\tgroup\na\ttreated\nb\ttreated\nc\tvehicle\nd\tvehicle\n")
    assert p.read_bytes() != ours
    assert cli("runs", "approve", "RUN-001")[0] == 0 and cli("run", "--queue", "RUN-001")[0] == 0
    p.write_bytes(ours)
    code, _, err = cli(*GO)
    assert code != 0 and "was made with another" in err and not (rented / "studies/s/results").exists()


def test_the_script_for_the_machine_checks_what_it_fetches():
    text = rx.there_script("studies/s/r-colab/genes-1234abcd")
    assert text.count("sha256sum -c") == 2 and rx.DATA[1] in text and "sha256sum -c" in text and rx.MAMBA["linux-64"][1] in text and text.index("sha256sum") < text.index("create") and "set -eu" in text
    assert subprocess.run(["sh", "-n"], input=text, text=True).returncode == 0


# ---------------------------------------------------------------- the real R, where it is installed
def test_the_example_in_r_gives_its_known_answer():
    if not rx.is_ready(rx.environment()):
        pytest.skip("this R is not installed")
    ok, said = rr.test("rnaseq-counts", in_r=True)
    assert ok, "\n".join(said)


def test_every_form_of_a_table_gives_the_same_genes_in_both(tmp_path):
    env = rr.environment(rr.load("rnaseq-counts"))
    if not rx.is_ready(rx.environment()) or not rr.is_ready(env):
        pytest.skip("this R or the Python packages are not installed")
    folder = rr.HOME / "rnaseq-counts/example"
    job = json.loads((folder / "job.json").read_text())
    text = (folder / job["inputs"]["table"]).read_text()
    rows = [line.split("\t" if "\t" in text else ",") for line in text.splitlines()]
    group = next(iter(job["groups"]))
    old, job["groups"][group][0] = job["groups"][group][0], "é NA"
    rows[0] = [c if c != old else "é NA" for c in rows[0]][1:]                               # as R writes it: nothing above the genes
    rows[1][0], rows[2][0], rows[3][0] = "NA", "β-catenin", rows[4][0]
    (tmp_path / "t.txt").write_text("\n".join(";".join(r) for r in rows) + "\n")
    job |= {"inputs": {"table": str(tmp_path / "t.txt")}, "runs": job["runs"][:1], "control_runs": 1}
    (tmp_path / "job.json").write_text(json.dumps(job))
    for name, body in rx.files(job, job["inputs"]["table"]).items():
        (tmp_path / name).write_text(body)
    command, setting = rx.program("install")
    subprocess.run([*command, str(rx.script()), str(tmp_path)], env=setting, check=True, capture_output=True)
    subprocess.run(rr.command_line(rr.load("rnaseq-counts"), env, tmp_path / "job.json", tmp_path / "out.json"), check=True, capture_output=True)
    cid = job["comparisons"][0]["id"]
    genes = [r["gene"] for r in csv.DictReader((tmp_path / f"{cid}.csv").open(encoding="utf-8"))]
    assert genes == [r["gene"] for r in json.loads((tmp_path / "out.json").read_text())["tables"][f"{cid}.csv"]] and genes[:2] == ["NA", "β-catenin"]
