"""Stands in for LineOrigin's compiled part, of which files.py uses this class only."""


class BadFile(ValueError):
    """A file that cannot be used; the message says why."""
