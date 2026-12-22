"""The execution envelope (1.3, H6; DESIGN_unattended_sprints §3, §6.4): what a sprint may do while the researcher is
away, approved by the researcher before leaving.

```toml
[sprint.unattended]               # in the sprint file
profile = "overnight"             # optional: a named envelope in steward.toml, [unattended.profiles.overnight]
approved_by = "the researcher"    # a name; the approval itself is the ledger record `researcher overnight` writes
max_hours = 10                    # no new task starts after this many hours from the approval (or the opening)
retry_limit = 1                   # automatic retries of a failed task, only inside an approved overnight
stop_when = ["no-eligible-work"]  # end the dispatcher when only the researcher can move the sprint on
human_decisions = "queue"         # queue: record the decision and continue other work; stop: record it and stop
allow = ["run the benchmark"]     # optional words for the permitted activities, shown in the debrief
```

An envelope never contains signing, waivers, amendments, scope changes, edits to frozen protocols or releases: an
`allow` entry that names one is refused when the file is read, by the lists the authorization paths already keep
(`authorize.ACTIONS`, the sprint's signature kinds, the default deny list), plus the design's three nouns no list
names (sign, scope, frozen). Restrictions (`max_hours`, `stop_when`, `human_decisions = "stop"`) always apply; what
widens unattended work (automatic retries) applies only while the researcher's overnight approval of this exact
envelope stands.

This module imports nothing from the toolkit at import time: `models` and `sprint` import its classes.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

STOP_WHEN = ("no-eligible-work", "budget", "hard-limit")
# The design's nouns that no existing list names (§3: "signing", "scope changes", "edits to frozen protocols").
_DESIGN_WORDS = ("sign", "scope", "frozen")
_STEMS = {"signing": "sign", "signature": "sign", "signatures": "sign", "signed": "sign", "waiver": "waive",
          "waivers": "waive", "waiving": "waive", "amendment": "amend", "amendments": "amend", "amending": "amend",
          "releases": "release", "releasing": "release", "freeze": "frozen", "freezing": "frozen",
          "publishing": "publish", "scopes": "scope", "policies": "policy"}


def _words(text: str) -> list[str]:
    return [_STEMS.get(w, w) for w in re.findall(r"[a-z]+", text.lower())]


def prohibited_words() -> set[str]:
    """The words an envelope may not name, from the lists the authorization paths keep."""
    from . import authorize, sprint

    words = set(_DESIGN_WORDS)
    for action in (*authorize.ACTIONS, *sprint.SIGNATURES):
        words.update(_words(action))
    words -= {"go", "public", "change", "supersede", "confirmatory", "retire", "pin", "spend", "anchor", "run"}
    words.update({"waive", "amend", "release", "publish", "policy", "unseal"})
    return words


def prohibited(entry: str) -> str | None:
    """Why `entry` cannot be in an envelope, or None."""
    from . import sprint

    hit = sorted(set(_words(entry)) & prohibited_words())
    if hit:
        return (f"it names {', '.join(hit)}: signing, waivers, amendments, scope changes, frozen-protocol edits and "
                "releases need the researcher's own authorization (steward authorize), never an envelope")
    if any(sprint._covers(d, entry) for d in sprint.DEFAULT_DENY):
        return "it names a command the default deny list keeps denied for every agent task"
    return None


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    approved_by: str | None = Field(default=None, min_length=1, max_length=120)
    max_hours: float | None = Field(default=None, gt=0, le=168, allow_inf_nan=False)
    retry_limit: int = Field(default=0, ge=0, le=5)
    stop_when: list[Literal["no-eligible-work", "budget", "hard-limit"]] = Field(default_factory=list)
    human_decisions: Literal["queue", "stop"] = "queue"
    allow: list[str] = Field(default_factory=list)

    @field_validator("allow")
    @classmethod
    def _allow(cls, v: list[str]) -> list[str]:
        for entry in v:
            if (why := prohibited(entry)) is not None:
                raise ValueError(f"the execution envelope cannot allow {entry!r}: {why}")
        return v


class SprintEnvelope(Envelope):
    """`[sprint.unattended]`: an envelope, or a profile's name with fields that override it."""

    profile: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class UnattendedSection(BaseModel):
    """`[unattended]` in steward.toml: named envelope profiles the researcher approves once."""

    model_config = ConfigDict(extra="forbid", strict=True)

    profiles: dict[str, Envelope] = Field(default_factory=dict)


def effective(cfg: Any, sf: Any) -> Envelope | None:
    """The sprint's envelope, its profile's fields overridden by the ones the sprint file sets; None without one."""
    env = getattr(sf.sprint, "unattended", None)
    if env is None:
        return None
    fields = {k: getattr(env, k) for k in env.model_fields_set if k != "profile"}
    if env.profile is None:
        return Envelope(**fields)
    section = getattr(cfg, "unattended", None)
    profiles = section.profiles if section is not None else {}
    if env.profile not in profiles:
        raise ValueError(f"sprint {sf.sprint.id} names envelope profile {env.profile!r}; steward.toml has "
                         + (", ".join(sorted(profiles)) or "no [unattended.profiles]"))
    return profiles[env.profile].model_copy(update=fields)


def digest(env: Envelope) -> str:
    return hashlib.sha256(json.dumps(env.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


def approval(evs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The latest overnight approval in the sprint ledger (written by `steward researcher overnight --sprint`)."""
    return next((e for e in reversed(evs) if e.get("kind") == "envelope_approved"), None)


class Session:
    """What the dispatcher asks each round (small hooks in `sprint._dispatch`)."""

    def __init__(self, root, cfg, sf, lg, out):
        from . import availability

        self.root, self.cfg, self.lg, self.out = root, cfg, lg, out
        self.sid = sf.sprint.id
        self.said_hold = False
        self.said_deadline = False
        self.holding = False  # under this project's ground stop (a researcher pause)
        try:
            self.env = effective(cfg, sf)
        except ValueError as e:
            out(f"steward: {e}; the sprint runs without its envelope")
            self.env = None
        self.availability = availability

    def refresh(self, sf) -> None:
        try:
            self.env = effective(self.cfg, sf)
        except ValueError:
            self.env = None

    def _status(self) -> dict[str, Any]:
        return self.availability.status(self.root)

    def active(self) -> bool:
        """Decisions are written as records when the sprint has an envelope or the researcher is not available."""
        return self.env is not None or self._status()["mode"] in ("limited", "away", "overnight")

    def approved(self, evs: list[dict[str, Any]]) -> dict[str, Any] | None:
        """The approval that stands: overnight for this sprint, recorded for this exact envelope."""
        if self.env is None:
            return None
        doc = self._status()
        a = approval(evs)
        if doc["mode"] != "overnight" or doc.get("sprint") != self.sid or a is None:
            return None
        return a if a.get("sha256") == digest(self.env) else None

    def deadline(self, evs: list[dict[str, Any]]) -> dt.datetime | None:
        if self.env is None or self.env.max_hours is None:
            return None
        a = approval(evs)
        start = (a or next((e for e in evs if e.get("kind") == "opened"), {})).get("time")
        try:
            t = dt.datetime.fromisoformat(start) if isinstance(start, str) else None
        except ValueError:
            t = None
        return None if t is None else t + dt.timedelta(hours=self.env.max_hours)

    def may_start(self, evs: list[dict[str, Any]], now: dt.datetime) -> bool:
        """False under this project's ground stop (holding) or after the envelope's max_hours."""
        stop = self.availability.project_ground_stop(self.root)
        self.holding = stop is not None
        if stop is not None:
            if not self.said_hold:
                self.said_hold = True
                self.out(f"holding: {self.availability.describe_project_stop(stop)}")
            return False
        self.said_hold = False
        end = self.deadline(evs)
        if end is not None and now >= end:
            if not self.said_deadline:
                self.said_deadline = True
                self.out(f"the envelope's max_hours ({self.env.max_hours:g}) ended at {end.isoformat()}: no new "
                         "task starts")
            return False
        return True

    def sweep(self, sf, evs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Write the decisions that wait for the researcher (deduplicated) and, inside an approved overnight, order
        the automatic retries the envelope allows. Returns the decisions written now."""
        from . import sprint as sp
        from . import sprint_decisions as sd

        if not self.active():
            return []
        st = sp.states(sf, evs)
        if self.env is not None and self.env.retry_limit and self.approved(evs) is not None:
            for tid, s in st.items():
                if s["state"] != "failed" or s.get("recovery_pending") or s.get("hold"):
                    continue
                failures = sum(1 for e in evs if e.get("kind") == "state" and e.get("task") == tid
                               and e.get("state") == "failed")
                retries = sum(1 for e in evs if e.get("kind") == "order" and e.get("task") == tid
                              and e.get("by") == "envelope")
                if failures <= self.env.retry_limit and retries < failures:
                    self.lg.append("order", {"task": tid, "order": "go", "retry": True, "by": "envelope",
                                             "reason": f"retry {retries + 1} of {self.env.retry_limit} "
                                                       "(execution envelope)"})
                    self.out(f"{tid}: retry {retries + 1} of {self.env.retry_limit} ordered by the envelope")
            evs = sp.events(self.root, self.sid)
        written = sd.write_pending(self.root, self.cfg, sf, evs)
        for d in written:
            self.out(f"decision {d['id']} queued for the researcher: {d['task'] or 'sprint'} ({d['class']}): "
                     f"{d['reason']}")
        if written and self.env is not None and self.env.human_decisions == "stop" and sp.stopped(evs) is None:
            self.lg.append("stop", {"now": False, "by": "envelope",
                                    "reason": "a decision waits for the researcher (human_decisions = stop)"})
            self.out(f"sprint {self.sid}: stopped (human_decisions = stop); running tasks finish")
        return written

    def no_eligible_work(self, sf, evs: list[dict[str, Any]], now: dt.datetime) -> bool:
        """With `stop_when = ["no-eligible-work"]`: True when nothing can start or run without the researcher, after
        writing every decision that waits."""
        from . import sprint as sp

        if self.env is None or "no-eligible-work" not in self.env.stop_when:
            return False
        st = sp.states(sf, evs)
        planned = sp.plan(evs) or sp.order(sf)
        tasks = {t.id: t for t in sf.task}
        for tid in planned:
            s = st.get(tid)
            if s is None or s.get("hold"):
                continue
            if s["state"] in sp.BUSY:
                return False
            if s["state"] == "waiting":  # a worker's reset: work that needs no one
                return False
            if s["state"] in sp.STARTABLE and (s.get("go") or sf.sprint.dispatch == "auto") and \
                    now + dt.timedelta(minutes=tasks[tid].limits.wall_minutes) <= sf.sprint.window.end:
                return False
        if not [i for i in planned if i in st and st[i]["state"] not in ("done", "skipped")]:
            return False  # every task is finished: the ordinary end
        self.sweep(sf, evs)
        self.lg.append("no_eligible_work", {"by": "envelope", "note": "only the researcher can move the sprint on; "
                                            "the dispatcher ended after writing its decisions"})
        self.out(f"sprint {self.sid}: no eligible work remains (stop_when = no-eligible-work); the decisions wait in "
                 f"steward researcher decisions {self.sid}")
        return True
