"""Reading the package's own tables.

A leaf: this module imports nothing of LineOrigin's own, so a module that needs only the tables can have them without
reaching the C extension. `studies` is such a module - it reads `table.tsv` and counts nothing - and it used to take
`data` from `mc38`, which imports `engine`, which imports `_count`. Those two hops made the study lookup need a
compiled extension it never calls.
"""
from __future__ import annotations

from importlib import resources


def data(name: str) -> str:
    """The text of one file of the package's `data` folder."""
    return resources.files(__package__).joinpath("data", name).read_text(encoding="utf-8")
