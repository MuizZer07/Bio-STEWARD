"""1.0.1 (R1 fix pass, M1): the configuration snippets the upgrade guide tells a user to paste are valid."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from steward.models import StewardConfig

ROOT = Path(__file__).resolve().parents[1]


def _blocks(text: str) -> list[str]:
    return re.findall(r"```toml\n(.*?)```", text, flags=re.S)


def _base(tmp: Path) -> dict:
    """The configuration `steward init` writes in a new repository: the snippets are pasted into it."""
    subprocess.run(["git", "init", "-q", str(tmp)], check=True)
    subprocess.run([sys.executable, "-m", "steward.cli", "init", "--no-prompt", "--repo", str(tmp)], check=True,
                   capture_output=True, env={**os.environ, "STEWARD_NO_REGISTRY": "1"})
    return tomllib.loads((tmp / "steward.toml").read_text(encoding="utf-8"))


def test_AH8_every_upgrade_guide_snippet_is_a_valid_config_fragment(tmp_path: Path) -> None:
    base = _base(tmp_path)
    blocks = _blocks((ROOT / "docs" / "upgrading-to-1.0.md").read_text(encoding="utf-8"))
    assert blocks, "the upgrade guide has TOML snippets"
    for block in blocks:
        # A block may show the deprecated form beside the 1.0 form; each half must be valid on its own.
        for part in re.split(r"(?m)^(?=# 1\.0)", block):
            fragment = tomllib.loads(part)
            if not fragment:
                continue
            StewardConfig.model_validate({**base, **fragment})


def test_AH8_the_gate_snippet_lists_its_rules() -> None:
    text = (ROOT / "docs" / "upgrading-to-1.0.md").read_text(encoding="utf-8")
    snippet = next(b for b in _blocks(text) if "[gates.submission]" in b)
    gate = tomllib.loads(snippet.split("[gates.submission]", 1)[1].join(["[gates.submission]", ""]))
    assert gate["gates"]["submission"]["require"]
    assert gate["gates"]["submission"]["require_validated"] is True
