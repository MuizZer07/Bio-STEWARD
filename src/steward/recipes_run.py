"""1.8.0 (STW-097): the tested recipes of the studies, and the environment they run in.

A recipe is a folder in `steward/recipes`: its description, one script, the lock file it uses, and a small made-up example with
its known answer. Steward itself never imports a recipe or a package of one. The environment is built from the lock file (exact
versions, by hash) with uv, only after a person has seen the size and said yes, and `steward recipes remove` deletes it."""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tomllib
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Literal

from pydantic import Field

from .models import Strict, Text

HOME = Path(__file__).with_name("recipes")
PYTHON = "3.12"
MOST_MB, MOST_MINUTES = 2048, 240     # above these Steward stops: section S3 of the specification
UV_HELP = "https://docs.astral.sh/uv/getting-started/installation/"


class RecipeError(ValueError):
    """Something the person can correct; the message says what."""


class RecipeSetting(Strict):
    id: Text
    text: Text
    options: list[Text] = Field(default_factory=list)   # empty: a number that the paper or the plan gives
    is_a: Literal["number", "whole", "share", "fold"] = "number"   # whole: a count; share: 0.05 or 5%; fold: 1.5, or log2 1
    only: dict[Text, list[Text]] = Field(default_factory=dict)      # needed only where another setting has one of these values


class Recipe(Strict):
    schema_: Literal["steward.recipe/0.1"] = Field(alias="schema")
    id: Text
    title: Text
    about: Text
    version: Text
    lock: Text
    download_mb: int
    disk_mb: int
    memory_mb: int
    minutes: int                       # for a table of `cells` values (rows x samples); larger ones take longer
    cells: int
    inputs: list[Text]
    groups: list[Text]                 # the group names it needs; empty: any
    comparisons: bool = False
    control_pairs: Text | None = None  # it can compare each donor with themselves; then this is its control
    lists: bool = False                # takes ranked lists beside its inputs
    measures: list[Text]
    control: Text
    control_runs: int
    cannot: list[Text]
    licences: Text
    settings: list[RecipeSetting]

    @property
    def lock_path(self) -> Path:
        return HOME / "env" / f"{self.lock}.lock"


RECIPE_IN_R = "rnaseq-counts"


def names() -> list[str]:
    return sorted(p.parent.name for p in HOME.glob("*/recipe.toml"))


def load(name: str) -> Recipe:
    if name not in names():
        raise RecipeError(f"no recipe {name!r}; there are: {', '.join(names())}")
    return Recipe.model_validate(tomllib.loads((HOME / name / "recipe.toml").read_text(encoding="utf-8")))


# ---------------------------------------------------------------- the environment
def cache() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or ""
    return (Path(base) if os.path.isabs(base) else Path.home() / ".cache") / "bio-steward" / "recipes"


def environment(recipe: Recipe) -> Path:
    sha = hashlib.sha256(recipe.lock_path.read_bytes()).hexdigest()[:12]
    return cache() / f"{recipe.lock}-{sha}-py{PYTHON}-{sys.platform}-{platform.machine().lower()}"


def python_of(env: Path) -> Path:
    return env / "bin" / "python"


def is_ready(env: Path) -> bool:
    return (env / "steward-recipe.json").is_file() and python_of(env).exists()


def size_mb(path: Path) -> float:
    return sum(p.lstat().st_size for p in path.rglob("*") if not p.is_dir()) / 1e6


def _uv_env() -> dict[str, str]:
    """No setting of the person's own uv, pip or Python: the lock file alone decides, from the public index."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("UV_", "PIP_", "PYTHON", "VIRTUAL_ENV", "CONDA_"))}


@contextmanager
def _alone(env: Path) -> Iterator[None]:
    env.parent.mkdir(parents=True, exist_ok=True)
    with open(env.parent / f".{env.name}.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _uv(*args: str) -> None:
    try:
        done = subprocess.run(["uv", *args], env=_uv_env(), capture_output=True, text=True, timeout=1800)
    except FileNotFoundError:
        raise RecipeError(f"uv is not installed; it builds the recipe's environment. Install it ({UV_HELP}) and try again") from None
    except subprocess.TimeoutExpired:
        raise RecipeError("building the environment took longer than 30 minutes") from None
    if done.returncode:
        last = [line for line in done.stderr.strip().splitlines() if line.strip()][-4:]
        raise RecipeError("the environment could not be built: " + " ".join(last)[:600])


def build(recipe: Recipe) -> Path:
    """Build the environment, or give the one that is there. Half-built ones are never used."""
    env = environment(recipe)
    if is_ready(env):
        return env
    free = shutil.disk_usage(next(p for p in [env, *env.parents] if p.exists())).free / 1e6
    if free < 3 * recipe.disk_mb + 500:
        raise RecipeError(f"{free:,.0f} MB are free on this disk; the environment needs {3 * recipe.disk_mb + 500:,} to be safe")
    with _alone(env):
        if is_ready(env):
            return env
        if env.exists():
            shutil.rmtree(env)      # our own, left from a build that stopped
        try:
            _uv("venv", "--no-config", "--python", PYTHON, str(env))
            _uv("pip", "sync", "--no-config", "--python", str(python_of(env)), "--require-hashes", "--only-binary", ":all:",
                "--index-url", "https://pypi.org/simple", str(recipe.lock_path))
        except BaseException:
            shutil.rmtree(env, ignore_errors=True)
            raise
        (env / "steward-recipe.json").write_text(json.dumps({"lock": recipe.lock, "mb": round(size_mb(env))}) + "\n")
    return env


def remove(recipe: Recipe) -> float:
    env = environment(recipe)
    if not env.is_dir() or env.is_symlink():
        raise RecipeError(f"nothing is installed for {recipe.id}")
    with _alone(env):
        mb = size_mb(env)
        shutil.rmtree(env)
    return mb


def cost(recipe: Recipe) -> str:
    env = environment(recipe)
    if is_ready(env):
        return f"its environment is installed ({size_mb(env):,.0f} MB)"
    return f"downloads about {recipe.download_mb} MB from PyPI and takes about {recipe.disk_mb} MB on disk, once (Python {PYTHON} too, where it is missing)"


def weak(recipe: Recipe) -> str | None:
    """Why this computer may be too small, in a sentence; None when it is not."""
    import psutil

    have = psutil.virtual_memory()
    if have.total / 1e6 < recipe.memory_mb:
        return f"this computer has {have.total / 1e9:.0f} GB of memory and the recipe can need {recipe.memory_mb / 1000:.0f} GB"
    if have.available / 1e6 < recipe.memory_mb / 2:
        return f"only {have.available / 1e9:.1f} GB of memory are free now; close something first"
    return None


# ---------------------------------------------------------------- one job
def command_line(recipe: Recipe, env: Path, job: Path, out: Path) -> list[str]:
    return [str(python_of(env)), "-I", str(HOME / recipe.id / "recipe.py"), str(job), str(out)]


def read_output(path: Path, runs: int) -> dict[str, Any]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(doc["program"], str) and len(doc["values"]) == runs and all(isinstance(v, dict) for v in doc["values"])
        assert all(type(n) is int for n in doc["control"])
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        raise RecipeError("the recipe ended without a complete answer") from None
    return doc


def test(name: str, in_r: bool = False) -> tuple[bool, list[str]]:
    """The recipe's own small example against its known answer. Its environment must be there."""
    import tempfile

    recipe = load(name)
    env, folder = environment(recipe), HOME / name / "example"
    if not in_r and not is_ready(env):
        raise RecipeError(f"nothing is installed for {name} yet: steward recipes install {name}")
    job = json.loads((folder / "job.json").read_text(encoding="utf-8"))
    known_r = job.pop("known_r", None)
    known = known_r if in_r else job.pop("known")
    job.pop("known", None)
    job["inputs"] = {k: str(folder / v) for k, v in job["inputs"].items()}
    with tempfile.TemporaryDirectory(prefix="steward-recipe-") as t:
        (Path(t) / "job.json").write_text(json.dumps(job))
        command, setting = command_line(recipe, env, Path(t) / "job.json", Path(t) / "out.json"), _uv_env()
        if in_r:
            from . import recipes_r as rx

            command, setting = rx.program("install")
            command = [*command, str(rx.script()), t]
            for f, text in rx.files(job, job["inputs"]["table"]).items():
                (Path(t) / f).write_text(text, encoding="utf-8")
        done = subprocess.run(command, cwd=t, env=setting, capture_output=True, text=True, timeout=600)
        if done.returncode:
            raise RecipeError(f"the example stopped: {' '.join(done.stderr.split())[-400:] or done.returncode}")
        out = rx.read_output(Path(t), job) if in_r else read_output(Path(t) / "out.json", len(job["runs"]))
    said, ok = [out["program"]], True
    for i, want in enumerate(known["values"]):
        for k, v in want.items():
            got = out["values"][i].get(k)
            good = got == v if isinstance(v, str) else got is not None and abs(got - v) <= known["within"]
            ok &= good
            said.append(f"{'ok ' if good else 'NOT'} {k}: {got}, known {v}")
    found = sorted(out["control"])
    middle = found[len(found) // 2] if found else math.inf
    ok &= middle <= known["control_most"]
    said.append(f"{'ok ' if middle <= known['control_most'] else 'NOT'} control finds {', '.join(map(str, found))}")
    return ok, said


# ---------------------------------------------------------------- the commands
def add_parser(sub: Any, common: Any) -> None:
    a = sub.add_parser("recipes", parents=[common], help="the tested recipes for studies: list, show, install, test, remove")
    s = a.add_subparsers(dest="recipes_command", required=True)
    s.add_parser("list", parents=[common], help="the recipes, and what is installed")
    for verb, text in (("show", "what a recipe does, its settings, its size and what it cannot do"), ("install", "build a recipe's environment, after a yes"),
                       ("test", "run a recipe's small example against its known answer"), ("remove", "delete a recipe's environment")):
        p = s.add_parser(verb, parents=[common], help=text)
        p.add_argument("recipe")
        if verb != "show":
            p.add_argument("--r", action="store_true", help="the R for the second check instead of the Python packages (rnaseq-counts only)")
        if verb == "install":
            p.add_argument("--yes", action="store_true", help="a person has seen the size and agreed")


def _in_r(args: Any, recipe: Recipe) -> int:
    from . import recipes_r as rx
    from .status import EXIT_FAIL, EXIT_OK

    if recipe.id != rx.RECIPE:
        raise RecipeError(f"only {rx.RECIPE} has a check in R")
    env = rx.environment()
    if args.recipes_command == "remove":
        print(f"R for {recipe.id}: {rx.remove():,.0f} MB removed")
    elif args.recipes_command == "test":
        ok, said = test(recipe.id, in_r=True)
        print("\n".join(said))
        return EXIT_OK if ok else EXIT_FAIL
    elif not rx.is_ready(env) and not args.yes:
        print(f"R {rx.R} with DESeq2 {rx.DESEQ2}: {rx.cost()}.\nNothing was downloaded. To go on: steward recipes install {recipe.id} --r --yes\nAn agent asks the person first.")
    else:
        env = rx.build()
        print(f"R {rx.R} with DESeq2 {rx.DESEQ2}: installed, {size_mb(env):,.0f} MB in {re.sub('^' + re.escape(str(Path.home())), '~', str(env))}\nNext: steward recipes test {recipe.id} --r")
    return EXIT_OK


def cmd_recipes(args: Any) -> int:
    from .status import EXIT_DATAERR, EXIT_FAIL, EXIT_OK

    try:
        if args.recipes_command == "list":
            for n in names():
                r = load(n)
                print(f"{r.id:<18} {r.title}\n{'':<18} {cost(r)}")
                if r.id == RECIPE_IN_R:
                    from . import recipes_r as rx

                    print(f"{'':<18} second check in R, if you choose it: {rx.cost()}")
            return EXIT_OK
        r = load(args.recipe)
        if getattr(args, "r", False):
            return _in_r(args, r)
        if args.recipes_command == "show":
            print(f"{r.title} ({r.id} {r.version})\n{r.about}\n\nSize: {cost(r)}\nMemory: up to {r.memory_mb / 1000:.0f} GB · time: about {r.minutes} min for a usual study")
            print("Settings (a paper's own, or each option is run):")
            for x in r.settings:
                print(f"  {x.id}: {x.text}" + (f" ({', '.join(x.options)})" if x.options else " (a number)") + (f", only with {' or '.join(f'{k} = ' + ' or '.join(v) for k, v in x.only.items())}" if x.only else ""))
            print(f"Numbers: {', '.join(r.measures)}\nControl: {r.control}\nCannot: {'; '.join(r.cannot)}\nLicences: {r.licences}")
        elif args.recipes_command == "install":
            if not is_ready(environment(r)) and not args.yes:
                print(f"{r.title}: {cost(r)}.\nNothing was downloaded. To go on: steward recipes install {r.id} --yes\nAn agent asks the person first.")
                return EXIT_OK
            env = build(r)
            print(f"{r.id}: installed, {size_mb(env):,.0f} MB in {re.sub('^' + re.escape(str(Path.home())), '~', str(env))}\nNext: steward recipes test {r.id}")
        elif args.recipes_command == "test":
            ok, said = test(r.id)
            print("\n".join(said))
            return EXIT_OK if ok else EXIT_FAIL
        else:
            shared = [n for n in names() if n != r.id and load(n).lock == r.lock]
            print(f"{r.id}: {remove(r):,.0f} MB removed" + (f" (also used by {', '.join(shared)})" if shared else "") + ". uv keeps the downloaded packages in a cache of its own: uv cache clean")
    except (RecipeError, OSError) as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR
    return EXIT_OK
