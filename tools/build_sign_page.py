#!/usr/bin/env python3
"""Build docs/sign.html, the phone signing page, from tools/sign_page/: one file, its script allowed by hash only.
`--check` exits 1 when the built page is stale."""

import base64
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build() -> str:
    src = ROOT / "tools/sign_page"
    script = "\n" + (src / "sign.js").read_text(encoding="utf-8")
    digest = "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return (src / "page.html").read_text(encoding="utf-8").replace("SCRIPT_HASH", digest).replace("SCRIPT_BODY", script)


def main() -> int:
    out, page = ROOT / "docs/sign.html", build()
    if "--check" in sys.argv[1:]:
        if not out.is_file() or out.read_text(encoding="utf-8") != page:
            print("docs/sign.html is stale: run tools/build_sign_page.py", file=sys.stderr)
            return 1
        return 0
    out.write_text(page, encoding="utf-8")
    print("wrote docs/sign.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
