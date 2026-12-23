"""steward-cuts: new, script, look, preview, make, setup, mcp."""

from __future__ import annotations

import argparse
import os
import signal
import sys
from pathlib import Path

from . import MakerError, __version__
from .studio import KINDS


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="steward-cuts", description="Make the video of an approved Steward video plan, on this computer.")
    ap.add_argument("--version", action="version", version=f"steward-cuts {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)
    for cmd, text in (("script", "print the script, the claims and the stage for the person to read"), ("look", "write a draft look.toml"),
                      ("preview", "voice, times and a contact sheet, without a video file"), ("make", "make the video files, then measure and check them")):
        p = sub.add_parser(cmd, help=text)
        p.add_argument("name", nargs="?", help="the video's name in steward.toml")
        p.add_argument("--repo", type=Path, default=None, help="project folder (default: search upwards from here)")
        if cmd == "make":
            p.add_argument("--script-approved", metavar="WORDS", help="the person's own words when they said yes to the script")
            p.add_argument("--code", metavar="CODE", help="the script code that `steward-cuts script` printed when the person read it")
            p.add_argument("--by", metavar="NAME", help="who said yes")
    nw = sub.add_parser("new", help="start a video: a story, a case, a description or research")
    nw.add_argument("name")
    nw.add_argument("--kind", choices=KINDS, required=True)
    nw.add_argument("--repo", type=Path, default=None, help="project or folder (default: the Steward project here, else the Steward Cuts folder)")
    mc = sub.add_parser("mcp", help="serve these steps to a desktop app over MCP (stdio)")
    mc.add_argument("--folder", type=Path, default=None, help="where the videos live (default: the Steward project here, else the Steward Cuts folder)")
    mc.add_argument("--allow-code", action="store_true", help="let the app write custom drawings in Python, which run as you")
    st = sub.add_parser("setup", help="say what is missing and download the voice files (about 120 MB, once)")
    st.add_argument("--check", action="store_true", help="only say what is missing")
    args = ap.parse_args(argv)
    _follow_server()
    old = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # an orderly end removes the unfinished files
    try:
        return _run(args)
    except (MakerError, OSError) as e:
        print(f"steward-cuts: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("steward-cuts: stopped; no video was replaced", file=sys.stderr)
        return 130
    finally:
        signal.signal(signal.SIGTERM, old)


def _run(args: argparse.Namespace) -> int:
    from . import voice

    if args.command == "setup":
        if not args.check:
            for line in voice.fetch():
                print(line)
        missing = voice.ready()
        for m in missing:
            print(f"missing: {m}")
        print("not ready" if missing else "ready")
        return 1 if missing else 0

    from . import look as lk, make as mk, studio

    if args.command == "new":
        root = place(args.repo)
        print(f"wrote {root / studio.new(root, args.name, args.kind)}")
        return 0
    if args.command == "mcp":
        from .mcp import serve

        chosen = os.environ.get("STEWARD_CUTS_FOLDER", "")  # an app that leaves the setting empty may send its placeholder
        return serve(place(args.folder or (Path(chosen) if chosen and "${" not in chosen else None)), args.allow_code)

    if args.command == "make" and len({bool(x) for x in (args.script_approved, args.by, args.code)}) > 1:
        raise MakerError("--script-approved, --by and --code go together")
    root = place(args.repo)
    job = mk.load(root, args.name)
    if args.command == "script":
        print(mk.script_text(job))
        return 0
    if args.command == "look":
        if (job.folder / "look.toml").exists():
            raise MakerError("look.toml is already there; edit it")
        print("wrote " + job.save("look.toml", lk.draft(job.plan)))
        return 0
    if args.command == "preview":
        tm, sheets = mk.preview(job)
        for s in tm.scenes:
            print(f"{s.start:7.1f} to {s.end:6.1f} s  {s.id}" + (f"  (time to think: {s.answer_at - s.question_end:.1f} s)" if s.answer_at else ""))
        for path, _ in sheets:
            print(f"wrote {path.relative_to(root)}")
        if not sheets:
            print("the plan declares no [[outputs]] yet, so there is no contact sheet")
        print("Look at every picture of the sheet before you make the video.")
        return 0
    if args.script_approved:
        mk.ready_for_a_yes(job)
        print("wrote " + mk.approve(job, args.by, args.script_approved, args.code))
    mk.make(job, lambda s: print(s, flush=True))
    return _check(root, job.name)


def _follow_server() -> None:
    """Started by the app's server: ends when the server is gone, however that ended."""
    if (server := os.environ.pop("STEWARD_CUTS_SERVER", "")).isdigit():
        import threading
        import time

        def watch() -> None:
            while os.getppid() == int(server):
                time.sleep(1)
            os.kill(os.getpid(), signal.SIGTERM)

        threading.Thread(target=watch, daemon=True).start()


def place(given: Path | None) -> Path:
    """The folder that was named, else the Steward project around this folder, else the Steward Cuts folder."""
    from . import make as mk, studio

    if given:
        return given.expanduser().resolve()
    try:
        return mk.find_root(Path.cwd())
    except MakerError:
        return studio.default()


def _check(root: Path, name: str) -> int:
    """The kit measures the files and runs its checks, as for a video from any other tool."""
    from steward import video_review as vr
    from steward.cli import main as steward

    # the hand-over entry of the review record: a person's answers are for these files
    code = steward(["video", "measure", name, "--repo", str(root)])
    row = next((v for v in (vr.document(root) or {"videos": []})["videos"] if v["name"] == name), None)
    if row is None or code:
        return 1
    print(vr.render({"videos": [row], "not_checked": vr.SEES_NOT}))
    if row["checks"]["state"] == "clear":
        steward(["video", "review", name, "--repo", str(root)])
        print("Now the person watches the video. Nothing has been published.")
    return 0 if row["checks"]["state"] == "clear" else 1


if __name__ == "__main__":
    raise SystemExit(main())
