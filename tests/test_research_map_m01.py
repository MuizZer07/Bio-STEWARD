import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest
from jsonschema import Draft202012Validator

from conftest import REPO
from steward import charts
from steward.ledger import Ledger
from steward.models import RunSection, load_config
from steward.research_map import KINDS

GOLDEN = REPO / "tests/golden/research-map"
NS = {"svg": "http://www.w3.org/2000/svg"}


def _svg(text):
    tree = ElementTree.fromstring(text)
    assert tree.findtext("svg:title", namespaces=NS) == "Research map"
    assert tree.findtext("svg:desc", namespaces=NS)
    assert "@media (prefers-color-scheme: dark)" in text
    for element in tree.iter():
        assert element.tag.split("}")[-1] != "script"
        for attr, value in element.attrib.items():
            attr = attr.split("}")[-1]
            assert not attr.lower().startswith("on")
            assert attr != "href" or value.startswith("#")
    return tree


@pytest.mark.parametrize("name", ["toy-expression-benchmark", "biology-geo"])
def test_worked_example_goldens(cli, name, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("research map used the network")

    monkeypatch.setattr("socket.socket.connect", offline)
    monkeypatch.setattr("socket.getaddrinfo", offline)
    root = REPO / "examples" / name
    code, out, err = cli("research", "map", "--format", "json", "--repo", root)
    assert (code, err) == (0, "")
    assert out == (GOLDEN / f"{name}.json").read_text(encoding="utf-8")
    doc = json.loads(out)
    schema = json.loads((REPO / "schemas/steward.research_map-0.1.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(doc)
    assert doc["schema"] == "steward.research_map/0.1"
    kinds = [KINDS.index(n["kind"]) for n in doc["nodes"]]
    assert kinds == sorted(kinds)
    assert all((root / n["path"]).is_file() and not Path(n["path"]).is_absolute() for n in doc["nodes"])
    assert all(e["from"] in {n["id"] for n in doc["nodes"]} and e["to"] in {n["id"] for n in doc["nodes"]}
               for e in doc["edges"])

    code, out, err = cli("research", "map", "--format", "svg", "--repo", root)
    assert (code, err) == (0, "")
    assert out == (GOLDEN / f"{name}.svg").read_text(encoding="utf-8")
    desc = _svg(out).findtext("svg:desc", namespaces=NS)
    for node in doc["nodes"]:
        assert node["id"] in desc
    for edge in doc["edges"]:
        assert f"{edge['from']} → {edge['to']} ({edge['relation']})" in desc
    if name == "biology-geo":
        assert out == (REPO / "docs/assets/research-map.svg").read_text(encoding="utf-8")


def test_dead_end_contradiction_supersession_and_stale_inputs(cli, example):
    def write(rel, data):
        path = example / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")

    with (example / "steward.toml").open("a", encoding="utf-8") as config:
        config.write("\n[research]\n[studies]\n")
    write("development/studies/study.toml", '''
schema = "steward.study/1"
id = "study"
title = "Study"
results = [{path = "results/negative.tsv"}, {path = "results/missing.tsv"}]
''')
    write("development/research/dead.toml", '''
schema = "steward.research/1"
id = "dead"
title = "A dead end <script> & café"
kind = "dead-end"
date = 2026-11-28
relates = ["study"]
[dead_end]
results = ["results/negative.tsv", "run:trial", "results/missing.tsv"]
decision = "stop"
''')
    write("results/negative.tsv", "observed")
    previous = hashlib.sha256(b"previous").hexdigest()
    data = f'''
schema = "steward.validation/0.1"
kind = "replication"
by = "Example"
study = "study"
evidence = {{file = "results/negative.tsv", sha256 = "{previous}"}}
claim = {{text = "The original outcome holds", paper = "main", section = "Results"}}
'''
    write("development/validation/VAL-1.toml", data + '''
id = "VAL-1"
outcome = "contradicts"
dated = 2026-11-27
''')
    write("development/validation/VAL-2.toml", data + '''
id = "VAL-2"
outcome = "inconclusive"
dated = 2026-11-28
supersedes = "VAL-1"
''')
    cfg = load_config(example)
    runs = Ledger(example / RunSection().ledger, "runs", cfg.steward.repo_id)
    runs.append("started", {"run": "trial", "contract": "expr-clf", "inputs": {"results/negative.tsv": previous}})
    runs.append("outcome", {"run": "trial", "status": "finished", "outputs": {"results/negative.tsv": previous}})

    code, out, err = cli("research", "map", "--repo", example, "--format", "json")
    assert (code, err) == (0, "")
    doc = json.loads(out)
    nodes = {n["id"]: n for n in doc["nodes"]}
    assert nodes["research record:dead"]["marks"] == ["dead-end"]
    assert nodes["validation:VAL-1"]["marks"] == ["contradicts", "superseded", "stale"]
    assert nodes["run:trial"]["marks"] == ["stale"]
    assert nodes["result:results/negative.tsv"]["marks"] == ["stale"]
    assert [n["id"] for n in doc["nodes"] if n["kind"] == "validation"] == ["validation:VAL-2", "validation:VAL-1"]
    triples = {(e["from"], e["to"], e["relation"]) for e in doc["edges"]}
    assert {
        ("result:results/negative.tsv", "run:trial", "run"),
        ("result:results/negative.tsv", "study:study", "study"),
        ("research record:dead", "run:trial", "dead-end evidence"),
        ("validation:VAL-1", "result:results/negative.tsv", "evidence"),
        ("validation:VAL-1", "paper:main", "claim"),
        ("validation:VAL-2", "validation:VAL-1", "supersedes"),
    } <= triples
    assert not any(e[1] == "result:results/missing.tsv" for e in triples)
    assert {ref["path"] for ref in doc["dangling"] if ref["reference"] == "results/missing.tsv"} == {
        "development/research/dead.toml", "development/studies/study.toml",
    }

    code, out, err = cli("research", "map", "--repo", example)
    assert (code, err) == (0, "")
    assert "    → run:trial (dead-end evidence)" in out and "[contradicts, superseded, stale]" in out
    assert "Dangling references" in out
    code, out, err = cli("research", "map", "--repo", example, "--format", "svg")
    assert (code, err) == (0, "")
    tree = _svg(out)
    labels = [e.text for e in tree.findall(".//svg:text", NS)]
    assert any("dead-end" in label for label in labels) and any("contradicts" in label for label in labels)
    assert "map-dead-end" in out and "stroke-dasharray" in out and "map-warning-label" in out
    assert "<script>" not in out


def test_large_svg_counts_omitted_nodes_and_keeps_full_description():
    nodes = [{"id": f"study:study-{n}", "kind": "study", "title": f"Study {n}", "state": "active", "marks": []}
             for n in range(charts.MAP_LIMIT + 2, 0, -1)]
    svg = charts.research_map({"nodes": nodes, "edges": [], "dangling": []})
    desc = _svg(svg).findtext("svg:desc", namespaces=NS)
    assert "2 nodes omitted from the drawing to keep columns readable" in svg
    assert all(node["id"] in desc for node in nodes)


@pytest.mark.parametrize("name", ["biology-geo", "toy-expression-benchmark"])
def test_benchmark_contract_record_edges(cli, name, tmp_path):
    import shutil

    from test_interface_w02 import _check_golden, _valid

    root = tmp_path / name
    toy = REPO / "examples" / "toy-expression-benchmark"
    shutil.copytree(REPO / "examples" / name, root)
    contract = root / "benchmarks/expr-clf.contract.toml"
    prior = root / "development/prior_work/expr-clf.prior.toml"
    if name == "biology-geo":
        for relative in (contract.relative_to(root), prior.relative_to(root)):
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(toy / relative, root / relative)
        study_id = "pd-substantia-nigra"
    else:
        study_id = "example-study"
        study = root / f"development/studies/{study_id}.toml"
        study.parent.mkdir(parents=True, exist_ok=True)
        study.write_text(f'schema = "steward.study/1"\nid = "{study_id}"\ntitle = "Example study"\n')
        with (root / "steward.toml").open("a", encoding="utf-8") as config:
            config.write("\n[studies]\n")

    original = contract.read_text()
    line_end = original.index("\n", original.index("schema"))
    contract.write_text(original[:line_end] + f'\nstudy = "{study_id}"\nprior_work = "expr-clf"'
                        + original[line_end:])
    code, out, err = cli("research", "map", "--repo", root, "--format", "json")
    assert code == 0 and not err
    doc = _valid(json.loads(out))
    edges = [edge for edge in doc["edges"] if edge["from"] == "benchmark:expr-clf"
             and edge["relation"] in ("study", "prior work")]
    assert {edge["to"] for edge in edges} == {f"study:{study_id}", "prior work:expr-clf"}
    _check_golden(f"{name}.c03-benchmark-edges.json", edges)
    _, svg, _ = cli("research", "map", "--repo", root, "--format", "svg")
    desc = _svg(svg).findtext("svg:desc", namespaces=NS)
    assert all(f"{edge['from']} → {edge['to']} ({edge['relation']})" in desc for edge in edges)
