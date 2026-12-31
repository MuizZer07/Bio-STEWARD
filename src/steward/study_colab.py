"""1.8.0 (STW-098): the R check of a study on a Google Colab machine.

Steward writes the files of the job into the study's folder and adds the run to the queue. A person approves it as every Colab run
(`steward runs approve`), `steward run --queue` does the work, and `steward study go ID --r colab --yes` takes the answer in."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import recipes_r as rx
from . import recipes_run as rr
from .study_paper import Claims, Step, StudyPaperError, folder

LEAST_HOURS = 2


def _time(root: Path, cfg: Any, claims: Claims, step: Step) -> tuple[int, int]:
    """(minutes we expect, hours at most): half an hour for the installation, then the work on a slower machine."""
    import math

    from .study_go import minutes_for

    minutes = 30 + 2 * minutes_for(root, claims, step, rr.load(rx.RECIPE))
    return minutes, max(1, int(min(max(LEAST_HOURS, math.ceil(2.5 * minutes / 60)), colab.max_hours if (colab := getattr(cfg.compute, "colab", None)) else LEAST_HOURS)))


def _folder(cfg: Any, study: str, step: Step, now: str) -> str:
    return f"{folder(cfg, study)}/r-colab/{step.id}-{now[:8]}"


def _drop(ident: str) -> str:
    return f'steward runs drop {ident} --reason "to start again"'


def _files(root: Path, cfg: Any, study: str, step: Step, job: dict[str, Any], now: str) -> dict[str, bytes]:
    """Everything the machine gets besides the table, by its path in the project."""
    rel = _folder(cfg, study, step, now)
    own = {name: text.encode() for name, text in rx.files(job, step.inputs["table"].path).items()}
    own |= {"recipe.R": rx.script().read_bytes(), "packages.lock": rx.lock("linux-64").read_bytes(), "there.sh": rx.there_script(rel).encode()}
    return {f"{rel}/{name}": data for name, data in own.items()}


def _entry(root: Path, cfg: Any, study: str, step: Step, now: str) -> dict[str, Any] | None:
    """The newest queue entry of this step and plan that was not dropped."""
    from . import run_queue

    label = f"study {study}: {step.id} in R on Colab, plan {now[:8]}"
    mine = [i for i in run_queue.fold(run_queue.read(root, cfg)).values() if i["label"] == label and i["closed"] != "dropped"]
    return mine[-1] if mine else None


def _outcome(root: Path, cfg: Any, entry: dict[str, Any]) -> dict[str, Any]:
    """How the entry's run ended; empty while there is none."""
    from .run_queue import run_entries

    return next((e for e in reversed(run_entries(root, cfg)) if entry["run"] and e.get("kind") == "outcome" and e.get("run") == entry["run"]), {})


def _steps(claims: Claims) -> list[Step]:
    return [s for s in claims.steps if s.recipe == rx.RECIPE]


def prepare(root: Path, cfg: Any, study: str, claims: Claims, now: str) -> str | None:
    """Write the job and add it to the queue, or say what is still to do; None when every step came back."""
    from .fsutil import safe_write
    from .study_go import _job

    said, waits = [], False
    for step in _steps(claims):
        entry = _entry(root, cfg, study, step, now)
        if entry is None:
            job, _ = _job(root, root, claims, step, rr.load(rx.RECIPE), claims.runs())
            files, rel = _files(root, cfg, study, step, job, now), _folder(cfg, study, step, now)
            for path, data in {f"{rel}/.gitignore": b"*\n", **files}.items():
                safe_write(root, path, data)
            uploads = [x for f in [*files, step.inputs["table"].path] for x in ("--upload", f)]
            outputs = [x for n in (*rx.ANSWERS, *(f"{c.id}.csv" for c in step.comparisons)) for x in ("--output", f"{rel}/{n}")]
            minutes, hours = _time(root, cfg, claims, step)
            done = subprocess.run([sys.executable, "-P", "-m", "steward.cli", "runs", "add", "--repo", str(root), "--title", f"DESeq2 in R for the study {study}, step {step.id}",
                                   "--label", f"study {study}: {step.id} in R on Colab, plan {now[:8]}", "--estimate-min", str(minutes), "--on", "colab", "--machine", "cpu", "--max-hours", str(hours),
                                   *uploads, *outputs, "--", "sh", f"{rel}/there.sh"], cwd=root, capture_output=True, text=True)
            if done.returncode:
                raise StudyPaperError(f"the run could not be added: {done.stderr.strip().removeprefix('steward: ')}\nThe files it needs: {rel}/* and {step.inputs['table'].path}")
            entry = _entry(root, cfg, study, step, now)
            assert entry is not None
        ended = _outcome(root, cfg, entry).get("status")
        if ended != "finished":
            waits, i = True, entry["id"]
            said.append(f"{i} ({step.id}): " + (
                f"its run ended as {ended}. See its log, then {_drop(i)} and start here again" if ended else
                "its run has not ended yet" if entry["run"] else
                f"nothing has left this computer yet. To go on: steward runs approve {i} (a person does this), then steward run --queue {i}"))
    return "\n".join([*said, f"Afterwards: steward study go {study} --r colab --yes \"…\" takes the numbers in."]) if waits else None


def collect(root: Path, cfg: Any, study: str, step: Step, job: dict[str, Any], now: str) -> tuple[Path, str]:
    """The folder with the answer, and the run that made it. The job must still be the one that this plan makes."""
    entry = _entry(root, cfg, study, step, now)
    if entry is None or _outcome(root, cfg, entry).get("status") != "finished":
        raise StudyPaperError(f"step {step.id} has not come back from Colab")
    sent = {step.inputs["table"].path: step.inputs["table"].sha256}
    for path, data in _files(root, cfg, study, step, job, now).items():
        p = root / path
        if p.is_symlink() or not p.is_file() or p.read_bytes() != data:
            raise StudyPaperError(f"{path} is not what this plan sends to Colab; add the run again: {_drop(entry['id'])}")
        sent[path] = hashlib.sha256(data).hexdigest()
    left = {str(k): str(v).removeprefix("sha256:") for k, v in ((entry["last"] or {}).get("code") or {}).items()}
    if odd := [p for p, sha in sent.items() if left.get(p) != sha]:       # files put back afterwards do not make it this plan's run
        raise StudyPaperError(f"run {entry['run']} was made with another {odd[0]} than this plan names; add the run again: {_drop(entry['id'])}")
    back = root / _folder(cfg, study, step, now)
    for name, sha in (_outcome(root, cfg, entry).get("outputs") or {"no output": ""}).items():
        p = root / name
        if p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            raise StudyPaperError(f"{name} is not what run {entry['run']} brought back")
    return back, str(entry["run"])
