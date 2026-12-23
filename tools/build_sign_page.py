#!/usr/bin/env python3
"""Build the phone signing pages from tools/sign_page/: one file each, its script allowed by hash only.
docs/sign.html is the page of 1.4.0 and stays as it is, because released versions compare the live page with it.
docs/sign-2.html (1.6.0) is the same page and also knows the actions added since. `--check` exits 1 when one is stale."""

import base64
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEFORE = '  "release.go-public": ['
ADDED = '''  "release.preview": ["Send a preview to the public repository", "This puts unreleased work on a public test branch, where anyone can read it."],
'''
GRAVE = 'const GRAVE = ["release.publish", '


def build(second: bool = False) -> str:
    src = ROOT / "tools/sign_page"
    script = "\n" + (src / "sign.js").read_text(encoding="utf-8")
    if second:
        if script.count(BEFORE) != 1 or script.count(GRAVE) != 1:
            raise SystemExit("tools/sign_page/sign.js changed: the second page cannot be derived from it")
        script = script.replace(BEFORE, ADDED + BEFORE).replace(GRAVE, GRAVE + '"release.preview", ')
    digest = "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return (src / "page.html").read_text(encoding="utf-8").replace("SCRIPT_HASH", digest).replace("SCRIPT_BODY", script)


def main() -> int:
    for name, second in (("sign.html", False), ("sign-2.html", True)):
        out, page = ROOT / "docs" / name, build(second)
        if "--check" in sys.argv[1:]:
            if not out.is_file() or out.read_text(encoding="utf-8") != page:
                print(f"docs/{name} is stale: run tools/build_sign_page.py", file=sys.stderr)
                return 1
            continue
        out.write_text(page, encoding="utf-8")
        print(f"wrote docs/{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
