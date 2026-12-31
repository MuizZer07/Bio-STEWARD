"""1.8.0 (STW-098): the second check with DESeq2 in R, where a paper or a study needs it.

R is never shipped with Steward and never chosen for a person. There are three ways: the R that is on this computer, a
machine on Google Colab, or an environment that Steward downloads after a yes: exact packages by address and sha256, put
in place by micromamba, one small program that is fetched with them. All three run the same script, `recipe.R`.

One package of bioconda would fetch its data by itself after the installation, and compare only an md5. It is not in the
package lists; Steward fetches that data (DATA) by sha256 as well."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .recipes_run import HOME, Recipe, RecipeError, _alone, cache, size_mb

WAYS = ("here", "install", "colab")
RECIPE = "rnaseq-counts"               # the only recipe with a script in R
R, DESEQ2 = "4.3.3", "1.40.2"
CHANNEL = "https://conda.anaconda.org/conda-forge"
MAMBA = {                              # micromamba 2.10.0, BSD-3-Clause
    "osx-64": ("osx-64/micromamba-2.10.0-1.tar.bz2", "535116f6c9ef426f43ca9500615954951fc6f0664f98d43f0d20bc02d6ee8acf"),
    "osx-arm64": ("osx-arm64/micromamba-2.10.0-1.tar.bz2", "9288bb5412a65b1f71ee0651292750fe53c91bd49561707a5d4d164d6afdeb6f"),
    "linux-64": ("linux-64/micromamba-2.10.0-1.tar.bz2", "ac4e93e4e20c41525042e7c789efc6a3a615a954dfed52afebe83ddafe4199ad"),
}
DATA = ("https://bioconductor.org/packages/3.18/data/annotation/src/contrib/GenomeInfoDbData_1.2.11.tar.gz",
        "311fe287842e6161f24fc1faaa824a6d5ce88afcbf4c0203f5e309456e667bc2")
DOWNLOAD_MB = {"osx-64": 310, "linux-64": 710}
DISK_MB = {"osx-64": 1250, "linux-64": None}       # None: not measured by us
SETTINGS = ("model", "alpha", "filter", "shrink", "fdr", "fold")


def script() -> Path:
    return HOME / RECIPE / "recipe.R"


# ---------------------------------------------------------------- the R that is here
def _own(code: str) -> list[str] | None:
    """What the person's own R says, started in their home folder as they would start it."""
    try:
        done = subprocess.run(["Rscript", "-e", code], cwd=Path.home(), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return [line[1:] for line in done.stdout.splitlines() if line.startswith("\x01")] if done.returncode == 0 else None


def here() -> dict[str, Any]:
    """{'r', 'deseq2', 'paths'}: versions, None where missing, and the folders that were searched. It only looks."""
    said = _own('cat(paste0("\\001", c(paste0(R.version$major, ".", R.version$minor), if (nzchar(system.file(package = "DESeq2"))) '
                'as.character(packageVersion("DESeq2")) else "-", .libPaths())), sep = "\\n")')
    if not said or len(said) < 2:
        return {"r": None, "deseq2": None, "paths": []}
    return {"r": said[0], "deseq2": None if said[1] == "-" else said[1], "paths": said[2:]}


# ---------------------------------------------------------------- download and install
def system() -> str | None:
    """The package list for this computer; None where we have none."""
    machine = platform.machine().lower()
    if sys.platform == "darwin":       # there is none for Apple chips: the Intel one runs through Rosetta
        return "osx-64"
    return "linux-64" if sys.platform.startswith("linux") and machine in ("x86_64", "amd64") else None


def rosetta_missing() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64" and not Path("/Library/Apple/usr/libexec/oah/libRosettaRuntime").exists()


def lock(which: str) -> Path:
    return HOME / "env" / "r" / f"deseq2-{which}.lock"


def environment() -> Path | None:
    which = system()
    return cache() / f"deseq2-{hashlib.sha256(lock(which).read_bytes()).hexdigest()[:12]}-{which}" if which else None


def is_ready(env: Path | None) -> bool:
    return env is not None and (env / "steward-recipe.json").is_file() and (env / "bin" / "Rscript").exists()


def cost() -> str:
    which, env = system(), environment()
    if which is None or env is None:
        return "there is no package list for this kind of computer"
    if is_ready(env):
        return f"it is installed ({size_mb(env):,.0f} MB)"
    disk = f"about {DISK_MB[which]:,} MB on disk" if DISK_MB[which] else "probably more than 1,500 MB on disk (not measured)"
    return f"downloads about {DOWNLOAD_MB[which]} MB from conda-forge, bioconda and Bioconductor, once; {disk}, and for some minutes about twice as much more"


def clean_env() -> dict[str, str]:
    """No setting of the person's own R or conda: the package list alone decides."""
    return {k: v for k, v in os.environ.items() if k != "RHOME" and not k.startswith(("R_", "CONDA", "MAMBA", "_CE_", "PIP_", "PYTHON", "LD_", "DYLD_")) and not k.endswith("_MIRROR")} | _utf8()


def _utf8() -> dict[str, str]:
    """Names such as β-catenin need it, whatever the terminal says."""
    return {"LC_ALL": "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"}


def _fetch(url: str, sha: str) -> bytes:
    import http.client
    import urllib.request

    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "bio-steward"}), timeout=60) as r:
            data = r.read(50_000_000)
    except (OSError, http.client.HTTPException) as e:
        raise RecipeError(f"{url.split('/')[2]} did not answer: {e}") from None
    if hashlib.sha256(data).hexdigest() != sha:
        raise RecipeError(f"{url.rsplit('/', 1)[-1]} is not the file it should be; nothing was installed")
    return data


def _run(command: list[str], seconds: int, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Run it in a group of its own, and end the whole group when we have to stop."""
    import signal

    child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, start_new_session=True)
    try:
        out, err = child.communicate(timeout=seconds)
    except BaseException:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        child.wait()
        raise
    return subprocess.CompletedProcess(command, child.returncode, out, err)


@contextmanager
def _stopped_is_an_error() -> Iterator[None]:
    """A polite stop (SIGTERM, a closed terminal) cleans up as Ctrl-C does."""
    import signal
    import threading

    def stop(number: int, frame: Any) -> None:
        raise SystemExit(128 + number)
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    old = {s: signal.signal(s, stop) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for s, before in old.items():
            signal.signal(s, before)


def _micromamba(folder: Path) -> Path:
    own = "osx-arm64" if sys.platform == "darwin" and platform.machine() == "arm64" else str(system())
    part, sha = MAMBA[own]
    data = _fetch(f"{CHANNEL}/{part}", sha)
    (folder / "m.tar.bz2").write_bytes(data)
    program = folder / "micromamba"
    with tarfile.open(folder / "m.tar.bz2") as t:
        inside = t.extractfile("bin/micromamba")
        assert inside is not None
        program.write_bytes(inside.read())
    program.chmod(0o755)
    return program


LOADS = 'suppressPackageStartupMessages(library(DESeq2)); cat(as.character(packageVersion("DESeq2")), paste0(R.version$major, ".", R.version$minor))'


def _work(env: Path) -> Path:
    return env.with_name(f"{env.name}.work")


def build() -> Path:
    env, which = environment(), system()
    if env is None or which is None:
        raise RecipeError("there is no package list for this kind of computer; use your own R or Google Colab")
    if is_ready(env):
        return env
    if rosetta_missing():
        raise RecipeError("this R is made for Intel; a Mac with an Apple chip needs Rosetta first: softwareupdate --install-rosetta")
    free = shutil.disk_usage(next(p for p in [env, *env.parents] if p.exists())).free / 1e6
    if free < 6000:
        raise RecipeError(f"{free:,.0f} MB are free on this disk; the installation needs 6,000 to be safe")
    with _alone(env), _stopped_is_an_error():
        if is_ready(env):
            return env
        for old in (env, work := _work(env)):
            if old.exists():
                shutil.rmtree(old)     # our own, left from an installation that stopped
        work.mkdir()
        try:
            program = _micromamba(work)
            data = work / DATA[0].rsplit("/", 1)[-1]
            data.write_bytes(_fetch(*DATA))
            done = _run([str(program), "create", "--yes", "--quiet", "--no-rc", "--prefix", str(env), "--file", str(lock(which))], 3600,
                                  clean_env() | {"MAMBA_ROOT_PREFIX": str(work), "CONDA_PKGS_DIRS": str(work / "pkgs"), "CONDA_SUBDIR": which, "HOME": str(work)})
            if done.returncode:
                raise RecipeError("R could not be installed: " + " ".join((done.stderr or done.stdout).strip().splitlines()[-4:])[:600])
            done = _run([str(env / "bin" / "R"), "CMD", "INSTALL", f"--library={env / 'lib' / 'R' / 'library'}", str(data)], 600, clean_env() | {"HOME": str(work)})
            if done.returncode:
                raise RecipeError("the data for R could not be installed: " + " ".join(done.stderr.strip().splitlines()[-2:])[:600])
            said = _run([str(env / "bin" / "Rscript"), "--vanilla", "-e", LOADS], 300, clean_env())
            if said.returncode or said.stdout.strip() != f"{DESEQ2} {R}":
                raise RecipeError(f"R was installed and does not start as it should: {said.stderr.strip()[-300:]}")
            (env / "steward-recipe.json").write_text(json.dumps({"r": R, "deseq2": DESEQ2, "mb": round(size_mb(env))}) + "\n")
        except subprocess.TimeoutExpired:
            shutil.rmtree(env, ignore_errors=True)
            raise RecipeError("installing R took longer than an hour") from None
        except BaseException:
            shutil.rmtree(env, ignore_errors=True)
            raise
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return env


def remove() -> float:
    env = environment()
    left = [p for p in (env, _work(env)) if p.is_dir() and not p.is_symlink()] if env else []
    if env is None or not left:
        raise RecipeError("this R is not installed")
    with _alone(env):
        mb = sum(size_mb(p) for p in left)
        for p in left:
            shutil.rmtree(p)
    return mb


# ---------------------------------------------------------------- one job
def program(way: str) -> tuple[list[str], dict[str, str]]:
    """The command up to the script, and the environment it runs in."""
    if way == "here":
        found = here()
        if not found["deseq2"]:
            raise RecipeError(missing(found))
        # --vanilla keeps profiles out of the run; the person's own package folders have to be named then
        return [str(shutil.which("Rscript")), "--vanilla"], {**{k: v for k, v in os.environ.items() if not k.startswith(("R_PROFILE", "R_ENVIRON"))}, "R_LIBS": os.pathsep.join(found["paths"])} | _utf8()
    env = environment()
    if env is None or not is_ready(env):
        raise RecipeError("this R is not installed")
    return [str(env / "bin" / "Rscript"), "--vanilla"], clean_env()


def missing(found: dict[str, Any]) -> str:
    if not found["r"]:
        return "no R was found here (Rscript is not on the PATH)"
    return f"R {found['r']} is here without DESeq2; looked in {', '.join(found['paths'])}. Steward installs nothing into your own R"


def files(job: dict[str, Any], table: str) -> dict[str, str]:
    """The job as small text files, so that R needs no package to read it."""
    def sheet(head: tuple[str, ...], body: list[list[str]]) -> str:
        if any(set("\t\r\n\"") & set(str(c)) for row in body for c in row):
            raise RecipeError("a sample, group or comparison has a tab, a quotation mark or a line break in its name")
        return "\n".join("\t".join(map(str, row)) for row in [head, *body]) + "\n"

    donor = {s: f"d{n:03d}" for n, own in enumerate(job.get("donors", {}).values(), 1) for s in own}   # numbers: a donor's name may be a patient's code
    return {"table.txt": table + "\n", "control.txt": f"{job['control_runs']}\n",
            "samples.tsv": sheet(("sample", "group", *(["donor"] if donor else [])), [[s, g, *([donor[s]] if donor else [])] for g, members in job["groups"].items() for s in members]),
            "comparisons.tsv": sheet(("id", "case", "control"), [[c["id"], c["case"], c["control"]] for c in job["comparisons"]]),
            "runs.tsv": sheet(SETTINGS, [[r[k] for k in SETTINGS] for r in job["runs"]])}


ANSWERS = ("values.tsv", "control_found.txt", "done.txt")


def read_output(folder: Path, job: dict[str, Any], exact: bool = True) -> dict[str, Any]:
    """The script's answer in the form that the Python recipes give. `exact`: it must be the R of our package list."""
    try:
        deseq2, r, *notes = (folder / "done.txt").read_text(encoding="utf-8").splitlines()
        assert re.fullmatch(r"\d+(\.\d+){1,3}", deseq2) and re.fullmatch(r"\d+(\.\d+){1,3}", r) and notes
        values: list[dict[str, Any]] = [{} for _ in job["runs"]]
        with open(folder / "values.tsv", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                k = int(row["run"]) - 1
                assert 0 <= k < len(values) and row["measure"] not in values[k]
                values[k][row["measure"]] = int(row["value"])
        assert all(values) and len({frozenset(v) for v in values}) == 1
        control = [int(n) for n in (folder / "control_found.txt").read_text().split()]
        assert control and all((folder / f"{c['id']}.csv").is_file() for c in job["comparisons"])
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        raise RecipeError("R ended without a complete answer") from None
    if exact and (deseq2, r) != (DESEQ2, R):
        raise RecipeError(f"another R answered: R {r} with DESeq2 {deseq2}, and it should be R {R} with DESeq2 {DESEQ2}")
    return {"program": f"DESeq2 {deseq2} in R {r}", "values": values, "control": control, "notes": notes}


# ---------------------------------------------------------------- the choice
def ways(colab: Any) -> str:
    """The three ways with their state. Nothing is chosen for the person."""
    found = here()
    own = f"R {found['r']} with DESeq2 {found['deseq2']}" + ("" if found["deseq2"] == DESEQ2 else f"; ours is {DESEQ2}, so its numbers can differ a little") if found["deseq2"] else "not possible now: " + missing(found)
    there = ("it is set up in steward.toml" if colab else "needs [compute.colab] in steward.toml first: docs/guides/colab.md")
    return "\n".join([
        "DESeq2 in R, as a second check. You choose; R is not part of Steward.",
        f"  --r here      the R on this computer. {own}. Nothing is downloaded.",
        f"  --r install   R {R} with DESeq2 {DESEQ2}, in a folder of its own: {cost()}. Your own R is not touched. Remove it with: steward recipes remove {RECIPE} --r",
        f"  --r colab     the same versions on a rented machine; {there}. The table of counts, the sample names and which samples share a donor leave this computer. You approve the run first, and it uses some Colab units.",
    ])


def there_script(folder: str) -> str:
    """What the rented machine does: fetch micromamba and the packages, each compared with its sha256, and run the same script."""
    part, sha = MAMBA["linux-64"]
    f = shlex.quote(folder)
    return f"""#!/bin/sh
# Written by Steward. Installs R {R} with DESeq2 {DESEQ2} on a Colab machine from exact packages, and runs recipe.R.
set -eu
W=$(mktemp -d)
curl -fsSL -o "$W/m.tar.bz2" {CHANNEL}/{part}
echo "{sha}  $W/m.tar.bz2" | sha256sum -c -
tar -xjf "$W/m.tar.bz2" -C "$W" bin/micromamba
MAMBA_ROOT_PREFIX="$W/root" "$W/bin/micromamba" create --yes --quiet --no-rc --prefix "$W/env" --file {f}/packages.lock
export LC_ALL=C.UTF-8
unset RHOME R_HOME R_LIBS R_LIBS_USER R_LIBS_SITE R_PROFILE R_PROFILE_USER R_ENVIRON R_ENVIRON_USER || true
curl -fsSL -o "$W/{DATA[0].rsplit('/', 1)[-1]}" {DATA[0]}
echo "{DATA[1]}  $W/{DATA[0].rsplit('/', 1)[-1]}" | sha256sum -c -
"$W/env/bin/R" CMD INSTALL --library="$W/env/lib/R/library" "$W/{DATA[0].rsplit('/', 1)[-1]}"
"$W/env/bin/Rscript" --vanilla {f}/recipe.R {f}
"""
