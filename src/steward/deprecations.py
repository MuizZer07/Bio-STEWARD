"""The deprecated forms of the 1.0 contract (1.0.0): each one keeps working until 2.0 and has a replacement.

``DEPRECATED_FORMS`` is the one registry of them. The deprecation notices, ``steward interface`` and the upgrade guide
read it: ``guide_problems`` lists every form, or replacement, that ``docs/upgrading-to-1.0.md`` does not name.
A task that deprecates a form adds its entry here, newest first, and the guide's section in the same change.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Set to 1 to silence every deprecation notice; standard output never carries one.
SILENCE_ENV = "STEWARD_NO_DEPRECATION_NOTICE"
UPGRADE_GUIDE = "docs/upgrading-to-1.0.md"


@dataclass(frozen=True)
class DeprecatedForm:
    """One deprecated form: how it is written, what replaces it, and when it goes."""

    form: str  # as a user writes it: an option (`--json`) or a setting (`[table] key`)
    kind: str  # "option" or "setting"
    replacement: str  # the form to use instead, as a user writes it
    deprecated_in: str = "1.0"
    removed_in: str = "2.0"


# Newest first. Both entries are deprecated in 1.0; a later deprecation goes on top.
DEPRECATED_FORMS: tuple[DeprecatedForm, ...] = (
    DeprecatedForm(form="[validation] require_validated", kind="setting",
                   replacement="[gates.<name>] require_validated = true"),
    DeprecatedForm(form="--json", kind="option", replacement="--format json"),
)


def guide_problems(guide: Path) -> list[str]:
    """Each deprecated form, its replacement and the silencing variable appear in the upgrade guide as code (`…`)."""
    if not guide.is_file():
        return [f"{UPGRADE_GUIDE}: missing; it must name the {len(DEPRECATED_FORMS)} deprecated forms"]
    text = guide.read_text(encoding="utf-8")
    out = [f"{UPGRADE_GUIDE}: does not name the deprecated {d.kind} `{d.form}`"
           for d in DEPRECATED_FORMS if f"`{d.form}`" not in text]
    out += [f"{UPGRADE_GUIDE}: does not name `{d.replacement}`, the replacement for `{d.form}`"
            for d in DEPRECATED_FORMS if f"`{d.replacement}" not in text]
    if DEPRECATED_FORMS and f"`{SILENCE_ENV}=1" not in text:
        out.append(f"{UPGRADE_GUIDE}: does not say how to silence the notice (`{SILENCE_ENV}=1`)")
    return out
