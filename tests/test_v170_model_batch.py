"""1.7.0 (RELEASE_v1.7.0_SPEC §5): the recipe for a batch with a larger model, against a stand-in for Ollama. No model, no network."""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

FILE = Path(__file__).resolve().parents[1] / "docs/guides/files/model_batch.py"
D1, D2 = "a" * 64, "b" * 64


@pytest.fixture
def batch(monkeypatch):
    spec = importlib.util.spec_from_file_location("model_batch", FILE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    asked = []

    class Ollama(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, doc):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(doc).encode())

        def do_GET(self):
            self.reply({"version": "0.40"} if "version" in self.path else {"models": [{"name": "small", "digest": D1}, {"name": "large", "digest": "sha256:" + D2}]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            asked.append(body["prompt"])
            if len(asked) == m.die_after:
                self.connection.close()
                return
            self.reply({"response": "Yes." if body["model"] == "large" or body["prompt"] == "p1" else "no", "done_reason": "stop"})
    server = HTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(m, "URL", f"http://127.0.0.1:{server.server_port}")
    m.asked, m.die_after = asked, None

    def go(*argv):
        monkeypatch.setattr("sys.argv", ["model_batch.py", *map(str, argv)])
        m.main()
    m.go = go
    yield m
    server.shutdown()


@pytest.fixture
def prompts(tmp_path):
    p = tmp_path / "p.jsonl"
    p.write_text("".join(json.dumps({"id": str(n), "prompt": f"p{n}", "expect": "yes"}) + "\n" for n in range(1, 5)))
    return p


def test_a_stopped_batch_goes_on_without_asking_twice(batch, prompts, tmp_path):
    out = tmp_path / "a.jsonl"
    batch.die_after = 3
    with pytest.raises(Exception):
        batch.go("run", prompts, out, "--model", "large", "--digest", D2)
    out.write_bytes(out.read_bytes() + b'{"id": "3", "answ')  # cut off while it was written
    batch.die_after = None
    batch.asked.clear()
    batch.go("run", prompts, out, "--model", "large", "--digest", "sha256:" + D2)
    assert batch.asked == ["p3", "p4"] and [json.loads(x)["id"] for x in out.read_text().splitlines()] == ["1", "2", "3", "4"]
    batch.asked.clear()
    batch.go("run", prompts, out, "--model", "large", "--digest", D2)
    assert batch.asked == []


def test_another_digest_model_or_prompt_is_refused(batch, prompts, tmp_path):
    out = tmp_path / "a.jsonl"
    with pytest.raises(SystemExit, match="nothing was asked"):
        batch.go("run", prompts, out, "--model", "large", "--digest", D1)
    assert batch.asked == [] and not out.exists()
    batch.go("run", prompts, out, "--model", "large", "--digest", D2)
    with pytest.raises(SystemExit, match="another model"):
        batch.go("run", prompts, out, "--model", "small", "--digest", D1)
    prompts.write_text(prompts.read_text().replace("p2", "other"))
    with pytest.raises(SystemExit, match="other prompts"):
        batch.go("run", prompts, out, "--model", "large", "--digest", D2)


def test_without_a_digest_the_one_found_is_recorded_and_kept(batch, prompts, tmp_path, monkeypatch):
    out = tmp_path / "a.jsonl"
    with pytest.raises(SystemExit, match="12 characters"):
        batch.go("run", prompts, out, "--model", "large", "--digest", "bbb")
    batch.die_after = 2
    with pytest.raises(Exception):
        batch.go("run", prompts, out, "--model", "large")
    batch.die_after = None
    assert json.loads(out.read_text().splitlines()[0])["digest"] == D2
    with monkeypatch.context() as m:  # the name stands for another file now
        m.setattr(batch, "digest_of", lambda model: D1)
        with pytest.raises(SystemExit, match="nothing was asked"):
            batch.go("run", prompts, out, "--model", "large")
    batch.go("run", prompts, out, "--model", "large", "--digest", D2[:12])
    assert len(out.read_text().splitlines()) == 4


def test_the_report_compares_and_does_not_overclaim(batch, prompts, tmp_path):
    a, b, report = tmp_path / "a.jsonl", tmp_path / "b.jsonl", tmp_path / "r.md"
    batch.go("run", prompts, a, "--model", "small", "--digest", D1)
    batch.go("run", prompts, b, "--model", "large", "--digest", D2)
    batch.go("compare", prompts, a, b, report)
    said = report.read_text()
    assert "| as expected | 1 of 4 | 4 of 4 |" in said and "Only the second was right: 3 (2, 3, 4)" in said and "too few to call one of them better" in said
    rows = [json.loads(x) for x in b.read_text().splitlines()]
    b.write_text("".join(json.dumps({**r, "digest": None}) + "\n" for r in rows))
    with pytest.raises(SystemExit, match="known digest"):
        batch.go("compare", prompts, a, b, report)
    b.write_text("".join(json.dumps(r) + "\n" for r in rows[:3]))
    with pytest.raises(SystemExit, match="missing"):
        batch.go("compare", prompts, a, b, report)
