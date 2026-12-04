"""Typed destinations for cockpit rows."""

from pathlib import Path
import re
from typing import Annotated, Literal

from pydantic import Field
from typing_extensions import TypedDict

from .exchange import ITEM_ID

# POSIX paths without roots, drive prefixes, dot segments or control characters.
PATH_PATTERN = r"^(?!/)(?!~)(?!(?:.*/)?\.{1,2}(?:/|$))[^/:\\\x00-\x1f\x7f]+(?:/[^/:\\\x00-\x1f\x7f]+)*$"
CHECK_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,31}$"
PEER_PATTERN = r"^[A-Z]{2,6}$"
NONCE_PATTERN = r"^[0-9a-f]{32}$"
MILESTONE_PATTERN = r"^[a-z0-9][a-z0-9._-]{0,63}$"
DECISION_PATTERN = r"^[0-9a-f]{12}$"
RUN_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
SPRINT_PATTERN = r"^[a-z0-9][a-z0-9._-]{0,63}(?:/[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$"
ProjectPath = Annotated[str, Field(pattern=re.compile(PATH_PATTERN))]


class FileAction(TypedDict):
    kind: Literal["open_file"]
    target: ProjectPath


class MessageAction(TypedDict):
    kind: Literal["open_message", "reply", "record_noted"]
    target: Annotated[str, Field(pattern=ITEM_ID.pattern)]


class CheckAction(TypedDict):
    kind: Literal["run_check"]
    target: Annotated[str, Field(pattern=CHECK_PATTERN)]


class PeerAction(TypedDict):
    kind: Literal["pull_peer"]
    target: Annotated[str, Field(pattern=PEER_PATTERN)]


class ApprovalAction(TypedDict):
    kind: Literal["review_approval"]
    target: Annotated[str, Field(pattern=NONCE_PATTERN)]


class SprintAction(TypedDict):
    kind: Literal["open_sprint"]
    target: Annotated[str, Field(pattern=SPRINT_PATTERN)]


class RunAction(TypedDict):
    kind: Literal["open_run"]
    target: Annotated[str, Field(pattern=RUN_PATTERN)]


class DecisionAction(TypedDict):
    kind: Literal["open_decision"]
    target: Annotated[str, Field(pattern=DECISION_PATTERN)]


class MilestoneAction(TypedDict):
    kind: Literal["open_milestone"]
    target: Annotated[str, Field(pattern=MILESTONE_PATTERN)]


Action = FileAction | MessageAction | CheckAction | PeerAction | ApprovalAction | SprintAction
_PATTERNS = {
    "open_file": PATH_PATTERN, "open_message": ITEM_ID.pattern, "reply": ITEM_ID.pattern,
    "record_noted": ITEM_ID.pattern, "run_check": CHECK_PATTERN, "pull_peer": PEER_PATTERN,
    "review_approval": NONCE_PATTERN, "open_sprint": SPRINT_PATTERN,
    "open_milestone": MILESTONE_PATTERN, "open_decision": DECISION_PATTERN, "open_run": RUN_PATTERN,
}


def project_path(root: Path, target: str) -> bool:
    if not re.fullmatch(PATH_PATTERN, target):
        return False
    try:
        return (root / target).resolve().is_relative_to(root.resolve())
    except (OSError, RuntimeError):
        return False


def action(root: Path, kind: str, target: str) -> dict:
    if kind == "open_file":
        if not project_path(root, target) or not (root / target).is_file():
            return {}
    elif not re.fullmatch(_PATTERNS[kind], target):
        return {}
    return {"action": {"kind": kind, "target": target}}
