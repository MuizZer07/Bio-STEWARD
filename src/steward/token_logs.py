"""Read-only adapters. Only usage, event metadata, read paths and output sizes cross this module."""

from __future__ import annotations

import json
import os
import re
import shlex
import stat
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def identifier(value: Any) -> str | None:
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,159}", value):
        return value
    return None


def timestamp(value: Any) -> datetime | None:
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            pass
    return None


def _object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _array(value: Any) -> list:
    return value if isinstance(value, list) else []


def _count(value: Any) -> int | None:
    return value if type(value) is int and 0 <= value < 2**63 else None


def _path(value: Any) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= 4096 and value.isprintable():
        return value
    return None


def _size(output: Any) -> int | None:
    """Measure recorded output bytes without returning, displaying or interpreting the payload."""
    if isinstance(output, str):
        return len(output.encode("utf-8", errors="surrogatepass"))
    if isinstance(output, (dict, list)):
        return len(json.dumps(output, ensure_ascii=True, separators=(",", ":")).encode("ascii"))
    return None


def _strings(value: Any, depth: int = 0) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif depth < 16 and isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _strings(item, depth + 1)


def _shape(output: Any) -> tuple[int | None, int | None]:
    """Count recorded output lines and words (1.3, T1) without returning, displaying or interpreting the payload."""
    if not isinstance(output, (str, dict, list)):
        return None, None
    texts = list(_strings(output))
    if not texts:
        return 0, 0
    return sum(t.count("\n") for t in texts) + 1, sum(len(t.split()) for t in texts)


# 1.3 (T1): programs whose next word (a subcommand) is part of the family; never a path, flag or value
_SUBCOMMANDS = {"git", "npm", "pnpm", "yarn", "uv", "steward", "cargo", "go", "docker", "gh", "pip", "pip3"}
_SHELLS = {"bash", "sh", "zsh", "dash"}
_PREFIXES = {"env", "sudo", "time", "exec", "nohup", "command"}
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")
_PROGRAM = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}")
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_SEPARATORS = {"&&", "||", ";", "|", "&"}


def _words(command: Any) -> list[str]:
    if isinstance(command, list):
        words = [w for w in command if isinstance(w, str)]
        if len(words) >= 3 and Path(words[0]).name in _SHELLS and words[1].startswith("-") and "c" in words[1]:
            return _words(words[2])  # ["bash", "-lc", "git diff"]
        return words
    if not isinstance(command, str):
        return []
    lines = [line for line in command.strip().split("\n") if line.strip()] or [""]
    for n, line in enumerate(lines):
        try:
            lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            words = list(lexer)
        except ValueError:
            words = line.split()
        # 1.3 sprint 3: a script that opens with a bare `cd DIR` line (Codex) is its next line's command
        if words[:1] == ["cd"] and not any(w in _SEPARATORS for w in words) and n + 1 < len(lines):
            continue
        return words
    return []


def command_family(command: Any) -> str | None:
    """The family of a shell command (1.3, T1): its program name, plus the subcommand for git, npm, uv, steward and
    the like (`uv run TOOL`), `python -m MODULE` and `npx TOOL`. Never the arguments: no path, flag or value is
    kept. A leading `cd DIR &&`, environment assignments and `env`/`time`-style prefixes are skipped. None when there
    is no recognisable program."""
    words = _words(command)
    while words:
        if words[0] in ("for", "while", "until", "if") and any(w in ("do", "then") for w in words):
            words = words[next(i for i, w in enumerate(words) if w in ("do", "then")) + 1:]  # the body's first command
        elif words[0] == "cd":
            cut = next((i for i, w in enumerate(words) if w in _SEPARATORS), None)
            if cut is None:
                return "cd"
            words = words[cut + 1:]
        elif words[0] in _PREFIXES or _ASSIGNMENT.match(words[0]):
            words = words[1:]
        else:
            break
    if not words:
        return None
    program = Path(words[0]).name
    if not _PROGRAM.fullmatch(program):
        return None
    family = [program]
    rest = words[1:3]
    if re.fullmatch(r"python[0-9.]*", program) and len(rest) == 2 and rest[0] == "-m" and _WORD.fullmatch(rest[1]):
        family += rest
    elif program in ("npx", "uvx") and rest and _WORD.fullmatch(rest[0]):
        family.append(rest[0])
    elif program in _SUBCOMMANDS and rest and _WORD.fullmatch(rest[0]):
        family.append(rest[0])
        if program == "uv" and rest[0] == "run" and len(rest) > 1 and _WORD.fullmatch(rest[1]):
            family.append(rest[1])  # `uv run pytest`
    return " ".join(family)


@dataclass(frozen=True)
class Usage:
    input: int  # all input, including cache
    output: int  # all output, including reasoning when recorded
    cache_read: int | None
    cache_write: int | None
    reasoning: int | None = None  # A03: part of `output`, where the log records it (Codex, Gemini); else unknown

    @property
    def tokens(self) -> int:
        return self.input + self.output


@dataclass(frozen=True)
class Event:
    time: datetime
    session: str | None
    model: str | None
    key: tuple
    usage: Usage | None = None
    paths: tuple[str, ...] = ()
    output_bytes: int | None = None
    missing_usage: bool = False
    # 1.3 (T1, `tokens profile`): what produced a tool result, where the log records it; None where it does not
    tool: str | None = None  # the harness tool name (Read, Bash, read_file, run_shell_command, exec_command, ...)
    command: str | None = None  # a shell command's family only (command_family), never the command line
    parsed: str | None = None  # the harness's own reading of a command (Codex parsed_cmd: read, search, list_files)
    edits: tuple[str, ...] = ()  # the files the call wrote or edited
    output_lines: int | None = None
    output_words: int | None = None


@dataclass
class Log:
    include_tools: bool = True
    events: list[Event] = field(default_factory=list)
    issues: set[str] = field(default_factory=set)
    folders: dict[str | None, str] = field(default_factory=dict)  # AL25: session -> the folder it worked in

    def add(self, when, session, model, key, **metrics) -> None:
        time = timestamp(when)
        if time is None:
            if "usage" in metrics or metrics.get("missing_usage"):
                self.issues.add("usage without a timestamp")
            return
        self.events.append(Event(time, session, model, key, **metrics))

    def message_usage(self, messages: dict[tuple, Event], when: Any, session: str | None, model: str | None,
                      msg_id: str | None, usage: Usage | None) -> None:
        at = timestamp(when)
        if at is None:
            self.issues.add("usage without a timestamp")
            return
        key = ("usage", msg_id or (at, len(self.events)))
        event = Event(at, session, model, key, usage, missing_usage=usage is None)
        if msg_id is None:
            self.events.append(event)
            return
        prior = messages.get((session, msg_id))
        # Streaming snapshots share an ID. Preserve the first timestamp and the most complete count.
        if prior is None or (usage and (prior.usage is None or usage.tokens >= prior.usage.tokens)):
            messages[session, msg_id] = replace(event, time=min(prior.time, at)) if prior else event


def _jsonl(stream, log: Log) -> Iterator[dict]:
    for line in stream:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if isinstance(row, dict):
                yield row
                continue
        except (ValueError, RecursionError):
            pass
        log.issues.add("unreadable record")


_CLAUDE_EDITS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def _claude(rows: Iterable[dict], log: Log) -> None:
    # Claude can persist the same assistant message more than once while streaming.
    messages: dict[tuple, Event] = {}
    reads: dict[tuple, str] = {}
    calls: dict[tuple, dict] = {}  # 1.3 (T1): each tool call's name, command family and edited file
    for row in rows:
        kind = row.get("type")
        session = identifier(row.get("sessionId"))
        when = row.get("timestamp")
        msg = _object(row.get("message"))
        blocks = map(_object, _array(msg.get("content"))) if log.include_tools else ()
        if kind == "assistant":
            for block in blocks:
                if block.get("type") != "tool_use":
                    continue
                call, name = identifier(block.get("id")), identifier(block.get("name"))
                data = _object(block.get("input"))
                if call and name:
                    edited = (_path(data.get("file_path") or data.get("notebook_path"))
                              if name in _CLAUDE_EDITS else None)
                    calls[session, call] = {
                        "tool": name, "command": command_family(data.get("command")) if name == "Bash" else None,
                        "edits": (edited,) if edited else ()}
                if name == "Read":
                    path = _path(data.get("file_path"))
                    if call and path:
                        reads[session, call] = path
            if msg.get("model") == "<synthetic>":
                continue
            model = identifier(msg.get("model"))
            msg_id = identifier(msg.get("id"))
            data = _object(msg.get("usage"))
            fresh, output = (_count(data.get(field)) for field in ("input_tokens", "output_tokens"))
            cache = [data.get(field) for field in ("cache_read_input_tokens", "cache_creation_input_tokens")]
            read, write = map(_count, cache)
            usage = None
            if fresh is not None and output is not None and all(v is None or _count(v) is not None for v in cache):
                usage = Usage(fresh + (read or 0) + (write or 0), output, read, write)
            log.message_usage(messages, when, session, model, msg_id, usage)
        elif kind == "user":
            for block in blocks:
                if block.get("type") != "tool_result":
                    continue
                call = identifier(block.get("tool_use_id"))
                path = reads.get((session, call)) if call else None
                failed = block.get("is_error") is True
                about = dict(calls.get((session, call), {})) if call else {}
                if failed:
                    about.pop("edits", None)
                lines, words = _shape(block.get("content"))
                log.add(when, session, None, ("tool", call) if call else ("tool", when, len(log.events)),
                        paths=(path,) if path and not failed else (),
                        output_bytes=_size(block.get("content")), output_lines=lines, output_words=words, **about)
    log.events.extend(messages.values())


def _codex_counts(value: Any) -> Usage | None:
    data = _object(value)
    inp, out = (_count(data.get(field)) for field in ("input_tokens", "output_tokens"))
    cache = [data.get(field) for field in ("cached_input_tokens", "cache_write_input_tokens")]
    read, write = map(_count, cache)
    if (inp is None or out is None or (read or 0) + (write or 0) > inp
            or any(v is not None and _count(v) is None for v in cache)):
        return None
    total = data.get("total_tokens")
    if total is not None and _count(total) != inp + out:
        return None
    reasoning = _count(data.get("reasoning_output_tokens"))
    return Usage(inp, out, read, write, reasoning if reasoning is not None and reasoning <= out else None)


def _counts(usage: Usage) -> tuple:
    """The counts that identify a snapshot (A03: the reasoning count is reported, never compared)."""
    return usage.input, usage.output, usage.cache_read, usage.cache_write


def _successive_codex_usage(total: Usage, previous: Usage | None, last: Usage) -> bool:
    """Check that a cumulative snapshot advances by exactly one recorded response."""
    if previous is None:
        return _counts(total) == _counts(last)
    for field in ("input", "output", "cache_read", "cache_write"):
        cumulative, before, response = (getattr(value, field) for value in (total, previous, last))
        if None not in (cumulative, before, response) and cumulative - before != response:
            return False
    return True


def _codex(rows: Iterable[dict], log: Log) -> None:
    session = model = None
    previous = None
    tools: dict[str, dict] = {}
    for row in rows:
        payload = _object(row.get("payload"))
        kind, item, when = row.get("type"), payload.get("type"), row.get("timestamp")
        if kind == "session_meta":
            session = identifier(payload.get("id"))
            if isinstance(payload.get("cwd"), str):
                log.folders[session] = payload["cwd"]
        elif kind == "turn_context":
            model = identifier(payload.get("model"))
        elif kind == "event_msg" and item == "token_count":
            info = payload.get("info")
            if "info" in payload and info is None:  # rate limits can be emitted without usage
                continue
            data = _object(info)
            last = _codex_counts(data.get("last_token_usage"))
            total = _codex_counts(data.get("total_token_usage"))
            if total is not None and previous is not None and _counts(total) == _counts(previous):
                continue
            missing = last is None or (data.get("total_token_usage") is not None and total is None)
            if total and last:
                missing |= not _successive_codex_usage(total, previous, last)
            previous = total
            log.add(when, session, identifier(payload.get("model")) or model, ("usage", when, total, last),
                    usage=last, missing_usage=missing)
        elif log.include_tools:
            if kind == "response_item" and item in ("function_call", "custom_tool_call"):
                call = identifier(payload.get("call_id"))
                if call:  # 1.3 (T1): what the call was; its output arrives in a later record
                    tool = tools.setdefault(call, {"when": when, "model": model})
                    for name, value in _codex_call(payload).items():
                        if value:
                            tool.setdefault(name, value)
            elif kind == "response_item" and item in ("function_call_output", "custom_tool_call_output"):
                _codex_tool(tools, payload, when, model, identifier(payload.get("call_id")), command=False)
            elif kind == "event_msg" and item == "exec_command_end":
                _codex_tool(tools, payload, when, model, identifier(payload.get("call_id")), command=True)
            elif kind == "event_msg" and item == "item_completed":
                result = _object(payload.get("item"))
                if result.get("type") in ("CommandExecution", "FunctionCallOutput"):
                    _codex_tool(tools, result, when, model, identifier(result.get("id")),
                                command=result["type"] == "CommandExecution")
    for call, tool in tools.items():
        log.add(tool.pop("when"), session, tool.pop("model"), ("tool", call), **tool)


# 1.3 (T1): a command inside a JavaScript tool call, e.g. tools.exec_command({cmd: "git diff"}); the first one counts
_JS_COMMAND = re.compile(r"""\b(?:cmd|command)["']?\s*:\s*(?:"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)'|`([^`]*)`)""")
_JS_MCP = re.compile(r"\btools\.mcp__([A-Za-z0-9-]+?)__")
_JS_BROWSER = re.compile(r"\b(?:cua\.|createBrowserTab|getScreenshot)\b")
_PATCHED = re.compile(r"^\*\*\* (?:Update|Add|Delete) File: (.+)$", re.M)


def _js_command(text: str) -> str | None:
    found = _JS_COMMAND.search(text)
    if not found:
        return None
    double, single, template = found.groups()
    if double is not None:
        try:
            return json.loads(f'"{double}"')
        except ValueError:
            return double
    return single if single is not None else template


def _codex_call(payload: dict) -> dict:
    """The tool name, command family and edited files of a Codex function or custom tool call (1.3, T1). Only the
    family of a command is kept; the command line, the patch and every other argument are not."""
    name = identifier(payload.get("name"))
    raw = payload.get("arguments") if payload.get("type") == "function_call" else payload.get("input")
    args: dict = {}
    if isinstance(raw, str):
        try:
            args = _object(json.loads(raw))
        except (ValueError, RecursionError):
            args = {}
    elif isinstance(raw, dict):
        args = raw
    command = args.get("cmd") if "cmd" in args else args.get("command")
    edits: tuple[str, ...] = ()
    if name == "apply_patch":
        text = args.get("input") if args else raw
        if isinstance(text, str):
            edits = tuple(p for p in (_path(m.strip()) for m in _PATCHED.findall(text)) if p)
    elif command is None and isinstance(raw, str):
        code = args.get("code") if isinstance(args.get("code"), str) else raw
        command = _js_command(code)  # newer Codex logs wrap shell commands in JavaScript
        if command is not None:
            name = "exec_command"
        elif (server := _JS_MCP.search(code)) is not None:
            name = f"mcp:{server.group(1)}"  # an MCP tool called from JavaScript: the server name only
        elif _JS_BROWSER.search(code):
            name = "browser"  # the in-app browser (tabs, screenshots)
    return {"tool": name, "command": command_family(command) if command is not None else None, "edits": edits}


def _codex_tool(tools, record, when, model, call, *, command):
    tool = tools.setdefault(call or ("unidentified", len(tools)), {"when": when, "model": model})
    if command:
        parsed = list(map(_object, _array(record.get("parsed_cmd"))))
        paths = [_path(cmd.get("path")) for cmd in parsed if cmd.get("type") == "read"]
        if record.get("exit_code") in (None, 0) and record.get("status") not in ("failed", "declined"):
            tool["paths"] = tuple(p for p in paths if p)
        tool.setdefault("output_bytes", _size(record.get("aggregated_output")))
        lines, words = _shape(record.get("aggregated_output"))
        tool.setdefault("output_lines", lines)
        tool.setdefault("output_words", words)
        tool.setdefault("tool", "exec_command")
        if tool.get("command") is None and record.get("command") is not None:
            tool["command"] = command_family(record.get("command"))
        if parsed and parsed[0].get("type") in ("read", "search", "list_files"):
            tool.setdefault("parsed", parsed[0]["type"])
    else:
        size = _size(record.get("output"))
        if size is not None:
            lines, words = _shape(record.get("output"))
            tool.update(output_bytes=size, when=when, model=model, output_lines=lines, output_words=words)


def _gemini_usage(data: dict) -> Usage | None:
    inp, out = (_count(data.get(field)) for field in ("input", "output"))
    cached, total = _count(data.get("cached")), _count(data.get("total"))
    thoughts, tool = (_count(data.get(field, 0)) for field in ("thoughts", "tool"))
    if None in (inp, out, total, thoughts, tool) or (cached is not None and cached > inp):
        return None
    # Some records include the tool prompt in input. The total distinguishes the two layouts.
    output = out + thoughts
    if total not in (inp + output, inp + output + tool):
        return None
    return Usage(total - output, output, cached, None, thoughts if "thoughts" in data else None)


_GEMINI_EDITS = {"replace", "write_file", "edit"}


def _gemini(rows: Iterable[dict], log: Log) -> None:
    session = None
    messages: dict[tuple, Event] = {}
    calls: dict[tuple, Event] = {}
    for row in rows:
        if "sessionId" in row:
            session = identifier(row.get("sessionId"))
        if log.include_tools and "$patch" in row:
            patch = _object(row["$patch"])
            for update in [patch, *map(_object, _array(patch.get("updates")))]:
                for call in map(_object, _array(update.get("toolCalls"))):
                    key = (session, identifier(update.get("id")), identifier(call.get("id")))
                    found = calls.get(key)
                    if found and "result" in call:  # patches can arrive after the initial message
                        lines, words = _shape(call["result"])
                        calls[key] = replace(found, output_bytes=_size(call["result"]), output_lines=lines,
                                             output_words=words)
        if row.get("type") != "gemini":
            continue
        when = row.get("timestamp")
        msg_id, model = identifier(row.get("id")), identifier(row.get("model"))
        usage = _gemini_usage(_object(row.get("tokens")))
        if model is not None or row.get("tokens") is not None:
            log.message_usage(messages, when, session, model, msg_id, usage)
        for call in map(_object, _array(row.get("toolCalls"))) if log.include_tools else ():
            call_time = timestamp(call.get("timestamp")) or timestamp(when)
            if call_time is None:
                continue
            call_id = identifier(call.get("id"))
            args = _object(call.get("args"))
            path = _path(args.get("file_path") or args.get("path")) if call.get("name") == "read_file" else None
            name = identifier(call.get("name"))
            edited = _path(args.get("file_path") or args.get("path")) if name in _GEMINI_EDITS else None
            if call.get("status") in ("error", "cancelled"):
                path = edited = None
            key = (session, msg_id, call_id or len(calls))
            lines, words = _shape(call.get("result"))
            calls[key] = Event(call_time, session, model, ("tool", msg_id, key[-1]), paths=(path,) if path else (),
                               output_bytes=_size(call.get("result")), tool=name,
                               command=command_family(args.get("command")) if name == "run_shell_command" else None,
                               edits=(edited,) if edited else (), output_lines=lines, output_words=words)
    log.events.extend(messages.values())
    log.events.extend(calls.values())


_ADAPTERS = {"claude": _claude, "codex": _codex, "gemini": _gemini}
AGENTS = tuple(_ADAPTERS)


def read(agent: str, path: Path, *, include_tools: bool = True) -> Log:
    log = Log(include_tools=include_tools)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise OSError("expected a regular file")
            if agent == "gemini" and path.suffix.lower() == ".json":
                document = _object(json.load(stream))
                _gemini([document, *map(_object, _array(document.get("messages")))], log)
            else:
                _ADAPTERS[agent](_jsonl(stream, log), log)
    except (OSError, ValueError, RecursionError):
        log.issues.add("unreadable log")
    return log
