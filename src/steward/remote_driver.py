"""Runs on the rented machine, not here: sets it up, fetches inputs, runs the job, and leaves a receipt (1.7.0, part B).

    driver.py work LIFE JOB       the job, stopped after JOB seconds
    driver.py release LIFE JOB    waits LIFE seconds, then asks Colab to release the machine from inside

It needs only Python's own library and keeps working when nobody is connected. The second role is a process of its own, so that a full
disk, a stuck step or a crash of the first does not keep the machine."""

import collections
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.request

HOME = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HOME, "work")
LOG = os.path.join(HOME, "job.log")
KEEP_LOG = 5_000_000
KEEP_TAIL = 200_000  # of the log, with each copy of the kept files
START = time.time()
FLAGS = []
KEPT = {}  # the newest archive of kept files, as the status names it
STAGED = {}  # kept file -> what it looked like when it was copied, and the copy
LEFT = {}  # kept file -> what it looked like when it was too large
NEW = []  # something was copied and is not in an archive yet


class Stage(Exception):
    def __init__(self, stage, why):
        super().__init__(why)
        self.stage, self.why = stage, why


def put(name, **kw):
    path = os.path.join(HOME, name)
    with open(path + ".tmp", "w") as f:
        json.dump(kw, f)
    os.replace(path + ".tmp", path)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def end(which):
    """When to stop: 1 the machine, 2 the job. The other side can shorten it with ends.txt (seconds from when that file arrived)."""
    first = START + float(sys.argv[1 + which])
    try:
        path = os.path.join(HOME, "ends.txt")
        with open(path) as f:
            return min(first, os.path.getmtime(path) + float(f.read().split()[which - 1]))
    except (OSError, ValueError, IndexError):
        return first


def watcher():
    """The rules that look for repeated failures, restarts and slower steps. The job never depends on them."""
    try:
        from log_watch import LogWatch

        return LogWatch()
    except Exception:
        return None


def look(watch, at):
    if watch is None:
        return at
    try:
        with open(LOG, "rb") as f:
            f.seek(at)
            chunk = f.read(1 << 20)
        watch.feed(chunk)
        FLAGS[:] = watch.flags
        return at + len(chunk)
    except Exception:
        return at + (1 << 20)


def status(phase):
    put("status.json", phase=phase, elapsed_s=round(time.time() - START), flags=FLAGS, log_bytes=os.path.getsize(LOG) if os.path.exists(LOG) else 0,
        **({"kept": KEPT} if KEPT else {}))


def inside(rel):
    path = os.path.join(WORK, rel)
    return path if os.path.isfile(path) and os.path.realpath(path).startswith(os.path.realpath(WORK) + os.sep) else None


def tail(to, most):
    """The end of the log, as a file of its own. How large the whole log is, and how much of it is there."""
    size = os.path.getsize(LOG) if os.path.exists(LOG) else 0
    with open(to, "wb") as out:
        if size:
            with open(LOG, "rb") as f:
                f.seek(max(0, size - most))
                out.write(f.read(most))
    return size, min(size, most)


def copy(rel, n, most):
    """Copy one kept file when it is new. A file that changes under the copy is tried again, and then left for the next time."""
    place = os.path.join(HOME, "keep")
    os.makedirs(place, exist_ok=True)
    for _ in range(3):
        path = inside(rel)
        if path is None:
            return
        s = os.stat(path)
        seen = (s.st_ino, s.st_mtime_ns, s.st_size)
        if seen in (LEFT.get(rel), STAGED.get(rel, (None,))[0]):
            return
        if s.st_size > most:
            LEFT[rel] = seen
            return
        new, mine, left = os.path.join(place, "%d.new" % n), os.path.join(place, str(n)), s.st_size + 1
        with open(path, "rb") as f, open(new, "wb") as out:
            while left and (block := f.read(min(left, 1 << 20))):  # never more than it had: it may grow as fast as it is read
                out.write(block)
                left -= len(block)
        s = os.stat(path)
        if seen == (s.st_ino, s.st_mtime_ns, s.st_size) and left == 1:
            os.replace(new, mine)
            STAGED[rel] = (seen, mine)
            LEFT.pop(rel, None)
            NEW[:] = [True]
            return


def keep(spec):
    """Copies of the kept files, for the other side to fetch while the job works. Nothing that goes wrong here touches the job."""
    try:
        for n, rel in enumerate(spec["keep"]):
            copy(rel, n, spec["keep_bytes"])
        sizes = {rel: os.path.getsize(mine) for rel, (_, mine) in STAGED.items()}
        while sum(sizes.values()) > spec["keep_bytes"]:  # the largest stays out, the others go
            rel = max(sizes, key=sizes.get)
            LEFT[rel] = STAGED.pop(rel)[0]
            del sizes[rel]
        if NEW and STAGED:
            n = KEPT.get("n", 0) + 1
            pack = os.path.join(HOME, "kept-%d.tgz" % (n % 2))  # the one before may be on its way to the other side: it stays as it is
            tail(os.path.join(HOME, "tail.txt"), KEEP_TAIL)
            with tarfile.open(pack, "w:gz") as t:
                t.add(os.path.join(HOME, "tail.txt"), "log.txt")
                for rel, (_, mine) in STAGED.items():
                    t.add(mine, "out/" + rel)
            KEPT.update(n=n, sha256=sha(pack), at=round(time.time() - START))
            NEW.clear()  # only now: what was not packed is packed the next time
        KEPT.pop("trouble", None)
        if LEFT:
            KEPT["trouble"] = "too large, at most %d MB together: %s" % (spec["keep_bytes"] // 10**6, ", ".join(sorted(LEFT)))
    except Exception as e:  # noqa: BLE001
        KEPT["trouble"] = "they could not be copied on the machine (%s)" % type(e).__name__


def run(cmd, cwd, phase, env=None, keeper=None, every=0):
    """The exit code, or None when the time was over and the whole group was stopped."""
    with open(LOG, "ab") as log:
        at, watch = os.path.getsize(LOG), watcher() if phase == "job" else None
        p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, env=env)
        said, last = 0, time.time()
        while p.poll() is None:
            if time.time() > end(2):
                for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 10)):
                    try:
                        os.killpg(p.pid, sig)
                        p.wait(wait)
                    except (ProcessLookupError, subprocess.TimeoutExpired):
                        pass
                return None
            at = look(watch, at)
            if keeper and time.time() - last > every:
                keeper()
                last = time.time()
            if time.time() - said > 10:
                status(phase)
                said = time.time()
            time.sleep(0.2)
        while at < os.path.getsize(LOG) and watch:
            at = look(watch, at)
        if watch:
            FLAGS[:] = watch.flags + watch.ended(p.returncode)
        return p.returncode


def packages():
    r = subprocess.run([sys.executable, "-m", "pip", "list", "--format=freeze", "--disable-pip-version-check"], capture_output=True, text=True, timeout=120)
    return sorted(r.stdout.split())


def machine():
    facts = {"python": sys.version.split()[0], "cores": os.cpu_count(), "ram_mb": None, "gpu": None}
    try:
        facts["ram_mb"] = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") >> 20
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"], capture_output=True, text=True, timeout=30)
        facts["gpu"] = r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return facts


def fetch(item):
    status("inputs")
    path, h, size = os.path.join(WORK, item["path"]), hashlib.sha256(), 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with urllib.request.urlopen(item["url"], timeout=60) as r, open(path, "wb") as f:
            for block in iter(lambda: r.read(1 << 20), b""):
                if time.time() > end(2):
                    raise Stage("deadline", "the approved time was over while fetching inputs")
                f.write(block)
                h.update(block)
                size += len(block)
    except (OSError, ValueError) as e:
        raise Stage("input", "%s could not be fetched (%s)" % (item["path"], type(e).__name__))
    kind, _, want = item["expect"].partition(":")
    if want != (h.hexdigest() if kind == "sha256" else str(size)):
        raise Stage("input", "%s is not the expected file (its %s differs)" % (item["path"], kind))
    return h.hexdigest()


def work(spec, receipt):
    if any(os.path.exists(os.path.join(WORK, i["path"])) for i in spec["fetch"]):
        raise Stage("input", "a fetched input would replace an uploaded file")
    for rel, want in spec["files"].items():
        if sha(os.path.join(WORK, rel)) != want:
            raise Stage("input", "%s changed on its way" % rel)
    status("setup")
    before = packages() if spec["requirements"] else None
    steps = []
    if spec["apt"]:
        steps += [["apt-get", "update", "-qq"], ["apt-get", "install", "-y", "-qq", *spec["apt"]]]
    if spec["requirements"]:
        steps.append([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", spec["requirements"]])
    for step in steps:
        code = run(step, WORK, "setup")
        if code is None:
            raise Stage("deadline", "the approved time was over during set-up")
        if code:
            raise Stage("setup", "%s ended with exit code %d" % (" ".join(step[:4]), code))
    now = packages()
    receipt.update(machine=machine(), packages_sha256=hashlib.sha256("\n".join(now).encode()).hexdigest(), installed=sorted(set(now) - set(before or now)))
    receipt["fetched"] = {i["path"]: fetch(i) for i in spec["fetch"]}
    receipt["setup_s"] = round(time.time() - START, 1)
    for rel in [*spec["outputs"], *spec["keep"]]:
        os.makedirs(os.path.dirname(os.path.join(WORK, rel)), exist_ok=True)
    began = time.time()
    try:
        code = run(spec["command"], os.path.join(WORK, spec["cwd"]), "job", {**os.environ, "PYTHONUNBUFFERED": "1"},
                   (lambda: keep(spec)) if spec["keep"] else None, spec["keep_s"])
    except OSError as e:
        raise Stage("job", "the command could not start (%s)" % type(e).__name__)
    finally:
        receipt["job_s"] = round(time.time() - began, 1)
        receipt["flags"] = FLAGS
        if spec["keep"]:  # however it ended: also when its time was over
            keep(spec)
    try:
        import resource

        receipt["peak_mb"] = round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / (1 << 20 if sys.platform == "darwin" else 1 << 10), 1)
    except ImportError:
        pass
    if code is None:
        raise Stage("deadline", "the approved time was over")
    receipt["exit"] = code


def pack(spec, receipt):
    """The declared outputs and the end of the log in one file: the contents service may rewrite a text file, never an archive."""
    kept = os.path.join(HOME, "log.txt")
    size, there = tail(kept, KEEP_LOG)
    receipt["log"] = {"bytes": size, "kept": there}
    found = {rel: inside(rel) for rel in spec["outputs"]}
    receipt["outputs"] = {rel: sha(p) if p else None for rel, p in found.items()}

    def write(files):
        with tarfile.open(os.path.join(HOME, "results.tgz"), "w:gz") as t:
            t.add(kept, "log.txt")
            for rel, p in files.items():
                if p:
                    t.add(os.path.realpath(p), "out/" + rel)
        return os.path.getsize(os.path.join(HOME, "results.tgz"))
    plain = sum(os.path.getsize(p) for p in found.values() if p)
    total = write(found) if plain <= spec["max_unpacked"] else plain
    if total > spec["max_bytes"] or plain > spec["max_unpacked"]:
        receipt["too_large_mb"] = round(total / 1e6, 1)
        write({})
    receipt["results_sha256"] = sha(os.path.join(HOME, "results.tgz"))


def main():
    with open(os.path.join(HOME, "spec.json")) as f:
        spec = json.load(f)
    receipt = collections.OrderedDict(run=spec["run"], stage="done", why=None, exit=None)
    for step in (work, pack):
        try:
            step(spec, receipt)
        except Stage as e:
            receipt.update(stage=e.stage, why=e.why)
        except Exception as e:  # noqa: BLE001 - whatever happens, the other side gets a receipt
            receipt.update(stage="driver", why="%s: %s" % (type(e).__name__, str(e)[:200]))
    try:
        put("receipt.json", **receipt)
    except OSError:  # a full disk: make room, and say so
        shutil.rmtree(WORK, ignore_errors=True)
        receipt.update(stage="driver", why="the disk of the machine was full")
        put("receipt.json", **receipt)
    status("done")


def release():
    while time.time() < end(1):
        time.sleep(min(5, max(0.05, end(1) - time.time())))
    while True:  # until the machine, and this process with it, is gone
        try:
            from google.colab import runtime

            runtime.unassign()
        except ImportError:
            return
        except BaseException as e:  # noqa: BLE001
            print("release:", type(e).__name__, flush=True)
        time.sleep(float(os.environ.get("STEWARD_RELEASE_PAUSE", "30")))


if __name__ == "__main__":
    release() if sys.argv[1] == "release" else main()
