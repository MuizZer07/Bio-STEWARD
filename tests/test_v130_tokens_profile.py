"""1.3 (T1, DESIGN_token_optimization_v1.3): `steward tokens profile`, where an agent's context went.

Small synthetic logs for all three agents (a Claude re-read and an edit, a Codex JavaScript exec record and a parsed
read, Gemini shell and web calls): the categories, re-reads, file ranking and command families; the totals equal
`tokens report`'s for the same logs; no content and no command line is printed; the JSON validates against its schema;
a field a log lacks is "not recorded"; the SVG has a title, a text alternative and no script."""

import json
import xml.etree.ElementTree as ET

import pytest

from steward.token_logs import command_family, read
from steward.tokens_profile import category
from test_interface_w02 import _valid
from test_tokens import jsonl

SECRET = "never-print-this-tool-output"
ARG = "never-print-this-argument"
T = "2026-11-25T12:{:02d}:00+00:00"


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "steward.toml").write_text("""[steward]
schema = "steward.toml/0.2"
repo_id = "123e4567-e89b-42d3-a456-426614174000"
project = "Profile fixture"
""")
    return tmp_path


def _text(lines: int) -> str:
    return "\n".join(f"{SECRET} {i}" for i in range(lines))


def claude_log(root):
    big = str(root / "src" / "big.py")
    rows = []
    minute = iter(range(60))

    def call(tool, data, output, *, usage=None, error=False):
        n = next(minute)
        message = {"id": f"m{n}", "model": "claude-test",
                   "content": [{"type": "tool_use", "id": f"t{n}", "name": tool, "input": data}]}
        if usage:
            message["usage"] = usage
        rows.append({"type": "assistant", "sessionId": "s-claude", "timestamp": T.format(n), "message": message})
        result = {"type": "tool_result", "tool_use_id": f"t{n}", "content": output}
        if error:
            result["is_error"] = True
        rows.append({"type": "user", "sessionId": "s-claude", "timestamp": T.format(n), "message": {
            "content": [result]}})

    usage = {"input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 50,
             "cache_creation_input_tokens": 5}
    call("Read", {"file_path": big}, _text(40), usage=usage)
    call("Read", {"file_path": big}, _text(40), usage=usage)  # a re-read, no edit between
    call("Bash", {"command": f"cd {root} && git diff --stat -- {ARG}"}, _text(5))
    call("Grep", {"pattern": ARG, "path": str(root)}, [{"type": "text", "text": _text(300)}])  # a wide search
    call("Edit", {"file_path": big, "old_string": ARG, "new_string": ARG}, "ok")
    call("Read", {"file_path": big}, _text(40))  # after the edit: not a re-read
    call("Read", {"file_path": "/elsewhere/outside.txt"}, _text(3))
    call("Bash", {"command": f"uv run pytest -q tests/{ARG}.py"}, _text(2))
    call("Bash", {"command": f"PYTHONPATH=src python -m pytest {ARG}"}, _text(2))
    return jsonl(root / "claude.jsonl", rows)


def codex_log(root):
    def usage(inp, cached, out):
        return {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out,
                "reasoning_output_tokens": 3, "total_tokens": inp + out}

    js = (f'const r = await tools.exec_command({{cmd: "rg -n {ARG} src", yield_time_ms: 1000}});\n'
          'await tools.exec_command({cmd: "git status"});')
    return jsonl(root / "codex.jsonl", [
        {"type": "session_meta", "payload": {"id": "s-codex"}},
        {"type": "turn_context", "payload": {"model": "codex-test"}},
        {"type": "event_msg", "timestamp": T.format(1), "payload": {"type": "token_count", "info": {
            "last_token_usage": usage(40, 10, 8), "total_token_usage": usage(40, 10, 8)}}},
        {"type": "response_item", "timestamp": T.format(2), "payload": {
            "type": "custom_tool_call", "call_id": "c1", "name": "exec", "input": js}},
        {"type": "response_item", "timestamp": T.format(2), "payload": {
            "type": "custom_tool_call_output", "call_id": "c1", "output": _text(250)}},
        {"type": "response_item", "timestamp": T.format(3), "payload": {
            "type": "function_call", "call_id": "c2", "name": "shell",
            "arguments": json.dumps({"command": ["bash", "-lc", "nl -ba src/big.py"]})}},
        {"type": "event_msg", "timestamp": T.format(3), "payload": {
            "type": "exec_command_end", "call_id": "c2", "command": ["bash", "-lc", "nl -ba src/big.py"],
            "parsed_cmd": [{"type": "read", "path": "src/big.py", "cmd": ARG}], "aggregated_output": _text(30)}},
        {"type": "response_item", "timestamp": T.format(4), "payload": {
            "type": "function_call_output", "call_id": "c3", "output": _text(4)}},  # what ran is not recorded
        {"type": "event_msg", "timestamp": T.format(5), "payload": {
            "type": "exec_command_end", "call_id": "c4", "command": f"ls -la {ARG}",
            "parsed_cmd": [{"type": "list_files", "cmd": ARG}], "aggregated_output": _text(6)}},
        {"type": "response_item", "timestamp": T.format(6), "payload": {
            "type": "custom_tool_call", "call_id": "c5", "name": "apply_patch",
            "input": f"*** Begin Patch\n*** Update File: src/big.py\n+{ARG}\n*** End Patch\n"}},
        {"type": "response_item", "timestamp": T.format(6), "payload": {
            "type": "custom_tool_call_output", "call_id": "c5", "output": "Done"}},
    ])


def gemini_log(root):
    message = {"id": "g1", "type": "gemini", "model": "gemini-test", "timestamp": T.format(7), "content": SECRET,
               "tokens": {"input": 22, "cached": 5, "output": 8, "thoughts": 3, "tool": 2, "total": 35},
               "toolCalls": [
                   {"id": "g-1", "name": "run_shell_command", "args": {"command": f"npm test -- {ARG}"},
                    "timestamp": T.format(7), "result": _text(8)},
                   {"id": "g-2", "name": "read_file", "args": {"file_path": "docs/guide.md"},
                    "timestamp": T.format(8), "result": [{"functionResponse": {"response": {"output": _text(12)}}}]},
                   {"id": "g-3", "name": "google_web_search", "args": {"query": ARG},
                    "timestamp": T.format(9), "result": _text(3)}]}
    path = root / "gemini.json"
    path.write_text(json.dumps({"sessionId": "s-gemini", "messages": [message]}))
    return path


def logs(root):
    return ["--claude", str(claude_log(root)), "--codex", str(codex_log(root)), "--gemini", str(gemini_log(root))]


def _profile(cli, root, *extra):
    code, out, err = cli("tokens", "profile", "--repo", root, "--format", "json", *logs(root), *extra)
    assert code == 0 and not err, err
    return _valid(json.loads(out)), out


# ---------------------------------------------------------------- the mapping, one function, unit-tested
@pytest.mark.parametrize(("command", "family"), [
    ("git diff --stat -- secret", "git diff"),
    ("cd /some/where && git log -5", "git log"),
    ("grep -rn pattern src", "grep"),
    ("rg -n 'a b' src", "rg"),
    ("uv run pytest -q tests/x.py", "uv run pytest"),
    ("uv run --extra dev pytest", "uv run"),
    ("PYTHONPATH=src python3 -m pytest -q", "python3 -m pytest"),
    (".venv/bin/python script.py", "python"),
    ("steward check --summary", "steward check"),
    ("npm test -- --watch", "npm test"),
    ("npx tsc --noEmit", "npx tsc"),
    ("sed -n '1,200p' README.md", "sed"),
    (["bash", "-lc", "cat src/x.py"], "cat"),
    (["git", "show", "HEAD"], "git show"),
    ("git -C repo status", "git"),
    ("", None),
    (None, None),
    ("echo 'unclosed", "echo"),
    ("cd editors/vscode\nsed -n '1,9p' src/a.ts\nrg -n x src", "sed"),       # Codex: a bare cd line, then the work
    (["/bin/zsh", "-lc", "cd sub\n\ngit diff --stat"], "git diff"),
    ("cd sub", "cd"),                                                     # nothing after it
    ("cd a\ncd b", "cd"),
])
def test_command_family_keeps_only_the_family(command, family):
    assert command_family(command) == family


@pytest.mark.parametrize(("tool", "command", "parsed", "expected"), [
    ("Read", None, None, "reading"), ("read_file", None, None, "reading"),
    ("Bash", "cat", None, "reading"), ("Bash", "sed", None, "reading"), ("exec_command", "nl", "read", "reading"),
    ("Grep", None, None, "searching"), ("Glob", None, None, "searching"),
    ("search_file_content", None, None, "searching"), ("Bash", "rg", None, "searching"),
    ("Bash", "find", None, "searching"), ("exec_command", None, "search", "searching"),
    ("list_directory", None, None, "listing"), ("Bash", "ls", None, "listing"),
    ("exec_command", None, "list_files", "listing"), ("Bash", "tree", None, "listing"),
    ("Bash", "git diff", None, "git"), ("run_shell_command", "git status", None, "git"),
    ("Bash", "pytest", None, "tests_builds"), ("Bash", "uv run pytest", None, "tests_builds"),
    ("Bash", "python -m pytest", None, "tests_builds"), ("Bash", "npm test", None, "tests_builds"),
    ("Bash", "npx tsc", None, "tests_builds"), ("Bash", "make", None, "tests_builds"),
    ("Bash", "cargo test", None, "tests_builds"),
    ("Bash", "steward check", None, "steward"), ("Bash", "uv run steward", None, "steward"),
    ("Bash", "python -m steward", None, "steward"),
    ("Edit", None, None, "editing"), ("Write", None, None, "editing"), ("apply_patch", None, None, "editing"),
    ("replace", None, None, "editing"), ("write_file", None, None, "editing"),
    ("WebFetch", None, None, "web"), ("WebSearch", None, None, "web"), ("web_fetch", None, None, "web"),
    ("google_web_search", None, None, "web"),
    ("Bash", "python", None, "other"), ("Bash", "uv run python", None, "other"), (None, None, None, "other"),
    ("mcp__server__tool", None, None, "other"),
])
def test_category_mapping(tool, command, parsed, expected):
    assert category(tool, command, parsed) == expected


def test_adapters_record_tool_and_family_only(project):
    claude = read("claude", claude_log(project))
    tools = [(e.tool, e.command) for e in sorted(claude.events, key=lambda e: e.time) if e.output_bytes is not None]
    assert tools[:4] == [("Read", None), ("Read", None), ("Bash", "git diff"), ("Grep", None)]
    edit = next(e for e in claude.events if e.tool == "Edit")
    assert edit.edits == (str(project / "src" / "big.py"),) and edit.paths == ()
    codex = {e.key: e for e in read("codex", codex_log(project)).events if e.key[0] == "tool"}
    assert (codex["tool", "c1"].tool, codex["tool", "c1"].command) == ("exec_command", "rg")  # the first command
    assert (codex["tool", "c2"].tool, codex["tool", "c2"].command, codex["tool", "c2"].parsed) == ("shell", "nl", "read")
    assert (codex["tool", "c3"].tool, codex["tool", "c3"].command) == (None, None)
    assert (codex["tool", "c4"].tool, codex["tool", "c4"].command) == ("exec_command", "ls")
    assert codex["tool", "c5"].edits == ("src/big.py",)
    gemini = {e.tool: e for e in read("gemini", gemini_log(project)).events if e.tool}
    assert gemini["run_shell_command"].command == "npm test"
    assert gemini["read_file"].output_lines == 12
    for log in (claude, read("codex", codex_log(project)), read("gemini", gemini_log(project))):
        for e in log.events:
            assert ARG not in repr((e.tool, e.command, e.parsed)) and SECRET not in repr(e)


# ---------------------------------------------------------------- the profile
def test_profile_sections(cli, project):
    doc, _ = _profile(cli, project)
    cats = {row["category"]: row for row in doc["by_category"]}
    assert set(cats) == {"reading", "searching", "listing", "git", "tests_builds", "editing", "web", "other"}
    assert cats["reading"]["calls"] == 6  # four Claude Reads (one outside), the Codex `nl`, Gemini read_file
    assert cats["searching"]["calls"] == 2 and cats["git"]["calls"] == 1 and cats["web"]["calls"] == 1
    assert cats["tests_builds"]["calls"] == 3  # uv run pytest, python -m pytest, npm test
    assert cats["editing"]["calls"] == 2 and cats["listing"]["calls"] == 1 and cats["other"]["calls"] == 1
    total = doc["tool_results"]["bytes"]
    assert sum(row["bytes"] for row in doc["by_category"]) == total
    assert [row["bytes"] for row in doc["by_category"]] == sorted((row["bytes"] for row in doc["by_category"]),
                                                                  reverse=True)
    assert doc["tool_results"]["tool_not_recorded"] == 1
    families = {row["command"]: row for row in doc["by_command"]}
    assert set(families) == {"git diff", "rg", "nl", "ls", "uv run pytest", "python -m pytest", "npm test"}
    assert families["rg"]["category"] == "searching" and families["nl"]["category"] == "reading"
    # files: repository-relative, the outside one by its name only, largest first
    paths = [row["path"] for row in doc["files"]]
    assert paths[0] == "src/big.py"
    big = doc["files"][0]
    assert big["reads"] == 4  # three Claude reads and the Codex parsed read
    assert "(outside)/outside.txt" in paths and "docs/guide.md" in paths
    assert not any(p.startswith("/") for p in paths)
    # the re-read: twice in the Claude session before the edit; the read after the edit starts again
    assert doc["rereads"] == [{"path": "src/big.py", "count": 2,
                               "bytes": len(_text(40).encode()), "sessions": 1}]
    # wide searches: the Grep (300 lines) and the Codex rg (250 lines)
    assert doc["wide_search_count"] == 2
    assert {(r["tool"], r["command"], r["rule"]) for r in doc["wide_searches"]} == {
        ("Grep", None, "lines > 200"), ("exec_command", "rg", "lines > 200")}
    assert len(doc["largest"]) == 10 and doc["largest"][0]["tool"] == "Grep"
    assert [r["bytes"] for r in doc["largest"]] == sorted((r["bytes"] for r in doc["largest"]), reverse=True)


def test_totals_equal_the_report(cli, project):
    doc, _ = _profile(cli, project)
    code, out, err = cli("tokens", "report", "--repo", project, "--format", "json", *logs(project))
    assert code == 0, err
    task, = json.loads(out)["tasks"]
    assert task["task"] == "all activity"
    assert doc["totals"]["tokens"] == task["tokens"]
    by_agent = {}
    for m in task["models"]:
        row = by_agent.setdefault(m["agent"], {"input": 0, "output": 0, "cache_read": 0})
        for field in row:
            row[field] += m[field]
    assert {a["agent"]: {"input": a["input"], "output": a["output"], "cache_read": a["cached_input"]}
            for a in doc["agents"]} == by_agent
    assert doc["totals"]["input"] == sum(r["input"] for r in by_agent.values())
    assert doc["totals"]["cached_input"] == sum(r["cache_read"] for r in by_agent.values())


def test_missing_fields_are_not_recorded(cli, project):
    doc, _ = _profile(cli, project)
    agents = {a["agent"]: a for a in doc["agents"]}
    assert agents["claude"]["reasoning"] is None and agents["claude"]["not_recorded"] == ["reasoning"]
    assert agents["codex"]["reasoning"] == 3 and agents["codex"]["cache_write"] is None
    assert doc["totals"]["reasoning"] is None and "reasoning" in doc["totals"]["not_recorded"]
    assert {"tool": None, "calls": 1, "bytes": len(_text(4).encode()), "words": 8,
            "share": next(r["share"] for r in doc["by_tool"] if r["tool"] is None)} in doc["by_tool"]
    code, text, err = cli("tokens", "profile", "--repo", project, *logs(project))
    assert code == 0 and not err
    assert "reasoning not recorded" in text and "tool not recorded" in text
    assert "reasoning 0" not in text


def test_privacy_no_content_no_command_line(cli, project):
    for fmt in ("text", "json", "svg"):
        code, out, err = cli("tokens", "profile", "--repo", project, "--format", fmt, *logs(project))
        assert code == 0 and not err
        for secret in (SECRET, ARG, "--stat", "-q tests", "PYTHONPATH", str(project), "/elsewhere", "s-claude"):
            assert secret not in out, (fmt, secret)


def test_svg(cli, project):
    code, svg, err = cli("tokens", "profile", "--repo", project, "--format", "svg", *logs(project))
    assert code == 0 and not err
    tree = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    assert tree.tag == f"{ns}svg" and tree.get("role") == "img"
    assert tree.get("aria-labelledby") == "profile-title profile-desc"
    assert tree.find(f"{ns}title").text and "reading" in tree.find(f"{ns}desc").text
    assert "<script" not in svg.lower() and "prefers-color-scheme: dark" in svg
    assert svg.count('class="profile-bar"') == 8


def test_scope_and_empty(cli, project):
    doc, _ = _profile(cli, project, "--since", "2026-11-26")
    assert doc["scope"] == {"task": None, "since": "2026-11-26"}
    assert doc["tool_results"]["calls"] == 0 and doc["totals"]["tokens"] is None
    assert doc["reason"] == "no usage or tool results in the selected logs matched the scope"
    code, out, err = cli("tokens", "profile", "--repo", project, "--format", "json")
    doc = _valid(json.loads(out))
    assert code == 0 and doc["reason"].startswith("no agent logs named")
    assert cli("tokens", "profile", "--repo", project, "--since", "26-11-2026")[0] == 64
    code, _, err = cli("tokens", "profile", "--repo", project, "--task", "NOPE-1", *logs(project))
    assert code == 64 and "no window recorded" in err


def test_task_window(cli, project, monkeypatch):
    from datetime import datetime

    from steward import tokens
    from steward.cli import main

    for op, when in (("start", T.format(0)), ("done", T.format(3))):
        monkeypatch.setattr(tokens, "now", lambda when=when: datetime.fromisoformat(when))
        assert main(["task", op, "TEST-001"]) == 0
    monkeypatch.setattr(tokens, "now", lambda: datetime.fromisoformat("2026-11-26T00:00:00+00:00"))
    doc, _ = _profile(cli, project, "--task", "TEST-001")
    assert doc["scope"]["task"] == "TEST-001"
    # minutes 0 to 2: three Claude results and the Codex rg (its call is at minute 2)
    assert doc["tool_results"]["calls"] == 4


def test_interface_lists_profile(cli):
    code, out, _ = cli("interface", "--format", "json")
    doc = json.loads(out)
    assert doc["commands"]["tokens profile"] == {"argv": ["--format", "json"], "schema": "steward.tokens_profile/0.1"}
    assert doc["schema_files"]["steward.tokens_profile/0.1"] == "steward.tokens_profile-0.1.schema.json"


def test_master_review_loops_codex_js_mcp_and_browser():
    # Master review on real logs: loops took the keyword as their family; Codex JavaScript calls to MCP tools and
    # the in-app browser fell into "other".
    from steward.token_logs import _codex_call, command_family
    from steward.tokens_profile import category
    assert command_family("for f in a b; do sed -n 1,5p $f; done") == "sed"
    assert command_family("if test -f x; then git status; fi") == "git status"
    js = {"type": "custom_tool_call", "name": "exec", "input": "text(await tools.mcp__google-drive__fetch({url: 'u'}))"}
    assert _codex_call(js)["tool"] == "mcp:google-drive" and _codex_call(js)["command"] is None
    web = {"type": "function_call", "name": "js",
           "arguments": '{"code": "var t = await cua.createBrowserTab(\\"iab\\", \\"http://x\\");", "title": "t"}'}
    assert _codex_call(web)["tool"] == "browser" and category("browser", None) == "web"
    inner = {"type": "function_call", "name": "js", "arguments": '{"code": "await tools.exec_command({cmd: \\"git diff\\"})"}'}
    assert _codex_call(inner) == {"tool": "exec_command", "command": "git diff", "edits": ()}
