"""study(): what LineOrigin's table says about a public study. Nothing is downloaded."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache

from ._data import data

WORDS = {"A": "MC38-A", "B": "MC38-B", "C": "MC38-C", "D": "MC38-D", "other": "not one of the four MC38 tumors", "mixed": "more than one tumor or line, in one sample or in different samples of the study", "none": "no tumor could be named"}
SOURCES = ("costa_2026", "wilder_2026", "rodrigues_2026", "lineorigin", "lineorigin_cells", "lineorigin_dna", "lineorigin_spatial")


class Fixed(dict):
    """A dict that cannot be changed by accident: the table is shared by all who ask. It can be copied, pickled and written as JSON; dict(x) gives one that can be changed."""
    def _no(self, *_, **__): raise TypeError("the table cannot be changed; take dict(...) of it")
    __setitem__ = __delitem__ = __ior__ = clear = pop = popitem = setdefault = update = _no
    def __reduce__(self): return Fixed, (dict(self),)
    def __copy__(self): return self
    def __deepcopy__(self, memo): return self


@dataclass(frozen=True)
class Study:
    study: str
    gse: tuple
    title: str
    tumor: str                         # A, B, C, D, other, mixed or none
    agreement: str
    sources: dict                      # source -> what it says
    pmid: tuple
    row: dict                          # the whole row of the table

    @property
    def note(self):
        """What the sources add, in short."""
        same = "The two sources use the same marks, so this is not independent." if set(self.sources) == {"costa_2026", "rodrigues_2026"} else ""
        return " ".join([same] * bool(same) + [f"{s}: {self.row[s + '_note']}." for s in self.sources if self.row.get(s + "_note")])

    def __str__(self): return f"{self.study}{' (' + ', '.join(self.gse) + ')' if self.gse else ''}: {WORDS.get(self.tumor, self.tumor)} [{self.agreement}: {', '.join(f'{k} {v}' for k, v in self.sources.items()) or 'no source names a tumor'}]" + (f"\n  {self.note}" if self.note else "")


@dataclass(frozen=True)
class Answer:
    """found is False if the table does not hold the study. That says nothing about its data."""
    asked: str
    studies: tuple

    @property
    def found(self): return bool(self.studies)
    def __iter__(self): return iter(self.studies)
    def __len__(self): return len(self.studies)
    def __bool__(self): return self.found
    def __str__(self): return "\n".join(map(str, self.studies)) or f"{self.asked}: not in the table. That says nothing about its data: the table holds studies that name MC38 and were read by one of the sources."


def _split(x): return tuple(v.strip() for v in x.replace(";", ",").split(",") if v.strip())


@lru_cache(maxsize=1)
def table() -> tuple:
    """All studies."""
    return tuple(Study(r["study"], _split(r["gse"]), r["title"], r["tumor"], r["agreement"], Fixed({s: r[s] for s in SOURCES if r.get(s)}), _split(r["pmid"]), Fixed(r)) for r in csv.DictReader(data("table.tsv").splitlines(), delimiter="\t"))


def study(number) -> Answer:
    """A GEO series (GSE...), a BioProject (PRJ...) or a PubMed number. One number can stand for several studies; all are returned."""
    asked = str(number).strip(); key = asked.upper().removeprefix("PMID:").strip()
    return Answer(asked, tuple(s for s in table() if key and key in (s.study.upper(), *map(str.upper, s.gse), *s.pmid)))
