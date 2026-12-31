"""1.8.0 B3, B4 (STW-093): the text a person signs for a release says what is new, and Steward writes it."""

import re
import shlex
import subprocess
import tarfile

import pytest

from conftest import codes, one
from steward import authorize as az
from steward import phone, release_news
from steward.models import load_config
from test_authorize import repo, sh  # noqa: F401
from test_v130_review_h3 import owner_dir  # noqa: F401
from test_v160_release_exchange import heads, pub  # noqa: F401


def commit(repo, **files):
    for name, data in files.items():
        p = repo / name.replace("__", "/")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data) if isinstance(data, bytes) else p.write_text(data)
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-qm", "work")


def tagged(repo, tag, **files):
    commit(repo, **files)
    sh(repo, "git", "tag", "-a", tag, "-m", tag)


def request(cli, *words, summary=None):
    """Ask for a release; prepare the request that it names. Returns the nonce and the text to sign."""
    code, _, err = cli("release", *words, "--push")
    assert code != 0 and "release authorization refused" in err, err
    command = shlex.split(err.strip().splitlines()[-1])
    code, out, err = cli(*command[1:], *(("--summary", summary) if summary else ()))
    assert code == 0, err
    return re.search(r"^nonce: (\w+)$", out, re.M).group(1), out.split("\nRead the payload above")[0]


def sign(repo, nonce):
    sh(repo, "git", "tag", "-s", f"steward/auth/{nonce}", "-F", f".steward/pending/{nonce}.txt")
    return f"steward/auth/{nonce}"


def watch(repo, *globs):
    with open(repo / "steward.toml", "a") as f:
        f.write(f"\n[release]\nwatch = {list(globs)!r}\n".replace("'", '"'))


@pytest.fixture
def published(cli, repo, pub):
    """v1.0.0 is public; `ways.txt` is watched."""
    watch(repo, "ways.txt")
    tagged(repo, "v1.0.0", **{"ways.txt": "one\ntwo\n", "pyproject.toml": '[project]\nname = "x"\nversion = "1"\ndependencies = ["numpy>=1"]\n'})
    nonce, text = request(cli, "publish", "v1.0.0")
    assert "No earlier release is recorded" in text
    code, _, err = cli("release", "publish", "v1.0.0", "--push", "--authorization", sign(repo, nonce))
    assert code == 0, err
    return repo


def test_a_new_line_in_a_watched_list_is_in_the_text_to_sign(cli, published, pub):
    tagged(published, "v1.1.0", **{"ways.txt": "one\nthree goes out\ntwo\n"})
    nonce, text = request(cli, "publish", "v1.1.0", summary="publish 1.1.0")
    assert "New since v1.0.0" in text and "ways.txt" in text and "+ three goes out" in text
    assert text.index("three goes out") < text.index("publish 1.1.0")  # what steward found comes first
    code, _, err = cli("release", "publish", "v1.1.0", "--push", "--authorization", sign(published, nonce))
    assert code == 0, err
    assert "refs/tags/v1.1.0" in heads(pub)


def test_dependencies_and_unreadable_files_are_in_it(cli, published):
    with open(published / "steward.toml", "a") as f:
        f.write("\n")
    toml = (published / "steward.toml").read_text().replace("[publish]\n", '[publish]\nbinary = ["*.bin"]\n')
    tagged(published, "v1.1.0", **{"blob.bin": b"\0\1\2", "steward.toml": toml, "pyproject.toml":
           '[project]\nname = "x"\nversion = "1"\ndependencies = ["numpy>=2", "telemetry"]\n', "requirements.txt": "scipy==1.0\n"})
    _, text = request(cli, "publish", "v1.1.0")
    for want in ("telemetry", "numpy>=1 -> numpy>=2", "scipy==1.0", "blob.bin (3 bytes)"):
        assert want in text, text
    assert "Watched paths: no change" in text


def test_nothing_new_is_said_and_a_preview_has_the_text_too(cli, published):
    commit(published, **{"notes.md": "x\n"})
    _, text = request(cli, "preview", "HEAD")
    assert "New since v1.0.0" in text and "Dependencies: no change" in text and "cannot be read: none" in text


def test_a_signature_on_a_text_without_it_is_refused_and_not_used_up(cli, published, pub):
    tagged(published, "v1.1.0", **{"ways.txt": "one\ntwo\nthree goes out\n"})
    nonce, _ = request(cli, "publish", "v1.1.0")
    path = published / f".steward/pending/{nonce}.txt"
    fields = az.parse(path.read_text())
    path.write_text(az.render(fields, "New since v1.0.0: nothing. All is well."))
    tag = sign(published, nonce)
    for _ in range(2):
        code, _, err = cli("release", "publish", "v1.1.0", "--push", "--authorization", tag)
        assert code != 0 and "does not say what is new" in err and "already used" not in err
    assert "refs/tags/v1.1.0" not in heads(pub)
    assert cli("authorize", "verify", tag)[0] == 0  # the signature itself still verifies


def test_without_the_record_of_a_publication_an_earlier_tag_is_compared_and_named(cli, repo, pub):
    watch(repo, "ways.txt", "gone/**")
    tagged(repo, "v1.0.0", **{"ways.txt": "one\n"})
    tagged(repo, "v1.1.0", **{"ways.txt": "one\ntwo\n"})
    _, text = request(cli, "publish", "v1.1.0")
    assert "No earlier release is recorded" in text and "v1.0.0" in text and "+ two" in text
    assert "gone/** matches no public file" in text


def test_a_first_watched_file_says_that_there_was_none(cli, repo, pub):
    watch(repo, "ways.txt")
    tagged(repo, "v1.0.0", **{"notes.md": "x\n"})
    tagged(repo, "v1.1.0", **{"ways.txt": "one\ntwo\n"})
    _, text = request(cli, "publish", "v1.1.0")
    assert "ways.txt: new file, 2 lines; there was none before" in text


@pytest.mark.parametrize("line", ["-----BEGIN SSH SIGNATURE-----", "a\rb", "a b", "﻿x", "a\x1b[31mb", "  nonce: 0", "x\x85y", "e‮vil"])
def test_a_strange_line_stays_one_line_that_can_be_signed(cli, published, line):
    (published / "ways.txt").write_bytes(f"one\ntwo\n{line}\n".encode())
    sh(published, "git", "commit", "-qam", "w")
    sh(published, "git", "tag", "-a", "v1.1.0", "-m", "v1.1.0")
    nonce, _ = request(cli, "publish", "v1.1.0")
    data = az.read_pending(published, nonce)
    summary = az.canonical(data)["summary"]
    assert all(c == "\n" or c.isprintable() for c in summary)
    code, _, err = cli("release", "publish", "v1.1.0", "--push", "--authorization", sign(published, nonce))
    assert code == 0, err


def test_a_long_list_is_shortened_with_a_count_and_the_link_still_fits(cli, published):
    many = {f"b{n:04}.bin": bytes([0, n % 256]) for n in range(400)}
    toml = (published / "steward.toml").read_text().replace("[publish]\n", '[publish]\nbinary = ["*.bin"]\n')
    deps = ", ".join(f'"package-with-a-long-name-{n}>=1.0"' for n in range(300))
    tagged(published, "v1.1.0", **many, **{"steward.toml": toml, "ways.txt": "é" * 5000 + "\n" + "line\n" * 900,
           "pyproject.toml": f'[project]\nname = "x"\nversion = "1"\ndependencies = [{deps}]\n'})
    nonce, text = request(cli, "publish", "v1.1.0", summary="publish")
    assert re.search(r"and \d+ more", text) and "steward release plan v1.1.0" in text
    cfg = load_config(published)
    assert len(phone.link(published, cfg, nonce)) <= phone.LINK_MAX
    code, out, _ = cli("release", "plan", "v1.1.0")
    assert code == 0 and "b0399.bin" in out and "package-with-a-long-name-299" in out  # the whole list


def test_private_names_do_not_enter_the_text(cli, published):
    tagged(published, "v1.1.0", **{"development__secret.bin": b"\0", "development__pyproject.toml": '[project]\nname="p"\ndependencies=["hush"]\n'})
    _, text = request(cli, "publish", "v1.1.0")
    assert "secret" not in text and "hush" not in text


def test_what_cannot_be_compared_is_said(repo, pub):
    text = release_news.text(repo, load_config(repo), "0" * 40)
    assert "cannot say what is new" in text


# ---------------------------------------------------------------- B4
def release_with(example, line):
    with open(example / "steward.toml", "a") as f:
        f.write(f"\n[release]\nrequired = []\n{line}\n")
    (example / "dist").mkdir()
    (example / "blob.bin").write_bytes(b"\0\1")
    with tarfile.open(example / "dist/x-1.0.tar.gz", "w:gz") as t:
        t.add(example / "blob.bin", "x-1.0/blob.bin")


@pytest.mark.parametrize("line, found", [("", False), ("unreadable = []", True), ('unreadable = ["**/*.png"]', True),
                                         ('unreadable = ["**/*.bin"]', False)])
def test_an_unreadable_file_needs_a_named_allowance_only_when_asked(cli, example, line, found):
    release_with(example, line)
    r = one(cli.check(example, "release")[1], "R-42")
    assert ("R-42.unreadable" in codes(r)) is found
    assert (r["status"] == "FAIL") is found or not found
    code, out, _ = cli("release", "audit", "--repo", example)
    assert ("(unreadable)" in out) is found and (code != 0) is found
