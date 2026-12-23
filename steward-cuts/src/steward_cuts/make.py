"""From the approved plan to the finished file. Files are the only interface with the kit's records."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import re
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from steward import video as vd
from steward.engine import evaluate_rules
from steward.fsutil import canonical_json, safe_write
from steward.models import format_errors, load_config
from steward.rules import Ctx
from steward.status import Status
from steward.video_review import is_person

from . import MakerError, __version__, look as lk, render, timing, voice, words
from .stage import Stage

APPROVAL, LOG, WORK = "script-approval.json", "render-log.json", ".maker"
PLAN_RULES = ["R-16", "R-17", "R-18", "R-19", "R-20"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass
class Job:
    root: Path
    cfg: Any
    name: str
    vv: Any
    plan: Any
    text: str
    raw: dict[str, Any]
    shown: dict[str, str]
    rows: list[dict[str, Any]]

    @property
    def folder(self) -> Path:
        return self.root / self.vv.dir

    def ctx(self) -> Any:
        cfg = self.cfg.model_copy(update={"video": {self.name: self.vv}})
        return Ctx(self.root, config=cfg, final=True)

    def save(self, name: str, text: str) -> str:
        safe_write(self.root, self.vv.rel(name), text.encode("utf-8"))
        return self.vv.rel(name)


def find_root(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "steward.toml").is_file():
            return p
    raise MakerError("no steward.toml here; run `steward init --video NAME` in the project first")


def load(root: Path, name: str | None) -> Job:
    try:
        cfg = load_config(root)
    except (ValueError, OSError) as e:
        raise MakerError("steward.toml is not valid; run `steward check config`") from e
    if not cfg.video:
        raise MakerError("no [video.<name>] table in steward.toml; `steward init --video NAME` adds one")
    name = name or (next(iter(cfg.video)) if len(cfg.video) == 1 else None)
    if name not in cfg.video:
        raise MakerError(f"name a video: {', '.join(sorted(cfg.video))}")
    vv = cfg.video[name]
    if name in vd.linked_dirs(root, cfg):
        raise MakerError(f"the folder of video {name} is a link; name the real folder in steward.toml")
    path = root / vv.rel(vv.plan)
    try:
        import tomllib

        text = path.read_bytes().decode("utf-8")  # line ends as they are
        plan = vd.VideoPlan.model_validate(tomllib.loads(text))
    except ValidationError as e:
        f = format_errors(e)[0]
        raise MakerError(f"{vv.rel(vv.plan)}: {f.get('field', '')}: {f.get('message', 'invalid')}") from e
    except (OSError, ValueError) as e:
        raise MakerError(f"{vv.rel(vv.plan)}: {str(e).splitlines()[0]}") from e
    if not plan.scenes:
        raise MakerError("the plan has no scenes yet")
    for s in plan.scenes:  # what a person can read, and what the checks can read quickly
        if len(s.narration) > 2000 or len(s.on_screen) > 40 or any(len(t) > 1000 for t in [*s.on_screen, s.label]):
            raise MakerError(f"scene {s.id!r} is too long; split it (2000 characters of narration, 40 texts of 1000 characters)")
    clean(plan.model_dump(), vv.rel(vv.plan))
    if len(plan.scenes) > 120:
        raise MakerError("more than 120 scenes; make several videos")
    if any(o.captions and Path(o.captions).name in (APPROVAL, LOG) for o in plan.outputs):
        raise MakerError("a caption file has the name of a record")
    vf, comp, errors = vd.registry(Ctx(root, config=cfg), name, vv)
    rows, found = vd.numbers(plan, vf, comp)
    wrong = [d for k, d in found if k in ("fail", "unknown")]
    if errors or wrong:
        first = (errors or wrong)[0]  # why the registry was refused, before what is therefore missing
        raise MakerError(f"the numbers are not ready: {first.get('value', '')}: {first.get('message', 'the values registry cannot be read')}")
    clean(comp.text if comp else {}, "a value")
    return Job(root, cfg, name, vv, plan, text, dict(comp.raw) if comp else {}, dict(comp.text) if comp else {}, rows)


def clean(x: Any, where: str) -> None:
    """Refuses characters that a person cannot see: they could make the script read differently from what is made."""
    if isinstance(x, dict):
        for v in (*x, *x.values()):
            clean(v, where)
    elif isinstance(x, (list, tuple)):
        for v in x:
            clean(v, where)
    elif isinstance(x, str):
        if bad := next((c for c in x if c not in "\n\r\t" and unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs", "Cn")), None):
            raise MakerError(f"{where}: the text {x[:40]!r} holds the invisible character U+{ord(bad):04X}; remove it")


# ---------------------------------------------------------------- the yes to the script
def say_of(job: Job) -> dict[str, str]:
    """The readings that look.toml gives to the voice: a person says yes to them too."""
    say = dict(sorted(lk.load(job.folder, job.plan)[0].say.items())) if (job.folder / "look.toml").is_file() else {}
    clean(say, "look.toml")
    return say


def script_code(job: Job) -> str:
    """A short code of the script. The person's yes is given to the script with this code."""
    return script_hash(job)[:8]


def script_hash(job: Job) -> str:
    """What the person said yes to: the words, the labels, the claims with their sources, and the stage. Not the times."""
    p = job.plan
    return sha(canonical_json({
        "say": say_of(job),
        "content": p.content, "stage": p.stage, "stage_source": p.stage_source, "disclosures": p.disclosures.model_dump(), "audience": p.audience, "language": p.language,
        "scenes": [[s.id, s.kind, s.narration, s.on_screen, s.label, s.representation, s.claims, s.no_claims_reason] for s in p.scenes],
        "claims": [c.model_dump() for c in p.claims], "resources": [r.model_dump() for r in p.resources],
        "values": {k: job.shown.get(k) for k in vd.values_document(job.name, p, _Text(job.shown), job.rows)["values"]},
    }).encode())


class _Text:
    def __init__(self, text: dict[str, str]) -> None:
        self.text = text


def approve(job: Job, by: str, said: str, code: str) -> str:
    if not is_person(by) or not any(c.isalnum() for c in said):
        raise MakerError("an approval needs the name of the person, not of an agent (--by), and their own words (--script-approved)")
    if code.strip().lower() != script_code(job):
        raise MakerError(f"the yes was for script {code!r}, but the script is now {script_code(job)}: it changed after it was shown. Show it again and ask again")
    try:  # an earlier yes stays in the record
        old = json.loads((job.folder / APPROVAL).read_text(encoding="utf-8"))
        before = [*old.pop("earlier", []), old]
    except (OSError, ValueError, AttributeError, TypeError):
        before = []
    doc = {"schema": "steward.video_script_approval/0.1", "earlier": before, "video": job.name, "script": script_hash(job), "approved_by": by.strip(),
           "words": said.strip(), "date": date.today().isoformat(), "written_by": "steward-cuts; not a signature"}
    return job.save(APPROVAL, canonical_json(doc))


def approved(job: Job) -> str | None:
    """None when the current script has a yes, else what is missing."""
    path = job.folder / APPROVAL
    how = "Show the person the script, the claims with their sources and the stage. After their yes, add --by NAME --script-approved \"their words\" --code CODE; `steward-cuts script` prints the code"
    if not path.is_file():
        return f"nobody has said yes to this script yet. {how}"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        same = doc["script"] == script_hash(job)
    except (OSError, ValueError, KeyError, TypeError):
        return f"{APPROVAL} cannot be read. {how}"
    return None if same else f"the script, a claim or a number changed after the yes. {how}"


def ready_for_a_yes(job: Job) -> None:
    if bad := plan_problems(job, before_voice=True):
        raise MakerError("the plan does not pass its checks yet, so no yes was written down:\n" + "\n".join(bad))


# ---------------------------------------------------------------- the steps
def prepare(job: Job, speaker: Any = None) -> tuple[Job, Any, Any, Any, Any]:
    """Voice, then times. Writes the times into the plan and the caption files. (job again, times, look, theme, voice)"""
    look, theme = lk.load(job.folder, job.plan)
    for rel in (WORK, f"{WORK}/voice", LOG, APPROVAL, *(x for o in job.plan.outputs for x in (o.file, o.captions) if x)):
        real(job.folder, rel)
    silent = look.voice.name == "none"
    said = job.plan.disclosures.ai_voice.used
    if said is silent and isinstance(said, bool):
        raise MakerError("the plan says that " + ("an AI voice is used, but look.toml has no voice" if silent else "no AI voice is used, but the maker speaks with one")
                         + "; correct disclosures.ai_voice in video.toml")
    v = voice.Silent(job.plan.language) if silent else speaker or voice.Kokoro(look.voice.name, look.voice.speed, job.plan.language)
    cache = job.folder / WORK / "voice"
    tm = timing.build(job.plan, job.shown, look, lambda text: voice.cached(v, text, cache))
    for wide in sorted({o.format == "16:9" for o in job.plan.outputs}):  # find a drawing problem before anything is written
        render.rehearse(Stage(job.plan, tm, look, theme, job.shown, job.raw, job.folder, wide))
    log = _log(job)
    new = timing.write_plan(job.text, tm)
    caps = {}
    for o in job.plan.outputs:
        if o.captions:
            if not any(s.lines for s in tm.scenes):
                raise MakerError(f"{o.captions}: there is no narration, so there are no captions; remove `captions` from the output")
            text = timing.captions(tm, o.captions.lower().endswith(".vtt"))
            path = job.folder / o.captions
            if path.is_dir():
                raise MakerError(f"{o.captions} is a folder")
            if path.exists():
                old = path.read_bytes()
                if old != text.encode() and sha(old) != log.get("captions", {}).get(o.captions):
                    raise MakerError(f"{o.captions} was edited, or not written by the maker; rename or remove it first")
            caps[o.captions] = text
    if (job.folder / job.vv.plan).read_bytes() != job.text.encode():
        raise MakerError(f"{job.vv.plan} was edited while the voice was being made; nothing was written. Run it again")
    if new != job.text:
        job.save(job.vv.plan, new)
    for name, text in caps.items():
        job.save(name, text)
    if caps:
        log["captions"] = log.get("captions", {}) | {n: sha(t.encode()) for n, t in caps.items()}
        _save_log(job, log)
    again = load(job.root, job.name)
    if script_hash(again) != script_hash(job) or again.shown != job.shown or again.raw != job.raw:
        raise MakerError("the script or a number changed while the voice was being made. Run it again")
    return again, tm, look, theme, v


def real(folder: Path, rel: str) -> None:
    """Refuses a link anywhere on the way: the maker writes inside the video's folder only."""
    at = folder
    for part in Path(rel).parts:
        at = at / part
        if at.is_symlink():
            raise MakerError(f"{at.relative_to(folder)} is a link; the maker writes inside the video's folder only")


def untouched(job: Job) -> None:
    """Refuses to replace a video that the maker did not write, or that a person changed."""
    known = _log(job).get("outputs", {})
    for o in job.plan.outputs:
        path = job.folder / o.file
        row = known.get(o.file) or {}
        if path.exists() and (not path.is_file() or voice.sha(path) not in (row.get("sha256"), row.get("replaces", "none"))):
            raise MakerError(f"{o.file} is not the file that the maker wrote; rename or remove it first")


def describe(job: Job, about: str | None) -> str:
    """The text under the video: `about`, or what stands there now, then the sources and disclosures. An edited file is kept."""
    from steward import video_package as pk

    path = job.folder / job.vv.description
    first = " ".join((about or "").split())
    if not first and path.is_file():
        first = path.read_text(encoding="utf-8").split("\n\n")[0].strip()
    files = pk.build(job.ctx(), job.vv, job.plan)
    if first:
        rest = files[job.vv.description].split("\n\n", 1)
        files[job.vv.description] = first + ("\n\n" + rest[1] if len(rest) > 1 else "\n")
    _, kept = pk.write(job.root, job.vv, files)
    return f"\n{', '.join(kept)} was edited by hand and stays as it is." if kept else ""


def _log(job: Job) -> dict[str, Any]:
    try:
        doc = json.loads((job.folder / LOG).read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_log(job: Job, log: dict[str, Any]) -> None:
    job.save(LOG, canonical_json({"schema": "steward.video_render/0.1", "video": job.name} | {k: v for k, v in log.items() if k not in ("schema", "video")}))


TIMES = {"R-16.quiz_times", "R-16.past_end", "R-16.scene_times", "R-16.scene_overlap", "R-16.quiz_pause"}


def plan_problems(job: Job, before_voice: bool = False) -> list[str]:
    """What the plan's checks refuse. Before the voice was made, its times are rough: the maker sets them."""
    ctx = job.ctx()
    out = []
    pause = {s.id for s in job.plan.scenes if s.min_pause_s is None}  # the maker does not write this one
    for r in evaluate_rules(ctx, PLAN_RULES):
        if r.status not in (Status.PASS, Status.NOT_APPLICABLE):
            if before_voice and r.details and all(d.get("code") in TIMES and not (d["code"] == "R-16.quiz_times" and d.get("value") in pause) for d in r.details):
                continue
            out.append(f"{r.rule} {r.status.value}: {r.reason}")
            out += [f"    {d.get('value', '')}: {d.get('message', '')}" for d in r.details
                    if d.get("message") and d.get("code") not in ("R-18.plain_count", "R-18.listed")][:6]
    return out


def look_files(job: Job, look: Any, theme: Any) -> dict[str, str | None]:
    """The files that decide how the video looks, with their hashes."""
    names = ["look.toml", look.theme, *(s.file for s in look.scenes), theme.logo, theme.heading_font, theme.text_font]
    return {f: voice.sha(job.folder / f) if (job.folder / f).is_file() else None for f in dict.fromkeys(names) if f}


def make(job: Job, say: Any = print, speaker: Any = None) -> list[str]:
    """Render every output of the plan. Gives the names of the files."""
    if missing := approved(job):
        raise MakerError(missing)
    if not job.plan.outputs:
        raise MakerError("the plan declares no [[outputs]] yet")
    render.possible(job.plan.outputs)
    untouched(job)
    wanted, yes = job.plan.duration_s, script_hash(job)
    inputs = look_files(job, *lk.load(job.folder, job.plan))  # before they are used, so that the log names what was drawn
    job, tm, look, theme, v = prepare(job, speaker)
    say(f"voice: {len([1 for s in tm.scenes for _ in s.lines])} sentences, {tm.total:g} s ({v.id})")
    if isinstance(wanted, (int, float)) and abs(wanted - tm.total) > job.plan.duration_tolerance_s:
        say(f"the plan said {wanted:g} s; the voice needs {tm.total:g} s, and the plan now says so. To shorten it, cut words.")
    if bad := plan_problems(job):
        raise MakerError("the plan does not pass its checks:\n" + "\n".join(bad))
    job.save("values.json", canonical_json(vd.values_document(job.name, job.plan, _Text(job.shown), job.rows)))
    done, outs = [], {}
    with tempfile.TemporaryDirectory(dir=job.folder, prefix=".maker-") as tmp:  # all files, or none
        for n, o in enumerate(job.plan.outputs):
            stage = Stage(job.plan, tm, look, theme, job.shown, job.raw, job.folder, o.format == "16:9")
            part = Path(tmp) / str(n) / Path(o.file).name
            info = render.write(stage, o, part, look.music, say)
            outs[o.file] = info | {"sha256": voice.sha(part), "size": list(o.size), "fps": o.fps}
        now = load(job.root, job.name)
        if script_hash(now) != yes or approved(job) or inputs != look_files(job, look, theme) or inputs != look_files(job, *lk.load(job.folder, now.plan)):
            raise MakerError("the script, a number or the look changed while the video was being made; no video was replaced. Run it again")
        log = _log(job) | {
            "outputs": outs, "voice": {"id": v.id, "files": getattr(v, "files", {}), "sentences": len([1 for s in tm.scenes for _ in s.lines])},
            "inputs": inputs | {"script": yes}, "fonts": {p.name: voice.sha(p) for p in dict.fromkeys(stage.fonts.files.values())}, "tools": tools(),
            "music": "computed by the maker" if look.music else "none"}
        untouched(job)
        # The log comes first and also names the files that are being replaced: whenever this stops, both versions are the maker's own.
        old = {o.file: voice.sha(job.folder / o.file) for o in job.plan.outputs if (job.folder / o.file).is_file()}
        _save_log(job, log | {"outputs": {f: d | ({"replaces": old[f]} if f in old else {}) for f, d in outs.items()}, "finished": False})
        for n, o in enumerate(job.plan.outputs):
            real(job.folder, o.file)
            (job.folder / o.file).parent.mkdir(parents=True, exist_ok=True)
            os.replace(Path(tmp) / str(n) / Path(o.file).name, job.folder / o.file)
            done.append(o.file)
            say(f"wrote {job.vv.rel(o.file)}")
    _save_log(job, log | {"finished": True})
    return done


def tools() -> dict[str, str]:
    out = {"steward-cuts": __version__, "python": platform.python_version(), "system": f"{platform.system()} {platform.machine()}"}
    for p in ("bio-steward", "skia-python", "onnxruntime", "numpy"):
        try:
            out[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            out[p] = "not installed as a package"
    import subprocess

    for t, a in (("ffmpeg", "-version"), ("espeak-ng", "--version")):
        try:
            head = subprocess.run([t, a], capture_output=True, text=True, timeout=20).stdout.splitlines()[0]
            m = re.search(r"\d+(\.\d+)+", head)
            out[t] = m.group(0) if m else head[:60]
        except (OSError, IndexError, subprocess.TimeoutExpired):
            out[t] = "not found"
    return out


def preview(job: Job, speaker: Any = None) -> tuple[Any, list[tuple[Path, list[tuple[float, str]]]]]:
    """Voice, times and contact sheets, without a video file. Needs no yes: the person may want to see it first."""
    job, tm, look, theme, _ = prepare(job, speaker)
    out = []
    for old in (job.folder / WORK).glob("sheet-*.png"):  # a format that is no longer planned
        old.unlink()
    for wide in sorted({o.format == "16:9" for o in job.plan.outputs}):
        path = job.folder / WORK / f"sheet-{'16x9' if wide else '9x16'}.png"
        stage = Stage(job.plan, tm, look, theme, job.shown, job.raw, job.folder, wide)
        out.append((path, render.sheet(stage, path)))
    return tm, out


def script_text(job: Job) -> str:
    """The script as a person reads it before saying yes."""
    p, out = job.plan, []
    out += [f"Video: {job.name}", (f"Research stage: {p.stage} ({p.stage_source})" if p.content == "research" else "General content: a story, a case or a description, no research results of our own")
            + f"   Audience: {p.audience}", ""]
    for n, s in enumerate(p.scenes, 1):
        said = " ".join(words.shown(x, job.shown) for x in words.sentences(s.narration))
        out.append(f"{n}. {s.id}  ({s.representation})" + (f"  [{s.label}]" if s.label else "") + ("  (quiz)" if s.kind == "quiz" else ""))
        out.append(f"   Voice:  {said or '(silent)'}")
        out += [f"   Screen: {words.resolve(t, job.shown)}" for t in s.on_screen]
        out.append(f"   Claims: {', '.join(s.claims) or 'none: ' + (s.no_claims_reason or 'no reason given')}")
    out += ["", "Claims"]
    for c in p.claims:
        out += [f"- {c.id} ({c.origin}, {c.status}): {c.text}", f"    sources: {', '.join(c.sources) or c.no_source_reason or 'NONE'}"]
    if not p.claims:
        out.append("- none")
    if p.resources:
        out += ["", "Links", *(f"- {r.title} ({r.kind}): {', '.join(x for x in (r.url, r.identifier) if x)}   shown in: {', '.join(r.show)}" for r in p.resources)]
    count = sum(len(words.shown(x, job.shown).split()) for s in p.scenes for x in words.sentences(s.narration))
    quiz = sum(max(s.min_pause_s or 0, timing.MIN_PAUSE) for s in p.scenes if s.kind == "quiz")
    told = [(k.replace("_", " "), getattr(p.disclosures, k)) for k in ("ai_voice", "ai_visuals", "own_interest")]
    out += ["", "Disclosures", *(f"- {k}: " + (d.text if d.used is True else "no" if d.used is False else str(d.used)) for k, d in told),
            f"- altered or synthetic content, as the platform asks: {p.disclosures.altered_content_answer}"]
    if say := say_of(job):
        out += ["", "The voice reads", *(f"- {w} as: {s}" for w, s in say.items())]
    out += ["", f"About {round(count / 2.6 + quiz + 1.2 * len(p.scenes))} seconds ({count} words). The voice decides the exact length.",
            f"Script code: {script_code(job)}   (it changes when any of this changes)"]
    # one entry is one line: a line break inside a text must not look like a line of this script
    return "\n".join(x[:len(x) - len(x.lstrip(" "))] + re.sub(r"\s*[\n\r\t\v\f\x1c-\x1e\x85\u2028\u2029]\s*", " ", x.lstrip(" ")).rstrip() for x in out)
