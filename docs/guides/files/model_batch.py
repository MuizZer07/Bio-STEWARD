"""A batch of prompts for one model through Ollama, here or on a rented machine, and a comparison of two batches.

    python model_batch.py run PROMPTS.jsonl ANSWERS.jsonl --model NAME [--digest HEX] [--install]
    python model_batch.py compare PROMPTS.jsonl A.jsonl B.jsonl REPORT.md

PROMPTS.jsonl has one line for each prompt: {"id": "1", "prompt": "...", "expect": "..."} ("expect" is for the comparison and may be missing).
Each answer is saved when it is made. Run it again with the same files and it goes on with the prompts that have no answer yet.
The digest says which file a model name stood for. Without --digest the one that is found is recorded, and going on later needs the same one.
The same name can be another file on a Mac than on Linux, with another digest.
It needs only Python and, with --install, the internet. Edit this copy as you like; it is yours."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

URL = "http://127.0.0.1:11434"  # only this machine can reach it
SETTINGS = {"temperature": 0, "seed": 7, "num_ctx": 8192, "num_predict": 512}


def ask(path, body=None, timeout=3600):
    req = urllib.request.Request(URL + path, json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def lines(path):
    """The complete lines of a file. The last one can be cut off when a run was stopped; then its prompt is asked again."""
    out = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                try:
                    if line.endswith("\n") and line.strip():
                        out.append(json.loads(line))
                except ValueError:
                    sys.exit(f"{path}, line {n} cannot be read")
    return out


def prompts(path):
    rows = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
    if not rows or len({r["id"] for r in rows}) != len(rows):
        sys.exit(f"{path}: every prompt needs an id of its own")
    return rows


def text_hash(prompt):
    return hashlib.sha256(prompt.encode()).hexdigest()


def start(install):
    try:
        return ask("/api/version", timeout=5)["version"]
    except OSError:
        pass
    if install:
        subprocess.run("(command -v zstd || (apt-get update -qq && apt-get install -y -qq zstd)) >/dev/null 2>&1; "
                       "curl -fsSL https://ollama.com/install.sh | sh", shell=True, check=True, stdout=subprocess.DEVNULL)
    subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            return ask("/api/version", timeout=5)["version"]
        except OSError:
            time.sleep(1)
    sys.exit("Ollama did not start")


def digest_of(model):
    return next((m["digest"].removeprefix("sha256:") for m in ask("/api/tags")["models"] if m["name"] == model), None)


def run(a):
    todo, done = prompts(a.prompts), lines(a.answers)
    asked = (a.digest or "").removeprefix("sha256:").lower()
    if a.digest is not None and not re.fullmatch(r"[0-9a-f]{12,64}", asked):
        sys.exit("--digest needs at least the first 12 characters, as `ollama list` shows them")
    known = {d.get("digest") for d in done}
    if any(d.get("model") != a.model or d.get("settings") != SETTINGS for d in done) or len(known) > 1 or \
            any(not d or not d.startswith(asked) for d in known):
        sys.exit(f"{a.answers} holds answers of another model, digest or setting; use a new file")
    asked = next(iter(known), asked)
    want = {p["id"]: text_hash(p["prompt"]) for p in todo}
    if any(d["id"] not in want or d["prompt_sha256"] != want[d["id"]] for d in done):
        sys.exit(f"{a.answers} holds answers to other prompts; use a new file")
    version = start(a.install)
    if digest_of(a.model) is None:
        print(f"fetching {a.model}", flush=True)
        ask("/api/pull", {"model": a.model, "stream": False})
    found = digest_of(a.model)
    if not found or not found.startswith(asked):
        sys.exit(f"{a.model} is {found} here, not {asked}; nothing was asked")
    print(f"{a.model}, digest {found}", flush=True)
    about = {"model": a.model, "digest": found, "settings": SETTINGS}
    with open(a.answers, "r+b" if os.path.exists(a.answers) else "wb") as f:  # drop a line that was cut off
        whole = f.read() if done or os.path.getsize(a.answers) else b""
        f.seek(whole.rfind(b"\n") + 1)
        f.truncate()
        left = [p for p in todo if p["id"] not in {d["id"] for d in done}]
        for n, p in enumerate(left, len(done) + 1):
            t = time.time()
            r = ask("/api/generate", {"model": a.model, "stream": False, "think": False, "options": SETTINGS, "prompt": p["prompt"]})
            row = {"id": p["id"], "prompt_sha256": want[p["id"]], "answer": r["response"], "seconds": round(time.time() - t, 2),
                   "cut_off": r.get("done_reason") == "length", "ollama": version, **about}
            f.write((json.dumps(row, ensure_ascii=False) + "\n").encode())
            f.flush()
            os.fsync(f.fileno())
            print(f"{n}/{len(todo)}", flush=True)


def compare(a):
    rows = prompts(a.prompts)
    sets = []
    for path in (a.first, a.second):
        answers = {d["id"]: d for d in lines(path)}
        kinds = {(d.get("model"), d.get("digest"), json.dumps(d.get("settings"), sort_keys=True)) for d in answers.values()}
        if len(kinds) != 1 or not next(iter(kinds))[1]:
            sys.exit(f"{path}: the answers must come from one model with a known digest and one setting")
        if any(p["id"] not in answers or answers[p["id"]]["prompt_sha256"] != text_hash(p["prompt"]) for p in rows):
            sys.exit(f"{path}: an answer is missing, or belongs to another prompt")
        sets.append((path, answers, *next(iter(kinds))))
    scored = [p for p in rows if isinstance(p.get("expect"), str)]

    def right(answers, p):
        return answers[p["id"]]["answer"].strip().strip(".").casefold() == p["expect"].strip().casefold()
    out = ["# Comparison of two models", "", f"{len(rows)} prompts, {len(scored)} with an expected answer. An answer counts when it is the same text, without case and final full stop.", "",
           "| | " + " | ".join(m for _, _, m, _, _ in sets) + " |", "|---|---|---|",
           "| digest | " + " | ".join(d[:12] for *_, d, _ in sets) + " |",
           "| as expected | " + " | ".join(f"{sum(right(x, p) for p in scored)} of {len(scored)}" for _, x, *_ in sets) + " |",
           "| cut off at the length limit | " + " | ".join(str(sum(bool(x[p['id']].get('cut_off')) for p in rows)) for _, x, *_ in sets) + " |",
           "| seconds, all answers | " + " | ".join(f"{sum(x[p['id']]['seconds'] for p in rows):.0f}" for _, x, *_ in sets) + " |"]
    one, two = sets[0][1], sets[1][1]
    only = [[p["id"] for p in scored if right(x, p) and not right(y, p)] for x, y in ((one, two), (two, one))]
    out += ["", f"- Only the first was right: {len(only[0])} ({', '.join(only[0][:20]) or 'none'})", f"- Only the second was right: {len(only[1])} ({', '.join(only[1][:20]) or 'none'})",
            f"- Different answers where nothing was expected: {sum(one[p['id']]['answer'] != two[p['id']]['answer'] for p in rows if p not in scored)}", "",
            "The run ledger has the time and units of each run. The settings may differ between the two: " + ("yes" if sets[0][4] != sets[1][4] else "no") + "."]
    if len(sum(only, [])) < 10:
        out.append("Fewer than 10 prompts tell the two apart: too few to call one of them better.")
    with open(a.report, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out[4:]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    q = p.add_subparsers(dest="what", required=True)
    r = q.add_parser("run")
    r.add_argument("prompts"), r.add_argument("answers")
    r.add_argument("--model", required=True)
    r.add_argument("--digest", help="refuse any other file of this name; at least 12 characters")
    r.add_argument("--install", action="store_true", help="install Ollama first (on a rented machine)")
    c = q.add_parser("compare")
    for n in ("prompts", "first", "second", "report"):
        c.add_argument(n)
    a = p.parse_args()
    run(a) if a.what == "run" else compare(a)


if __name__ == "__main__":
    main()
