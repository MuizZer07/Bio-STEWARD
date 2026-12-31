#!/usr/bin/env python3
"""Build the phone signing pages from tools/sign_page/: one file each, its script allowed by hash only.
docs/sign.html is the page of 1.4.0 and stays as it is, because released versions compare the live page with it.
docs/sign-2.html (1.6.0) is the same page and also knows the actions added since. docs/sign-3.html (1.8.0) can also go back to the
Steward that waits on the same computer, so that nobody copies a code. `--check` exits 1 when one is stale."""

import base64
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEFORE = '  "release.go-public": ['
ADDED = '''  "release.preview": ["Send a preview to the public repository", "This puts unreleased work on a public test branch, where anyone can read it."],
'''
GRAVE = 'const GRAVE = ["release.publish", '


# 1.8.0. The link names only a port and a random word (&back=PORT.WORD); the address is always 127.0.0.1, this computer.
BACK = """
// ------------------------------------------------------------------------------------------------ back to this computer
const BACK = /^(\\d{4,5})\\.([A-Za-z0-9_-]{22})$/;
const elsewhere = () => /Mobi|Android|iPhone|iPad/.test(navigator.userAgent) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1); // Steward does not wait on a phone
const waits = (back) => back !== null && !elsewhere();
const split = (text) => { const [head, tail, ...more] = text.replace(/%26back%3[Dd]/, "&back=").split("&back="); const m = tail === undefined ? null : BACK.exec(tail);
  if (more.length || (tail !== undefined && (!m || +m[1] < 1024 || +m[1] > 65535))) throw new Error("the way back is damaged"); return { head, back: m && { port: +m[1], word: m[2] } }; };
const wayBack = (back, text) => `http://127.0.0.1:${back.port}/${back.word}?c=${text}`;

"""
THIRD = (
    ("// ------------------------------------------------------------------------------------------------ the page\n",
     BACK.lstrip("\n") + "// ------------------------------------------------------------------------------------------------ the page\n"),
    ("function review(req) {", """// Another window can change the link under a person's finger: then nothing is drawn again, and the button sleeps after each drawing.
const REST = 1500, LOOK = 2500; // milliseconds: before the button wakes, and to read once more what was signed
let drawn = null;
const same = () => location.hash === drawn;
// Where a code is needed. A phone lets a page copy only in answer to a tap, and Face ID comes in between: so the copy is asked for at the tap, and filled after it.
const copyLater = (words) => { try { return navigator.clipboard.write([new ClipboardItem({ "text/plain": words.then((t) => new Blob([t], { type: "text/plain" })) })]).then(() => true, () => false); } catch { return Promise.resolve(false); } };
const copyNow = async (text) => { try { await navigator.clipboard.writeText(text); return true; } catch { return false; } };
// Browsers let a page close only its own tab, and only one that was opened for it. A tap, a key or the wheel keeps it open.
// An iPhone and an iPad did not allow it (tried on 2026-12-30), so a phone gets no promise.
const closing = () => {
  const note = el("p", { className: "soft" }, elsewhere() ? "Go back to where you started and paste it. You can close this page." : "This page closes by itself in 3 seconds, if your browser allows it. Click it to keep it open."), stay = (text) => { note.textContent = text; };
  const timer = setTimeout(() => { if (!note.isConnected) return; close(); if (!elsewhere()) setTimeout(stay, 700, "You can close this page now."); }, 3000);
  for (const sign of ["pointerdown", "keydown", "wheel"]) addEventListener(sign, () => { clearTimeout(timer); if (!elsewhere()) stay("This page stays open."); }, { once: true });
  document.querySelector("#app h1").after(note);
};
// The code of the last signature, for this browser only: the same link shows it again, and only for the very request that was signed. It is no secret and works once.
const KEPT = "steward-signed";
const keep = (f, text) => { const k = { request: JSON.stringify(f), code: text }; history.replaceState(k, ""); try { localStorage.setItem(KEPT, JSON.stringify(k)); return true; } catch { return false; } };
const kept = (f) => { const fits = (k) => k && k.request === JSON.stringify(f) && typeof k.code === "string" && /^SP1\\.[\\w-]+$/.test(k.code); if (fits(history.state)) return history.state.code; try { const k = JSON.parse(localStorage.getItem(KEPT)); return fits(k) ? k.code : null; } catch { return null; } };
const forget = () => { history.replaceState(null, ""); try { localStorage.removeItem(KEPT); } catch { /* it holds nothing */ } };
// In a tab of its own the last page takes the place of this one, so that it may close itself; else Back leads here.
const goBack = (back, text, safe) => { if (history.length === 1 && safe) location.replace(wayBack(back, text)); else location.assign(wayBack(back, text)); };
const changed = () => { if (drawn === null) return start(); if (!same()) show(el("h1", null, "The link changed"), el("p", { className: "warn" }, "Another request came while this page was open. Close this page, and open the link again from where you got it.")); };

function review(req, back) {"""),
    ('"app").replaceChildren(...kids);', '"app").replaceChildren(...kids.filter((k) => k !== null));'),
    ("""  const over = () => Date.parse""", """  let awake = 0, busy = false, tried = false;
  const asleep = () => busy || performance.now() < awake;
  const rest = () => { awake = performance.now() + REST; ready(); setTimeout(ready, REST + 20); };
  const over = () => Date.parse"""),
    ("go.disabled = over() || (mustRead && !read.checked); };", "else go.textContent = asleep() && !busy ? \"One moment\\u2026\" : \"Sign with passkey\"; go.disabled = asleep() || over() || !same() || (mustRead && !read.checked); };"),
    ("  read.onchange = ready; ready();\n", "  read.onchange = ready; drawn = location.hash; addEventListener(\"focus\", rest); addEventListener(\"pageshow\", rest); document.addEventListener(\"visibilitychange\", rest); rest();\n"),
    ("    if (over()) return ready();\n", "    if (over() || !same() || asleep()) return ready();\n    busy = true;\n    let give, refuse;\n    const words = new Promise((yes, no) => { give = yes; refuse = no; });\n    words.catch(() => {});\n"),
    ("      const text = await sign(req, location.hostname, location.origin);\n", """      const signing = sign(req, location.hostname, location.origin);
      const copied = waits(back) || tried ? null : copyLater(words);   // after a failure without it: the passkey comes first
      tried = true;
      const text = await signing;
"""),
    ("""      const text = await signing;
""", """      const text = await signing;
      if (!same()) { refuse(); return changed(); }   // what was signed is no longer what the link says: nothing leaves this page
      const safe = keep(f, text);
"""),
    ("""      code("Signed. Now paste the code", text,
""", """      if (waits(back)) {
        show(el("h1", null, `You signed: ${verb}`), el("dl", { className: "card" }, ...row("Project", f.repo_id), ...row("Exact object", f.object), ...(f.scope === "-" ? [] : row("Applies to", f.scope)), ...(f.budget !== "none" || f.action === "spend" ? row("Spending limit", f.budget) : []), ...row("Request", f.nonce.slice(0, 8))),
          el("p", null, "This page now goes back to Steward on this computer."));
        return setTimeout(() => { if (!same()) return changed(); signed(text, "Signed. Now paste the code"); goBack(back, text, safe); }, LOOK);
      }
      give(text);
      signed(text, "Signed. Now paste the code");
      if (await copied || await copyNow(text)) {
        const box = document.querySelector("#app textarea");
        if (same() && box && box.value === text) { document.querySelector("#app h1").textContent = "Signed and copied. Now paste it"; document.querySelector("#app button").textContent = "Copied. Copy again"; closing(); }
      }
    } catch (e) {
      refuse(e);
      failed.textContent = e.name === "NotAllowedError" ? "Not signed. It was cancelled, or this device has no signing key." : `Not signed: ${e.message}.`;
      failed.hidden = false; busy = false; ready();
    }
  };
  const signed = (text, title) => code(title, text,
"""),
    ("""The code works once, for this request only.`));
    } catch (e) {
      failed.textContent = e.name === "NotAllowedError" ? "Not signed. It was cancelled, or this device has no signing key." : `Not signed: ${e.message}.`;
      failed.hidden = false; ready();
    }
  };
""", """The code works once, for this request only.`));
  const before = kept(f);
  if (before) {
    signed(before, "Signed. Now paste the code");
    const again = el("button", { type: "button" }, "Not accepted? Sign again");
    again.onclick = () => { forget(); start(); };
    if (waits(back)) {
      const send = el("button", { type: "button" }, "Send it to Steward again");
      send.onclick = () => { if (!same()) return changed(); goBack(back, before, true); };
      document.getElementById("app").append(send);
    }
    return document.getElementById("app").append(again);
  }
"""),
    ("""    go, failed, el("p", { className: "soft" }, "Not what you expected?""",
     """    waits(back) ? el("p", { className: "soft" }, "After you sign, this page goes back to Steward on this computer. You copy nothing.")
      : el("p", { className: "soft" }, "One step follows: after you sign, this page shows a code, already copied if your browser allows it. Paste it where you got this link. The page cannot send it for you."),
    go, failed, el("p", { className: "soft" }, "Not what you expected?"""),
    ("  let req;\n  try { req = request(hash.slice(2)); }", "  let req, back;\n  try { const parts = split(hash.slice(2)); back = parts.back; req = request(parts.head); }"),
    ("  return review(req);", "  return review(req, back);"),
    ("This page holds no request by itself, and it sends nothing anywhere.", "This page holds no request by itself."),
    ('addEventListener("hashchange", start);', 'addEventListener("hashchange", changed);'),
)


def build(second: bool = False, third: bool = False) -> str:
    src = ROOT / "tools/sign_page"
    script = "\n" + (src / "sign.js").read_text(encoding="utf-8")
    if second:
        if script.count(BEFORE) != 1 or script.count(GRAVE) != 1:
            raise SystemExit("tools/sign_page/sign.js changed: the second page cannot be derived from it")
        script = script.replace(BEFORE, ADDED + BEFORE).replace(GRAVE, GRAVE + '"release.preview", ')
    for old, new in THIRD if third else ():
        if script.count(old) != 1:
            raise SystemExit("tools/sign_page/sign.js changed: the third page cannot be derived from it")
        script = script.replace(old, new)
    digest = "sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return (src / "page.html").read_text(encoding="utf-8").replace("SCRIPT_HASH", digest).replace("SCRIPT_BODY", script)


def main() -> int:
    for name, kind in (("sign.html", ()), ("sign-2.html", (True,)), ("sign-3.html", (True, True))):
        out, page = ROOT / "docs" / name, build(*kind)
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
