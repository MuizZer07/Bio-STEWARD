"""Sprint 8 implementation regressions for performance, adoption and document quality."""
import json
import time
from pathlib import Path

import pytest

from steward import __version__, adoption, integrity, rules
from steward.engine import run_check
from steward.ledger import Ledger
from steward.models import StewardConfig
from conftest import append
from test_authorize import repo  # noqa: F401


def test_r37_hashes_each_sealed_file_once(example, monkeypatch):
    append(example, "steward.toml", "\n[integrity]\n[run]\n")
    config = StewardConfig.model_validate(__import__("tomllib").loads((example / "steward.toml").read_text()))
    dataset = type("Dataset", (), {"paths": ["sealed/*"]})()
    monkeypatch.setattr(integrity, "load_datasets", lambda *_: type("Datasets", (), {"datasets": {"test": dataset}})())
    integrity_file = example / config.integrity.ledger
    integrity_file.parent.mkdir(exist_ok=True, parents=True)
    Ledger(integrity_file, "integrity").append("seal", {"dataset": "test"})
    monkeypatch.setattr(integrity, "state", lambda *_: type("State", (), {"entries": [{"kind": "seal", "dataset": "test", "time": "2000"}]})())
    lists, hashes = [], []
    def synthetic_walk(_):
        lists.append(1)
        yield from (f"venv/untracked/{i}" for i in range(300_000))
        yield from (f"sealed/{i}" for i in range(1000))
    monkeypatch.setattr(integrity, "iter_repo_files", synthetic_walk)
    monkeypatch.setattr(integrity, "file_sha", lambda _, name: hashes.append(name) or name)
    ledger = Ledger(example / config.run.ledger, "runs")
    ledger.append("started", {"run": "synthetic", "inputs": {f"input/{i}": "different" for i in range(10_000)} | {"renamed": "sealed/2"}})
    start = time.monotonic()
    rep = run_check(example, areas=["integrity"], rule="R-37")
    elapsed = time.monotonic() - start
    assert lists == [1] and len(hashes) == 1000
    assert elapsed < 10
    result = next(r for r in rep["verdict"]["results"] if r["rule"] == "R-37")
    assert result["status"] == "FAIL" and len(result["details"]) == 1
    assert {r["rule"] for r in rep["verdict"]["results"]} == {"R-01", "R-37"}


def test_check_timeout_reports_incomplete(cli, example, monkeypatch):
    import os
    import subprocess
    import sys
    child_pid = example / "child-pid"

    def slow(ctx):
        subprocess.run([sys.executable, "-c", "import os,time,pathlib,sys; pathlib.Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(5)", str(child_pid)], check=True)
        return []
    monkeypatch.setitem(rules.RULE_FUNCS, "R-37", slow)
    before = time.monotonic()
    code, _, err = cli("check", "--repo", example, "--rule", "R-37", "--max-seconds", "0.2")
    assert code == 2 and "INCOMPLETE" in err and "R-37" in err
    assert time.monotonic() - before < 2
    assert child_pid.exists()
    with pytest.raises(ProcessLookupError):
        os.kill(int(child_pid.read_text()), 0)


def test_usage_status_tracks_evidence_and_window(example, cli):
    append(example, "steward.toml", "\n[run]\n")
    cfg = __import__("steward.models", fromlist=["load_config"]).load_config(example)
    ledger = Ledger(example / cfg.run.ledger, "runs", cfg.steward.repo_id)
    ledger.append("started", {"run": "research-run", "tool_version": __version__})
    ledger.append("outcome", {"run": "research-run", "status": "failed", "exit_code": 1})
    path = example / ".steward/adoption.jsonl"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"schema": "steward.adoption_declaration/0.1", "id": "private-id",
                                "toolkit_version": __version__, "capability": "run-recording",
                                "from": "2000-01-01", "to": "2100-01-01", "applicability": "applicable",
                                "runs": ["research-run"]}) + "\n")
    args = ("adoption", "status", "--repo", example, "--from", "2000-01-01", "--to", "2100-01-01", "--format", "json")
    code, out, err = cli(*args)
    assert code == 0, err
    assert json.loads(out)["items"][0]["state"] == "ACTIVE"
    code, out, err = cli(*args, "--share", "--capability", "run-recording")
    assert code == 0, err
    assert "private-id" not in out and "research-run" not in out and "development/" not in out
    assert set(json.loads(out)["items"][0]) == {"id", "state", "evidence_kind"}
    assert cli("adoption", "explain", "run-recording", "--format", "json")[0] == 0


def test_adoption_stays_offline_and_read_only(example, cli, monkeypatch):
    from steward import exchange
    monkeypatch.setattr(exchange, "discover_peers", lambda *_: pytest.fail("peer discovery"))
    before = set(example.rglob("*"))
    code, out, _ = cli("adoption", "status", "--repo", example, "--from", "2000-01-01", "--to", "2100-01-01", "--format", "json")
    assert code == 0 and json.loads(out)["items"][0]["state"] == "UNKNOWN"
    assert before == set(example.rglob("*"))
    with pytest.raises(ValueError):
        adoption.safe_read(example, "../secret")


def test_figure_document_defaults_and_draft_checks(example, cli):
    from steward import paper_quality as q
    path = example / "draft.tex"
    path.write_text(r"""\section{Status}
Draft 0.1 2026-01-01.
\section{Roadmap}
\item A task
\begin{figure}[h]
\caption{A caption with enough words for repeating the important message in the text}
\label{fig:one}
\end{figure}
Figure \ref{fig:one} A caption with enough words for repeating the important message in the text.
\cite{missing}
\bibitem{unused} Unused source.
We would run a test.
""")
    append(example, "steward.toml", '\n[paper.figures]\nmax_repeat_words = 8\n[paper.research_draft]\npath = "draft.tex"\nsections = ["Status", "Roadmap", "Evaluation"]\nresults = []\n')
    results = run_check(example, areas=["paper"])["verdict"]["results"]
    r95 = next(r for r in results if r["rule"] == "R-95")
    r96 = next(r for r in results if r["rule"] == "R-96")
    assert r95["status"] == "FAIL" and {"R-95.float", "R-95.repeat"} <= {d["code"] for d in r95["details"]}
    assert r96["status"] == "FAIL" and {"R-96.sections", "R-96.status", "R-96.citation", "R-96.proposal"} <= {d["code"] for d in r96["details"]}
    assert q.draft_version("Draft 0.2") > q.draft_version("Draft 0.1")


def test_installed_registry_matches_generated_inventory():
    from importlib.util import spec_from_file_location, module_from_spec
    path = Path(__file__).parents[1] / "tools/build_capabilities.py"
    spec = spec_from_file_location("build_capabilities", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert adoption.registry() == module.registry()


def test_release_clearance_signature_and_replay(cli, repo, tmp_path, monkeypatch):
    import argparse
    import shlex
    from types import SimpleNamespace
    from steward import authorize
    from steward.cli_research import _confirm_release
    from steward.models import load_config
    from steward.publish import PublishError
    from test_authorize import keygen, sh

    # test-only seam: the owner configuration directory is the fixture's pin directory, never the real account's
    monkeypatch.setattr(authorize, "owner_config_dir", lambda: tmp_path / "config-home")
    cfg = load_config(repo)
    args = argparse.Namespace(release_command="publish", authorization=None)
    pub = SimpleNamespace(remote="disposable.git", branch="main")
    sha = sh(repo, "git", "rev-parse", "HEAD").strip()
    with pytest.raises(PublishError, match="release authorization refused") as refusal:
        _confirm_release(repo, cfg, args, "sha256:" + "a" * 64, pub, "v1.3.0", source_commit=sha)
    command = shlex.split(str(refusal.value).splitlines()[-1])
    flags = dict(zip(command[4::2], command[5::2]))
    nonce, _ = authorize.prepare(repo, cfg, command[3], flags["--object"], flags["--scope"], "none", flags["--expires"], "")
    # The attacker cannot replace the pinned signer via environment inputs.
    agent_pub = keygen(tmp_path / "agent")
    monkeypatch.setenv("STEWARD_TRUST_BASELINE", sha)
    monkeypatch.setenv("STEWARD_TRUST_SIGNERS", "agent@example.org " + agent_pub)
    args.authorization = "steward/auth/" + nonce
    sh(repo, "git", "-c", f"user.signingkey={tmp_path / 'agent'}", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")
    with pytest.raises(PublishError, match="signature"):
        _confirm_release(repo, cfg, args, "sha256:" + "a" * 64, pub, "v1.3.0", source_commit=sha)
    sh(repo, "git", "tag", "-d", args.authorization)
    sh(repo, "git", "tag", "-s", args.authorization, "-F", f".steward/pending/{nonce}.txt")
    with pytest.raises(PublishError, match="object changed"):
        _confirm_release(repo, cfg, args, "sha256:" + "a" * 64, pub, "v1.3.0", source_commit="f" * 40)
    _confirm_release(repo, cfg, args, "sha256:" + "a" * 64, pub, "v1.3.0", source_commit=sha)
    with pytest.raises(PublishError, match="already used"):
        _confirm_release(repo, cfg, args, "sha256:" + "a" * 64, pub, "v1.3.0", source_commit=sha)


def test_vector_figure_font_and_empty_space(tmp_path):
    import shutil
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    from steward.paper_quality import figure_pdf
    from steward.models import FigureQualitySection

    def make_pdf(path, size):
        writer = PdfWriter()
        page = writer.add_blank_page(width=345, height=345)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                                NameObject("/Subtype"): NameObject("/Type1"),
                                                NameObject("/BaseFont"): NameObject("/Helvetica")})})})
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 {size} Tf 1 0 0 1 50 100 Tm (A) Tj ET\n".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
        writer.write(path)

    path = tmp_path / "figure.pdf"
    make_pdf(path, 5)
    rows, panels = figure_pdf(path, path.name, FigureQualitySection())
    assert any(r["code"] == "R-95.font" and r["status"] == "FAIL" for r in rows), rows
    if shutil.which("pdftoppm"):
        pytest.importorskip("PIL")
        assert any(r["code"] == "R-95.empty" and r["status"] == "INCOMPLETE" for r in rows), rows
    make_pdf(path, 12)
    rows, panels = figure_pdf(path, path.name, FigureQualitySection(max_empty=1))
    assert not any(r["status"] in ("FAIL", "INCOMPLETE") for r in rows), rows


def test_research_draft_template_passes_after_filling_status(example):
    from steward.models import DRAFT_SECTIONS
    from steward.resources import template
    path = example / "draft.tex"
    path.write_text(template("research-draft.tex").replace("YYYY-MM-DD", "2026-12-17").replace("[describe the recorded research]", "recorded synthetic study"))
    append(example, "steward.toml", '\n[paper.research_draft]\npath = "draft.tex"\nresults = []\n')
    report = run_check(example, areas=["paper"], rule="R-96")
    row = next(r for r in report["verdict"]["results"] if r["rule"] == "R-96")
    assert row["status"] == "PASS", row
    assert all(section in path.read_text() for section in DRAFT_SECTIONS)


def test_timeout_config_and_versioned_error(cli, example, monkeypatch):
    append(example, "steward.toml", "\n[check]\nmax_seconds = 0.1\n")
    monkeypatch.setitem(rules.RULE_FUNCS, "R-37", lambda _: time.sleep(5))
    code, out, err = cli("check", "--repo", example, "--rule", "R-37", "--format", "json")
    assert code == 2, (out, err)
    doc = json.loads(out)
    assert doc["schema"] == "steward.error/0.1" and "INCOMPLETE" in doc["message"] and "R-37" in doc["message"]


def test_multiplanel_caption_and_fixed_version(example):
    from pypdf import PdfWriter
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    from steward.models import FigureQualitySection
    from steward.paper_quality import document
    from steward.rules import Ctx, r01

    writer = PdfWriter()
    page = writer.add_blank_page(width=345, height=345)
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({
        NameObject("/F1"): DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                            NameObject("/Subtype"): NameObject("/Type1"),
                                            NameObject("/BaseFont"): NameObject("/Helvetica")})})})
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 1 0 0 1 50 100 Tm (A) Tj ET\nBT /F1 12 Tf 1 0 0 1 100 200 Tm (B) Tj ET\n"
                     b"BT /F1 12 Tf 1 0 0 1 200 300 Tm (C) Tj ET\n")
    page[NameObject("/Contents")] = writer._add_object(content)
    writer.write(example / "panels.pdf")
    main = example / "figures.tex"
    bad = r"\begin{figure}\includegraphics{panels.pdf}\caption{(A) and (B) describe the first panels with enough words for the caption minimum.}\end{figure}"
    main.write_text(bad)
    ctx = Ctx(example)
    r01(ctx)
    settings = FigureQualitySection(max_empty=1)
    rows = document(ctx, "figures.tex", settings)
    assert any(r["code"] == "R-95.caption" and "missing panels ['C']" in r["message"] for r in rows), rows
    main.write_text(bad.replace("minimum.", "minimum. Panel C describes the second measurement."))
    fresh = Ctx(example)
    r01(fresh)
    fixed = document(fresh, "figures.tex", settings)
    assert not any(r["status"] in ("FAIL", "INCOMPLETE") for r in fixed), fixed
