"""1.8.0 (STW-099): which tumour is it, and are the read files usable. The code is LineOrigin's; these tests hold the border."""

import ast
import gzip
import hashlib
import json
import re

import pytest

from conftest import REPO, codes
from steward import identity
from steward import study_paper as sp
from test_v0120_features import xproj  # noqa: F401
from test_v180_recipes import setting, stand_in, study  # noqa: F401
from test_v180_study_question import QUESTION, asked, check  # noqa: F401

BORROWED = {"studies.py": "08e3a9f5c83c38fe7645b879a7d94e9f199331a9a055a39fc9a1a53f455e6d99", "files.py": "8dd081c4ce3b9c414bcacf3ef165a8a3fa8c049c8cfff45874a2e151faf96476",
            "_data.py": "29858651e5c1af8e763da61db0e6a557fe360a076d9081770c165d64f4440ff8", "data/table.tsv": "5b289ab9eb3afcc05e4b3b67d6e6194eedaa087e27cbcb1a9eadf905aa5b1c48"}
SRC = REPO / "src/steward"
A, B = "GSE295063", "PRJNA775970"          # tumour A; tumour C


def test_the_borrowed_files_are_unchanged():
    for name, sha in BORROWED.items():
        assert hashlib.sha256((SRC / "_lineorigin" / name).read_bytes()).hexdigest() == sha, name
        assert f"`{sha[:8]}`" in (SRC / "_lineorigin/NOTICE.md").read_text()


def test_only_one_module_uses_them():
    for p in SRC.rglob("*.py"):
        if "_lineorigin" in p.parts or p.name == "identity.py":
            continue
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
            assert "_lineorigin" not in " ".join([*names, getattr(node, "module", "") or ""]), p


def test_a_tumour_with_its_sources():
    said = identity.said(identity.look([A])[0])
    assert "MC38 tumour A" in said and "Costa 2026 says A, Wilder 2026 says A; they agree" in said


def test_the_same_marks_are_not_two_answers():
    assert "not two independent answers" in identity.said(identity.look([B])[0])


def test_not_in_the_table_is_never_good_news():
    said = identity.said(identity.look(["GSE3585"])[0])
    assert "says nothing about its data" in said and not re.search(r"\b(clean|ok|fine|pass|passed|no problem|safe)\b", said, re.I)


@pytest.mark.parametrize("text, want", [("MC38 tumours", True), ("MC-38 cells", True), ("mc38-OVA", True), ("MC\u201138", True), ("MC380", False), ("SMC38", False), ("B16", False)])
def test_when_to_ask(text, want):
    assert identity.asks(text) is want


def named(root, *numbers):
    """The question's study, with public numbers at its inputs."""
    p = root / "studies/q/claims.toml"
    n = iter(numbers)
    p.write_text(re.sub(r"(inputs\.\w+ = \{ path = [^}]*?) \}", lambda m: f'{m[1]}, study = "{x}" }}' if (x := next(n, None)) else m[0], p.read_text()))
    return p


def test_the_answer_is_in_the_plan_and_on_the_page(cli, asked):
    named(asked, A)
    code, out, err = cli("study", "claims", "q")
    assert code == 0 and "MC38 tumour A" in out, err
    assert "MC38 tumour A" in cli("study", "plan", "q", "--fix")[1]
    kept = json.loads((asked / "studies/q/plan.json").read_text())["plans"][0]["identity"][0]
    assert kept["asked"] == A and kept["answer"] == "A" and kept["table_sha256"] == BORROWED["data/table.tsv"] and kept["version"] == "0.5.0"
    assert cli("study", "go", "q", "--yes", "Ada: yes")[0] == 0 and cli("study", "page", "q")[0] == 0
    page = (asked / "studies/q/page.md").read_text()
    assert "## Which tumour is it?" in page and "the same owner" in page and "changes no verdict" in page and "CC BY 4.0" in page


def test_the_fingerprint_covers_the_answer_and_a_later_table_changes_no_plan(cli, asked, monkeypatch):
    named(asked, A)
    assert cli("study", "plan", "q", "--fix")[0] == 0
    p = asked / "studies/q/plan.json"
    before = p.read_text()
    monkeypatch.setattr(identity, "table_sha256", lambda: "0" * 64)
    assert "already fixed" in cli("study", "plan", "q", "--fix")[1]
    p.write_text(before.replace('"answer": "A"', '"answer": "B"'))
    assert "CHANGED since it was fixed" in cli("study", "plan", "q")[1]
    assert "R-75.plan_changed" in [c for r in cli.check(asked, "studies")[1]["verdict"]["results"] if r["rule"] == "R-75" for c in codes(r)]


def test_two_tumours_stop_the_plan_until_somebody_says_why(cli, asked):
    p = named(asked, A, B)
    code, _, err = cli("study", "plan", "q", "--fix")
    assert code != 0 and "different tumours" in err and "A, C" in err and not (asked / "studies/q/plan.json").exists()
    p.write_text(p.read_text() + '\n[identity]\nwhy = "We want to know whether both answer alike."\n')
    assert cli("study", "plan", "q", "--fix")[0] == 0
    assert cli("study", "go", "q", "--yes", "Ada: yes")[0] == 0 and cli("study", "page", "q")[0] == 0
    assert "We want to know whether both answer alike." in (asked / "studies/q/page.md").read_text()


def test_other_and_mixed_warn_and_do_not_stop():
    from steward._lineorigin.studies import table

    for kind in ("other", "mixed"):
        number = next(s.study for s in table() if s.tumor == kind)
        seen = identity.look([number, A])
        assert identity.warnings(seen) and not identity.different(seen)


def test_a_study_without_numbers_keeps_its_fingerprint_and_is_asked_when_it_speaks_of_the_line(cli, asked):
    p = asked / "studies/q/claims.toml"
    claims = sp.parse_claims(p.read_bytes())
    assert claims.digest() == claims.digest([])
    assert "MC38" not in cli("study", "claims", "q")[1]
    p.write_text(p.read_text().replace("Does the drug lower defence genes?", "Does the drug lower defence genes in MC38?").replace('id = "GSE1"', 'id = "our own data"'))
    assert "nobody looked up which one" in cli("study", "claims", "q")[1]


# ---------------------------------------------------------------- read files
def reads(path, name, side, n=60, length=100, colon=True, zipped=True):
    seq = "ACGT" * (length // 4)
    text = "".join(f"@{name}:{i}{f' {side}:N:0:AAA' if side else ''}\n{seq}\n+\n{'I' * len(seq)}\n" for i in range(n))
    path.write_bytes(gzip.compress(text.encode(), mtime=0) if zipped else text.encode())


def test_a_folder_of_read_files(cli, tmp_path):
    reads(tmp_path / "a_R1.fastq.gz", "a", 1)
    reads(tmp_path / "a_R2.fastq.gz", "a", 2, length=96)
    reads(tmp_path / "b.fq", "b", 0, zipped=False)
    (tmp_path / "copy.fq").write_bytes((tmp_path / "b.fq").read_bytes())
    (tmp_path / "empty.fastq").write_bytes(b"")
    (tmp_path / "torn.fastq.gz").write_bytes(b"\x1f\x8b\x08\x00 not packed")
    (tmp_path / "web.fastq").write_text("<html>not found</html>\n")
    (tmp_path / "link.fastq.gz").symlink_to(tmp_path / "a_R1.fastq.gz")
    (tmp_path / "both.fastq").write_text("".join(f"@r{i}/{s}\nACGTACGT\n+\nIIIIIIII\n" for i in range(9) for s in (1, 2)))
    (tmp_path / "notes.txt").write_text("x")
    code, out, _ = cli("study", "files", str(tmp_path))
    row = {(line.split() or [""])[0]: line for line in out.splitlines() if line.strip()}
    assert code != 0 and "pair 1" in row["a_R1.fastq.gz"] and "pair 1" in row["a_R2.fastq.gz"] and " 96" in row["a_R2.fastq.gz"]
    assert "a copy?" in row["copy.fq"] and "empty" in row["empty.fastq"] and "damaged" in row["torn.fastq.gz"] and "does not begin" in row["web.fastq"] and "share a name" in row["both.fastq"]
    assert "the same file as a_R1.fastq.gz" in row["link.fastq.gz"] and "both reads" in row["both.fastq"] and "notes.txt" not in out
    assert "Without a partner: b.fq" in out and "stays unseen" in out


def test_good_files_give_no_trouble_and_single_cells_are_seen(cli, tmp_path):
    reads(tmp_path / "s_S1_L001_R1_001.fastq.gz", "s", 1, length=28)
    reads(tmp_path / "s_S1_L001_R2_001.fastq.gz", "s", 2, length=92)
    code, out, _ = cli("study", "files", str(tmp_path))
    assert code == 0 and "look like single cells" in out and "in s_S1_L001_R2_001.fastq.gz" in out


def test_nothing_to_look_at(cli, tmp_path):
    assert "no read files" in cli("study", "files", str(tmp_path))[2]
    assert cli("study", "files", str(tmp_path / "gone"))[0] != 0


def test_the_notices_name_what_was_borrowed():
    """`steward licence notices --write` lists packages only and would drop these lines."""
    text = (REPO / "THIRD_PARTY_NOTICES.md").read_text()
    for name in ("LineOrigin 0.5.0", "Costa 2026", "Wilder 2026", "Rodrigues 2026", "CC BY 4.0"):
        assert name in text


# ---------------------------------------------------------------- the independent review
def page(cli, root):
    assert cli("study", "plan", "q", "--fix")[0] == 0 and cli("study", "go", "q", "--yes", "Ada: yes")[0] == 0 and cli("study", "page", "q")[0] == 0
    return (root / "studies/q/page.md").read_text()


def write(p, old, new):
    text = p.read_text()
    assert old in text
    p.write_text(text.replace(old, new, 1))


def test_not_in_the_table_is_never_good_news_on_the_page(cli, asked):
    named(asked, "GSE3585")
    part = page(cli, asked).split("## What the table of tumours says")[1].split("## ")[0]
    assert "says nothing about its data" in part and "Input: genes/" in part and not re.search(r"\b(clean|ok|fine|pass|passed|no problem|safe)\b", part, re.I)


def test_a_reason_without_two_tumours_is_refused(cli, asked):
    p = named(asked, A)
    p.write_text(p.read_text() + '\n[identity]\nwhy = "no reason"\n')
    assert "take it away" in cli("study", "plan", "q", "--fix")[2]


def test_a_page_says_that_nobody_looked(cli, asked):
    write(asked / "studies/q/claims.toml", 'id = "GSE1"', 'id = "our own data"')
    write(asked / "studies/q/claims.toml", "Does the drug lower defence genes?", "Does the drug lower defence genes in MC38?")
    assert "nobody looked up which one" in cli("study", "plan", "q")[1]
    assert "nobody looked up which one" in cli("study", "plan", "q", "--fix")[1]
    assert "nobody looked up which one" in page(cli, asked)
    kept = asked / "studies/q/plan.json"
    doc = json.loads(kept.read_text())
    doc["plans"][0]["unknown"] = []
    kept.write_text(json.dumps(doc))
    assert "CHANGED since it was fixed" in cli("study", "plan", "q")[1]


def test_an_input_without_a_number_is_named(cli, asked):
    write(asked / "studies/q/claims.toml", "Does the drug lower defence genes?", "Does the drug lower defence genes in MC38?")
    named(asked, A)
    assert "No public number at sets/" in cli("study", "claims", "q")[1]


def test_numbers_can_stand_outside_the_inputs(cli, asked):
    p = asked / "studies/q/claims.toml"
    write(p, 'id = "GSE2"\ntaken = false', f'id = "{B}"\ntaken = true')
    assert "MC38 tumour C" in cli("study", "claims", "q")[1]                 # a dataset that was taken
    p.write_text(p.read_text() + f'\n[identity]\nnumbers = ["{A}"]\n')
    assert "different tumours" in cli("study", "plan", "q", "--fix")[2]


def test_a_later_table_does_not_stop_a_fixed_plan(cli, asked, monkeypatch):
    named(asked, A, "GSE186753")
    write(asked / "studies/q/claims.toml", "GSE186753", A)
    assert cli("study", "plan", "q", "--fix")[0] == 0
    now = identity.look([A])[0]
    monkeypatch.setattr(identity, "look", lambda numbers: [now, now.model_copy(update={"study": "X", "asked": "GSE9", "answer": "C"})])
    assert cli("study", "go", "q", "--yes", "Ada: yes")[0] == 0 and cli("study", "what-if", "q", "model=two")[0] == 0
    assert "tumour C" not in cli("study", "plan", "q")[1]


def test_the_doubts_of_the_sources_are_shown():
    said = identity.said(identity.look(["GSE241285"])[0])
    assert "Their notes:" in said and "MCA205" in said and "lineorigin_" not in said and "costa_2026" not in said


def test_one_study_under_two_numbers_is_one(cli, asked):
    assert len(identity.look(["PRJNA801871", "GSE195710"])) == 1
    for text, want in ((" gse295063 ", "GSE295063"), ("PMID:41904143", "41904143")):
        assert identity.number(text) == want
    for bad in ("GSM123", "SRP123456", "GSE0295063", "GSE\u0661\u0662\u0663\u0664", ""):
        with pytest.raises(ValueError, match="public number"):
            identity.number(bad)


def test_damage_in_the_part_that_was_read_is_found(cli, tmp_path):
    import random

    rng = random.Random(1)
    text = "".join(f"@r:{i} 1:N:0:A\n{''.join(rng.choice('ACGT') for _ in range(100))}\n+\n{''.join(rng.choice('ABCDEFGHI') for _ in range(100))}\n" for i in range(400))
    whole = gzip.compress(text.encode(), mtime=0)
    assert len(whole) < 262144
    (tmp_path / "good.fastq.gz").write_bytes(whole)
    (tmp_path / "bgzip.fastq.gz").write_bytes(gzip.compress(text[:text.index("@r:200 ")].encode(), mtime=0) + gzip.compress(text[text.index("@r:200 "):].encode(), mtime=0))
    (tmp_path / "half.fastq.gz").write_bytes(whole[:len(whole) // 2])
    (tmp_path / "flip.fastq.gz").write_bytes(whole[:9000] + bytes([whole[9000] ^ 255]) + whole[9001:])
    (tmp_path / "middle.fastq").write_text(text[:text.index("@r:9 ") + 40])
    (tmp_path / "head.fastq").write_text("@only:1\n")
    (tmp_path / "plain.fastq.gz").write_text(text.replace("@r:", "@p:"))
    (tmp_path / "packed.fastq").write_bytes(gzip.compress(text.replace("@r:", "@q:").encode()))
    (tmp_path / "x.fastq.bz2").write_bytes(b"BZh")
    out = cli("study", "files", str(tmp_path))[1]
    row = {(line.split() or [""])[0]: line for line in out.splitlines()}
    for name, want in {"half.fastq.gz": "cut off", "flip.fastq.gz": "", "middle.fastq": "middle of a read", "head.fastq": "cut off", "plain.fastq.gz": "not packed", "packed.fastq": "does not end in .gz"}.items():
        assert want in row[name] and not row[name].rstrip().endswith("100"), (name, row[name])
    assert row["good.fastq.gz"].rstrip().endswith("100") and row["bgzip.fastq.gz"].rstrip().endswith("100") and "Not looked at" in out and "x.fastq.bz2" in out


def test_one_bad_file_does_not_hide_the_folder_and_names_cannot_act(cli, tmp_path):
    reads(tmp_path / "a_R1.fastq.gz", "a", 1)
    (tmp_path / "locked.fastq").write_text("@x\nA\n+\nI\n")
    (tmp_path / "locked.fastq").chmod(0)
    reads(tmp_path / "\x1b[31mred\nrow.fastq", "b", 0, zipped=False)
    reads(tmp_path / ("n" * 200 + ".fastq"), "c", 0, zipped=False)
    out = cli("study", "files", str(tmp_path))[1]
    assert "\x1b" not in out and "\\x1b[31mred\\nrow.fastq" in out and "cannot be read" in out and "Without a partner: a_R1.fastq.gz" in out and max(map(len, out.splitlines())) < 200


def test_mates_and_cells_beside_ordinary_pairs(cli, tmp_path):
    reads(tmp_path / "s_S1_L001_R1_001.fastq.gz", "s", 1, length=28)
    reads(tmp_path / "s_S1_L001_R2_001.fastq.gz", "s", 2, length=92)
    reads(tmp_path / "bulk_R1.fastq.gz", "bulk", 1)
    reads(tmp_path / "bulk_R2.fastq.gz", "bulk", 2, length=96)
    reads(tmp_path / "z_R1.fastq.gz", "z", 1)
    reads(tmp_path / "z_R2.fastq.gz", "other", 2, length=96)
    out = cli("study", "files", str(tmp_path))[1]
    assert "The gene reads are in s_S1_L001_R2_001.fastq.gz." in out and out.count("do not start with the same read") == 2


def test_a_number_that_is_not_in_the_table_was_looked_up(cli, asked):
    write(asked / "studies/q/claims.toml", "Does the drug lower defence genes?", "Does the drug lower defence genes in MC38?")
    write(asked / "studies/q/claims.toml", 'id = "GSE2"\ntaken = false', 'id = "GSE3585"\ntaken = true')
    out = cli("study", "claims", "q")[1]
    assert "GSE3585: not in the table" in out and "nobody knows here which one" in out and "nobody looked up which one" not in out
    named(asked, "GSE3585", "GSE3585")
    text = page(cli, asked)
    assert "nobody knows here which one" in text and "nobody looked up which one" not in text


def test_a_plan_without_its_record_does_not_fit(cli, asked):
    p = named(asked, A, "GSE186753")
    write(asked / "studies/q/claims.toml", "GSE186753", A)
    assert cli("study", "plan", "q", "--fix")[0] == 0
    write(p, f', study = "{A}"', ', study = "GSE186753"')
    kept = asked / "studies/q/plan.json"
    doc = json.loads(kept.read_text())
    doc["plans"][0] |= {"identity": [], "sha256": sp.parse_claims(p.read_bytes()).digest()}
    kept.write_text(json.dumps(doc))
    assert cli("study", "go", "q", "--yes", "Ada: yes")[0] != 0
    assert "R-75.plan_changed" in [c for r in cli.check(asked, "studies")[1]["verdict"]["results"] if r["rule"] == "R-75" for c in codes(r)]


def test_good_files_with_odd_ends_and_a_damaged_partner(cli, tmp_path):
    read = "@a:1 1:N:0:A\nACGT\n+\nIIII\n"
    for name, text in {"blank": read + "\n", "two": read + "\n\n", "bare": read[:-1], "windows": read.replace("\n", "\r\n") + "\r\n", "void": read + "@a:2\n\n+\n\n"}.items():
        (tmp_path / f"{name}.fastq").write_bytes(text.replace("@a", f"@{name}").encode())
        (tmp_path / f"{name}z.fastq.gz").write_bytes(gzip.compress(text.replace("@a", f"@{name}z").encode()))
    (tmp_path / "long.fastq").write_text("@long\n" + "A" * 300000 + "\n+\n" + "I" * 300000 + "\n")
    code, out, _ = cli("study", "files", str(tmp_path))
    assert code == 0 and "may be very long, or this is no file of reads: long.fastq" in out, out
    reads(tmp_path / "p_R1.fastq.gz", "p", 1)
    reads(tmp_path / "p_R2.fastq.gz", "p", 2)
    (tmp_path / "p_R2.fastq.gz").write_bytes((tmp_path / "p_R2.fastq.gz").read_bytes()[:-20])
    out = cli("study", "files", str(tmp_path))[1]
    assert "cut off" in out and "partner: p_R1" not in out and "p_R1.fastq.gz," not in out


def test_two_halves_by_name_only_are_a_question(cli, tmp_path):
    reads(tmp_path / "a_1.fastq", "SRR1", 0, zipped=False)
    reads(tmp_path / "a_2.fastq", "SRR2", 0, zipped=False)
    code, out, _ = cli("study", "files", str(tmp_path))
    assert code == 0 and "a_1.fastq and a_2.fastq look like a pair by their names, but do not start with the same read" in out


def test_an_unnumbered_input_is_named_beside_a_number_that_is_not_in_the_table(cli, asked):
    p = asked / "studies/q/claims.toml"
    write(p, "Does the drug lower defence genes?", "Does the drug lower defence genes in MC38?")
    write(p, 'id = "GSE1"', 'id = "our own data"')
    p.write_text(re.sub(r"(inputs\.gene_sets = \{ path = [^}]*?) \}", r'\1, study = "GSE3585" }', p.read_text()))
    out = cli("study", "claims", "q")[1]
    assert "nobody knows here which one" in out and "No public number at genes/" in out


def test_no_page_for_a_list_that_changed_after_the_plan(cli, asked):
    p = named(asked, A)
    write(p, "[[steps]]", "[[steps]]")
    p.write_text(re.sub(r'(\[\[claims\]\]\nid = "[^"]+")', r'\1\ncould_not_run = "the data are not public"', p.read_text()))
    assert cli("study", "plan", "q", "--fix")[0] == 0 and cli("study", "page", "q")[0] == 0
    write(p, f'study = "{A}"', 'study = "GSE186753"')
    code, _, err = cli("study", "page", "q")
    assert code != 0 and "not the ones that were fixed" in err


@pytest.mark.parametrize("text, good", [("@a\nAC\n+\nII\n\n\n", True), ("@a\nAC\n+\n\n", False), ("@a\nAC\n\n\n", False), ("@a\n\n\n\n", False), ("@b\nAC\n+\nII\n@a\n\n+\n\n", True)])
def test_empty_lines_do_not_hide_a_cut(text, good):
    assert (identity._broken(text.encode(), True) == "") is good
