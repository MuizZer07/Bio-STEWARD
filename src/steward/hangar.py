"""The Hangar (1.8.0, STW-102): what Bio-STEWARD can do for this project, what is on, and what is still done by hand.

The cards are in hangar.toml. What to suggest comes from fixed signs in files on this computer: no model, no network, and every
suggestion names the file that caused it. `on`, `off` and `import` say first what they would do and write only after a yes. An import
never changes or removes the file it reads. "Not for me" is kept in .steward/, for this person only."""

from __future__ import annotations

import fnmatch
import hashlib
import html
import json
import os
import posixpath
import re
import subprocess
import tomllib
from bisect import bisect_right
from datetime import date, datetime, timezone
from collections import Counter
from pathlib import Path
from typing import Any

from .fsutil import escapes_root, git_run, iter_repo_files, safe_write
from .resources import skills_dir

HERE = Path(__file__).resolve().parent
MUTED = ".steward/hangar.json"
MOST = 3                      # suggestions at one time
LARGEST = 400_000             # bytes of a file that is looked into
READ = 20_000_000             # characters of scripts that are looked through for one sign
FILES = 20_000                # files that are looked at by name
NOT_OURS = {"node_modules", "tests", "test", "fixtures", "examples", "example", "templates", "vendor", "third_party", "archive", "evidence", "snapshot", "snapshots", "dist", "build", "site-packages"}
FIXED = ("checks", "toolkit")  # always there, never switched off


class HangarError(Exception):
    pass


# ---------------------------------------------------------------- the cards
def cards() -> list[dict[str, Any]]:
    return tomllib.loads((HERE / "hangar.toml").read_text(encoding="utf-8"))["module"]


def card(module: str) -> dict[str, Any]:
    found = next((c for c in cards() if module.lower() in (c["id"], c["name"].lower())), None)
    if found is None:
        raise HangarError(f"no module {module!r}; there are: {', '.join(c['id'] for c in cards())}")
    return found


def words(c: dict[str, Any]) -> int:
    """The words that an agent loads in every session when the module's skills are here: the skills' descriptions."""
    total = 0
    for name in c["skills"]:
        m = re.search(r"^description:\s*(.+)$", (skills_dir() / name / "SKILL.md").read_text(encoding="utf-8"), re.M)
        total += len(m.group(1).split()) if m else 0
    return total


# ---------------------------------------------------------------- what is on
def _plain(root: Path, rel: str) -> str | None:
    """A file of the project, never through a link and never a huge one."""
    p = root / rel
    try:
        if escapes_root(rel) or p.resolve() != root.resolve() / rel or not p.is_file() or p.stat().st_size > LARGEST:
            return None
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def files(root: Path) -> list[str]:
    """What git knows here, or every file when git cannot say; without folders of tests, examples and other people's code."""
    try:
        got = git_run(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        names = [n.decode("utf-8", "surrogateescape") for n in got.stdout.split(b"\0") if n] if got.returncode == 0 else None
    except OSError:
        names = None
    every = list(names if names is not None else iter_repo_files(root))
    others = tuple(f.removesuffix("steward.toml") for f in every if f.endswith("/steward.toml"))   # a project inside this one looks after itself
    out = []
    for rel in every:
        if not any(p in NOT_OURS or p.startswith(".") for p in rel.split("/")[:-1]) and not (others and rel.startswith(others)):
            out.append(rel)
            if len(out) >= FILES:
                break
    return sorted(set(out))


def folders(root: Path) -> list[Path]:
    """The folders that agents of this project read their skills from, each once; a link to another one does not count."""
    from .init import _configured_skills

    found = []
    for rel in dict.fromkeys([*_configured_skills(root)[:1], ".agents/skills", ".claude/skills"]):
        p = root / rel
        if not escapes_root(rel) and p.is_dir() and p.resolve() == root.resolve() / rel:
            found.append(p)
    return found


def _count(n: int, one: str, more: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def _seen(root: Path, cfg: Any, c: dict[str, Any], names: list[str]) -> str | None:
    """How the project uses the module, in a few words; None when it does not."""
    from . import decisions, records, story

    i = c["id"]
    if i == "decisions":
        got = decisions.recorded(root, cfg)
        return f"{_count(len(got), 'decision')}, the last one from {got[0]['date']}" if got else None
    if i == "runs":
        rel, ended, last = cfg.run.ledger if cfg.run else "development/runs.jsonl", set(), ""
        p = root / rel
        if not escapes_root(rel) and p.is_file() and p.resolve() == root.resolve() / rel:
            with open(p, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and e.get("run_id"):
                        ended.add(str(e["run_id"]))
                        last = str(e.get("time") or last)
        return f"{_count(len(ended), 'run')}, the last one from {last[:10]}" if ended else ("set up in steward.toml, no run yet" if cfg.run else None)
    if i == "studies":
        n = len(records.load_studies(root, cfg)[0]) if cfg.studies else 0
        return _count(n, "study", "studies") if n else None
    if i == "story":
        return "the story is there" if (root / story.story_path(cfg)).is_file() else None
    if i in ("paper", "talk", "video"):
        there = list(getattr(cfg, i))
        return f"{_count(len(there), i)}: {', '.join(there[:3])}" if there else None
    if i == "tasks":
        globs = cfg.tasks.specs if cfg.tasks else [f"{cfg.paths.records.rstrip('/')}/tasks/*.md"]
        n = sum(any(fnmatch.fnmatch(f, g) for g in globs) for f in names)
        return _count(n, "task") if n else None
    if i == "signing":
        return "the approvals of this project are signed" if cfg.policy else None
    if i in FIXED:
        return "always there"
    mine = [t for t in c["tables"] if t in cfg.model_fields_set and getattr(cfg, t, None)]
    return "set up in steward.toml" if mine else None


def _has_skills(root: Path, c: dict[str, Any]) -> bool:
    return bool(c["skills"]) and any(all((d / s / "SKILL.md").is_file() for s in c["skills"]) for d in folders(root))


# ---------------------------------------------------------------- what is done by hand
SKIP_NUMBER = re.compile(r"\\(?:\w*ref|cite\w*|label|input|include\w*|usepackage|documentclass|vspace|hspace|begin|end|url|href)\*?(?:\[[^\]]*\])*(?:\{[^}]*\})*|(?<!\\)%[^\n]*")
NUMBER = re.compile(r"(?<![\w.\\{-])\d[\d,]*(?:\.\d+)?(?![\w}])")
ACCESSION = re.compile(r"[\"'/=](GSE\d{3,}|PRJ[END][AB]\d{3,}|SRP\d{4,}|E-MTAB-\d{3,})")
ADR = re.compile(r"(?:^|/)(?:adr|adrs|decisions)/[^/]+\.md$|(?:^|/)adr[-_]?\d+[^/]*\.md$", re.I)
NOTES = re.compile(r"(?:^|/)(?:[^/]*[-_ ])?decisions?(?:[-_ ]?(?:log|records?|made))?\.md$", re.I)
HEAD = re.compile(r"^ {0,3}(#{1,6})\s+(.*)$")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
FIRST = re.compile(r"^[\[(]?(\d{4}-\d{2}-\d{2})(?:[\])]|\b)(?:\s*[:—–]\s*|\s+-\s+|[.,]?\s+)?(.*)$")      # a date counts at the start of a heading ...
LAST = re.compile(r"[\[(](\d{4}-\d{2}-\d{2})[\])]")                                  # ... or alone in brackets at its end
FACT = re.compile(r"^[\s>*_-]*(date|decided|status)\b[\s*_]*[:=][\s*_\"']*(.*?)[\s*_\"']*$", re.I)
YES = ("accepted", "approved", "decided", "done", "agreed", "adopted", "final", "implemented")
NO = ("superseded", "deprecated", "reject", "replaced", "withdr", "revok", "revert", "obsolete", "abandon", "no longer", "not ", "never", "|")
AFTER_YES = re.compile(r"\d{4}-\d{2}-\d{2}|\bsupersedes\b.*|\bby(?: [\w.-]+){1,4}$|\b(?:on|at|in|as of|since|unanimously)\b")
JOURNAL = re.compile(r"\W*(?:(?:the|our|my|project|team|lab|meeting|design|architecture|architectural|technical|decisions?|change|session|daily|weekly|of|and)\W+)*"
                     r"(?:decisions?|logs?|records?|notes|journal|changelog)(?:\s+(?:we\s+)?made)?[\W\d]*", re.I)      # a file's own title, not a decision
NO_NAME = re.compile(r"\W*(?:(?:next|last)\s+)?(?:review(?:ed)?|meeting|deadline|due|expiry|updated?)\W*", re.I)      # a date below these is not of a decision
UNREAD = re.compile(r"^\W*(?:status|state)\W*$|^\W*(?:\w+\s+){0,2}(?:status|state)[\W_]*[:=|]|^[\s>-]*(?:\*\*|__)(?:status|state)\b", re.I)                          # a status in a table, for example
META = re.compile(r"^[\w .-]+:|^\s|^- |^#\s|^$")


def _exact(root: Path, rel: str) -> str | None:
    """The file's text, whatever its size, or None for a link, or for bytes that are not UTF-8: nothing is guessed that is copied."""
    p = root / rel
    try:
        if escapes_root(rel) or p.resolve() != root.resolve() / rel or not p.is_file():
            return None
        return p.read_bytes().decode("utf-8").removeprefix("\ufeff").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None


def _same(text: str) -> str:
    """For comparing: without line breaks."""
    return " ".join(text.split())


def _headings(text: str) -> list[tuple[int, int, str]]:
    from .decisions import markdown_lines

    return [(n, len(m[1]), _name(m[2])) for n, line in markdown_lines(text) if (m := HEAD.match(line))]


def _name(heading: str) -> str:
    """Without the closing marks of "## Title ##"; the one in "Use C#" stays."""
    whole = heading.strip()
    while (bare := whole.rstrip("#")) != whole and (not bare or bare[-1].isspace()):
        whole = bare.rstrip()
    return whole


def _day(text: str) -> str | None:
    """The date that the text begins with, when there is such a day."""
    try:
        return date.fromisoformat(m.group(0)).isoformat() if (m := DAY.match(text.strip())) else None
    except ValueError:
        return None


def _titled(title: str) -> tuple[str | None, str]:
    """(the day of the decision, its name). A date elsewhere in the heading can be anything: a deadline, for example."""
    if (m := FIRST.match(title)) and _day(m[1]):
        return m[1], m[2].strip()
    if (m := LAST.fullmatch(title[-12:])) and _day(m[1]) and title[:-12].strip():
        return m[1], title[:-12].strip()
    return None, title


def _refused(status: str) -> bool:
    """Only a clear yes, or no status at all, makes a decision. After the yes only a day, a name or what it supersedes may stand."""
    said = " ".join(re.sub(r"~~.*?~~", " ", status).lower().split())
    if any(w in said for w in NO):
        return True
    if not status.strip():
        return False
    m = re.search(r"[a-z]+", said)
    return m is None or m[0] not in YES or re.search(r"[a-z]", AFTER_YES.sub(" ", said[m.end():])) is not None


def _hidden(lines: list[str], shown: dict[int, str]) -> tuple[set[int], int]:
    """The lines of HTML comments: an example there is no decision. And where one never ends."""
    out: set[int] = set()
    at = 1
    while at <= len(lines):
        line = re.sub(r"`[^`]*`", "", lines[at - 1]) if at in shown and "<!--" in lines[at - 1] else ""
        if "<!--" in line:
            begins = line.lstrip().startswith("<!--")
            closed = "-->" in line[line.rindex("<!--"):]
            end = at if closed else next((n for n in range(at + 1, len(lines) + 1) if "-->" in lines[n - 1]), 0)
            if not end:
                return out, at
            out |= set(range(at if begins else at + 1, end + 1))
            at = end
        at += 1
    return out, 0


def _read(text: str, rel: str, log: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    """The decisions of one file, whole, and what in it is not taken. A heading makes one when it has a date, or a line "Date:" of
    its own, or a part "Date" below it; an ADR's title also takes the date of the front matter or of the file's name. What stands
    under a heading belongs to it, except for the decisions in it. `log`: our own log, where no status counts."""
    from .decisions import markdown_lines

    lines, shown = text.splitlines(), dict(markdown_lines(text + "\nend"))
    hidden, never = (set(), 0) if log else _hidden(lines, shown)
    front = lines.index("---", 1) + 1 if lines[:1] == ["---"] and "---" in lines[1:60] else 0
    if not all(META.match(x) for x in lines[1:front - 1]):
        front = 0                                                # a line across the page, not front matter
    heads = [h for h in _headings(text) if h[0] > front and h[0] not in hidden]
    plain = {n: m for n, line in shown.items() if n > front and n not in hidden and len(line) < 400 and (m := FACT.match(line))}
    adr = ADR.search(rel) is not None and not log
    head = {m[1].lower(): m[2].strip().strip("\"'") for x in lines[1:front] if (m := re.match(r"^(title|date|status|state)\s*:\s*(.*)$", x, re.I))}
    left = [] if len(lines) + 1 in shown else [f"{rel}: a code block in it never ends, so what follows it counts as part of it"]
    if never:
        left.append(f"{rel}, line {never}: a comment that never ends")
    for key in ("status", "state"):
        if not log and key in head and _refused(head[key] or "?"):
            return [], [f"{rel}: its status " + (f"is “{head[key][:40]}”" if head[key] else "cannot be read")]

    for at in range(front + 1, heads[0][0] if heads else len(lines) + 1) if adr else ():      # above the title, or no title
        words_ = plain[at][2] or "?" if at in plain and plain[at][1].lower() == "status" else "?" if at in shown and at not in hidden and UNREAD.match(lines[at - 1]) else ""
        if _refused(words_):
            return [], [f"{rel}: its status " + ("cannot be read" if words_ == "?" else f"is “{words_[:40]}”")]

    ends, parent = [len(lines) + 1] * len(heads), [None] * len(heads)
    up: list[int] = []
    for k, (n, level, _) in enumerate(heads):
        while up and heads[up[-1]][1] >= level:
            ends[up.pop()] = n
        parent[k] = up[-1] if up else None                       # type: ignore[call-overload]
        up.append(k)

    known: list[dict[str, str]] = [{} for _ in heads]            # the date that a heading's own lines say
    said: list[tuple[int, str]] = []                             # each word on a status: (line, words)
    status = [False] * len(heads)                                # is it the part "Status", or inside of it?
    words = [False] * len(heads)                                 # does it have text of its own?
    for k, (n, _, title) in enumerate(heads):
        until = heads[k + 1][0] if k + 1 < len(heads) else len(lines) + 1
        for at in range(n + 1, until):
            if at in plain:
                key = plain[at][1].lower()
                known[k].setdefault("date" if key == "decided" and _day(plain[at][2]) else key, plain[at][2])
                said += [(at, plain[at][2] or "?")] if key == "status" else []
            elif re.search(r"\w", lines[at - 1]):
                words[k] = True
                if at in shown and at not in hidden and UNREAD.match(lines[at - 1]):
                    said.append((at, "?"))
        under = [(at, lines[at - 1].strip()) for at in range(n + 1, until) if lines[at - 1].strip() and at not in hidden]
        if (name := title.strip().lower().strip(":")) == "status":
            said += [(n, x) for _, x in under]
            status[k] = True
        elif (over := parent[k]) is not None and status[over]:    # type: ignore[call-overload]
            said.append((n, title))
            status[k] = True
        elif (m := FACT.match(title)) and m[1].lower() == "status":
            said.append((n, m[2] or "?"))
            status[k] = True
        elif name == "date" and under and (over := parent[k]) is not None:
            known[over].setdefault("date", under[0][1])           # type: ignore[index]

    top = next((k for k, h in enumerate(heads) if h[1] == 1), None)
    found: dict[int, tuple[str, str]] = {}                       # heading -> (day, name)
    below = [False] * len(heads)                                 # does it hold another decision?
    for k in range(len(heads) - 1, -1, -1):
        day, name = _titled(heads[k][2]) if not status[k] else (None, "status")
        if day is None and not NO_NAME.fullmatch(name[:200]) and name.strip().lower() not in ("status", "date") and not (k == top and JOURNAL.fullmatch(name[:200])) and (words[k] or not below[k]):
            day = _day(known[k].get("date", ""))
        if day:
            found[k] = (day, name)
        if (day or below[k]) and (over := parent[k]) is not None:
            below[over] = True
    if adr and top is not None and top not in found and not JOURNAL.fullmatch(heads[top][2][:200]):
        day = _day(head.get("date", "")) or (None if found else _day(rel.rpartition("/")[2]))
        if day and (words[top] or not found):
            found[top] = (day, heads[top][2])
    meta = "\n".join(f"- {x}" for x in lines[1:front - 1] if x.strip() and (top is not None or not re.match(r"title\s*:", x, re.I))) if front and adr else ""
    if adr and not found:
        day, name = _day(head.get("date", "")) or _day(rel.rpartition("/")[2]), head.get("title", "")
        if heads and top is not None or not day or not name:
            return [], [*left, f"{rel}: it has no {'date' if not day else 'title'}"]
        if any(_refused(words_) for _, words_ in said):
            return [], [*left, f"{rel}: its status is not a clear yes"]
        return [{"date": day, "title": name, "body": f"{meta}\n\n" + "\n".join(lines[front:]).strip("\n"), "path": rel, "line": 1}], left

    owner: list[int | None] = [None] * (len(lines) + 2)          # line -> the innermost decision that it belongs to
    for k in sorted(found):
        owner[heads[k][0]:ends[k]] = [k] * (ends[k] - heads[k][0])
    no: dict[int, str] = {}                                      # heading -> a status that is not a clear yes
    starts = [h[0] for h in heads]
    for at, words_ in said:
        k = bisect_right(starts, at) - 1
        while k >= 0 and k not in found and (status[k] or heads[k][2].strip().lower().strip(":") in ("metadata", "meta")) and parent[k] is not None:
            k = parent[k]                                        # type: ignore[assignment]
        if _refused(words_):                              # it counts for its own part, and for the decision that holds it
            for of in (k, owner[at]):
                if of is not None and of >= 0:
                    no.setdefault(of, words_)
    for k in range(len(heads)):                                  # what stands under a no is no decision either
        if (over := parent[k]) is not None and over in no:
            no.setdefault(k, no[over])
    own: dict[int, list[str]] = {k: [] for k in found}
    used, outside = bool(meta) and top in found, 0
    for at in range(front + 1 if used or not front else 2, len(lines) + 1):
        if (k := owner[at]) is None:
            outside += 0 if at in shown and HEAD.match(lines[at - 1]) and at not in hidden and at > front else len(re.findall(r"\w+", lines[at - 1]))
        elif at != heads[k][0]:
            own[k].append(lines[at - 1])
    out: list[dict[str, Any]] = []
    for k in sorted(found):
        (day, name), n, body = found[k], heads[k][0], "\n".join(own[k]).strip("\n")
        if used and k == top:
            body = f"{meta}\n\n{body}"
        if not name and not body.strip():
            left += [] if below[k] else [f"{rel}, line {n}: a date and nothing else"]
        elif not log and k in no:
            left.append(f"{rel}, line {n}: its status " + ("cannot be read" if no[k] == "?" else f"is “{no[k][:40]}”"))
        else:
            out.append({"date": day, "title": name or "(no title)", "body": body, "path": rel, "line": n})
    left += [f"{rel}, line {n}: the date in “{title[:50]}” may not be the day of the decision" for n, _, title in heads if owner[n] is None and DAY.search(title)]
    left += [f"{rel}, line {n}: “{title[:50]}” has no date" for k, (n, _, title) in enumerate(heads) if owner[n] is None and not below[k] and not words[k] and not DAY.search(title)]
    if outside:
        left.append(f"{rel}: {_count(outside, 'word')} outside the decisions with a date")
    return out, left


def _key(e: dict[str, Any], body: str) -> tuple[str, str, str]:
    return e["date"], _same(e["title"]), _same(body)


def _by_hand(root: Path, cfg: Any, names: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
    """The decisions that stand in other files, and what was seen there and is not taken. Those already in the log are left out."""
    from .integrity import decision_logs

    logs = decision_logs(root, cfg)
    out: list[dict[str, Any]] = []
    left: list[str] = []
    for rel in names:
        if rel in logs or not (ADR.search(rel) or NOTES.search(rel)) or (root / rel).is_symlink():
            continue
        text = _exact(root, rel)
        if text is None:
            left.append(f"{rel}: it is not UTF-8 text, or it cannot be read")
            continue
        got, other = _read(text, rel)
        out += got
        left += other
    seen: dict[tuple[str, str, str], str] = {}
    if out:                                                      # equal, not only contained: "no" also stands inside other words
        have = {_key(e, re.sub(r"\A- \*\*Taken from:\*\* [^\n]*\n*", "", e["body"])) for rel in logs for e in _read(_exact(root, rel) or "", rel, log=True)[0]}
        new: list[dict[str, Any]] = []
        for e in out:
            key = _key(e, _body(e))
            if key in seen:
                left.append(f"{e['path']}, line {e['line']}: the same decision stands in {seen[key]} too")
            elif key not in have:
                new.append(e)
                seen[key] = e["path"]
        out = new
    return out, left


def _papers(root: Path, cfg: Any, names: list[str]) -> list[tuple[str, list[tuple[int, str, str]]]]:
    """LaTeX papers that Steward does not know, with the numbers typed into them: [(file, [(line, number, words around)])]."""
    known = ["" if posixpath.normpath(d) == "." else posixpath.normpath(d) + "/" for d in [p.dir for p in cfg.paper.values()] + [t.dir for t in cfg.talk.values()]]
    out = []
    for rel in names:
        if not rel.lower().endswith(".tex") or any(rel.startswith(k) if k else "/" not in rel for k in known):
            continue
        text = _plain(root, rel)
        if text is None or "\\documentclass" not in text or re.search(r"\\documentclass[^{]*\{(?:beamer|letter|scrlttr2|moderncv)\}|\\opening\{|\\begin\{letter\}|^\s*Dear\s", text, re.M):
            continue
        found, inside = [], False
        for n, line in enumerate(text.splitlines(), 1):
            inside = inside or "\\begin{document}" in line
            clean = SKIP_NUMBER.sub("", line)
            if inside:
                found += [(n, m.group(0), " ".join("".join(c if c.isprintable() else " " for c in clean).split())[:120]) for m in NUMBER.finditer(clean) if not re.fullmatch(r"(?:19|20)\d\d|\d", m.group(0))]
        if len(found) >= 5:
            out.append((rel, found))
    return out


def _signs(root: Path, cfg: Any, names: list[str]) -> list[dict[str, Any]]:
    """Everything that could be suggested, the most certain first."""
    out: list[dict[str, Any]] = []

    def add(module: str, kind: str, title: str, why: str, file: str) -> None:
        out.append({"module": module, "kind": kind, "title": title, "why": why, "file": file, "command": f"steward hangar {kind} {module}"})
    if hand := _by_hand(root, cfg, names)[0]:
        where = list(dict.fromkeys(e["path"] for e in hand))
        add("decisions", "import", f"Copy {_count(len(hand), 'decision')} from {where[0]}{f' and {len(where) - 1} more' if len(where) > 1 else ''} into the decision log",
            "Then you and your agent find them in one place. Your file stays as it is.", where[0])
    if papers := _papers(root, cfg, names):
        rel, found = papers[0]
        add("paper", "import", f"Tie the {len(found)} numbers in {rel} to your result files", "Then you see when a result changes and the text does not. Your text stays as it is.", rel)
    if not cfg.studies and (hits := _first(root, [n for n in names if not n.rpartition("/")[2].startswith("test_")], (".py", ".r", ".sh", ".ipynb", ".smk", ".nf"), ACCESSION, 2)):
        add("studies", "on", f"Keep a record of the public data that you use, such as {hits[1]}", f"{hits[0]} and another script name public data, and there is no study record.", hits[0])
    if not cfg.run and (hits := _first(root, names, (".sh", ".sbatch", ".slurm"), re.compile(r"^[^#\n]*\bnohup\b|^#SBATCH\b", re.M))):
        add("runs", "on", "Start long jobs with limits and a record", f"{hits[0]} starts a long job, and nothing writes down how it ended.", hits[0])
    if not cfg.licence and any(f in names for f in ("LICENSE", "LICENSE.md", "LICENSE.txt")) and (lock := next((f for f in ("uv.lock", "poetry.lock", "requirements.txt") if f in names), None)):
        add("licence", "on", "Check that the licences of your packages fit yours", f"{lock} lists packages, and nobody compares their licences.", lock)
    readme = next((f for f in names if f.lower() == "readme.md"), None)
    if readme and _seen(root, cfg, card("story"), names) is None and (n := len((_plain(root, readme) or "").split())) >= 1200:
        add("story", "on", "Give newcomers a short story of the project", f"{readme} has {n:,} words, and there is no short explanation.", readme)
    return [s for s in out if s["kind"] != "on" or not (_has_skills(root, c := card(s["module"])) or c["tables"] and getattr(cfg, c["tables"][0], None))]


def _first(root: Path, names: list[str], endings: tuple[str, ...], what: re.Pattern[str], least: int = 1) -> tuple[str, str] | None:
    """The first file that shows the sign, once `least` files do."""
    found, room = [], READ
    for rel in [n for n in names if n.lower().endswith(endings)][:2000]:
        text = _plain(root, rel) or ""
        room -= len(text)
        if room < 0:              # `steward next` asks this too, and nobody waits for a suggestion
            break
        if m := what.search(text):
            found.append((rel, m.group(m.lastindex or 0).strip()))
            if len(found) >= least:
                return found[0]
    return None


def _muted(root: Path) -> dict[str, dict[str, str]]:
    try:
        doc = json.loads(_plain(root, MUTED) or "{}")
        return {str(k): v for k, v in doc["no"].items() if isinstance(v, dict)}
    except (ValueError, KeyError, AttributeError, TypeError):
        return {}


def _muted_whole(root: Path) -> bool:
    try:
        doc = json.loads(_plain(root, MUTED) or "")
        return isinstance(doc, dict) and isinstance(doc.get("no"), dict) and all(isinstance(v, dict) for v in doc["no"].values())
    except ValueError:
        return False


def mute(root: Path, module: str, why: str | None, undo: bool = False) -> str:
    if (root / MUTED).exists() and not _muted_whole(root):
        raise HangarError(f"{MUTED} is damaged. Remove it, and say it again")
    c, now = {"id": "all", "name": "Every module"} if module == "all" else card(module), _muted(root)
    if undo:
        if c["id"] != "all" and "all" in now:
            return "All suggestions are switched off here. Switch them on again first: steward hangar undo all"
        if now.pop(c["id"], None) is None:
            return f"{c['name']} may be suggested already."
    else:
        now[c["id"]] = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%d"), **({"why": why.strip()} if why and why.strip() else {})}
    safe_write(root, MUTED, (json.dumps({"no": now}, indent=1, ensure_ascii=False) + "\n").encode())
    return f"{c['name']} may be suggested again." if undo else f"{c['name']} is not suggested here any more. Changed your mind: steward hangar undo {c['id']}"


def suggestions(root: Path, cfg: Any, names: list[str] | None = None) -> list[dict[str, Any]]:
    no = _muted(root)
    if "all" in no:
        return []
    return [s for s in _signs(root, cfg, files(root) if names is None else names) if s["module"] not in no][:MOST]


# ---------------------------------------------------------------- the documents
def document(root: Path, cfg: Any) -> dict[str, Any]:
    names, out = files(root), []
    for c in cards():
        seen, skills = _seen(root, cfg, c, names), _has_skills(root, c)
        out.append({"id": c["id"], "name": c["name"], "group": c["group"], "line": c["line"], "on": seen is not None or skills, "seen": seen or ("your agent knows it, nothing recorded yet" if skills else None),
                    "switch": _switch(root, cfg, c), "words": words(c), "download": c.get("download"), "guide": c["guide"]})
    return {"project": cfg.steward.project, "suggestions": suggestions(root, cfg, names), "modules": out,
            "not_for_me": [{"module": k, "at": str(v.get("at", "")), "why": v.get("why")} for k, v in sorted(_muted(root).items())]}


def _switch(root: Path, cfg: Any, c: dict[str, Any]) -> str | None:
    """What a switch would do now: `on`, `off`, or nothing (the module needs no setup, or its files are the person's own)."""
    if c["id"] in FIXED:
        return None
    if _has_skills(root, c):
        return "off"
    if folders(root) and c["skills"] or c.get("table") and not getattr(cfg, c["tables"][0]):
        return "on"
    return None


def render(doc: dict[str, Any]) -> str:
    out = [f"Hangar: find tools for this project ({doc['project']})", ""]
    if doc["suggestions"]:
        out.append("Suggested for this project")
        for s in doc["suggestions"]:
            out += [f"  {s['title']}", f"    {s['why']}", f"    {s['command']}        not for me: steward hangar no {s['module']}"]
        out.append("")
    on = [m for m in doc["modules"] if m["on"]]
    out.append(f"On in this project ({len(on)})")
    out += [f"  {m['id']:<12} {m['name']}: {m['seen']}" for m in on]
    out += ["", f"Available ({len(doc['modules']) - len(on)})"]
    group = None
    for m in doc["modules"]:
        if not m["on"]:
            if m["group"] != group:
                group = m["group"]
                out.append(f"  {group}")
            out.append(f"    {m['id']:<12} {m['line']}")
    return "\n".join([*out, "", "How one works: steward hangar manual NAME"])


def picture(c: dict[str, Any]) -> str:
    """What goes in, what Steward does, what comes out."""
    def lines(text: str, most: int = 24) -> list[str]:
        rows, row = [], ""
        for w in text.split():
            if row and len(row) + len(w) + 1 > most:
                rows.append(row)
                row = w
            else:
                row = f"{row} {w}".strip()
        return [*rows, row]
    boxes = (("You give", c["gives"], "#f4f6f8", "#5b6475"), ("Steward", c["does"], "#e8f3ec", "#1d7a4e"), ("You get", c["gets"], "#f4f6f8", "#5b6475"))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 150" role="img" aria-label="{html.escape("; ".join(f"{h}: {t}" for h, t, _, _ in boxes))}" font-family="system-ui, sans-serif">',
           '<rect width="720" height="150" rx="10" fill="#ffffff"/>']
    for n, (head, text, fill, edge) in enumerate(boxes):
        x = 20 + n * 240
        out += [f'<rect x="{x}" y="20" width="200" height="110" rx="10" fill="{fill}" stroke="{edge}"/>', f'<text x="{x + 100}" y="44" text-anchor="middle" font-size="13" font-weight="bold" fill="{edge}">{head}</text>']
        out += [f'<text x="{x + 100}" y="{66 + 18 * k}" text-anchor="middle" font-size="14" fill="#1d2330">{html.escape(t)}</text>' for k, t in enumerate(lines(text))]
        if n:
            out.append(f'<path d="M{x - 34} 75h22m-8 -6l8 6l-8 6" fill="none" stroke="#1d7a4e" stroke-width="2"/>')
    return "\n".join([*out, "</svg>"]) + "\n"


def manual(root: Path | None, cfg: Any, module: str) -> dict[str, Any]:
    c = card(module)
    return {**{k: c[k] for k in ("id", "name", "group", "line", "when", "gives", "does", "gets", "say", "start", "commands", "guide")}, "words": words(c), "download": c.get("download"),
            "switch": _switch(root, cfg, c) if root is not None and cfg is not None else None, "seen": _seen(root, cfg, c, files(root)) if root is not None and cfg is not None else None, "picture": picture(c)}


def render_manual(m: dict[str, Any]) -> str:
    cost = ([f"{m['words']} words that your agent loads in every session"] if m["words"] else []) + ([m["download"]] if m["download"] else [])
    out = [f"{m['name']}: the manual", m["line"], "", f"  {m['gives']}  →  {m['does']}  →  {m['gets']}", "", f"When            {m['when']}", f"Tell your agent \"{m['say']}\"", f"Or yourself     {m['start']}",
           f"Commands        {', '.join('steward ' + c for c in m['commands']) or 'steward check'}", f"Costs           {'; '.join(cost) or 'nothing until you use it'}"]
    if m["seen"]:
        out.append(f"Here            {m['seen']}")
    if m["switch"]:
        out.append(f"Switch {m['switch']:<9}steward hangar {m['switch']} {m['id']}")
    return "\n".join([*out, f"Guide           https://github.com/MuizZer07/Bio-STEWARD/blob/main/{m['guide']}"])


# ---------------------------------------------------------------- on, off, import: first said, then done
class Step:
    """One change: a new file, more lines at the end of a file, or a file of ours that goes."""

    def __init__(self, verb: str, path: str, data: bytes = b"", note: str = ""):
        self.verb, self.path, self.data, self.note = verb, path, data, note

    def line(self) -> str:
        return f"  {self.verb:<8} {self.path}{'  ' + self.note if self.note else ''}"


def _skill_files(name: str) -> dict[str, bytes]:
    base = skills_dir() / name
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def _toml(root: Path) -> str:
    text = _exact(root, "steward.toml")
    if text is None:
        raise HangarError("steward.toml cannot be read as UTF-8 text, or it is a link")
    return text


def _add_table(root: Path, block: str) -> Step:
    text = _toml(root)
    try:
        tomllib.loads(text.rstrip("\n") + "\n\n" + block)
    except tomllib.TOMLDecodeError as e:
        raise HangarError(f"steward.toml cannot take this table: {e}") from None
    return Step("add to", "steward.toml", ("\n" + block).encode(), " ".join(block.split("\n")[:1]))


ASKS = "The checks will ask for what is still missing there, so the gate can say NO-GO until it is filled in"


def on(root: Path, cfg: Any, module: str) -> tuple[list[Step], list[str]]:
    from .init import AG_BEGIN

    c, steps, said = card(module), [], []
    if c["id"] in FIXED:
        return [], [f"{c['name']}: always there, nothing to switch on"]
    for d in folders(root) if c["skills"] else []:
        for s in c["skills"]:
            if (d / s).is_symlink():
                continue
            ours, at = _skill_files(s), f"{d.relative_to(root).as_posix()}/{s}"
            there = {p.relative_to(d / s).as_posix() for p in (d / s).rglob("*") if not p.is_dir() or p.is_symlink()} if (d / s).is_dir() else set()
            if any(rel not in ours or (d / s / rel).is_symlink() or (d / s / rel).read_bytes() != ours[rel] for rel in there):
                said.append(f"Stays as it is: {at}, somebody changed it")
                continue
            steps += [Step("new", f"{at}/{rel}", data) for rel, data in ours.items() if rel not in there]
    if c["skills"] and not folders(root):
        said.append("Your agents have no skill folder here yet. For Claude Code: steward init --skills .claude/skills   for Codex and others: steward init --skills .agents/skills")
    if c.get("table") and not getattr(cfg, c["tables"][0]) and c["tables"][0] not in tomllib.loads(_toml(root)):
        steps.append(_add_table(root, c["table"]))
        if c["id"] == "studies":
            said.append(ASKS)
        if cfg.policy:
            said.append("steward.toml belongs to your signed policy, so this change needs your signature (R-33)")
    if c["id"] == "licence" and not cfg.licence:
        said.append("Its rules are set with: steward init --for licence")
    if words(c) and any(s.path.endswith("SKILL.md") for s in steps):
        said.append(f"Costs: {words(c)} words that your agent loads in every session")
    if any(s.path.endswith("video-ideas/SKILL.md") for s in steps) and AG_BEGIN in (_plain(root, "AGENTS.md") or ""):
        said.append("Steward's part of AGENTS.md gets its line about video ideas with: steward init")
    if c.get("download"):
        said.append(f"Needs later: {c['download']}")
    said.append(f"{'Then' if steps else 'It needs no new file here. To start,'} tell your agent: \"{c['say']}\"   or: {c['start']}")
    return steps, said


def off(root: Path, cfg: Any, module: str) -> tuple[list[Step], list[str]]:
    """Our own files go when nobody changed them; whatever a person or an agent wrote stays."""
    c, steps, said = card(module), [], []
    if c["id"] in FIXED:
        raise HangarError(f"{c['name']} cannot be switched off: everything else needs it")
    for d in folders(root):
        for s in c["skills"]:
            if not (d / s).is_dir() or (d / s).is_symlink():
                continue
            ours = _skill_files(s)
            there = {p.relative_to(d / s).as_posix(): p for p in sorted((d / s).rglob("*")) if not p.is_dir() or p.is_symlink()}
            if any(p.is_symlink() for p in there.values()) or any(rel not in ours or p.read_bytes() != ours[rel] for rel, p in there.items()):
                said.append(f"Stays: {(d / s).relative_to(root).as_posix()}, because it is not the copy of this version (somebody changed it, or an older Steward wrote it). Remove it yourself if you do not need it")
                continue
            steps += [Step("remove", p.relative_to(root).as_posix()) for p in there.values()]
            links = [e / s for e in (root / ".agents/skills", root / ".claude/skills") if (e / s).is_symlink() and (e / s).resolve() == (d / s).resolve()]
            steps += [Step("remove", p.relative_to(root).as_posix(), note="a link to it") for p in links]
    said.append("Your own files and records stay.")
    if any(getattr(cfg, t, None) for t in c["tables"]):
        said.append(f"The settings in steward.toml stay too: {', '.join('[' + t + ']' for t in c['tables'] if getattr(cfg, t, None))}")
    return steps, said


def _log(root: Path, cfg: Any) -> str:
    """The log that new entries go to: with several, the one with the newest decision."""
    from .integrity import decision_logs

    logs = decision_logs(root, cfg)
    if not logs:
        raise HangarError("[integrity] decisions names no log that exists. Make the file first")
    return max(logs, key=lambda rel: (max((e["date"] for e in _read(_exact(root, rel) or "", rel, log=True)[0]), default=""), rel)) if len(logs) > 1 else logs[0]


def _body(e: dict[str, Any]) -> str:
    """The words of an entry. Its own headings become bold lines, so that they do not end the entry; an open code block is closed."""
    heads = {n: title for n, _, title in _headings(e["body"])}
    body = "\n".join(f"**{heads[n].strip('*')}**" if n in heads else x for n, x in enumerate(e["body"].splitlines(), 1))
    for mark in ("", "\n```", "\n~~~", "\n" + "`" * 8, "\n" + "~" * 8):
        if _reads_on(body + mark):
            return body + mark
    raise HangarError(f"{e['path']}, line {e['line']}: a code block in it never ends. Close it there first")


def _entry(e: dict[str, Any]) -> str:
    return (f"\n## {e['date']}: {e['title']}\n- **Taken from:** {e['path']}, line {e['line']}, on {date.today().isoformat()}; its words are unchanged, "
            f"its headings are bold lines here.\n\n{_body(e)}".rstrip("\n") + "\n")


def _reads_on(text: str) -> bool:
    """Would the next entry after this text be seen?"""
    from .decisions import entries

    return any(x["title"] == "the next one" for x in entries(text.rstrip("\n") + "\n\n## 9999-12-31: the next one\nx\n", ""))


def bring(root: Path, cfg: Any, module: str) -> tuple[list[Step], list[str]]:
    """`hangar import`: new files, or more lines in our own log, from what the person did by hand."""
    from .decisions import entries

    c, names = card(module), files(root)
    if c["id"] == "decisions":
        got, left = _by_hand(root, cfg, names)
        not_taken = [f"Not taken: {x}" for x in left]
        if not got:
            raise HangarError("\n".join(["no decision with a date was found outside the log (looked for headings such as \"## 2026-12-30: title\", and for ADR files with a date)", *not_taken]))
        got.sort(key=lambda e: e["date"])
        log = _log(root, cfg)
        there = _exact(root, log)
        if there is None and ((root / log).exists() or (root / log).is_symlink()):
            raise HangarError(f"{log} is not UTF-8 text, or it is a link. Nothing is added to it")
        if there is not None and not _reads_on(there):
            raise HangarError(f"{log} has a code block that never ends, so new entries would not be seen. Close it first")
        text = "".join(_entry(e) for e in got)
        whole = (there or "") + "\n" + text
        seen = Counter((x["date"], _same(x["title"])) for x in entries(whole, log)) - Counter((x["date"], _same(x["title"])) for x in entries(there or "", log))
        want = Counter((e["date"], _same(e["title"])) for e in got)
        if missing := [e for e in got if seen[k := (e["date"], _same(e["title"]))] < want[k]]:      # read back before anything is written
            raise HangarError(f"{missing[0]['path']}, line {missing[0]['line']}: this one cannot be read back from a log. Copy it by hand")
        step = Step("add to", log, text.encode(), _count(len(got), "decision")) if there is not None else Step("new", log, ("# Decisions (append-only)\n" + text).encode(), _count(len(got), "decision"))
        return [step], [f"{', '.join(dict.fromkeys(e['path'] for e in got))}: not touched. Keep writing in one place only from now on: {log}", *not_taken]
    if c["id"] == "paper":
        from .init import PAPER_FILES
        from .resources import template

        papers = _papers(root, cfg, names)
        if not papers:
            raise HangarError("no LaTeX paper with numbers was found that Steward does not know yet. A new one: steward init --paper")
        rel, found = papers[0]
        folder, main = rel.rpartition("/")[0], rel.rpartition("/")[2]
        name = next(n for n in ("main", *(f"paper{k}" for k in range(2, 99))) if n not in cfg.paper)
        steps, said = [], [f"{rel}: not touched"]
        rows = "\n".join(f"| {n} | {number} | {around.replace('|', '/')} |" for n, number, around in found)
        table = (f"# Numbers in {main}\n\nThey stood in the text on {date.today().isoformat()}. For each one that is a result: name its file in `values.toml`, and use its key in the text. "
                 f"Remove this list when it is done.\n\n| Line | Number | Words around it |\n|---|---|---|\n{rows}\n")
        for fname, text in (("spec.toml", None), ("venue.toml", None), ("values.toml", None), ("numbers-in-the-text.md", table)):
            at = f"{folder}/{fname}".lstrip("/")
            if (root / at).exists() or (root / at).is_symlink():
                said.append(f"{at}: is there already, and stays as it is" + (". The list of numbers is not written" if text else ""))
            else:
                steps.append(Step("new", at, (text or template(PAPER_FILES[fname])).encode(), _count(len(found), "number") if text else "a form to fill in"))
        steps.append(_add_table(root, f"[paper.{name}]\ndir  = {json.dumps(folder or '.', ensure_ascii=False)}\nmain = {json.dumps(main, ensure_ascii=False)}\nmode = \"draft\"\n"))
        if beside := [r for r, _ in papers[1:] if r.rpartition("/")[0] == folder]:
            said.append(f"Also in this folder: {', '.join(beside[:3])}. If one of them is a paper of its own, add it to steward.toml by hand")
        if more := [r for r, _ in papers[1:] if r.rpartition("/")[0] != folder]:
            said.append(f"Another paper is here too: {', '.join(more[:3])}. After this one, the same command takes the next")
        return steps, [*said, ASKS, "What is still open: steward check paper --summary", *(["steward.toml belongs to your signed policy, so this change needs your signature (R-33)"] if cfg.policy else [])]
    raise HangarError(f"{c['name']} has nothing to import. These can: decisions, paper")


def plan_number(steps: list[Step]) -> str:
    """One number for exactly these changes, so that a program can ask for what the person saw, and for nothing else."""
    return hashlib.sha256(json.dumps([[s.verb, s.path, hashlib.sha256(s.data).hexdigest()] for s in steps]).encode()).hexdigest()[:32]


def _append(root: Path, rel: str, data: bytes) -> int:
    """More lines at the end. Every byte that is there stays; the new lines end as the file's own do. Gives back the old length."""
    p = root / rel
    if _exact(root, rel) is None:
        raise HangarError(f"{rel} is not UTF-8 text, or it is a link; nothing was added to it")
    old = p.read_bytes()
    end = b"\r\n" if b"\r\n" in old else b"\n"
    more = (b"" if not old or old.endswith(b"\n") else end) + data.replace(b"\n", end)
    with os.fdopen(os.open(p, os.O_WRONLY | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)), "wb") as f:
        try:
            f.write(more)
            f.flush()
            os.fsync(f.fileno())
        except OSError:
            os.truncate(p, len(old))
            raise
    return len(old)


def do(root: Path, steps: list[Step]) -> None:
    """All of it or nothing: what was done is taken back when a later step fails."""
    back: list[Any] = []

    def leave(folder: Path) -> None:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()

    try:
        for s in steps:
            p = root / s.path
            for up in [x for x in reversed(p.parents) if s.verb == "new" and not x.exists()]:
                back.append(lambda up=up: leave(up))
            if s.verb == "new":
                safe_write(root, s.path, s.data, exclusive=True)
                back.append(p.unlink)
            elif s.verb == "add to":
                size = _append(root, s.path, s.data)
                back.append(lambda p=p, size=size: os.truncate(p, size))
            elif s.verb == "remove":
                if p.is_symlink():
                    to = os.readlink(p)
                    p.unlink()
                    back.append(lambda p=p, to=to: p.symlink_to(to))
                else:
                    data = p.read_bytes()
                    p.unlink()
                    back.append(lambda s=s, data=data: safe_write(root, s.path, data, exclusive=True))
    except (OSError, HangarError) as e:
        failed = []
        for undo in reversed(back):
            try:
                undo()
            except OSError as why:
                failed.append(str(why))
        raise HangarError(f"nothing was changed: {e}" if not failed else f"it did not finish ({e}), and not everything could be taken back: {'; '.join(failed)}") from None
    for s in steps:                                            # folders of ours that are empty now
        for up in (root / s.path).parents if s.verb == "remove" else ():
            if up == root or up.name == "skills" or not up.is_dir() or any(up.iterdir()):
                break
            up.rmdir()


# ---------------------------------------------------------------- the command
def add_parser(sub: Any, common: Any) -> None:
    from .interface import add_json_format

    p = sub.add_parser("hangar", parents=[common], help="what Steward can do for this project: suggestions, what is on, how each module works")
    p.add_argument("--format", choices=["text", "json"], default="text", help="print text or versioned JSON")
    s = p.add_subparsers(dest="hangar_command", metavar="{manual,on,off,import,no,undo}")
    a = s.add_parser("manual", parents=[common], help="one module on one screen: what it does, when, what to say, what it costs")
    a.add_argument("module")
    add_json_format(a, "hangar manual")
    for verb, text in (("on", "switch a module on: says first what it adds"), ("off", "take our files of a module out again; yours stay"), ("import", "copy what you did by hand into the module; your file stays as it is")):
        v = s.add_parser(verb, parents=[common], help=text)
        v.add_argument("module")
        how = v.add_mutually_exclusive_group()
        how.add_argument("--yes", action="store_true", help="do it; without this it only shows what would happen")
        how.add_argument("--plan", metavar="NUMBER", help="do it, if it is still the plan with this number that was shown; for programs")
    n = s.add_parser("no", parents=[common], help="not for me: do not suggest this here again")
    n.add_argument("module", help="its name, or all for no suggestions at all")
    n.add_argument("--why", help="a word on why, for yourself")
    u = s.add_parser("undo", parents=[common], help="suggest it again")
    u.add_argument("module")


def cmd_hangar(args: Any, root: Path, cfg: Any) -> int:
    from .interface import OTHER_SCHEMAS, wants_json, write_document, write_json
    from .status import EXIT_DATAERR, EXIT_OK

    try:
        c = args.hangar_command
        if c is None:
            doc = document(root, cfg)
            if args.format == "json":
                write_document({"schema": OTHER_SCHEMAS["hangar"], **doc})
            else:
                print(render(doc))
        elif c == "manual":
            m = manual(root, cfg, args.module)
            if wants_json(args):
                write_json(args, {"manual": m})
            else:
                print(render_manual(m))
        elif c in ("no", "undo"):
            print(mute(root, args.module, getattr(args, "why", None), undo=c == "undo"))
        else:
            steps, said = {"on": on, "off": off, "import": bring}[c](root, cfg, args.module)
            if args.plan and args.plan != plan_number(steps):
                raise HangarError("nothing was written: this is no longer the plan that was shown. Look at it again")
            go = args.yes or bool(args.plan)
            if steps and go:
                do(root, steps)                                                      # first the work, then the word "done"
            print("\n".join([f"{card(args.module)['name']}: " + ("nothing to change" if not steps else "done" if go else "this would happen"), *(s.line() for s in steps), *said]))
            if steps and not go:
                for s in steps:
                    if c == "import" and s.note != "a form to fill in":
                        print(f"\n--- {s.path}\n{s.data.decode()}")
                print(f"\nNothing was written. To do it: steward hangar {c} {card(args.module)['id']} --yes\nPlan {plan_number(steps)}")
    except (HangarError, OSError, ValueError, subprocess.SubprocessError) as e:
        import sys

        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR
    return EXIT_OK
