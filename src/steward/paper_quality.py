"""Deterministic figure and living research draft checks (1.3)."""
from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from difflib import SequenceMatcher

from .fsutil import escapes_root, git_run, inside
from .models import FigureQualitySection
from .status import Status, combine, exit_code_for


def words(text: str) -> list[str]:
    return re.findall(r"\b\w+\b", text.casefold())


def finding(code: str, status: Status, path: str, message: str) -> dict:
    return {"code": code, "status": status.value, "path": path, "message": message}


def largest_regions(empty: list[tuple[int, int]]) -> list[dict]:
    """Four-connected empty cells, largest first, in placed-size grid coordinates."""
    remaining = set(empty)
    regions = []
    for first in sorted(remaining):
        if first not in remaining:
            continue
        remaining.remove(first)
        todo = [first]
        region = [first]
        while todo:
            x, y = todo.pop()
            for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    todo.append(neighbor)
                    region.append(neighbor)
        regions.append({"cells": len(region), "from": [min(x for x, _ in region), min(y for _, y in region)],
                        "to": [max(x for x, _ in region), max(y for _, y in region)]})
    return sorted(regions, key=lambda r: (-r["cells"], r["from"]))[:3]


def figure_pdf(path: Path, name: str, settings: FigureQualitySection, placed_pt: float | None = None) -> tuple[list[dict], set[str]]:
    """Read vector text and rendered pixels. Optional external Poppler tools run locally with bounded time."""
    rows: list[dict] = []
    panels: set[str] = set()
    try:
        from pypdf import PdfReader
        reader = PdfReader(path)
        for page in reader.pages:
            width = float(page.mediabox.width)
            scale = (placed_pt or settings.text_width_pt) / width
            sizes = []

            def visit(text, cm, tm, font, size):
                if text.strip():
                    sizes.append(size * math.hypot(cm[0] * tm[0] + cm[2] * tm[1], cm[1] * tm[0] + cm[3] * tm[1]) * scale)
                    panels.update(re.findall(r"^\s*\(?([A-Z])\)?[.:]?\s*$", text, re.M))
                    x = cm[0] * tm[4] + cm[2] * tm[5] + cm[4]
                    y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
                    if not (float(page.mediabox.left) - 0.5 <= x <= float(page.mediabox.right) + 0.5 and
                            float(page.mediabox.bottom) - 0.5 <= y <= float(page.mediabox.top) + 0.5):
                        rows.append(finding("R-95.overflow", Status.FAIL, name, "vector text origin outside page"))

            page.extract_text(visitor_text=visit)
            if not sizes:
                rows.append(finding("R-95.font", Status.UNKNOWN, name, "no measurable vector text"))
            elif min(sizes) < settings.min_pt:
                rows.append(finding("R-95.font", Status.FAIL, name, f"minimum printed font {min(sizes):.2f} pt < {settings.min_pt:g} pt"))
            contents = page.get_contents()
            if contents is not None:
                ops = {op for _, op in contents.operations}
                if b"re" in ops and not ops.intersection({b"c", b"v", b"y", b"l", b"Do"}):
                    rows.append(finding("R-95.shape", Status.NOT_APPLICABLE, name, "advisory: rectangle-only vector paths"))
    except Exception as exc:
        return [finding("R-95.pdf", Status.UNKNOWN, name, f"vector PDF unreadable ({type(exc).__name__})")], panels

    bbox = shutil.which("pdftotext")
    if bbox:
        try:
            out = subprocess.run([bbox, "-bbox-layout", str(path), "-"], capture_output=True, check=True, timeout=30)
            tree = ET.fromstring(out.stdout)
            for page in tree.iter():
                if page.tag.rsplit("}", 1)[-1] != "page":
                    continue
                width, height = float(page.get("width")), float(page.get("height"))
                boxes = []
                for node in page.iter():
                    if node.tag.rsplit("}", 1)[-1] != "word":
                        continue
                    x0, y0, x1, y1 = [float(node.get(k)) for k in ("xMin", "yMin", "xMax", "yMax")]
                    if min(x0, y0) < -0.5 or x1 > width + 0.5 or y1 > height + 0.5:
                        rows.append(finding("R-95.overflow", Status.FAIL, name, "text bounding box outside page"))
                    boxes.append((x0, y0, x1, y1))
                active = []
                for box in sorted(boxes):
                    x0, y0, x1, y1 = box
                    active = [b for b in active if b[2] > x0 + 0.5]
                    if any(min(x1, b[2]) - max(x0, b[0]) > 0.5 and min(y1, b[3]) - max(y0, b[1]) > 0.5 for b in active):
                        rows.append(finding("R-95.overlap", Status.FAIL, name, "overlapping text bounding boxes"))
                        break
                    active.append(box)
        except (OSError, ValueError, ET.ParseError, subprocess.SubprocessError):
            rows.append(finding("R-95.bbox", Status.UNKNOWN, name, "could not measure text bounding boxes"))
    else:
        rows.append(finding("R-95.bbox", Status.UNKNOWN, name, "pdftotext not installed"))

    raster = shutil.which("pdftoppm")
    if raster:
        try:
            from PIL import Image
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "page"
                subprocess.run([raster, "-r", "72", "-png", str(path), str(target)], capture_output=True, check=True, timeout=60)
                for image_file in sorted(Path(tmp).glob("page-*.png")):
                    with Image.open(image_file) as image:
                        rgb = image.convert("RGB")
                        width, height = rgb.size
                        placed = placed_pt or settings.text_width_pt
                        cell = max(1, round(settings.cell_inches * 72 * width / placed))
                        if math.ceil(width / cell) * math.ceil(height / cell) > 100_000:
                            rows.append(finding("R-95.empty", Status.UNKNOWN, name, "grid exceeds measurement bound"))
                            continue
                        empty, count = [], 0
                        for y in range(0, height, cell):
                            for x in range(0, width, cell):
                                crop = rgb.crop((x, y, min(x + cell, width), min(y + cell, height)))
                                count += 1
                                if all(hi - lo <= 2 for lo, hi in crop.getextrema()):
                                    empty.append((x // cell, y // cell))
                        fraction = len(empty) / count
                        if fraction > settings.max_empty:
                            rows.append(finding("R-95.empty", Status.INCOMPLETE, name,
                                                f"empty cells {fraction:.1%} > {settings.max_empty:.1%}; largest empty regions {largest_regions(empty)}"))
        except (ImportError, OSError, ValueError, subprocess.SubprocessError):
            rows.append(finding("R-95.empty", Status.UNKNOWN, name, "raster or Pillow unavailable"))
    else:
        rows.append(finding("R-95.empty", Status.UNKNOWN, name, "optional pdftoppm executable unavailable"))
    return rows, panels


def panel_letters(found: set[str]) -> set[str]:
    """Lone capitals read as panel labels only as a run A, B[, C …] of at least two: an axis label X or Y alone, or a
    letter outside the run, is not a panel."""
    run = []
    for code in range(ord("A"), ord("Z") + 1):
        if chr(code) not in found:
            break
        run.append(chr(code))
    return set(run) if len(run) >= 2 else set()


_SEP = r"\s*(?:,|;|\band\b|&|–|—|--|-|\bto\b)\s*"


def _expand(group: str) -> set[str]:
    """`A, B and D` -> {A, B, D}; `A–C` -> {A, B, C} (case folded to capitals)."""
    letters = re.findall(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z])", group)
    out = {x.upper() for x in letters}
    for a, b in re.findall(r"(?<![A-Za-z])([A-Za-z])\s*(?:–|—|--|-|\bto\b)\s*([A-Za-z])(?![A-Za-z])", group):
        lo, hi = sorted((a.upper(), b.upper()))
        out |= {chr(c) for c in range(ord(lo), ord(hi) + 1)}
    return out


def caption_panels(caption: str) -> set[str]:
    """The panels a caption names: `(A)`, `(a)`, `(A, B)`, `(A–C)`; `panel A` / `panels A and B`; a list or range of
    capitals (`A, B and C`, `A–C`); `A,` `A:` or `A.` at a clause start. A sentence-initial article `A` is not one."""
    named: set[str] = set()
    letter = r"[A-Za-z](?![A-Za-z])"
    for m in re.finditer(rf"\(\s*((?<![A-Za-z]){letter}(?:{_SEP}{letter})*)\s*\)", caption):
        named |= _expand(m[1])
    for m in re.finditer(rf"\b[Pp]anels?\s+({letter}(?:{_SEP}{letter})*)", caption):
        named |= _expand(m[1])
    cap = r"(?<![\w'’])[A-Z](?![\w'’])"
    for m in re.finditer(rf"{cap}(?:{_SEP}{cap})+", caption):
        named |= _expand(m[0])
    for m in re.finditer(r"(?:^|[.;:!?]\s+|\n\s*)([A-Z])[,.:]\s", caption):
        named.add(m[1])
    return named


def latex_argument(text: str, command: str) -> str:
    match = re.search(r"\\" + command + r"(?:\[[^\]]*\])?\s*\{", text)
    if not match:
        return ""
    depth, start = 1, match.end()
    for position in range(start, len(text)):
        if text[position] == "{":
            depth += 1
        elif text[position] == "}":
            depth -= 1
            if depth == 0:
                return text[start:position]
    return ""


UNKNOWN_PLACEMENT = -1.0  # the options size the figure in a way these checks cannot read


def _length(value: str, settings: FigureQualitySection) -> float | None:
    """`0.5\\textwidth`, `\\linewidth`, `120pt`, `3in`, `8cm`, `80mm` in points; None for any other length."""
    m = re.fullmatch(r"\s*([\d.]*)\s*(\\(?:textwidth|linewidth|columnwidth)|pt|in|cm|mm)\s*", value)
    if not m or (m[1] and not re.fullmatch(r"\d*\.?\d+|\d+\.", m[1])):
        return None
    unit = {"pt": 1, "in": 72, "cm": 72 / 2.54, "mm": 72 / 25.4}.get(m[2], settings.text_width_pt)
    return (float(m[1]) if m[1] else 1.0) * unit


def _options(options: str) -> dict[str, str | None]:
    return {k.strip(): (v.strip() if sep else None) for k, sep, v in (o.partition("=") for o in options.split(","))
            if k.strip()}


def placed_width(options: str, path: Path, settings: FigureQualitySection) -> float | None:
    """The width the figure is printed at, from `width=`, `scale=` (times the PDF page width) or `height=` (the
    page's aspect ratio kept); None when no size option is given (text width is assumed); UNKNOWN_PLACEMENT when the
    options size it in a way this cannot read (a combination, `totalheight=`, a length it does not know)."""
    keys = _options(options)
    sizing = {"width", "height", "totalheight", "scale"} & set(keys)
    if not sizing:
        return None
    if "totalheight" in sizing or ("scale" in sizing and len(sizing) > 1):
        return UNKNOWN_PLACEMENT
    width = _length(keys["width"] or "", settings) if "width" in keys else None
    height = _length(keys["height"] or "", settings) if "height" in keys else None
    if ("width" in keys and width is None) or ("height" in keys and height is None):
        return UNKNOWN_PLACEMENT
    if width is not None and height is None:
        return width
    try:
        from pypdf import PdfReader
        box = PdfReader(path).pages[0].mediabox
        w, h = float(box.width), float(box.height)
    except Exception:
        return UNKNOWN_PLACEMENT
    if w <= 0 or h <= 0:
        return UNKNOWN_PLACEMENT
    if "scale" in keys:
        if not re.fullmatch(r"\d*\.?\d+", keys["scale"] or ""):
            return UNKNOWN_PLACEMENT
        return w * float(keys["scale"])
    if height is None:
        return UNKNOWN_PLACEMENT
    if width is None:
        return height * w / h
    return min(width, height * w / h) if "keepaspectratio" in keys else width


def document(ctx, rel: str, settings: FigureQualitySection, *, base: Path | None = None, seen: set[str] | None = None) -> list[dict]:
    base = base if base is not None else Path(rel).parent
    seen = seen if seen is not None else set()
    if rel in seen:
        return []
    seen.add(rel)
    try:
        text = re.sub(r"(?<!\\)%[^\n]*", "", ctx.read(rel).decode("utf-8"))
    except UnicodeDecodeError:
        return [finding("R-95.encoding", Status.UNKNOWN, rel, "not UTF-8 text; convert the file to UTF-8 to check it")]
    rows = []
    if re.search(r"\\begin\{(?:figure|table)\*?\}\s*\[|\\FloatBarrier\b|\\usepackage(?:\[[^]]*\])?\{[^}]*\b(?:float|placeins)\b", text):
        rows.append(finding("R-95.float", Status.FAIL, rel, "forced float placement; use plain figure/table environments"))
    for match in re.finditer(r"\\begin\{(figure\*?)\}(.*?)\\end\{\1\}", text, re.S):
        body = match[2]
        caption = latex_argument(body, "caption")
        label = latex_argument(body, "label")
        panels = set()
        for graphic in re.finditer(r"\\includegraphics(?:\[([^]]*)\])?\s*\{([^}]+)\}", body):
            p = base / graphic[2]
            if not p.suffix:
                p = p.with_suffix(".pdf")
            name = p.as_posix()
            if escapes_root(name) or not inside(ctx.root, name) or p.suffix.lower() != ".pdf" or not (ctx.root / p).is_file():
                rows.append(finding("R-95.pdf", Status.UNKNOWN, rel, "figure unavailable or unsupported"))
                continue
            ctx.read(name)  # provenance of measured bytes
            placed = placed_width(graphic[1] or "", ctx.root / p, settings)
            if placed == UNKNOWN_PLACEMENT:  # the printed size is unknown: no printed-size claim either way
                got, letters = figure_pdf(ctx.root / p, name, settings)
                got = [r for r in got if r["code"] not in ("R-95.font", "R-95.empty")]
                got.append(finding("R-95.placement", Status.UNKNOWN, name,
                                   f"printed size unknown from [{graphic[1]}]; use width=, scale= or height="))
            else:
                got, letters = figure_pdf(ctx.root / p, name, settings, placed)
            rows.extend(got)
            panels |= letters
        missing = panel_letters(panels) - caption_panels(caption)
        if len(words(caption)) < settings.min_caption_words or missing:
            rows.append(finding("R-95.caption", Status.INCOMPLETE, rel, f"caption {label or '(unlabelled)'}: {len(words(caption))} words (minimum {settings.min_caption_words}); missing panels {sorted(missing)}"))
        if label and caption:
            rest = text[:match.start()] + text[match.end():]
            for paragraph in re.split(r"\n\s*\n", rest):
                if re.search(r"\\(?:ref|autoref|cref)\{" + re.escape(label) + r"\}", paragraph):
                    shared = SequenceMatcher(None, words(caption), words(paragraph), autojunk=False).find_longest_match().size
                    if shared > settings.max_repeat_words:
                        rows.append(finding("R-95.repeat", Status.INCOMPLETE, rel, f"caption repeats {shared} consecutive words (maximum {settings.max_repeat_words})"))
    for name in re.findall(r"\\(?:input|include)\s*\{([^}]+)\}", text):
        p = base / name
        if not p.suffix:
            p = p.with_suffix(".tex")
        child = p.as_posix()
        if p.suffix == ".tex" and not escapes_root(child) and inside(ctx.root, child) and (ctx.root / p).is_file():
            rows.extend(document(ctx, child, settings, base=base, seen=seen))
    return rows


def draft_version(text: str) -> tuple[int, ...] | None:
    m = re.search(r"\bdraft\s*(?:number|version)?\s*[:#]?\s*(\d+(?:\.\d+)*)", text, re.I)
    return tuple(map(int, m[1].split("."))) if m else None


def draft(ctx, settings) -> list[dict]:
    rel = settings.path
    if not inside(ctx.root, rel) or not (ctx.root / rel).is_file():
        return [finding("R-96.missing", Status.INCOMPLETE, rel, "configured research draft missing")]
    try:
        text = ctx.read(rel).decode("utf-8")
    except UnicodeDecodeError:
        return [finding("R-96.encoding", Status.UNKNOWN, rel, "not UTF-8 text; convert the file to UTF-8 to check it")]
    headings = re.findall(r"\\(?:sub)*section\*?\{([^}]+)\}|^#{1,6}\s+(.+)$", text, re.M)
    names = {" ".join(words(a or b)) for a, b in headings}
    rows = [finding("R-96.sections", Status.INCOMPLETE, rel, f"missing heading: {section}")
            for section in settings.sections if " ".join(words(section)) not in names]
    version = draft_version(text)
    if version is None or not re.search(r"\bstatus\b", text, re.I) or not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text) or not re.search(r"\bscope\b", text, re.I) or not re.search(r"development results?", text, re.I):
        rows.append(finding("R-96.version", Status.INCOMPLETE, rel, "status, draft number, date, scope and development-result statement required"))
    else:
        # A pre-commit check: the working copy against HEAD. Once a change is committed without a new draft number
        # it no longer shows here (the history is not searched). `./`: relative to the project root, which may be a
        # subdirectory of the repository.
        try:
            old = git_run(ctx.root, "show", f"HEAD:./{rel}", timeout=10)
        except subprocess.TimeoutExpired:
            rows.append(finding("R-96.version", Status.UNKNOWN, rel, "git timed out reading the committed draft"))
        else:
            committed = old.stdout.decode("utf-8", errors="replace") if old.returncode == 0 else None
            if committed is not None and committed != text and (previous := draft_version(committed)) and version <= previous:
                rows.append(finding("R-96.version", Status.INCOMPLETE, rel, "uncommitted draft changes must increment "
                                    "the draft number committed at HEAD (checked before commit)"))
    statuses = re.compile(r"\b(completed|supported|negative|inconclusive|pending|proposed)\b", re.I)
    current = ""
    for line in text.splitlines():
        heading = re.search(r"\\(?:sub)*section\*?\{([^}]+)\}|^#{1,6}\s+(.+)$", line)
        if heading:
            current = (heading[1] or heading[2]).casefold()
        if any(k in current for k in ("roadmap", "evaluation")) and re.match(r"\s*(?:[-*] |\\item\b)", line) and not statuses.search(line):
            rows.append(finding("R-96.status", Status.INCOMPLETE, rel, "roadmap or result item lacks status vocabulary"))
    for paragraph in re.split(r"\n\s*\n", text):
        if re.search(r"\b(propose|would)\b", paragraph, re.I) and not re.search(r"\bapproval\b", paragraph, re.I):
            rows.append(finding("R-96.proposal", Status.NOT_APPLICABLE, rel, "advisory: proposal lacks separate approval marker"))
    citations = {key.strip() for group in re.findall(r"\\(?:cite\w*)\*?(?:\[[^]]*\])*\{([^}]+)\}", text) for key in group.split(",")}
    unreadable_bib = False
    defined = set(re.findall(r"\\bibitem(?:\[[^]]*\])?\{([^}]+)\}", text))
    for group in re.findall(r"\\(?:bibliography|addbibresource)\{([^}]+)\}", text):
        for name in group.split(","):
            p = Path(rel).parent / name.strip()
            if not p.suffix:
                p = p.with_suffix(".bib")
            if inside(ctx.root, p.as_posix()) and (ctx.root / p).is_file():
                try:
                    bib = ctx.read(p.as_posix()).decode("utf-8")
                except UnicodeDecodeError:
                    rows.append(finding("R-96.encoding", Status.UNKNOWN, p.as_posix(), "not UTF-8 text; citations not checked"))
                    unreadable_bib = True
                    continue
                defined.update(re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib))
    for key in sorted(citations - defined) if not unreadable_bib else []:
        rows.append(finding("R-96.citation", Status.FAIL, rel, f"undefined citation {key}"))
    for key in sorted(defined - citations) if not unreadable_bib else []:
        rows.append(finding("R-96.citation", Status.INCOMPLETE, rel, f"uncited bibliography entry {key}"))
    # Evidence tracing is advisory. Do not open datasets or arbitrary files as part of writing a draft.
    numbers = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", text))
    from .integrity import load_datasets
    from .fsutil import glob_match
    ds = load_datasets(ctx.root, ctx.config) if ctx.config.integrity else None
    patterns = [pattern for data in ds.datasets.values() for pattern in data.paths] if ds else []
    found = set()
    for directory in settings.results:
        if not inside(ctx.root, directory):
            continue
        base = ctx.root / directory
        files = [base] if base.is_file() else base.rglob("*")
        for p in files:
            name = p.relative_to(ctx.root).as_posix()
            if p.suffix.lower() not in (".json", ".jsonl", ".toml", ".md", ".tsv", ".csv") or p.is_symlink() or not p.is_file() or p.stat().st_size > 1 << 20 or name == rel or any(glob_match(name, pattern) for pattern in patterns):
                continue
            if inside(ctx.root, name):
                found.update(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", ctx.read(name).decode("utf-8", errors="replace")))
    if numbers - found:
        rows.append(finding("R-96.numbers", Status.NOT_APPLICABLE, rel, "advisory: numbers without text matches in configured records: " + ", ".join(sorted(numbers - found))))
    return rows


def as_result(rule, subject, rows):
    from .rules import result
    causes = [Status(row["status"]) for row in rows if row["status"] != Status.NOT_APPLICABLE.value]
    return result(rule, subject, combine(causes), "document quality checks", rows)


def r95(ctx):
    from .rules import result
    if ctx.config.paper_figures is None:
        return [result("R-95", ".", Status.NOT_APPLICABLE, "[paper.figures] not configured; standalone checks use defaults")]
    settings = ctx.config.paper_figures
    sources = {p.rel(p.main) for p in ctx.config.paper.values() if p.ext == ".tex"}
    if ctx.config.research_draft and ctx.config.research_draft.path.endswith(".tex"):
        sources.add(ctx.config.research_draft.path)
    if not sources:
        return [result("R-95", ".", Status.INCOMPLETE, "no LaTeX document configured")]
    return [as_result("R-95", name, document(ctx, name, settings)) if inside(ctx.root, name) and (ctx.root / name).is_file()
            else result("R-95", name, Status.INCOMPLETE, "document missing") for name in sorted(sources)]


def r96(ctx):
    from .rules import result
    settings = ctx.config.research_draft
    if settings is None:
        return [result("R-96", ".", Status.NOT_APPLICABLE, "[paper.research_draft] not configured")]
    return [as_result("R-96", settings.path, draft(ctx, settings))]


def command(args, root: Path) -> int:
    from .rules import Ctx, r01
    ctx = Ctx(root)
    r01(ctx)
    if ctx.config is None:
        print("invalid project config")
        return 64
    settings = ctx.config.paper_figures or FigureQualitySection()
    statuses = []
    for path in args.files:
        p = path if path.is_absolute() else root / path
        if not p.resolve().is_relative_to(root.resolve()):
            print("FAIL: figure path outside project")
            statuses.append(Status.FAIL)
            continue
        rel = p.resolve().relative_to(root.resolve()).as_posix()
        if p.suffix.lower() == ".pdf":
            rows, _ = figure_pdf(p, rel, settings)
        elif p.suffix.lower() == ".tex" and p.is_file():
            rows = document(ctx, rel, settings)
        else:
            rows = [finding("R-95.pdf", Status.UNKNOWN, rel, "unsupported or missing file")]
        outcome = as_result("R-95", rel, rows)
        statuses.append(outcome.status)
        print(f"{outcome.status.value} {rel}")
        for row in rows:
            print(f"  {row['status']} {row['path']}: {row['message']}")
    return exit_code_for(combine(statuses))
