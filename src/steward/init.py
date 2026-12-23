"""`steward init`: scaffold a repository. Creates only what is missing; never overwrites (RELEASE_v0.1_SPEC §6).

The only edits to existing files are the delimited blocks steward owns: in .gitignore always, in AGENTS.md only
when its markers already exist or with --agents-md.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from string import Template

from .resources import skills_dir, template

GI_BEGIN, GI_END = "# >>> steward", "# <<< steward"
AG_BEGIN, AG_END = "<!-- >>> steward -->", "<!-- <<< steward -->"

TEMPLATE_FILES = {
    "development/DECISIONS.md": "DECISIONS.md",
    "development/templates/task.md": "task.md",
    "development/templates/benchmark.contract.toml": "benchmark.contract.toml",
    "development/templates/prior_work.prior.toml": "prior_work.prior.toml",
}


@dataclass
class Action:
    verb: str  # create | skip | update | unchanged | print
    path: str
    note: str = ""
    content: str | None = None

    def line(self, dry: bool) -> str:
        verb = f"would {self.verb}" if dry and self.verb in ("create", "update") else self.verb
        return f"{verb:<14} {self.path}{'  (' + self.note + ')' if self.note else ''}"


def _block(begin: str, end: str, body: str) -> str:
    return f"{begin}\n{body.rstrip()}\n{end}\n"


def _replace_block(text: str, begin: str, end: str, block: str) -> str | None:
    """Text with the owned block replaced, or None when the markers are absent or malformed."""
    i, j = text.find(begin), text.find(end)
    if i == -1 or j == -1 or j < i:
        return None
    return text[:i] + block.rstrip("\n") + text[j + len(end):]


def paper_block(name: str) -> str:
    pdir = "paper" if name == "main" else f"papers/{name}"
    return (f'\n[paper.{name}]                 # PaperKit: LaTeX is the primary format\n'
            f'dir  = "{pdir}"\nmain = "main.tex"\nmode = "draft"              # `steward check --final` before submission\n')


PAPER_FILES = {"spec.toml": "paper/spec.toml", "venue.toml": "paper/venue.toml",
               "main.tex": "paper/main.tex", "refs.bib": "paper/refs.bib", "values.toml": "paper/values.toml"}


def bundles() -> dict[str, list[str]]:
    import tomllib

    data = tomllib.loads((skills_dir() / "BUNDLES.toml").read_text(encoding="utf-8"))
    return {name: list(b["skills"]) for name, b in data.items()}


def talk_block(name: str, paper: str | None) -> str:
    link = f'paper = "{paper}"              # share its values registry and display manifest\n' if paper else ""
    return (f'\n[talk.{name}]                 # PresentationKit: Beamer is the primary format\n'
            f'dir  = "talks/{name}"\nmain = "slides.tex"\n{link}mode = "draft"\n')


def video_block(name: str, paper: str | None) -> str:
    link = f'paper = "{paper}"              # share its values registry and bibliography\n' if paper else ""
    return (f'\n[video.{name}]                # a short video; its folder is private unless [publish] video_public names a file\n'
            f'dir  = "videos/{name}"\n{link}mode = "draft"\n')


def project_name(root: Path) -> str:
    """The main repository's directory name, also from a linked worktree (AR-02); the directory name otherwise."""
    from .fsutil import git_run

    try:
        out = git_run(root, "rev-parse", "--path-format=absolute", "--git-common-dir", text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            common = Path(out.stdout.strip())
            if common.name == ".git":
                return common.parent.name
    except OSError:
        pass
    return root.resolve().name


OPTIONAL_TEMPLATES = {"contract": "benchmark.contract.toml", "prior-work": "prior_work.prior.toml"}

PROFILE_NOTES = {
    "exploratory": "profile exploratory: rules report, few demand; switch to confirmatory in steward.toml when ready "
                   "to require a benchmark contract and prior-work record",
    "confirmatory": "profile confirmatory: requires a benchmark contract and prior-work record, and recommends an "
                    "independent release review",
}


def skills_block(root: Path, skills: list[Path]) -> str:
    rel = [os.path.relpath(d, root).replace(os.sep, "/") for d in skills]
    return (f'\n[skills]                      # one canonical copy; the other harness directories link to it\n'
            f'canonical = "{rel[0]}"\ncopies = [{", ".join(chr(34) + r + chr(34) for r in rel[1:])}]\n')


def _configured_skills(root: Path) -> list[str]:
    """[canonical, *copies] from steward.toml [skills] when copies are configured, else []."""
    cfg = root / "steward.toml"
    if cfg.is_symlink() or not cfg.is_file():
        return []
    try:
        import tomllib

        data = tomllib.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    s = data.get("skills")
    if not isinstance(s, dict) or not isinstance(s.get("canonical"), str) or not s["canonical"].strip():
        return []
    copies = [c.strip() for c in s.get("copies", []) if isinstance(c, str) and c.strip()]
    return [s["canonical"].strip(), *copies] if copies else []


def _configured_delegation(root: Path) -> tuple[str, list[str]] | None:
    """(master, workers) from steward.toml [delegation], or None when absent or unreadable."""
    cfg = root / "steward.toml"
    if cfg.is_symlink() or not cfg.is_file():
        return None
    try:
        import tomllib

        data = tomllib.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    d = data.get("delegation")
    if not isinstance(d, dict) or not isinstance(d.get("master"), str) or not d["master"].strip():
        return None
    workers = [w.strip() for w in d.get("workers", []) if isinstance(w, str) and w.strip()]
    return d["master"].strip(), workers


def render_agents_block(root: Path, skills: list[Path] | None = None,
                        delegation: tuple[str, list[str]] | None = None, video: bool = False) -> str:
    """The delimited steward block for AGENTS.md: the base template, plus the [skills] copy note and the
    [delegation] master/workers note when configured."""
    agents_text = template("agents_block.md").rstrip()
    rel = ([os.path.relpath(d, root).replace(os.sep, "/") for d in skills]
           if skills and len(skills) > 1 else _configured_skills(root))
    if len(rel) > 1:
        agents_text += (f"\n- Skills: the one copy is in `{rel[0]}`; "
                        + ", ".join(f"`{r}`" for r in rel[1:]) + " link to it. Edit only the copy.")
    info = delegation if delegation is not None else _configured_delegation(root)
    if info is not None:
        master, workers = info
        w = f"; workers: {', '.join(f'`{x}`' for x in workers)}" if workers else ""
        agents_text += f"\n- Delegation: master is `{master}` (reviews, merges, keeps signed work){w}."
    if video or _has_video_ideas(root, skills):
        agents_text += VIDEO_NOTE
    return _block(AG_BEGIN, AG_END, agents_text)


# 1.5.0 (owner, 2026-12-22): only in projects that have the video kit
VIDEO_NOTE = ("\n- Video ideas: when a result, finding or study surprises you, offer one short-video idea in one line at the end of the "
              "task (`video-ideas` skill). The human decides.")


def _has_video_ideas(root: Path, skills: list[Path] | None) -> bool:
    dirs = [*(skills or []), *(root / r for r in _configured_skills(root)), root / ".agents/skills", root / ".claude/skills"]
    return any((d / "video-ideas" / "SKILL.md").is_file() for d in dirs)


def sync_agents_block(root: Path) -> bool:
    """Update the delimited steward block in an existing AGENTS.md (never creating or touching one without
    markers, and never following a link). Returns True when AGENTS.md changed."""
    from .fsutil import safe_write

    ag = root / "AGENTS.md"
    if ag.is_symlink() or not ag.is_file():
        return False
    text = ag.read_text(encoding="utf-8")
    new = _replace_block(text, AG_BEGIN, AG_END, render_agents_block(root))
    if new is None or new == text:
        return False
    safe_write(root, "AGENTS.md", new.encode("utf-8"))
    return True


def plan(root: Path, profile: str, agents_md: bool, skills: list[Path] | Path | None, paper: str | None = None,
         kits: list[str] | None = None, talk: str | None = None, video: str | None = None, project: str | None = None,
         templates: list[str] | None = None) -> list[Action]:
    acts: list[Action] = []
    if isinstance(skills, Path):
        skills = [skills]
    several = bool(skills) and len(skills) > 1  # 0.9.0 B7 (REQ-014)
    cfg = root / "steward.toml"
    if cfg.exists():
        if several and "[skills]" not in cfg.read_text(encoding="utf-8"):
            acts.append(Action("print", "steward.toml", "exists; steward.toml is never edited. Add this table",
                               skills_block(root, skills)))
        acts.append(Action("skip", "steward.toml", "exists; repo_id and profile kept"))
    else:
        text = Template(template("steward.toml.tmpl")).substitute(
            repo_id=str(uuid.uuid4()), project=json.dumps(project or project_name(root)), profile=profile,
            paper_block=(paper_block(paper) if paper is not None else "") + (talk_block(talk, paper) if talk else "")
            + (video_block(video, paper) if video else ""),
        ) + (skills_block(root, skills) if several else "")
        acts.append(Action("create", "steward.toml", PROFILE_NOTES.get(profile, f"profile {profile}"), text))
    if video is not None:  # 1.5.0
        for fname in ("video.toml", "values.toml") if paper is None else ("video.toml",):
            rel = f"videos/{video}/{fname}"
            acts.append(Action("skip", rel, "exists") if (root / rel).exists() else Action("create", rel, "video", template(f"video/{fname}")))
    if talk is not None:
        for fname in ("talk.toml", "slides.tex"):
            rel = f"talks/{talk}/{fname}"
            acts.append(Action("skip", rel, "exists") if (root / rel).exists() else Action("create", rel, "talk", template(f"talk/{fname}")))
    if paper is not None:
        pdir = "paper" if paper == "main" else f"papers/{paper}"
        for fname, tname in PAPER_FILES.items():
            rel = f"{pdir}/{fname}"
            acts.append(Action("skip", rel, "exists") if (root / rel).exists() else Action("create", rel, "paper", template(tname)))
    # AR-03: the contract and prior-work templates only for a confirmatory profile, or when asked for
    wanted = set(templates or []) | (set(OPTIONAL_TEMPLATES) if profile == "confirmatory" else set())
    optional = {v for k, v in OPTIONAL_TEMPLATES.items() if k not in wanted}
    for rel, name in TEMPLATE_FILES.items():
        if name in optional:
            continue
        acts.append(Action("skip", rel, "exists") if (root / rel).exists() else Action("create", rel, "", template(name)))

    gi_block = _block(GI_BEGIN, GI_END, ".steward/")
    gi = root / ".gitignore"
    if not gi.exists():
        acts.append(Action("create", ".gitignore", "steward block", gi_block))
    else:
        text = gi.read_text(encoding="utf-8")
        new = _replace_block(text, GI_BEGIN, GI_END, gi_block)
        if new is None:
            new = text + ("" if text.endswith("\n") or not text else "\n") + gi_block
        acts.append(Action("unchanged", ".gitignore", "steward block current") if new == text
                    else Action("update", ".gitignore", "steward block", new))

    ag_block = render_agents_block(root, skills, video=bool(skills) and "video" in (kits or []))
    ag = root / "AGENTS.md"
    if not ag.exists():
        acts.append(Action("create", "AGENTS.md", "steward block", "# Agent instructions\n\n" + ag_block))
    else:
        text = ag.read_text(encoding="utf-8")
        new = _replace_block(text, AG_BEGIN, AG_END, ag_block)
        if new is not None:
            acts.append(Action("unchanged", "AGENTS.md", "steward block current") if new == text
                        else Action("update", "AGENTS.md", "steward block", new))
        elif agents_md:
            sep = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
            acts.append(Action("update", "AGENTS.md", "steward block appended (--agents-md)", text + sep + ag_block))
        else:
            acts.append(Action("print", "AGENTS.md", "exists without a steward block; left untouched. Add this snippet, "
                               "or rerun with --agents-md", ag_block))

    if skills:
        chosen = {n for k in (kits or ["core"]) for n in bundles()[k]}
        for src in sorted(p for p in skills_dir().iterdir() if (p / "SKILL.md").is_file() and p.name in chosen):
            dest = skills[0] / src.name
            rel = dest.relative_to(root).as_posix() if dest.is_relative_to(root) else str(dest)
            acts.append(Action("skip", rel + "/", "exists") if dest.exists() else Action("create", rel + "/", "skill", str(src)))
        for other in skills[1:]:
            rel = other.relative_to(root).as_posix()
            acts.append(Action("skip", rel, "exists") if other.exists() or other.is_symlink()
                        else Action("create", rel, "skills link", str(skills[0])))
    return acts


def apply(root: Path, acts: list[Action], skills: Path | None) -> None:
    for a in acts:
        if a.verb not in ("create", "update"):
            continue
        if a.note == "skills link" and a.verb == "create":
            dest = root / a.path
            dest.parent.mkdir(parents=True, exist_ok=True)
            target = os.path.relpath(a.content, dest.parent)  # type: ignore[arg-type]
            try:
                os.symlink(target, dest, target_is_directory=True)
            except OSError:  # no links here (some filesystems): a pointer file instead (R-60 reads it)
                dest.mkdir()
                (dest / "STEWARD_SKILLS").write_text(os.path.relpath(a.content, dest) + "\n", encoding="utf-8")  # type: ignore[arg-type]
            continue
        if a.note == "skill" and a.verb == "create":
            dest = Path(a.path.rstrip("/"))
            dest = dest if dest.is_absolute() else root / dest
            shutil.copytree(a.content, dest)  # type: ignore[arg-type]
            continue
        target = root / a.path
        target.parent.mkdir(parents=True, exist_ok=True)
        if a.verb == "create":
            with open(target, "x", encoding="utf-8", newline="\n") as f:  # "x": never overwrite, even in a race
                f.write(a.content or "")
        else:
            target.write_text(a.content or "", encoding="utf-8", newline="\n")
