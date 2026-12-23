"""The final human review of a video (1.5.0, R-98) and `steward video status`.

`review.toml` is a person's record, one entry for each file and version. It is a plain record, not a signature: an agent
could write one by hand. After the person has watched the file and said what they think, `spoken` writes their answers
down with their exact words (decision of 2026-12-22); it never adds an answer of its own. The checks and the review are two separate answers.
"""

from __future__ import annotations

import json
import re
import tomllib
from datetime import date as _date
from typing import Annotated, Any, Literal, Union

from pydantic import Field, ValidationError, field_validator

from .models import Hex64, Strict, Text
from .video import SEES_NOT, VideoPlan, _each, _given, load_plan, printable

RECORD = "review.toml"
QUESTIONS = {
    "scientific_accuracy": "what is said and shown is correct",
    "claim_coverage": "nothing is stated beyond the claims in the plan",
    "narration": "the voice says the script, clearly",
    "visual_accuracy": "the pictures show what the plan says",
    "label_readability": "each label is visible and readable",
    "captions": "the captions match the voice",
    "asset_rights": "every image, sound and font may be used",
}
FACTS = ("scientific_accuracy", "claim_coverage")
# what an approval rests on: a change lapses these answers
LAPSES = {"sha256": tuple(QUESTIONS), "script": tuple(QUESTIONS), "values": tuple(QUESTIONS), "captions": ("captions",),
          "description": FACTS, "claims": FACTS}
NAMES = {"sha256": "the file"}
CHECKS = ("R-16", "R-17", "R-18", "R-19", "R-20", "R-30", "R-97")
Hash = Union[Hex64, Literal[""]]


class Answer(Strict):
    answer: Literal["", "approved", "changes-needed", "not-applicable"] = ""
    note: str = ""


class Answers(Strict):
    scientific_accuracy: Answer = Field(default_factory=Answer)
    claim_coverage: Answer = Field(default_factory=Answer)
    narration: Answer = Field(default_factory=Answer)
    visual_accuracy: Answer = Field(default_factory=Answer)
    label_readability: Answer = Field(default_factory=Answer)
    captions: Answer = Field(default_factory=Answer)
    asset_rights: Answer = Field(default_factory=Answer)


class Entry(Strict):
    output: Text
    reviewer: str = ""
    date: Union[_date, Annotated[str, Field(pattern=r"^(\d{4}-\d{2}-\d{2})?$")]] = ""
    @field_validator("date")
    @classmethod
    def _real(cls, v: Any) -> Any:
        if isinstance(v, str) and v:
            _date.fromisoformat(v)
        return v

    sha256: Hash
    script: Hash
    values: Hash
    captions: Hash = ""
    description: Hash = ""
    claims: Hash
    recorded_by: Literal["", "agent"] = ""  # agent: it wrote down what the reviewer said, given in `words`
    words: str = ""
    answers: Answers = Field(default_factory=Answers)


class ReviewFile(Strict):
    schema_: Literal["steward.video_review/0.1"] = Field(alias="schema")
    reviews: list[Entry] = Field(default_factory=list)


def load(ctx: Any, vv: Any) -> tuple[ReviewFile | None, str | None]:
    rel = vv.rel(RECORD)
    if not (ctx.root / rel).is_file():
        return None, "not a file" if (ctx.root / rel).exists() else None
    try:
        return ReviewFile.model_validate(tomllib.loads(ctx.read(rel).decode("utf-8"))), None
    except ValidationError as e:
        from .models import format_errors

        first = format_errors(e)[0]
        return None, f"{first.get('field', 'record')}: {first.get('message', 'invalid')}"
    except (ValueError, OSError, RecursionError) as e:
        return None, str(e).splitlines()[0]


def current(ctx: Any, name: str, vv: Any, plan: VideoPlan, o: Any) -> dict[str, str]:
    """The hashes a review of this output rests on. Without the file, its hash is the one in the media record."""
    from . import video_media as vm
    from .fsutil import sha256_bytes

    now, _ = vm.inputs(ctx, name, vv, plan, o)
    path, desc = vv.rel(o.file), vv.rel(vv.description)
    if (ctx.root / path).is_file():
        sha = vm.file_sha(ctx, path)
    else:
        rec, _ = vm.load(ctx, vv)
        sha = rec.outputs[o.file].sha256 if rec and o.file in rec.outputs else ""
    claims = [c.model_dump() for c in plan.claims]
    return {"sha256": sha, "script": now["script"] or "", "values": now["values"] or "", "captions": now["captions"] or "",
            "description": sha256_bytes(ctx.read(desc)) if (ctx.root / desc).is_file() else "",
            "claims": vm._hash({"claims": claims, "scenes": [[s.claims, s.no_claims_reason] for s in plan.scenes]})}


def asked(o: Any) -> list[str]:
    return [q for q in QUESTIONS if q != "captions" or o.captions]


def judge(rec: ReviewFile | None, o: Any, now: dict[str, str]) -> dict[str, tuple[str, str, str]]:
    """{question: (state, reviewer, note)}. The newest answer to a question decides, and older ones never replace it.
    States: approved, not-applicable, changes-needed, lapsed, open, note-missing, reviewer-missing."""
    out: dict[str, tuple[str, str, str]] = {}
    mine = [e for e in reversed(rec.reviews if rec else []) if e.output == o.file]
    for q in asked(o):
        e = next((e for e in mine if getattr(e.answers, q).answer), None)
        if e is None:
            out[q] = ("open", "", "")
            continue
        a: Answer = getattr(e.answers, q)
        changed = [NAMES.get(k, k) for k, qs in LAPSES.items() if q in qs and (getattr(e, k) != now[k] or (k == "sha256" and not now[k]))]
        if changed:
            state, note = "lapsed", f"changed since the answer: {', '.join(changed)}"
        elif not is_person(e.reviewer) or not e.date:
            state, note = "reviewer-missing", "the entry needs the name of the person who watched it, and the date"
        elif a.answer != "approved" and not a.note.strip():
            state, note = "note-missing", f"{a.answer} needs a note"
        else:
            state, note = a.answer, a.note
        out[q] = (state, e.reviewer.strip(), note)
    return out


def _by_agent(rec: ReviewFile | None, file: str) -> bool:
    return any(e.output == file and e.recorded_by for e in (rec.reviews if rec else []))


def state_of(answers: dict[str, tuple[str, str, str]]) -> str:
    states = {s for s, _, _ in answers.values()}
    if states <= {"approved", "not-applicable"} and states:
        return "approved"
    return "lapsed" if states <= {"approved", "not-applicable", "lapsed"} and states else "not approved"


def blank(output: str, now: dict[str, str]) -> str:
    lines = ["", "[[reviews]]", f"output = {json.dumps(output, ensure_ascii=False)}", 'reviewer = ""  # the person who watched this file',
             'date = ""  # YYYY-MM-DD']
    lines += [f'{k} = "{now[k]}"' for k in LAPSES]
    lines += ["", "[reviews.answers]  # approved | changes-needed | not-applicable; the last two need a note"]
    lines += [f"# {text}\n{q} = {{ answer = \"\", note = \"\" }}" for q, text in QUESTIONS.items()]
    return "\n".join(lines) + "\n"


HEADER = '''# Review record (schema steward.video_review/0.1). A person watches each finished file, then answers.
# Each entry is for one version of one file. Never change an old entry: `steward video review` adds a new one, and only
# the answers that lapsed, or that asked for changes, need answering again. An answer left empty keeps the earlier one.
schema = "steward.video_review/0.1"
'''


def add(ctx: Any, name: str, vv: Any, plan: VideoPlan) -> tuple[str | None, list[str], list[str]]:
    """(the new text of the record, lines to print, refusals)."""
    from . import video_media as vm

    rec, broken = load(ctx, vv)
    if broken:
        return None, [], [f"{vv.rel(RECORD)} cannot be read ({broken}); correct it first"]
    old = ctx.read(vv.rel(RECORD)).decode("utf-8") if rec else HEADER
    new, done, refused = "", [], []
    for o in plan.outputs:
        if not (ctx.root / vv.rel(o.file)).is_file():
            refused.append(f"{o.file}: the file does not exist, so nobody can review it")
            continue
        missing = vm.inputs(ctx, name, vv, plan, o)[1]
        if missing:
            refused.append(f"{o.file}: the value(s) {', '.join(missing)} cannot be computed")
            continue
        now = current(ctx, name, vv, plan, o)
        last = next((e for e in reversed(rec.reviews if rec else []) if e.output == o.file), None)
        again = last is not None and any(getattr(last.answers, q).answer == "changes-needed" for q in asked(o))
        if last is not None and not again and all(getattr(last, k) == now[k] for k in LAPSES):
            done.append(f"{o.file}: the last entry is for this version; nothing written")
            continue
        new += blank(o.file, now)
        done.append(f"{o.file}: a blank entry was added for this version")
    if not new:
        return None, done, refused
    text = old.rstrip("\n") + "\n" + new
    try:
        ReviewFile.model_validate(tomllib.loads(text))
    except ValueError as e:
        return None, [], [f"{vv.rel(RECORD)}: an entry cannot be added ({str(e).splitlines()[0]}); remove a line such as `reviews = []`"]
    return text, done, refused


_NO_NAME = frozenset("tbd unknown na n a none nobody me user human person reviewer owner the an my your our this that is agent agents assistant bot ai llm model "
                     "claude code codex chatgpt gpt openai anthropic gemini google antigravity copilot muse grok llama mistral deepseek qwen cursor "
                     "sonnet opus haiku fable cli app desktop test for on behalf of in with via user users you system chat approved by v version anonymous".split())
_VERSION = frozenset("m k context xhigh extended astra one two three four five six seven eight nine ten zero high low medium max mini nano pro flash ultra lite thinking preview latest".split())
_AGENT = frozenset("chatgpt gpt llm agent agents subagent subagents assistant chatbot".split())  # never part of a person's name, unlike Claude or Bot


def is_person(name: str) -> bool:
    """Whether a text can be a person's name. "Claude Shannon" is one; "Claude", "Claude Opus 5" and "an AI agent" are not."""
    found = re.findall(r"[^\W\d_]+", name)
    words = [w.casefold() for w in found]
    if words == ["an", "na"] and name.istitle():
        return True
    if any(w in _NO_NAME for w in words[:1]):  # "Claude Opus Five High", but a person may be called Max
        words = [w for w in words if w not in _VERSION] or words[:1]
    if words and all(len(w) == 1 and w.isascii() for w in words) and (len(words) == 1 or name != name.upper() or words == ["a", "i"]):  # "o3", "I", but "J. K."
        return False
    return _given(name) and bool(words) and not any(w in _AGENT for w in words) and not all(w in _NO_NAME for w in words)


def spoken(ctx: Any, name: str, vv: Any, plan: VideoPlan, file: str | None, reviewer: str, words: str, answers: list[str],
           notes: list[str]) -> tuple[str, str, list[str]]:
    """(the new text of the record, the file, the questions still open), or ValueError. Only what the person answered."""
    from . import video_media as vm

    def pairs(items: list[str], what: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for x in items:
            k, sep, v = x.partition("=")
            k = k.strip().replace("-", "_")
            if not sep or k not in QUESTIONS:
                raise ValueError(f"{what} {x!r}: write QUESTION=TEXT, one for each question they answered; there is no shortcut for all. "
                                 f"The questions: {', '.join(QUESTIONS)}")
            if k in out:
                raise ValueError(f"{what}: {k} is given twice")
            out[k] = v.strip()
        return out

    for what, v in (("--reviewer", reviewer), ("--words", words), *(("--note", x) for x in notes)):
        try:
            v.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError(f"{what} holds a character that is not text") from None
    if not is_person(reviewer):
        raise ValueError("--reviewer needs the name of the person who watched the file, not of an agent")
    if not any(c.isalnum() for c in words):
        raise ValueError("--words needs the person's own words")
    said, why = pairs(answers, "--answer"), pairs(notes, "--note")
    if not said:
        raise ValueError("--answer is missing: give each question the person answered")
    files = [o.file for o in plan.outputs]
    if file is None and len(files) != 1:
        raise ValueError(f"--file: name the file the person watched: {', '.join(files)}")
    o = next((o for o in plan.outputs if o.file == (file or files[0])), None)
    if o is None:
        raise ValueError(f"--file {file}: the plan has {', '.join(files)}")
    for q, a in said.items():
        if a not in ("approved", "changes-needed", "not-applicable"):
            raise ValueError(f"{q}={a}: use approved, changes-needed or not-applicable")
        if q not in asked(o):
            raise ValueError(f"{q}: this file has no captions to review")
        if a != "approved" and not why.get(q):
            raise ValueError(f"{q}={a} needs --note {q}=TEXT")
    if extra := [q for q in why if q not in said]:
        raise ValueError(f"--note {extra[0]}: there is no --answer for it")
    rec, broken = load(ctx, vv)
    if broken:
        raise ValueError(f"{vv.rel(RECORD)} cannot be read ({broken}); correct it first")
    if not (ctx.root / vv.rel(o.file)).is_file():
        raise ValueError(f"{o.file}: the file does not exist, so nobody can review it")
    if missing := vm.inputs(ctx, name, vv, plan, o)[1]:
        raise ValueError(f"{o.file}: the value(s) {', '.join(missing)} cannot be computed")
    now = current(ctx, name, vv, plan, o)
    last = next((e for e in reversed(rec.reviews if rec else []) if e.output == o.file), None)
    if last is None:
        raise ValueError(f"{o.file}: run `steward video review {name}` when you hand the file over, before the person watches it")
    if changed := [NAMES.get(k, k) for k, qs in LAPSES.items() if getattr(last, k) != now[k] and any(q in qs for q in said)]:
        raise ValueError(f"{o.file}: {', '.join(changed)} changed since it was handed over; run `steward video review {name}`, show them what changed and ask again")

    def text(v: str) -> str:
        return json.dumps(v, ensure_ascii=False).replace("\x7f", "\\u007f")

    lines = ["", "[[reviews]]", f"output = {text(o.file)}", f"reviewer = {text(reviewer.strip())}", f'date = "{_date.today().isoformat()}"']
    # The hashes of the hand-over, not of now: what these answers do not rest on may have changed, and nobody has seen it yet.
    lines += [f'{k} = "{getattr(last, k)}"' for k in LAPSES]
    lines += ['recorded_by = "agent"  # written down from what the reviewer said', f"words = {text(words.strip())}", "", "[reviews.answers]"]
    lines += [f"{q} = {{ answer = {text(a)}, note = {text(why.get(q, ''))} }}" for q, a in said.items()]
    old = ctx.read(vv.rel(RECORD)).decode("utf-8") if rec else HEADER
    new = old.rstrip("\n") + "\n" + "\n".join(lines) + "\n"
    got = ReviewFile.model_validate(tomllib.loads(new))
    return new, o.file, [q for q, (s, _, _) in judge(got, o, now).items() if s not in ("approved", "not-applicable", "changes-needed")]


# ---------------------------------------------------------------- R-98
def r98(ctx: Any) -> list[Any]:
    """R-98 video.review. A PASS says that a named person's answers are on record for the current files."""
    from .rules import _reason, result
    from .status import Status, combine

    def one(name: str, vv: Any, plan: VideoPlan, rel: str) -> Any:
        causes: list[Any] = []
        details: list[dict[str, Any]] = []

        def add_(status: Any, code: str, value: str, message: str) -> None:
            if status is not None:
                causes.append(status)
            details.append({"code": code, "value": value, "message": message})

        rec, broken = load(ctx, vv)
        if broken:
            add_(Status.FAIL, "R-98.invalid", vv.rel(RECORD), broken)
        elif rec is None or not rec.reviews:
            add_(Status.INCOMPLETE, "R-98.no_review", vv.rel(RECORD), f"no review yet; run: steward video review {name}")
        elif not plan.outputs:
            add_(Status.INCOMPLETE, "R-98.no_output", "outputs", "the plan declares no output file yet")
        else:
            for o in plan.outputs:
                people = set()
                for q, (state, who, note) in judge(rec, o, current(ctx, name, vv, plan, o)).items():
                    text = f"{q}: {note or QUESTIONS[q]}"
                    if state == "open":
                        add_(Status.INCOMPLETE, "R-98.not_answered", o.file, text)
                    elif state == "lapsed":
                        add_(Status.INCOMPLETE, "R-98.lapsed", o.file, text)
                    elif state == "reviewer-missing":
                        add_(Status.INCOMPLETE, "R-98.reviewer_missing", o.file, text)
                    elif state == "note-missing":
                        add_(Status.INCOMPLETE, "R-98.note_missing", o.file, text)
                    elif state == "changes-needed" and _by_agent(rec, o.file):  # their words stay in the private record
                        add_(Status.FAIL, "R-98.changes_needed", o.file, f"{q}: the reviewer asks for changes; the note is in {RECORD}")
                    elif state == "changes-needed":
                        add_(Status.FAIL, "R-98.changes_needed", o.file, text)
                    else:
                        people.add(who)
                if people:
                    by_agent = _by_agent(rec, o.file)
                    add_(None, "R-98.recorded_by", o.file, f"answers recorded by {', '.join(sorted(people))}"
                         + ("; at least one entry was written down by an agent from what they said" if by_agent else ""))
        status = combine(causes)
        return result("R-98", rel, status, _reason(
            status, f"video '{name}': the reviewer asks for changes, or the record is invalid", f"video '{name}': the human review is not complete for the current files",
            f"video '{name}': the review is not known", f"video '{name}': a person's review is on record for every current file"),
            details, ctx.evidence(rel))
    return _each(ctx, "R-98", one)


# ---------------------------------------------------------------- status
FOR_REVIEW = ("R-18.plain_count", "R-18.listed", "R-18.words_not_read", "R-18.dash_to_read", "R-20.answer_to_review", "R-20.resource_absent",
              "R-30.negations_not_read", "R-30.cue_left_out", "R-30.symbols_differ", "R-97.loudness_not_requested", "R-97.inputs_unaffected")


def document(root: Any) -> dict[str, Any] | None:
    """Every video, newest plan first: the checks as in a final check, the human review, and whether both allow a decision."""
    from .engine import evaluate_rules
    from .newest import newest_first
    from .publication import _modified
    from .rules import Ctx
    from .status import Status

    base = Ctx(root)
    evaluate_rules(base, ["R-01"])
    cfg = base.config
    if cfg is None:
        return None
    rows = []
    for name, vv in newest_first(cfg.video.items(), lambda i: _modified(root, i[1].rel(i[1].plan)), lambda i: i[0]):
        ctx = Ctx(root, config=cfg.model_copy(update={"video": {name: vv}}), final=True)
        results = evaluate_rules(ctx, list(CHECKS))
        blocked = [{"rule": r.rule, "status": r.status.value, "reason": r.reason} for r in results
                   if r.status not in (Status.PASS, Status.NOT_APPLICABLE)]
        plan, _ = load_plan(ctx, name, vv)
        rec, broken = load(ctx, vv)
        outputs, states = [], []
        for o in plan.outputs if plan else []:
            try:
                answers = {} if broken else judge(rec, o, current(ctx, name, vv, plan, o))
            except OSError as e:  # one unreadable file does not hide the other videos
                answers, broken = {}, f"{o.file}: a file it rests on cannot be read ({type(e).__name__})"
            state = state_of(answers)
            states.append(state)
            outputs.append({"file": o.file, "exists": (root / vv.rel(o.file)).is_file(), "review": state,
                            "written_by_agent": _by_agent(rec, o.file), "answers": {q: a[0] for q, a in answers.items()}})
        review = "approved" if states and set(states) == {"approved"} else \
            "lapsed" if states and set(states) <= {"approved", "lapsed"} else "not approved"
        rows.append({
            "name": name, "path": vv.rel(vv.plan), "mode": vv.mode,
            "checks": {"state": "blocked" if blocked else "clear", "blocked_by": blocked,
                       "not_applicable": [{"rule": r.rule, "reason": r.reason} for r in results if r.status is Status.NOT_APPLICABLE],
                       "for_review": [{"code": d["code"], "value": str(d.get("value", "")), "message": str(d.get("message", ""))}
                                      for r in results for d in r.details if str(d.get("code", "")) in FOR_REVIEW]},
            "review": {"state": review, "outputs": outputs, "error": broken},
            "publication": "ready for your decision to publish" if not blocked and review == "approved" else "not ready",
        })
    return {"videos": rows, "not_checked": SEES_NOT}


def render(doc: dict[str, Any]) -> str:
    lines = []
    for v in doc["videos"]:
        c = v["checks"]
        lines += [f"video {v['name']} ({v['mode']})  {v['path']}", f"  Checks, as for a final video: {c['state']}"]
        lines += [f"    {b['rule']} {b['status']}: {b['reason']}" for b in c["blocked_by"]]
        lines += [f"    {n['rule']} does not apply: {n['reason']}" for n in c["not_applicable"]]
        lines += [f"    to read: {x['value']}: {x['message']}" for x in c["for_review"]]
        lines.append(f"  Human review: {v['review']['state']}")
        if v["review"]["error"]:
            lines.append(f"    the review cannot be compared: {v['review']['error']}")
        for o in v["review"]["outputs"]:
            still = [f"{q.replace('_', ' ')} ({s})" for q, s in o["answers"].items() if s not in ("approved", "not-applicable")]
            lines.append(f"    {o['file']}{'' if o['exists'] else ' (file not here)'}: review {o['review']}" + (f"; {', '.join(still)}" if still else "")
                         + ("; answers written down by an agent from what the reviewer said" if o["written_by_agent"] else ""))
        lines.append(f"  Publication: {v['publication']}")
    return "\n".join([*lines, doc["not_checked"]])
