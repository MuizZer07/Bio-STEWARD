"""1.8.0 (STW-099): which tumour is it, and are the read files usable?

The one door to the code borrowed from LineOrigin (`_lineorigin/`, its NOTICE.md). Everything else in Steward knows
only the record below. A lookup reads a table that comes with Steward; nothing goes over the network. It never changes a
verdict, and "not in the table" says nothing about the data."""

from __future__ import annotations

import hashlib
import re
import zlib
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import Field

from .models import Strict

TOOL, VERSION = "LineOrigin", "0.5.0"
NAMED = ("A", "B", "C", "D")                     # tumours that go by one name
NAMES = {"costa_2026": "Costa 2026", "wilder_2026": "Wilder 2026", "rodrigues_2026": "Rodrigues 2026", "lineorigin": "LineOrigin", "lineorigin_cells": "LineOrigin (single cells)",
         "lineorigin_dna": "LineOrigin (DNA)", "lineorigin_spatial": "LineOrigin (spatial)"}
SAME_MARKS = {"costa_2026", "rodrigues_2026"}    # not two independent answers
NOT_FOUND = "not in the table. That says nothing about its data"
NOBODY_LOOKED = ("MC38 is a name for several different tumours, and nobody looked up which one these data hold. "
                 'Give their public number: study = "GSE…" at the input, or numbers = ["GSE…"] in [identity].')
NOT_KNOWN = "MC38 is a name for several different tumours. The numbers were looked up and are not in the table, so nobody knows here which one these data hold."
NUMBER = re.compile(r"GSE[1-9][0-9]{0,9}|PRJ[A-Z]{2}[1-9][0-9]{0,9}|[1-9][0-9]{3,8}")
OWNER = "LineOrigin and Bio-STEWARD have the same owner. Its table rests on Costa 2026 (MIT), Wilder 2026 and Rodrigues 2026 (both CC BY 4.0)."


class Identity(Strict):
    """What the table said about one study when the plan was fixed."""
    tool: str
    version: str
    table_sha256: str
    asked: str
    study: str | None = None                     # none: not in the table
    answer: str | None = None                    # A, B, C, D, other, mixed or none (no tumour could be named)
    sources: dict[str, str] = Field(default_factory=dict)
    agreement: str | None = None
    note: str | None = None


def number(text: str) -> str:
    """A public number in the one spelling that the table knows."""
    out = str(text).strip().upper().removeprefix("PMID:").strip()
    if not NUMBER.fullmatch(out):
        raise ValueError(f"{str(text)[:40]!r} is not a public number that can be looked up: give the GEO series (GSE…), the BioProject (PRJ…) or the PubMed number. "
                         "For a sample or run (GSM, SRP, SRR, ERP), take the series it belongs to")
    return out


@lru_cache(maxsize=1)
def table_sha256() -> str:
    return hashlib.sha256((Path(__file__).with_name("_lineorigin") / "data" / "table.tsv").read_bytes()).hexdigest()


def look(numbers: Iterable[str]) -> list[Identity]:
    """One record for each study; the same study under two numbers is there once."""
    from ._lineorigin.studies import study

    out = []
    for asked in sorted(set(numbers)):
        base = {"tool": TOOL, "version": VERSION, "table_sha256": table_sha256(), "asked": asked}
        found = [Identity(**base, study=s.study, answer=s.tumor, sources=dict(s.sources), agreement=s.agreement, note=s.note or None) for s in study(asked)]
        out += [r for r in found if r.study not in {x.study for x in out}] or ([] if found else [Identity(**base)])
    return out


def asks(text: str) -> bool:
    """Does the text speak of a line whose name stands for several tumours?"""
    return bool(re.search(r"(?<![A-Za-z0-9])MC[-\u2010-\u2015\u2212 ]?38(?![0-9])", text, re.I))


def _word(r: Identity) -> str:
    return f"MC38 tumour {r.answer}" if r.answer in NAMED else {"other": "none of the four tumours that go by this name", "mixed": "more than one tumour or line", "none": "no tumour could be named"}.get(r.answer or "", str(r.answer))


def said(r: Identity) -> str:
    """One study in one sentence."""
    if r.study is None:
        return f"{r.asked}: {NOT_FOUND}."
    who = ", ".join(f"{NAMES.get(k, k)} says {v}" for k, v in r.sources.items())
    if set(r.sources) == SAME_MARKS:
        how = "they use the same marks, so these are not two independent answers"
    else:
        how = {"agree": "they agree", "one source": "one source only"}.get(r.agreement or "", r.agreement or "")
    return f"{r.asked}{f' ({r.study})' if r.study.upper() != r.asked.upper() else ''}: {_word(r)}" + (f" ({who}; {how})" if who else "") + "." + (f" Their notes: {_note(r)}" if _note(r) else "")


def _note(r: Identity) -> str:
    """What the sources themselves doubt or add. The sentence on the same marks is said already."""
    text = re.sub(r"^The two sources use the same marks[^.]*\.\s*", "", r.note or "")
    for key in sorted(NAMES, key=len, reverse=True):
        text = text.replace(f"{key}: ", f"{NAMES[key]}: ")
    return text


def different(records: list[Identity]) -> list[str]:
    """The tumours, when there is more than one of A to D."""
    kinds = sorted({r.answer for r in records if r.answer in NAMED})
    return kinds if len(kinds) > 1 else []


def warnings(records: list[Identity]) -> list[str]:
    odd = [r for r in records if r.answer in ("other", "mixed")]
    return [f"Take care, {r.asked}: {_word(r)}, beside other data in this study." if len({x.asked for x in records}) > 1 else f"Take care, {r.asked}: {_word(r)}." for r in odd]


# ---------------------------------------------------------------- read files
READS = re.compile(r"\.(?:fastq|fq)(?:\.gz)?$", re.I)
OTHER = re.compile(r"\.(?:fastq|fq)(?:\.[a-z0-9]+)+$", re.I)
HALF = re.compile(r"[._-]R?[12](?:_[0-9]{3})?\.(?:fastq|fq)(?:\.gz)?$", re.I)
LOOK = 262144
CANNOT = ("Only the start of each file was read (256 KB). Damage further in stays unseen, and so does trimming. "
          "This says nothing about which cells or which species the reads come from.")


def _broken(start: bytes, whole: bool) -> str:
    """Damage in the part that was read. LineOrigin's first look passes over it in silence."""
    lines, tail = 0, b"\n"
    if start[:2] == b"\x1f\x8b":
        z, rest = zlib.decompressobj(31), start
        while rest:
            try:
                piece = z.decompress(rest, 1 << 20)
            except zlib.error:
                return "damaged: it cannot be unpacked"
            lines, tail = lines + piece.count(b"\n"), (tail + piece)[-64:]
            rest = z.unconsumed_tail
            if z.eof:
                rest = z.unused_data.lstrip(b"\0")
                if rest and rest[:2] != b"\x1f\x8b":
                    return "damaged: something else follows the packed reads"
                if rest:
                    z = zlib.decompressobj(31)
        if whole and not z.eof:
            return "cut off: the packed file ends too early"
    else:
        lines, tail = start.count(b"\n"), start[-64:]
    tail = tail.replace(b"\r", b"")
    text = tail.rstrip(b"\n")
    ends = len(tail) - len(text)
    lines -= ends - 1                                                    # empty lines at the end do no harm, and an empty last read ends in one
    before, _, last = text.rpartition(b"\n")
    if whole and lines % 4 and not (lines % 4 == 3 and ends > 1 and last[:1] == b"+" and before[-1:] == b"\n"):
        return "cut off: it ends in the middle of a read"
    return ""


def _trouble(p: Path, h: dict[str, Any], start: bytes, size: int) -> str:
    if size == 0:
        return "empty"
    if not h["header"]:
        return "no reads: damaged at its start, or empty inside"
    if not h["header"].startswith("@"):
        return "does not begin like a file of reads"
    if broken := _broken(start, size <= LOOK):
        return broken
    if not h["length"] and size <= LOOK:
        return "no complete read in the part that was looked at"
    packed = start[:2] == b"\x1f\x8b"
    if packed != p.name.lower().endswith(".gz"):
        return "packed, but its name does not end in .gz" if packed else "not packed, but its name ends in .gz"
    return ""


def _name(p: Path) -> str:
    from .authorize import visible

    name = visible(p.name)[0].replace("\n", "\\n")
    return name if len(name) <= 70 else f"{name[:40]}…{name[-29:]}"


def read_files(folder: Path) -> tuple[list[dict[str, str]], list[str]]:
    """(one row for each file: name, pair, length, trouble; what to know about the folder)."""
    from ._lineorigin.files import file_sets, gene_files, look_like_cells, pair_files, peek

    here = sorted(folder.iterdir(), key=lambda p: p.name)
    paths = [p for p in here if READS.search(p.name)]
    heads: list[dict[str, Any]] = []
    trouble: dict[int, str] = {}
    seen: dict[Any, int] = {}
    copies: dict[Any, int] = {}
    for i, p in enumerate(paths):
        heads.append({"name": p.name, "header": "", "next": "", "twice": False, "length": 0})
        try:
            if not p.is_file():
                trouble[i] = "not a file"
                continue
            s = p.stat()
            with open(p, "rb") as f:
                start = f.read(LOOK)
            heads[i] = h = peek(p)
        except OSError as e:
            trouble[i] = f"cannot be read: {e.strerror}"
            continue
        first, like = seen.setdefault((s.st_dev, s.st_ino), i), copies.setdefault((s.st_size, hashlib.sha256(start).hexdigest()), i)
        if first != i:
            trouble[i] = f"the same file as {_name(paths[first])}"
        elif why := _trouble(p, h, start, s.st_size):
            trouble[i] = why
        elif like != i:
            trouble[i] = f"the same size and the same start as {_name(paths[like])}: a copy?"
        elif h["twice"] or h["next"] and _spot(h["next"]) == _spot(h["header"]):
            trouble[i] = "its reads share a name: both reads of a pair in one file? Most programs want two files"
    good = [i for i in range(len(paths)) if i not in trouble]
    group = pair_files([(heads[i]["name"], heads[i]["header"]) for i in good])
    pair: dict[int, str] = {}
    n = 0
    for members in file_sets([heads[i]["name"] for i in good], group):
        if len(members) > 1:
            n += 1
            for m in members:
                pair[good[m]] = f"pair {n}"
            if len({_spot(heads[good[m]]["header"]) for m in members}) > 1:
                for m in members:
                    trouble[good[m]] = "the two files of this pair do not start with the same read"
    rows = [{"file": _name(p), "pair": pair.get(i, "–"), "length": str(heads[i]["length"] or "–"), "trouble": trouble.get(i, "")} for i, p in enumerate(paths)]
    notes = []
    good = [i for i in good if i not in trouble]
    cells = {_spot(heads[i]["header"]) for i in good if any(look_like_cells([heads[i], heads[j]]) for j in good if j != i)}
    of_cells = [i for i in good if _spot(heads[i]["header"]) in cells]
    if of_cells:
        looks = "These look like single cells: short reads (cell labels) beside long ones"
        try:
            genes, _ = gene_files([heads[i] for i in of_cells])
            notes.append(f"{looks}. The gene reads are in {', '.join(_name(paths[of_cells[i]]) for i, _ in genes)}.")
        except ValueError as e:
            notes.append(f"{looks} ({', '.join(_name(paths[i]) for i in of_cells)}). Which one holds the genes is not clear: {_shown(str(e))}")
    halves = [_half(p.name) for p in paths]
    if alone := [_name(paths[i]) for i in good if i not in pair and i not in of_cells and (n or halves[i]) and not (halves[i] and halves.count(halves[i]) > 1)]:
        notes.append(f"Without a partner: {', '.join(alone)}.")
    for name in dict.fromkeys(h for i, h in enumerate(halves) if h and i in good and i not in pair and i not in of_cells):
        if len(two := [i for i in good if halves[i] == name and i not in pair]) == 2:
            notes.append(f"{_name(paths[two[0]])} and {_name(paths[two[1]])} look like a pair by their names, but do not start with the same read. Two samples, or was one of them trimmed or mixed up?")
    if long := [_name(paths[i]) for i in good if not heads[i]["length"]]:
        notes.append(f"No complete read in the part that was looked at; the first read may be very long, or this is no file of reads: {', '.join(long)}.")
    if passed := [_name(p) for p in here if not READS.search(p.name) and OTHER.search(p.name)]:
        notes.append(f"Not looked at (only .fastq and .fq, also .gz, are read): {', '.join(passed[:10])}{' …' if len(passed) > 10 else ''}.")
    return rows, notes


def _half(name: str) -> str:
    """The name that both halves of a pair share; empty when the name is no half."""
    m = HALF.search(name)
    return name[:m.start()] + re.sub(r"[12]", "#", m[0], count=1) if m else ""


def _shown(text: str) -> str:
    from .authorize import visible

    return visible(text)[0].replace("\n", "\\n")


def _spot(header: str) -> str:
    from ._lineorigin.files import spot_name

    return spot_name(header)
