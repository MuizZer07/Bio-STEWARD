"""A stand-in for Google's `colab` program: machines are folders, and what is uploaded really runs there. No network.

`says.json` beside it changes its answers: new = ok | refuse | terms | unclear | wrong | nothing-said | late; stop = ok | fails; upload = ok | fails |
changed; results = ok | changed; email = the account; late = answers until a machine that was asked for appears; slow = seconds that `new` takes; offline = how many of the next answers fail; lose = true: the machine is gone at the next look (a number: so many times)."""

import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = '''import io, os, urllib.request
def urlopen(url, timeout=None):
    path = os.path.join(%r, "web", url.rsplit("/", 1)[1])
    if not os.path.exists(path):
        raise OSError("404")
    return io.BytesIO(open(path, "rb").read())
urllib.request.urlopen = urlopen
'''


def load(name, default):
    try:
        with open(os.path.join(HERE, name)) as f:
            return json.load(f)
    except OSError:
        return default


def save(name, doc):
    with open(os.path.join(HERE, name), "w") as f:
        json.dump(doc, f)


def end(folder):
    import psutil

    for p in psutil.process_iter():
        try:
            if any(str(a).endswith("driver.py") for a in p.cmdline()) and p.cwd().startswith(os.path.realpath(folder)):
                for q in [*p.children(recursive=True), p]:
                    q.kill()
        except (psutil.Error, SystemError):  # macOS: a process that is just ending
            pass


def fail(text):
    print(text, file=sys.stderr)
    sys.exit(1)


def main():
    argv = sys.argv[1:]
    config = None
    if argv[0] == "--config":
        config, argv = argv[1], argv[2:]
    says, machines = load("says.json", {}), load("machines.json", {})
    with open(os.path.join(HERE, "calls.jsonl"), "a") as f:
        f.write(json.dumps(argv) + "\n")
    command = argv[0]
    if command == "version":
        return print("Version: 0.8.1")
    if says.get("offline", 0) > 0:
        save("says.json", {**says, "offline": says["offline"] - 1})
        fail("connection error")
    mine = json.load(open(config)) if config and os.path.exists(config) else {}

    def remember():
        with open(config, "w") as f:
            json.dump(mine, f)
    if says.get("lose") and machines:
        for m in machines.values():
            end(m["folder"])
        machines = {}
        save("machines.json", machines)
        if type(says["lose"]) is int:  # so many machines, then no more
            says = {**says, "lose": says["lose"] - 1}
            save("says.json", says)
    if says.get("late") and command == "sessions":
        left = says["late"] - 1
        save("says.json", {**says, "late": left})
        if not left:
            machines["m-late"] = {"hardware": "T4", "shape": "Standard", "folder": os.path.join(HERE, "m-late"), "rate": 1.32}
            save("machines.json", machines)
    if command == "whoami":
        if says.get("email") == "none":
            return print("Auth provider: oauth2\nEmail:         <unavailable: token has no userinfo.email scope>")
        return print(f"Auth provider: oauth2\nEmail:         {says.get('email', 'me@example.org')}\nAudience:      x")
    if command == "usage":
        rate = sum(m["rate"] for m in machines.values())
        return print(f"Current balance: {says.get('balance', 100):.2f} compute units\nUsage rate: {rate:.2f}/hr\nActive assignments: {len(machines)}")
    if command == "sessions":
        names = {i: n for n, i in mine.items()}
        for i, m in machines.items():
            print(f"[{names.get(i, '?')}] {i} | Hardware: {m['hardware']} | Shape: {m['shape']} | Variant: GPU")
        if not machines:
            print("[colab] No active sessions found on server.")
        return None
    name = argv[argv.index("-s") + 1]
    if command == "new":
        how = says.get("new", "ok")
        time.sleep(says.get("slow", 0))
        if how == "late503":
            save("says.json", {**says, "late": 5})
            fail("[colab] Backend returned HTTP 503 while allocating T4. Open Colab once in a browser to accept the Colab Terms of Service.")
        if how == "late":
            save("says.json", {**says, "late": 5})
            fail("[colab] Allocation request for T4 timed out. Run `colab sessions` to check if an assignment succeeded on the server")
        if how == "refuse":
            fail("[colab] Allocation refused")
        if how == "terms":
            fail("[colab] Backend returned HTTP 503 while allocating T4. If this is a newly entitled account, open Colab once in a browser to accept the "
                 "Colab Terms of Service. Otherwise, capacity may be temporarily unavailable")
        gpu = argv[argv.index("--gpu") + 1] if "--gpu" in argv else "CPU"
        ident = f"m-{len(load('all.json', [])) + 1}"
        save("all.json", [*load("all.json", []), ident])
        folder = os.path.join(HERE, ident)
        os.makedirs(folder)
        machines[ident] = {"hardware": "CPU" if how == "wrong" else gpu, "shape": "High-RAM" if "--high-mem" in argv else "Standard", "folder": folder,
                           "rate": says.get("rate", 1.32)}
        save("machines.json", machines)
        if how == "unclear":
            fail("read timed out")
        mine[name] = ident
        remember()
        return print("[colab] Session READY.") if how != "nothing-said" else fail("read timed out")
    ident = mine.get(name, name)
    if ident not in machines:
        fail(f"[colab] Session '{name}' not found.")
    folder = machines[ident]["folder"]
    if command == "stop":
        if says.get("stop") == "fails":
            fail("backend error")
        end(folder)
        machines.pop(ident)
        save("machines.json", machines)
        mine.pop(name, None)
        return remember()
    if command == "upload":
        if says.get("upload") == "fails":
            fail("[colab] Upload failed")
        to = os.path.join(folder, os.path.relpath(argv[4], "/content"))
        shutil.copyfile(argv[3], to)
        if says.get("upload") == "changed":
            with open(to, "ab") as f:
                f.write(b"x")
        return None
    if command == "download":
        source = os.path.join(folder, os.path.relpath(argv[3], "/content"))
        if not os.path.isfile(source):
            fail("[colab] Download failed: 404")
        shutil.copyfile(source, argv[4])
        if says.get("results") == "changed" and source.endswith("results.tgz"):
            with open(argv[4], "ab") as f:
                f.write(b"x")
        return None
    if command == "exec":
        site = os.path.join(HERE, "site")
        os.makedirs(site, exist_ok=True)
        with open(os.path.join(site, "sitecustomize.py"), "w") as f:
            f.write(WEB % HERE)
        r = subprocess.run([sys.executable, argv[argv.index("-f") + 1]], cwd=folder, env={**os.environ, "PYTHONPATH": site})
        sys.exit(r.returncode)
    fail(f"unknown command {command}")


main()
