"""`steward researcher …` (1.3, H5 – H8): availability, the overnight approval of an envelope, the decision inbox and
the debrief. Setting availability is a person's (a terminal); reading it is anyone's."""

from __future__ import annotations

import argparse
import re
import sys

from .interface import add_json_format, wants_json, write_json
from .status import EXIT_DATAERR, EXIT_OK, EXIT_USAGE

SPRINT_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def add_parser(sub, common, parser_class) -> None:
    prs = sub.add_parser("researcher", parents=[common],
                         help="researcher availability, overnight sprints, the decision inbox and the debrief")
    rsub = prs.add_subparsers(dest="researcher_command", required=True, parser_class=parser_class)
    rst = rsub.add_parser("status", parents=[common], help="available, away, overnight, paused, or overdue")
    add_json_format(rst, "researcher status")
    raw = rsub.add_parser("away", parents=[common], help="a person says they are away until a time")
    raw.add_argument("--until", required=True, help="HH:MM, 'tomorrow HH:MM' or an ISO time with its zone")
    raw.add_argument("--note")
    raw.add_argument("--machine", action="store_true", help="set the machine-wide default instead of this project")
    limited = rsub.add_parser("limited", parents=[common], help="a person limits interruptions to critical decisions")
    limited.add_argument("--until", required=True)
    limited.add_argument("--note")
    limited.add_argument("--machine", action="store_true")
    rov = rsub.add_parser("overnight", parents=[common],
                          help="a person approves one sprint's execution envelope and goes away")
    rov.add_argument("--sprint", required=True)
    rov.add_argument("--until", help="expected return: HH:MM, 'tomorrow HH:MM' or an ISO time")
    rov.add_argument("--note")
    rav = rsub.add_parser("available", parents=[common], help="a person is back: ends away, overnight or a pause")
    rav.add_argument("--machine", action="store_true", help="clear the machine-wide default instead")
    rpa = rsub.add_parser("pause", parents=[common],
                          help="a person grounds this project's dispatcher: no new task starts; running ones continue")
    rpa.add_argument("--note")
    rde = rsub.add_parser("decisions", parents=[common], help="the decisions that wait for you, critical first")
    rde.add_argument("sprint", nargs="?", help="one sprint (default: every sprint with a decision waiting)")
    add_json_format(rde, "researcher decisions")
    rdb = rsub.add_parser("debrief", aliases=["briefing"], parents=[common],
                          help="the morning briefing from records only: decisions, tasks, resources, the night's story")
    rdb.add_argument("sprint", nargs="?", help="the sprint (default: the overnight sprint, else the latest)")
    add_json_format(rdb, "researcher debrief")


def command(args: argparse.Namespace, config) -> int:
    from . import availability as av
    from . import debrief as db
    from . import sprint as sp
    from . import sprint_decisions as sd
    from . import unattended as un

    root, cfg = config(args)
    if cfg is None:
        return EXIT_USAGE
    c = args.researcher_command
    if c == "status":
        doc = av.status(root)
        if wants_json(args):
            write_json(args, {k: v for k, v in doc.items() if k != "schema"})
        else:
            sys.stdout.write(av.render(doc))
        return EXIT_OK
    if c in ("away", "limited", "overnight", "available", "pause"):
        if (why := av.agent_refusal(c)) is not None:
            print(why, file=sys.stderr)
            return EXIT_USAGE
        try:
            until = av.parse_until(args.until) if getattr(args, "until", None) else None
        except ValueError as e:
            print(f"steward: {e}", file=sys.stderr)
            return EXIT_USAGE
        sprint = None
        if c == "overnight":
            if not SPRINT_ID.match(args.sprint) or not sp.path(root, args.sprint).is_file():
                print(f"steward: no sprint {args.sprint} (sprints live in {sp.DIR}/)", file=sys.stderr)
                return EXIT_USAGE
            sf, err = sp.validate_file(sp.path(root, args.sprint))
            if sf is None:  # an envelope naming a prohibited action is refused here, with the reason
                print(f"steward: {sp.DIR}/{args.sprint}.toml is not valid: {err}", file=sys.stderr)
                return EXIT_DATAERR
            try:
                env = un.effective(cfg, sf)
            except ValueError as e:
                print(f"steward: {e}", file=sys.stderr)
                return EXIT_DATAERR
            if env is None:
                print(f"steward: sprint {args.sprint} has no [sprint.unattended]: an overnight sprint runs only inside "
                      "an execution envelope you approve (see docs/guides/unattended-sprints.md)", file=sys.stderr)
                return EXIT_DATAERR
            sp.led(root, args.sprint, cfg.steward.repo_id).append("envelope_approved", {
                "by": "human", "approved_by": env.approved_by or "the researcher", "sha256": un.digest(env),
                "envelope": env.model_dump(mode="json")})
            sprint = args.sprint
        mode = {"limited": "limited", "away": "away", "overnight": "overnight", "available": "available", "pause": "paused"}[c]
        machine = bool(getattr(args, "machine", False))
        try:
            doc = av.set_mode(root, cfg, mode, until=until, sprint=sprint, note=getattr(args, "note", None),
                              machine=machine)
        except (OSError, ValueError) as e:
            print(f"steward: the availability record cannot be written: {e}", file=sys.stderr)
            return EXIT_DATAERR
        print(f"Researcher: {av.describe(doc)}" + (" (machine-wide default)" if machine else ""))
        if doc["logged_in"]:
            print(f"recorded in the ledger of sprint {', '.join(doc['logged_in'])}")
        if c == "pause":
            print("Lift it with: steward researcher available (the machine-wide ground stop is steward rtc ground-stop)")
        if c == "overnight":
            print(f"Start it with: steward sprint start {sprint} --watch (it runs only inside the approved envelope)")
        return EXIT_OK
    if c == "decisions":
        ids = [args.sprint] if args.sprint else [p.stem for p in sorted((root / sp.DIR).glob("*.toml"))]
        out = []
        for sid in ids:
            if not SPRINT_ID.match(sid) or not sp.path(root, sid).is_file():
                print(f"steward: no sprint {sid}", file=sys.stderr)
                return EXIT_USAGE
            sf, _ = sp.validate_file(sp.path(root, sid))
            if sf is None:
                continue
            try:
                waiting = sd.open_decisions(root, sf, sp.events(root, sid))
            except ValueError as e:
                print(f"steward: {e}", file=sys.stderr)
                return EXIT_DATAERR
            if waiting or args.sprint:
                out.append({"sprint": sid, "source": sd.rel(sid), "decisions": [
                    {k: d.get(k) for k in sd.FIELDS} for d in waiting]})
        if wants_json(args):
            write_json(args, {"sprints": out})
            return EXIT_OK
        if not any(s["decisions"] for s in out):
            print("No decisions wait for you.")
        for s in out:
            print(f"{sd.count_text(len(s['decisions']), s['sprint'])} ({s['source']})")
            for d in s["decisions"]:
                print(f"  {d['id']} [{d['class']}] {d['reason']}"
                      + (f"; blocks {', '.join(d['blocks'])}" if d["blocks"] else "")
                      + (" (needs your signature)" if d["authorization"] == "signature" else ""))
                for o in d["options"]:
                    print(f"      {o['command']}  ({o['consequence']})")
        if any(s["decisions"] for s in out):
            print("Answer with the commands shown; the inbox has no authority of its own.")
        return EXIT_OK
    # debrief (alias: briefing)
    sid = args.sprint
    if sid is None:
        status = av.status(root)
        sid = status.get("sprint") if status["mode"] == "overnight" else None
        sid = sid or db.latest_sprint(root)
    if sid is None or not SPRINT_ID.match(sid) or not sp.path(root, sid).is_file():
        print(f"steward: no sprint {sid or ''} to debrief (sprints live in {sp.DIR}/)".replace("  ", " "),
              file=sys.stderr)
        return EXIT_USAGE
    try:
        doc = db.build(root, cfg, sid)
    except ValueError as e:
        print(f"steward: {e}", file=sys.stderr)
        return EXIT_DATAERR
    if wants_json(args):
        write_json(args, {k: v for k, v in db.as_json(doc).items() if k != "schema"})
    else:
        sys.stdout.write(db.render(doc))
    return EXIT_OK
