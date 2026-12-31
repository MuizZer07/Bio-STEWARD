"""Which files belong together, and which hold the gene reads. The same rules as the checker page (core.js, cells.js, dna.js)."""
from __future__ import annotations

import re
import unicodedata
import zlib
from os import fspath, stat
from os.path import basename
from stat import S_ISREG

from ._count import BadFile

SHORTEST = 45                                  # letters of a gene read of single cells
LOOK = 262144                                  # packed bytes for the first look at a file
ASTRAY = "LineOrigin cannot tell which reads hold the genes. Please use the files as they came from the sequencer, before any trimming."


def pair_name(header: str) -> str:
    """The name that both reads of a pair share."""
    name = re.split(r"\s", header[1:], maxsplit=1)[0]
    return re.sub(r"^([SED]RR[0-9]+\.[0-9]+)\.[12]$", r"\1", re.sub(r"/[12]\Z", "", name))


def spot_name(header: str) -> str:
    """The same where an archive numbers the reads of a spot up to 4: SRR1.7.3, x/3."""
    return re.sub(r"^([SED]RR[0-9]+\.[0-9]+)\.[34]$", r"\1", re.sub(r"/[34]\Z", "", pair_name(header)))


def _side(header, pair):
    n = "[12]" if pair else "[1-4]"; slash, colon, run = rf"^\S+/({n})(?:\s|$)", rf"\s({n}):[YN]:", rf"^@[SED]RR[0-9]+\.[0-9]+\.({n})(?:\s|$)"
    for p in (slash, run, colon) if pair else (slash, colon, run):
        if m := re.search(p, header): return int(m[1])
    return 0


def _numbered(name):
    """x_R1_001.fastq.gz -> (x_R#_001.fastq.gz, 1)"""
    m = re.match(r"^(.*[._-]R?)([12])((?:_[0-9]{3})?(?:\.(?:fastq|fq))?(?:\.gz)?)$", name, re.I)
    return (m[1] + "#" + m[3], int(m[2])) if m else (None, 0)


def _part(name):
    """x_S1_L001_R2_001.fastq.gz -> stem, "R", 2; SRR1_3.fastq -> stem, "", 3"""
    m = re.match(r"^(.*[._-])([RI]?)([1-4])((?:_[0-9]{3})?(?:\.(?:fastq|fq))?(?:\.gz)?)$", name, re.I)
    return (m[1] + "#" + m[4], m[2].upper(), int(m[3])) if m else ("", "", 0)


def pair_files(files, single=False) -> list:
    """Which files are the two halves of read pairs? files: [(name, first header)]. A group number for each. single: no pairs at all."""
    f = []
    for name, header in files:
        stem, no = _numbered(name); f.append({"stem": stem, "no": no, "first": header and pair_name(header), "side": _side(header, True)})
    same = lambda a, b: a["first"] and a["first"] == b["first"]
    sides = lambda a, b: a["side"] and b["side"] and a["side"] != b["side"]
    clash = lambda a, b: a["side"] and a["side"] == b["side"]
    by_name = lambda a, b: a["stem"] and a["stem"] == b["stem"] and a["no"] != b["no"] and not clash(a, b) and (same(a, b) or sides(a, b))
    by_read = lambda a, b: same(a, b) and sides(a, b)
    group = [-1] * len(f)
    for fit in () if single else (by_name, by_read):
        free = [i for i in range(len(f)) if group[i] < 0]; of = lambda i: [j for j in free if j != i and fit(f[i], f[j])]
        for i in free:
            p = of(i)
            if len(p) == 1 and len(of(p[0])) == 1: group[i] = group[p[0]] = min(i, p[0])
    return [i if g < 0 else g for i, g in enumerate(group)]


def _start(path):
    """The first letters of a file, unpacked if needed. Damage is not reported here: the reading itself says what is wrong."""
    with open(path, "rb") as f: b = f.read(LOOK)
    if b[:2] != b"\x1f\x8b": return b[:400000]
    out, size, at = [], 0, 0; z = zlib.decompressobj(31)
    while at < len(b) and size < 400000:
        piece = b[at:at + 4096]; at += 4096
        while piece:
            before = z.copy()
            try: d = z.decompress(piece)
            except zlib.error:                     # what comes before the damage counts, as on the page: once more, letter by letter
                try:
                    for i in range(len(piece)): out.append(before.decompress(piece[i:i + 1]))
                except zlib.error: pass
                return b"".join(out)
            out.append(d); size += len(d); piece = z.unused_data
            if z.eof: z = zlib.decompressobj(31)
    return b"".join(out)


def peek(path) -> dict:
    """header, next (the second header), twice (two reads of one spot follow each other), length (of the longest of the first 200 reads)."""
    start = _start(path); l = start.decode("latin1").split("\n")[:800]; length, twice = 0, False
    for i in range(1, len(l) - 1, 4):
        length = max(length, len(l[i].rstrip()))
        if i > 4: twice = twice or spot_name(l[i - 1].rstrip()) == spot_name(l[i - 5].rstrip())
    return {"name": basename(fspath(path)), "header": l[0].rstrip(), "next": l[4].rstrip() if len(l) > 5 else "", "twice": twice, "length": length, "first_line": l[0].rstrip() if b"\n" in start else ""}


# Order of names as a browser sorts them: numbers by their value, signs before digits before letters, small before capital letters only where all else is equal.
_ORDER = {c: i for i, c in enumerate("\t\n\v\f\r _-,;:!?.'\"()[]{}@*/\\&#%`^+<=>|~$")}


_TWO = {"ß": "ss", "ẞ": "SS", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D"}


def name_key(name):
    main, small = [], []; name = "".join(_TWO.get(c, c) for c in name)
    for part in re.findall(r"[0-9]+|[^0-9]", unicodedata.normalize("NFD", name)):
        if part[0].isdecimal() and part.isascii(): main.append((1, int(part), "")); small.append(0)
        elif unicodedata.combining(part): small.append(ord(part) + 2)
        elif part in _ORDER: main.append((0, _ORDER[part], "")); small.append(0)
        else: main.append((2, 0, part.lower())); small.append(int(part != part.lower()))
    return main, small


def regular(paths) -> list:
    """The paths as text. Refuses what is not a normal file, and one file given twice, also under another path or through a link."""
    out, seen = [], {}
    for p in paths:
        p = fspath(p)
        if not isinstance(p, str): raise TypeError("file names must be text, not bytes")
        s = stat(p)
        if not S_ISREG(s.st_mode): raise BadFile(f"{basename(p) or p}: this is not a file.")
        if (s.st_dev, s.st_ino) in seen: raise ValueError(f"the same file was given twice: {seen[s.st_dev, s.st_ino]} and {p}")
        seen[s.st_dev, s.st_ino] = p; out.append(p)
    return out


def order_is_sure(names) -> None:
    """Where only the first reads are taken, the order of the files decides which. It is known to be that of the page for plain names only."""
    odd = [n for n in names if not n.isascii()]
    if len(names) > 1 and odd: raise BadFile(f"{odd[0]}: only a part of these files is read, and their order is not sure with such letters in the name. Please use names of plain letters, digits and signs.")


def gene_files(heads):
    """Which files to read? -> ([(number, another file of the spot has long reads too)], [(number, why it is left out)]). Stops where that is not clear: a wrong choice would give a wrong answer."""
    f, sets, read, skipped = [], {}, [], []
    for i, x in enumerate(heads):
        stem, kind, no = _part(x["name"]); f.append(x | {"i": i, "stem": stem, "kind": kind, "no": no, "first": x["header"] and spot_name(x["header"]), "side": _side(x["header"], False)})
    for x in f:
        if not x["header"]: raise BadFile(f"{x['name']}: no reads were found in this file.")
        if x.get("twice") or x["next"] and spot_name(x["next"]) == x["first"]: raise BadFile(f"{x['name']}: this file holds more than one read of each spot. Please use the separate files, read 1 and read 2.")
        sets.setdefault((x["first"], x["stem"]), []).append(x)
    for a in f:
        for b in f:
            if a["i"] < b["i"] and a["stem"] and a["stem"] == b["stem"] and a["first"] != b["first"] and ((a["kind"] and b["kind"]) or (a["side"] and b["side"] and a["side"] != b["side"])):
                raise BadFile(f"{a['name']} and {b['name']} do not start with the same read. Please use the files as they came from the sequencer.")
    order = lambda x: x["no"] or x["side"]
    for group in sets.values():
        index = [x for x in group if x["kind"] == "I"]; rest = [x for x in group if x["kind"] != "I"]
        if len(rest) > 1 and (any(not order(x) for x in rest) or len({order(x) for x in rest}) < len(rest)):
            raise BadFile(f"It is not clear which of these files holds the gene read: {', '.join(x['name'] for x in rest)}. Please choose only that one, usually read 2.")
        rest.sort(key=order)
        if len(rest) == 1 and (rest[0]["kind"] == "R" or rest[0]["side"]) and order(rest[0]) == 1 and rest[0]["length"] >= SHORTEST:
            raise BadFile(f"{rest[0]['name']} is read 1. Please choose read 2 of the same spots too, so that LineOrigin can tell which one holds the genes.")
        long = [x for x in rest if x["length"] >= SHORTEST]; gene = long[-1] if long else None
        if gene: read.append((gene, len(long) > 1))
        skipped += [(x["i"], "index") for x in index] + [(x["i"], "short" if x["length"] < SHORTEST else "other read") for x in rest if x is not gene]
    if not read: raise BadFile(f"None of these files holds gene reads: all reads are shorter than {SHORTEST} letters, like cell barcodes. Please add the other file, usually read 2.")
    read.sort(key=lambda x: name_key(x[0]["name"]))
    return [(x["i"], others) for x, others in read], skipped


def look_like_cells(heads) -> bool:
    """One file with reads of 24 to 32 letters, as cell barcodes have, beside one with long reads of the same spots."""
    return any(24 <= a["length"] <= 32 and b["length"] >= SHORTEST and a["header"] and b["header"] and spot_name(a["header"]) == spot_name(b["header"]) for a in heads for b in heads)


def file_sets(names, group) -> list:
    """Files that belong together (a pair, or one file), in the order of their names. -> [[file numbers]]"""
    by = {}
    for i, g in enumerate(group): by.setdefault(g, []).append(i)
    return sorted((sorted(s, key=lambda i: name_key(names[i])) for s in by.values()), key=lambda s: name_key(names[s[0]]))
