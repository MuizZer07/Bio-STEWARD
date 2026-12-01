"""Compatibility checks against the frozen 1.0 CLI and schema snapshot."""

import argparse
import json
import shutil
from copy import deepcopy

import pytest

from conftest import REPO
from steward.cli import build_parser
from steward.models import ADVISORY, StewardConfig
from steward.rules import RULES

GOLDEN = REPO / "tests" / "golden" / "contract"
ANNOTATIONS = {"$comment", "description", "examples", "title"}
NAMED_SCHEMAS = {"$defs", "properties", "patternProperties", "dependentSchemas"}
SCHEMA_BRANCHES = {"allOf", "anyOf", "oneOf", "prefixItems"}
SUBSCHEMAS = {"additionalProperties", "contains", "else", "if", "items", "not", "propertyNames",
              "then", "unevaluatedItems", "unevaluatedProperties"}
STABLE_EXIT_CODES = ("0", "1", "2", "3", "64", "65", "70", "73", "75", "77", "78", "124", "130")
CONFIG_SCHEMA = "steward.toml-0.2.schema.json"
DEFAULT_SEVERITY = {"advisory": 0, "blocking": 1}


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
        elif keyword == "enum" and keyword in old and keyword in new:
            # 1.1.0 (STW-069, Muiz 2026-11-30): a field with a fixed set of values may gain values in a minor release
            # (docs/stability.md); every value it had stays
            missing = [v for v in old[keyword] if v not in new[keyword]]
            assert not missing, f"{location}: removed values {missing}"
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


def test_AH7_v1_interface(cli):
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


def test_an_enum_may_gain_values_but_never_lose_one():
    old = {"properties": {"agent": {"enum": ["codex", "antigravity"], "type": "string"}}, "type": "object"}
    new = json.loads(json.dumps(old))
    new["properties"]["agent"]["enum"].append("muse")
    _check_schema(old, new, "example")
    new["properties"]["agent"]["enum"].remove("antigravity")
    with pytest.raises(AssertionError, match=r"agent/enum: removed values \['antigravity'\]"):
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


def test_AH12_unknown_gate_is_a_tagged_invocation_error(cli, example):
    code, out, err = cli("check", "--repo", example, "--gate", "missing", "--format", "json")
    assert code == 64 and err == "steward: unknown gate 'missing'\n"
    doc = json.loads(out)
    assert doc["schema"] == "steward.error/0.1"
    assert doc["code"] == "invalid_input" and doc["exit"] == 64 and "missing" in doc["message"]
    _validate_emitted(doc)
    assert cli("check", "--repo", example, "--gate", "missing") == (code, "", err)


def test_AH12_config_failures_keep_their_exit_distinction(cli, tmp_path):
    code, out, err = cli("check", "--repo", tmp_path, "--format", "json")
    doc = json.loads(out)
    assert code == doc["exit"] == 78 and doc["code"] == "not_configured"
    assert "no steward.toml" in doc["message"] and err
    _validate_emitted(doc)
    (tmp_path / "steward.toml").write_text("[steward\n", encoding="utf-8")
    code, report = cli.check(tmp_path)
    assert code == 1 and report["schema"] == "steward.report/0.1"
    assert next(r for r in report["verdict"]["results"] if r["rule"] == "R-01")["status"] == "FAIL"
    _validate_emitted(report)


def _validate_emitted(doc):
    from jsonschema import Draft202012Validator

    stem, version = doc["schema"].split("/")
    schema = _load(REPO / "schemas" / f"{stem}-{version}.schema.json")
    Draft202012Validator(schema).validate(doc)


@pytest.mark.parametrize("name", ["toy-expression-benchmark", "biology-geo"])
def test_AH11_worked_example_outputs_match_committed_schemas(cli, name, tmp_path):
    root = tmp_path / name
    shutil.copytree(REPO / "examples" / name, root, ignore=shutil.ignore_patterns(".steward", "__pycache__"))
    for command, tag in [(("validation", "list"), "steward.validations/0.1"),
                         (("check",), "steward.report/0.1")]:
        code, out, err = cli(*command, "--repo", root, "--format", "json")
        assert code in (0, 1, 2, 3) and not err and out
        doc = json.loads(out)
        assert doc["schema"] == tag
        _validate_emitted(doc)


def test_AH11_frozen_closed_schema_rejects_future_optional_fields(cli, example):
    from jsonschema import Draft202012Validator
    from jsonschema.exceptions import ValidationError

    _, report = cli.check(example, "config")
    report["verdict"]["gates"][0]["extra_evidence"] = []
    frozen = _load(GOLDEN / "schemas.json")["steward.report-0.1.schema.json"]
    with pytest.raises(ValidationError, match="Additional properties are not allowed"):
        Draft202012Validator(frozen).validate(report)
    docs = (REPO / "docs" / "stability.md").read_text(encoding="utf-8")
    assert "ignore unrecognized optional fields" in docs


def test_AH7_published_exit_codes_are_documented(cli):
    published = json.loads(cli("interface", "--format", "json")[1])["exit_codes"]
    assert set(published) == set(STABLE_EXIT_CODES)
    docs = (REPO / "docs" / "stability.md").read_text(encoding="utf-8")
    for code, meaning in published.items():
        assert f"| {code} | {meaning} |" in docs


def _frozen_config():
    schema = _load(GOLDEN / "schemas.json")[CONFIG_SCHEMA]
    # The generator adds this keyword when publishing the model's schema to disk.
    del schema["$schema"]
    return schema


def _rule_registry():
    config = StewardConfig.model_construct()
    default = config.gate_require("default")
    return {
        rule: {"name": name, "default_severity": "advisory" if rule in ADVISORY else "blocking",
               "gates": ["default"] if rule in default else []}
        for rule, (name, _) in RULES.items()
    }


def _check_rule_registry(old, new):
    assert old.keys() <= new.keys(), f"Removed rules: {sorted(old.keys() - new.keys())}"
    for rule, before in old.items():
        after = new[rule]
        assert before["name"] == after["name"], f"{rule}: reused rule ID"
        assert DEFAULT_SEVERITY[after["default_severity"]] <= DEFAULT_SEVERITY[before["default_severity"]], (
            f"{rule}: raised default severity")
        assert set(after["gates"]) <= set(before["gates"]), f"{rule}: added to a built-in gate"


def test_AH13_config_and_rule_contract():
    _check_schema(_frozen_config(), StewardConfig.model_json_schema(), CONFIG_SCHEMA)
    _check_rule_registry(_load(GOLDEN / "rules.json"), _rule_registry())


def test_AH13_config_allows_additions_and_rejects_key_loss_or_type_changes():
    before = _frozen_config()
    after = deepcopy(before)
    fields = after["$defs"]["GateSection"]["properties"]
    fields["extra"] = {"type": "string"}
    _check_schema(before, after, CONFIG_SCHEMA)
    del fields["require_validated"]
    with pytest.raises(AssertionError, match="removed.*require_validated"):
        _check_schema(before, after, CONFIG_SCHEMA)
    fields["require_validated"] = {"type": "string", "default": False}
    with pytest.raises(AssertionError, match="require_validated/type"):
        _check_schema(before, after, CONFIG_SCHEMA)


def test_AH13_rule_additions_preserve_existing_identity_and_severity():
    before = _load(GOLDEN / "rules.json")
    after = deepcopy(before)
    after["R-100"] = {"name": "fixture.rule", "default_severity": "blocking", "gates": ["default"]}
    _check_rule_registry(before, after)
    with pytest.raises(AssertionError, match="Removed rules"):
        _check_rule_registry(before, {"R-100": after["R-100"]})
    after["R-90"]["name"] = "fixture.other_rule"
    with pytest.raises(AssertionError, match="reused rule ID"):
        _check_rule_registry(before, after)
    after["R-90"]["name"] = before["R-90"]["name"]
    after["R-90"]["default_severity"] = "blocking"
    with pytest.raises(AssertionError, match="raised default severity"):
        _check_rule_registry(before, after)
    after["R-90"]["default_severity"] = before["R-90"]["default_severity"]
    after["R-90"]["gates"] = ["default"]
    with pytest.raises(AssertionError, match="added to a built-in gate"):
        _check_rule_registry(before, after)
