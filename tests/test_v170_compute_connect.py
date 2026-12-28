"""1.7.0 part A (RELEASE_v1.7.0_SPEC §2): connecting Google Colab and reading its status. A fake `colab` program stands in for
Google's: it logs every call, and holds a secret that must never leave it."""

import json
import os
import stat
import sys

import pytest

from steward import compute
from steward.cli import main
from steward.models import ColabSection

SECRET = "ya29.SECRET-token"
LINK = "https://accounts.google.com/o/oauth2/auth?client_id=SECRET-link"
USAGE = "Current balance: 198.72 compute units\nUsage rate: 1.32/hr\nActive assignments: 1"
SESSIONS = "[?] gpu-t4-s-abc123 | Hardware: T4 | Shape: Standard | Variant: GPU"
FAKE = """#!{python}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "stdin": sys.stdin.read()}}) + "\\n")
says = json.load(open(os.path.join(here, "says.json")))
code, out, err = says[[a for a in sys.argv[1:] if a in says][0]]
print(out)
print(err, file=sys.stderr)
sys.exit(code)
"""


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()

    def write(section='[compute.colab]\nupload = ["scripts/**"]\n'):
        (root / "steward.toml").write_text(f'[steward]\nschema = "steward.toml/0.2"\nrepo_id = "5b1f6f0e-6a55-4c1e-9d0a-2f6f3f1f7a10"\nproject = "demo"\n\n{section}')
        return root

    write()
    monkeypatch.chdir(root)
    return write


@pytest.fixture
def colab(tmp_path, monkeypatch, project):
    """Put a fake program on PATH; returns `says(...)`, which sets its answers, and the log of its calls."""
    folder = tmp_path / "bin"
    folder.mkdir()
    program = folder / "colab"
    program.write_text(FAKE.format(python=sys.executable))
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

    def says(version=(0, "Version: 0.8.1", ""), usage=(0, USAGE, ""), sessions=(0, SESSIONS, "")):
        (folder / "says.json").write_text(json.dumps({"version": version, "usage": usage, "sessions": sessions}))

    monkeypatch.setattr(compute, "_online", lambda: True)
    says()
    says.calls = lambda: [json.loads(x) for x in (folder / "calls.jsonl").read_text().splitlines()] if (folder / "calls.jsonl").exists() else []
    return says


def status(capsys):
    code = main(["compute", "status", "--format", "json"])
    return code, json.loads(capsys.readouterr().out)


def test_status_gives_the_balance_the_rate_and_every_machine(colab, capsys):
    code, doc = status(capsys)
    assert code == 0 and doc["schema"] == "steward.compute_status/0.1"
    assert (doc["balance"], doc["rate_per_hour"], doc["problem"], doc["next"]) == (198.72, 1.32, None, None)
    assert doc["machines"] == [{"id": "gpu-t4-s-abc123", "name": None, "hardware": "T4", "shape": "Standard"}]
    assert main(["compute", "status"]) == 0
    text = capsys.readouterr().out
    assert "198.72" in text and "T4" in text and "gpu-t4-s-abc123" in text


def test_cpu_machines_are_read_as_google_names_them(colab, capsys):
    colab(usage=(0, USAGE.replace("assignments: 1", "assignments: 2"), ""),
          sessions=(0, "[?] m-s-1 | Hardware: CPU | Shape: Standard | Variant: DEFAULT\n[night run] m-hm-2 | Hardware: CPU | Shape: High-RAM | Variant: DEFAULT", ""))
    machines = status(capsys)[1]["machines"]
    assert [(m["name"], m["hardware"], m["shape"]) for m in machines] == [(None, "CPU", "Standard"), ("night run", "CPU", "High-RAM")]


def test_no_machine_is_an_empty_list(colab, capsys):
    colab(usage=(0, USAGE.replace("assignments: 1", "assignments: 0").replace("1.32", "0.00"), ""),
          sessions=(0, "[colab] No active sessions found on server.", ""))
    assert status(capsys)[1]["machines"] == []


@pytest.mark.parametrize("sessions", [
    (0, "[colab] No active sessions found on server.", ""),  # what the program says when it could not ask
    (0, "a new format", ""), (1, "", "Traceback"), (0, SESSIONS + "\n" + SESSIONS.replace("abc123", "def456"), "")])
def test_a_machine_count_that_does_not_agree_is_unknown_and_never_none(colab, capsys, sessions):
    colab(sessions=sessions)
    code, doc = status(capsys)
    assert code == 3 and doc["machines"] is None and doc["problem"] == "machines" and doc["balance"] == 198.72


SIGNED_OUT = (1, "", f"To authorize colab-cli, visit this URL in any browser:\n\n  {LINK}\n\nEnter the authorization code: {SECRET}\nEOFError")


@pytest.mark.parametrize("says, problem, step", [
    ({"version": (0, "Version: 0.9.0", "")}, "version", "0.8.1"),
    ({"version": (0, "Version: 1.0.0", "")}, "version", "0.8.1"),
    ({"version": (2, "", "unknown command")}, "unreadable", "another program"),
    ({"usage": SIGNED_OUT}, "sign_in", "steward compute setup colab"),
    ({"usage": (1, "", "open Colab in a browser to accept the Colab Terms of Service. Otherwise, wait")}, "terms", compute.SITE),
    ({"usage": (1, "", f"Warning: failed to fetch compute-unit info: {SECRET}")}, "no_answer", "connection"),
    ({"usage": (1, "", "Warning: Could not read the OAuth token from the OS keyring (locked).\n" + SIGNED_OUT[2])}, "no_answer", "colab usage"),
    ({"usage": (0, "Balance: plenty", "")}, "no_answer", "connection"),
])
def test_each_problem_gives_one_clear_next_step(colab, capsys, says, problem, step):
    colab(**says)
    code, doc = status(capsys)
    assert code == 3 and doc["problem"] == problem and step in doc["next"] and doc["machines"] is None
    assert main(["compute", "status"]) == 3
    assert capsys.readouterr().out.count("Next: ") == 1


def test_a_missing_program_names_the_install_command_and_installs_nothing(project, monkeypatch, capsys):
    monkeypatch.setattr(compute, "find", lambda: None)
    monkeypatch.setattr(compute.subprocess, "run", lambda *a, **k: pytest.fail("ran a program"))
    code, doc = status(capsys)
    assert code == 3 and doc["problem"] == "missing" and compute.INSTALL in doc["next"]


def test_a_program_that_hangs_is_no_answer(colab, monkeypatch, capsys):
    real = compute._ask
    monkeypatch.setattr(compute, "_ask", lambda p, *a: real(p, *a) if a == ("version",) else (None, ""))
    assert status(capsys)[1]["problem"] == "no_answer"


def test_offline_is_not_taken_for_signed_out(colab, monkeypatch, capsys):
    """The program asks for a new sign-in when it cannot refresh its hourly token, also when only the network is gone."""
    colab(usage=SIGNED_OUT)
    monkeypatch.setattr(compute, "_online", lambda: False)
    doc = status(capsys)[1]
    assert doc["problem"] == "no_answer" and doc["signed_in"] is None and "connection" in doc["next"]


@pytest.mark.parametrize("argv", [["compute", "status"], ["compute", "status", "--format", "json"], ["compute", "setup", "colab"]])
@pytest.mark.parametrize("answers", [{"usage": SIGNED_OUT, "sessions": SIGNED_OUT}, {"usage": (0, USAGE + "\n" + SECRET, LINK)},
                                     {"version": (0, f"Version: {SECRET}", LINK)}])
def test_nothing_the_program_says_beyond_the_known_fields_is_shown_or_kept(colab, project, capsys, answers, argv):
    colab(**answers)
    main(argv)
    shown = capsys.readouterr()
    assert "SECRET" not in shown.out + shown.err
    root = project()
    assert not [p for p in root.rglob("*") if p.is_file() and "SECRET" in p.read_text(errors="replace")]


def test_only_reading_commands_run_with_closed_input_and_our_own_session_file(colab, project, capsys):
    main(["compute", "status"])
    main(["compute", "setup", "colab"])
    calls = colab.calls()
    assert {c["argv"][-1] for c in calls} == {"version", "usage", "sessions"} and all(c["stdin"] == "" for c in calls)
    listing = [c["argv"] for c in calls if c["argv"][-1] == "sessions"]
    assert all(a[0] == "--config" and a[1].startswith(str(project().resolve())) for a in listing)


def test_off_until_the_project_turns_it_on(colab, project, capsys):
    project("")
    code, doc = status(capsys)
    assert code == 0 and doc["problem"] == "off" and doc["enabled"] is False and not colab.calls()


def test_setup_lists_the_steps_and_says_what_google_asks_for_before_the_sign_in(colab, project, capsys):
    before = project("").joinpath("steward.toml").read_bytes()
    colab(usage=SIGNED_OUT)
    assert main(["compute", "setup", "colab"]) == 2
    text = capsys.readouterr().out
    assert "[x] the colab program 0.8.1" in text and "[ ] signed in" in text and "[ ] turned on" in text
    assert text.index("Google Cloud data") < text.index("in your terminal: colab usage") and "Google Cloud data" in text and "Drive" in text and "never reads or keeps" in text and "[compute.colab]" in text
    colab()
    project()
    assert main(["compute", "setup", "colab"]) == 0
    text = capsys.readouterr().out
    assert "Everything that can be checked" in text and "[?] Colab's terms accepted" in text
    project("")
    assert main(["compute", "setup", "colab"]) == 2
    assert (project("") / "steward.toml").read_bytes() == before


def test_the_settings_start_closed_and_stay_inside_the_repository():
    assert ColabSection().upload == [] and ColabSection().accelerators == ["cpu", "T4"]
    for bad in ("/etc/**", "~/x", "../other/**", "a/../../b", "a\\..\\b", "C:/x", " "):
        with pytest.raises(ValueError):
            ColabSection(upload=[bad])
    for bad in ({"accelerators": []}, {"accelerators": ["H100"]}, {"accelerators": ["A100"]}, {"max_hours": 0}, {"max_hours": 25}):
        with pytest.raises(ValueError):
            ColabSection(**bad)
