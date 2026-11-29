"""Tagged local reads added in A05."""

import json
import os
import shutil
import socket

from jsonschema import Draft202012Validator

from conftest import REPO, append
from test_interface import GOLDEN, _golden_bytes, machine_example  # noqa: F401

from steward import authorize, hooks
from steward.fsutil import git_run
from steward.resources import constitution_text, schemas_dir


def test_read_formats_goldens(cli, machine_example, monkeypatch):
    name, root = machine_example
    toy = name == "toy-expression-benchmark"
    append(root, "steward.toml", """
[policy]
baseline = "fixture"
[integrity]
""")
    append(root, "development/datasets.toml", """
schema = "steward.datasets/0.1"
[datasets.example]
role = "development"
identifier = "local:example"
""")
    if not toy:
        append(root, "steward.toml", """
[talk.progress-update]
dir = "talks/progress-update"
main = "slides.tex"
paper = "main"
""")
        plan = root / "talks/progress-update/talk.toml"
        plan.parent.mkdir(parents=True)
        shutil.copyfile(REPO / "examples/toy-expression-benchmark/talks/progress-update/talk.toml", plan)

    append(root, "data/example-new.txt", "new contents\n")
    append(root, "data/example-old.txt", "old contents\n")
    os.utime(root / "data/example-new.txt", (200, 200))
    os.utime(root / "data/example-old.txt", (100, 100))
    append(root, "development/studies/example.toml",
           'schema = "steward.study/1"\nid = "example"\ntitle = "Example study"\n'
           '[[inputs]]\nid = "fixture"\nsource = "local"\nfiles = [\n'
           '  { path = "data/example-old.txt" },\n'
           '  { path = "data/example-missing.txt" },\n'
           '  { path = "data/example-new.txt", sha256 = "' + "a" * 64 + '" },\n]\n')

    git_run(root, "init", "--template=", check=True)
    git_run(root, "config", "--local", "core.hooksPath", "fixture-hooks", check=True)
    if toy:
        hooks.install(root, [], "default", force=False)
        hook_dir = root / "fixture-hooks"
        (hook_dir / "pre-commit").write_text("edited\n")
        os.utime(hook_dir / "pre-push", (200, 200))
        os.utime(hook_dir / "pre-commit", (100, 100))

    def verify(_root, _cfg, tag, **_options):
        if not toy:
            raise authorize.AuthError("tag", "the tag is not an annotated tag")
        return authorize.Verified(tag, "fixture", {
            "action": "waive", "object": "sha256:" + "b" * 64, "expires": "2099-12-31T00:00:00Z",
        }, "working-tree")

    def no_network(*_args, **_kwargs):
        raise AssertionError("a local read attempted network access")

    monkeypatch.setattr(authorize, "verify", verify)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    code, out, err = cli("interface", "--format", "json")
    assert code == 0, err
    interface = json.loads(out)
    substitutions = {"TAG": "fixture", "DATASET": "example", "CONSUMER": "example",
                     "USE": "develop" if toy else "confirm", "ID": "example"}
    commands = ("authorize verify", "constitution", "hooks status", "integrity access", "study fingerprint", "talk values")
    expected = json.loads((GOLDEN / f"{name}.a05.json").read_text(encoding="utf-8"))
    assert set(commands) == expected.keys()
    for command in commands:
        advertised = interface["commands"][command]
        args = [substitutions.get(arg, arg) for arg in advertised["argv"]]
        code, out, err = cli(*command.split(), "--repo", root, *args)
        assert code == expected[command]["exit"], (command, err)
        assert not err, (command, err)
        assert out == _golden_bytes(expected[command]["stdout"]), command
        doc = json.loads(out)
        assert doc["schema"] == advertised["schema"]
        schema = json.loads((schemas_dir() / interface["schema_files"][doc["schema"]]).read_text())
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(doc)
    if not toy:
        assert not (root / "fixture-hooks").exists()


def test_read_formats_preserve_text_and_reject_write_options(cli, example):
    assert cli("constitution") == (0, constitution_text(), "")
    assert cli("constitution", "--version") == (0, "2\n", "")
    assert cli("constitution", "--changes") == (0, constitution_text().split("Version history:", 1)[1].strip() + "\n", "")
    for args in (
        ("constitution", "--changes"),
        ("constitution", "--version"),
        ("study", "fingerprint", "example", "--accept", "sample.txt"),
        ("study", "fingerprint", "example", "--write"),
        ("talk", "values", "--write"),
    ):
        code, out, err = cli(*args, "--repo", example, "--format", "json")
        assert code == 64 and not out and "cannot be used with" in err


def test_hooks_status_inspects_foreign_and_linked_files_without_following_them(cli, example):
    root = example.resolve()
    git_run(root, "init", "--template=", check=True)
    git_run(root, "config", "--local", "core.hooksPath", "fixture-hooks", check=True)
    hook_dir = root / "fixture-hooks"
    hook_dir.mkdir()
    (hook_dir / "pre-commit").symlink_to("missing-target")
    (hook_dir / "pre-push").touch()
    (hook_dir / "pre-push").chmod(0o644)
    code, out, err = cli("hooks", "status", "--repo", root, "--format", "json")
    assert code == 0, err
    rows = {row["name"]: (row["state"], row["executable"]) for row in json.loads(out)["hooks"]}
    assert rows == {"pre-commit": ("unmanaged", None), "pre-push": ("unmanaged", False)}
    assert sorted(p.name for p in hook_dir.iterdir()) == ["pre-commit", "pre-push"]
