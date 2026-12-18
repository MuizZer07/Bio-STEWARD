"""Unit conversions (synthetic)."""


def kmh_to_ms(v: float) -> float:
    return v / 3.6


def ms_to_kmh(v: float) -> float:
    return v * 3.6


def c_to_k(t: float) -> float:
    return t + 273.15


def unit_label(name: str) -> str:
    """The label printed next to a value. PRJ-007: SI labels are not done yet."""
    return {"speed": "mps", "temperature": "K"}[name]
