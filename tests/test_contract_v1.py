"""Compatibility checks against the frozen 1.0 CLI and schema snapshot."""

import argparse
import json

import pytest

from conftest import REPO
from steward.cli import build_parser

GOLDEN = REPO / "tests" / "golden" / "contract"
ANNOTATIONS = {"$comment", "description", "examples", "title"}
NAMED_SCHEMAS = {"$defs", "properties", "patternProperties", "dependentSchemas"}
SCHEMA_BRANCHES = {"allOf", "anyOf", "oneOf", "prefixItems"}
SUBSCHEMAS = {"additionalProperties", "contains", "else", "if", "items", "not", "propertyNames",
              "then", "unevaluatedItems", "unevaluatedProperties"}
STABLE_EXIT_CODES = ("0", "1", "2", "3", "64")


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _check_schema(old, new, path):
    if isinstance(old, bool) or isinstance(new, bool):
        assert old == new, path
        return

    assert set(old.get("required", [])) == set(new.get("required", [])), f"{path}/required"
    for keyword in sorted((old.keys() | new.keys()) - ANNOTATIONS - {"required"}):
        location = f"{path}/{keyword}"
        if keyword in NAMED_SCHEMAS:
            before, after = old.get(keyword, {}), new.get(keyword, {})
            assert before.keys() <= after.keys(), f"{location}: removed {sorted(before.keys() - after.keys())}"
            if keyword not in {"$defs", "properties"}:
                assert before.keys() == after.keys(), location
            for name, subschema in before.items():
                _check_schema(subschema, after[name], f"{location}/{name}")
        elif keyword in SCHEMA_BRANCHES and keyword in old and keyword in new:
            assert len(old[keyword]) == len(new[keyword]), location
            for index, (before, after) in enumerate(zip(old[keyword], new[keyword], strict=True)):
                _check_schema(before, after, f"{location}/{index}")
        elif keyword in SUBSCHEMAS and keyword in old and keyword in new:
            _check_schema(old[keyword], new[keyword], location)
        else:
            assert keyword in old and keyword in new and old[keyword] == new[keyword], location


def _check_schemas(old, new):
    assert old.keys() <= new.keys(), f"Removed schemas: {sorted(old.keys() - new.keys())}"
    for name, schema in old.items():
        _check_schema(schema, new[name], name)


def _check_interface(old, new):
    for key in ("schema", "interface_version", "error_schema"):
        assert old[key] == new.get(key), key
    for group in ("schema_files", "exit_codes"):
        names = old[group] if group == "schema_files" else STABLE_EXIT_CODES
        for name in names:
            assert new[group].get(name) == old[group][name], f"{group}/{name}"
    assert old["commands"].keys() <= new["commands"].keys(), (
        f"Removed commands: {sorted(old['commands'].keys() - new['commands'].keys())}"
    )
    for name, command in old["commands"].items():
        current = new["commands"][name]
        for key, value in command.items():
            if key in {"argv", "legacy_argv"}:
                remaining = iter(current.get(key, []))
                assert all(argument in remaining for argument in value), f"{name}/{key}"
            else:
                assert key in current and current[key] == value, f"{name}/{key}"


def _command_parsers(parser, prefix=()):
    yield prefix, parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield from _command_parsers(child, (*prefix, name))


def _check_parser(commands, parser):
    parsers = dict(_command_parsers(parser))
    for name, command in commands.items():
        route, _, suffix = name.partition(" --")
        words = tuple(route.split())
        assert words in parsers, f"Removed parser command: {route}"
        options = {flag for action in parsers[words]._actions for flag in action.option_strings}
        advertised = [*command["argv"], *command.get("legacy_argv", [])]
        if suffix:
            advertised += ("--" + suffix).split()
        missing = {arg for arg in advertised if arg.startswith("-")} - options
        assert not missing, f"{name}: removed parser options {sorted(missing)}"


def test_v1_interface(cli):
    code, out, err = cli("interface", "--format", "json")
    assert (code, err) == (0, "")
    frozen = _load(GOLDEN / "interface.json")
    _check_interface(frozen, json.loads(out))
    _check_parser(frozen["commands"], build_parser())


def test_v1_schemas():
    current = {path.name: _load(path) for path in (REPO / "schemas").glob("*.schema.json")}
    _check_schemas(_load(GOLDEN / "schemas.json"), current)


@pytest.mark.parametrize("change", ["required field removed", "field type changed", "required field added"])
def test_incompatible_schema_changes_are_rejected(change):
    old = {"$defs": {"Row": {"properties": {"label": {"type": "string"}}, "required": ["label"]}},
           "items": {"$ref": "#/$defs/Row"}, "type": "array"}
    new = json.loads(json.dumps(old))
    row = new["$defs"]["Row"]
    if change == "required field removed":
        del row["properties"]["label"]
        row["required"].clear()
    elif change == "field type changed":
        row["properties"]["label"]["type"] = "integer"
    else:
        row["properties"]["extra"] = {"type": "string"}
        row["required"].append("extra")
    with pytest.raises(AssertionError, match=r"\$defs/Row/"):
        _check_schema(old, new, "example")


def test_optional_schema_field_can_be_added():
    old = {"items": {"properties": {"label": {"type": "string"}}, "required": ["label"]}, "type": "array"}
    new = {"items": {"properties": {"label": {"type": "string"}, "extra": {"type": "integer"}},
                     "required": ["label"]}, "type": "array"}
    _check_schema(old, new, "example")


def test_removed_schema_is_rejected():
    with pytest.raises(AssertionError, match="Removed schemas"):
        _check_schemas({"example": {"type": "string"}}, {})


@pytest.mark.parametrize("name, new, message", [
    ("inspect missing", {"argv": []}, "Removed parser command"),
    ("inspect", {"argv": ["--missing"]}, "removed parser options"),
])
def test_removed_parser_surface_is_rejected(name, new, message):
    parser = argparse.ArgumentParser()
    parser.add_subparsers().add_parser("inspect")
    with pytest.raises(AssertionError, match=message):
        _check_parser({name: new}, parser)
