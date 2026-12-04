"""Build a local research graph from the project's declared records."""

from collections import defaultdict
import re
import tomllib
from pathlib import Path
from typing import Literal

from . import records, validation
from .compare import CompareError, _runs
from .cockpit_actions import action, project_path
from .displays import DisplaysFile
from .evidence import ClaimsFile
from .fsutil import escapes_root, matching_files
from .models import Contract, PaperSpec, PriorWork, RunSection, SENTINELS, StewardConfig, identifier_ok
from .newest import newest_first, when_key
from .talk import TalkPlan
from .values import KEY, ValuesFile

Kind = Literal["question", "research record", "prior work", "study", "benchmark", "run",
               "result", "validation", "paper", "talk"]
KINDS = ("question", "research record", "prior work", "study", "benchmark", "run",
         "result", "validation", "paper", "talk")
_VALUE_KEYS = re.compile(r"\{(" + KEY.removeprefix("^").removesuffix("$") + r")\}")


class _Map:
    def __init__(self, root: Path):
        self.root = root
        self.nodes = {}
        self.dates = {}
        self.by_name = defaultdict(list)
        self.by_path = defaultdict(list)
        self.refs = []
        self.edges = set()
        self.dangling = set()
        self.digests = {}
        self.result_hashes = {}

    def exists(self, path: str) -> bool:
        if escapes_root(path) or not Path(path).parts or "\0" in path or ".git" in Path(path).parts:
            return False
        try:
            with records.open_rel(self.root, path):
                return True
        except OSError:
            return False

    def digest(self, path: str) -> str | None:
        if path not in self.digests:
            try:
                self.digests[path] = records._sha_file(self.root, path) if self.exists(path) else None
            except OSError:
                self.digests[path] = None
        return self.digests[path]

    def record(self, path, model):
        if self.exists(path):
            try:
                return model.model_validate(tomllib.loads(records.read_rel(self.root, path).decode("utf-8")))
            except (OSError, ValueError, RecursionError):
                pass
        return None

    def add(self, kind: Kind, name: str, title: str, path: str, state: str, *, dated=None, marks=()) -> str:
        node = f"{kind}:{name}"
        if node in self.nodes:
            node = f"{node}@{path}"
        path = Path(path).as_posix()
        self.nodes[node] = dict(id=node, kind=kind, title=title, path=path, state=state, marks=list(marks))
        self.dates[node] = dated
        self.by_name[kind, name].append(node)
        if kind not in ("question", "run"):
            self.by_path[Path(path).as_posix()].append(node)
        return node

    def changed(self, path, sha) -> bool:
        return isinstance(sha, str) and sha not in SENTINELS and self.digest(path) != sha

    def stale(self, node):
        marks = self.nodes[node]["marks"]
        if "stale" not in marks:
            marks.append("stale")

    def ref(self, node, target, relation, *kinds: Kind, path=None):
        if isinstance(target, str) and target and target not in SENTINELS:
            prefix, sep, name = target.partition(":")
            if sep and prefix in kinds:
                kinds, target = (prefix,), name
            self.refs.append((node, target, relation, kinds, path or self.nodes[node]["path"]))

    def edge(self, source, target, relation):
        self.edges.add((source, target, relation))

    def missing(self, node, reference, relation, path=None, reason="missing"):
        self.dangling.add((node, reference, relation, path or self.nodes[node]["path"], reason))

    def result(self, owner, path, relation, *, produced_by=None, dated=None, sha=None):
        if not self.exists(path):
            self.missing(owner, path, relation)
            return
        path = Path(path).as_posix()
        result = f"result:{path}"
        if result not in self.nodes:
            self.add("result", path, Path(path).name, path, "recorded", dated=dated)
        if when_key(dated) > when_key(self.dates[result]):
            self.dates[result] = dated
        if isinstance(sha, str):
            date_key = when_key(dated)
            when, hashes = self.result_hashes.get(result, ((0, 0), set()))
            if date_key > when:
                when, hashes = date_key, set()
            if date_key == when:
                hashes.add(sha)
                self.result_hashes[result] = when, hashes
        if produced_by:
            self.edge(result, owner, produced_by)
        else:
            self.edge(owner, result, relation)

    def document(self):
        for node, (_, hashes) in self.result_hashes.items():
            if self.digest(self.nodes[node]["path"]) not in hashes:
                self.stale(node)
        for node, target, relation, kinds, path in self.refs:
            options = [item for kind in kinds for item in self.by_name[kind, target]]
            file = target.split("#", 1)[0]
            if not options and not escapes_root(file):
                options = [item for item in self.by_path[Path(file).as_posix()]
                           if not kinds or self.nodes[item]["kind"] in kinds]
            if len(options) == 1:
                self.edge(node, options[0], relation)
            elif options:
                self.missing(node, target, relation, path, "ambiguous")
            elif not identifier_ok(target) and "://" not in target and not self.exists(file):
                self.missing(node, target, relation, path)
        ordered = newest_first(self.nodes.values(), lambda node: self.dates[node["id"]], lambda node: node["id"])
        return {
            "nodes": sorted(ordered, key=lambda node: KINDS.index(node["kind"])),
            "edges": [{"from": source, "to": target, "relation": relation}
                      for source, target, relation in sorted(self.edges)],
            "dangling": [{"from": source, "reference": target, "relation": relation, "path": path, "reason": reason}
                         for source, target, relation, path, reason in sorted(self.dangling)],
        }


def _research(graph, cfg, bibliography):
    if cfg.research is None:
        return
    def source_ref(node, target, relation):
        if target in bibliography:
            for prior in bibliography[target]:
                graph.edge(node, prior, relation)
        elif "/" in target and not identifier_ok(target):
            graph.ref(node, target, relation)

    for name, (path, rec) in records.load_research(graph.root, cfg)[0].items():
        marks = ("dead-end",) if rec.kind == "dead-end" else ()
        node = graph.add("research record", name, rec.title, path, rec.status, dated=rec.date, marks=marks)
        for target in rec.relates:
            graph.ref(node, target, "relates", "study", "paper")
        if rec.review:
            question = graph.add("question", f"research:{name}", rec.review.question, path, rec.status, dated=rec.date)
            graph.edge(node, question, "question")
            for source in rec.review.sources:
                source_ref(node, source.id, "source")
        for contribution in rec.contributions:
            for target in contribution.nearest:
                source_ref(node, target, "nearest")
            for target in contribution.own_overlap:
                graph.ref(node, target, "overlap", "study", "paper")
        for gap in rec.gaps:
            if gap.source:
                source_ref(node, gap.source, "source")
        if rec.dead_end:
            for target in rec.dead_end.results:
                graph.ref(node, target, "dead-end evidence", "result", "run", "study")
            for option in rec.dead_end.options:
                for target in option.evidence:
                    graph.ref(node, target, "option evidence", "result", "run", "study", "prior work")


def _studies(graph, cfg):
    by_accession = defaultdict(set)
    if cfg.studies is None:
        return by_accession
    for name, (path, study) in records.load_studies(graph.root, cfg)[0].items():
        node = graph.add("study", name, study.title, path, study.status)
        for relation, file in records.study_files(study):
            if relation == "result":
                graph.result(node, file.path, relation, produced_by="study", sha=file.sha256)
            else:
                graph.ref(node, file.path, "input" if relation.startswith("input ") else relation)
            if graph.changed(file.path, file.sha256):
                graph.stale(node)
        graph.ref(node, study.references.chromosome_sizes, "chromosome sizes")
        if study.samples:
            for matrix in study.samples.matrix:
                graph.ref(node, matrix.path, "sample matrix")
        for inp in study.inputs:
            if inp.accession:
                by_accession[inp.accession].add(node)
            mapping = inp.references.mapping if inp.references else None
            if mapping:
                graph.ref(node, mapping.path, "mapping")
                if graph.changed(mapping.path, mapping.sha256):
                    graph.stale(node)
        for paper in study.papers:
            graph.ref(node, paper, "paper", "paper")
        for dep in study.depends_on:
            graph.ref(node, dep, "depends on", "study")
    return by_accession


def _benchmarks(graph, cfg):
    baselines = []
    for path in matching_files(graph.root, cfg.paths.contracts):
        contract = graph.record(path, Contract)
        if contract is None:
            continue
        node = graph.add("benchmark", contract.id, contract.title, path, contract.analysis)
        graph.ref(node, contract.study, "study", "study")
        graph.ref(node, contract.prior_work, "prior work", "prior work")
        baselines.extend((node, baseline.reference) for baseline in contract.baselines
                         if identifier_ok(baseline.reference))
        if contract.results:
            graph.result(node, contract.results.file, "result")
        if contract.comparison and contract.comparison.output:
            graph.result(node, contract.comparison.output, "comparison result")
        for split in contract.splits.sets:
            graph.ref(node, split.ids_file, "split")
        graph.ref(node, contract.splits.metadata, "sample metadata")
        if contract.exclusions:
            graph.ref(node, contract.exclusions.excluded_ids_file, "excluded IDs")
        for leak in (contract.leakage or {}).values():
            if not isinstance(leak, str):
                graph.ref(node, leak.evidence, "leakage evidence")
        if contract.llm_eval:
            graph.ref(node, contract.llm_eval.cases, "evaluation cases")
    bibliography = defaultdict(set)
    for path in matching_files(graph.root, cfg.paths.prior_work):
        prior = graph.record(path, PriorWork)
        if prior is None:
            continue
        node = graph.add("prior work", prior.id, prior.question, path, "recorded")
        question = graph.add("question", f"prior work:{prior.id}", prior.question, path, "recorded")
        graph.edge(node, question, "question")
        bibliography[prior.id].add(node)
        for work in prior.works:
            for name in (work.id, work.identifier):
                if name not in SENTINELS:
                    bibliography[name].add(node)
        for difference in prior.claimed_differences:
            if isinstance(difference.evidence, list):
                for target in difference.evidence:
                    graph.ref(node, target.removeprefix("contract:"), "evidence", "benchmark")
    for node, ref in baselines:
        for prior in bibliography.get(ref, ()):
            graph.edge(node, prior, "baseline")
    return bibliography


def _run_records(graph, cfg):
    path = (cfg.run or RunSection()).ledger
    if not graph.exists(path):
        return
    try:
        runs = _runs(graph.root, cfg, lambda rel: records.read_rel(graph.root, rel))
    except (CompareError, OSError, ValueError, RecursionError):
        return
    for name, entries in newest_first(runs.items(), lambda item: item[1][0].get("time"), lambda item: item[0]):
        start, outcome = entries[0], entries[-1]
        if start.get("kind") != "started":
            continue
        terminal = outcome.get("kind")
        state = outcome.get("status") or ("interrupted" if terminal == "interrupted" else "running")
        node = graph.add("run", name, str(start.get("label") or name), path, str(state), dated=start.get("time"))
        details = graph.nodes[node]
        details.update(run_id=name, **action(graph.root, "open_run", name))
        graph.ref(node, start.get("contract"), "contract", "benchmark")
        for field in ("inputs", "code"):
            inputs = start.get(field)
            if isinstance(inputs, dict):
                if field == "inputs":
                    details["inputs"] = [file for file in sorted(inputs, reverse=True) if project_path(graph.root, file)]
                for file, sha in inputs.items():
                    graph.ref(node, file, "input" if field == "inputs" else "code")
                    if graph.changed(file, sha):
                        graph.stale(node)
        outputs = outcome.get("outputs")
        if terminal == "outcome" and isinstance(outputs, dict):
            details["outputs"] = [
                {"path": file, "state": "missing" if outputs[file] is None else "recorded"}
                for file in sorted(outputs, reverse=True) if project_path(graph.root, file)
            ]
            for file, sha in outputs.items():
                if sha is None:
                    graph.ref(node, file, "declared output", "result")
                else:
                    graph.result(node, file, "output", produced_by="run", dated=outcome.get("time"), sha=sha)


def _publications(graph, cfg, claims, bibliography, by_accession):
    values = {name: graph.record(paper.rel(paper.values), ValuesFile) for name, paper in cfg.paper.items()}

    def value_sources(book, key):
        seen = set()
        pending = [key]
        while pending:
            key = pending.pop()
            if key in seen or key not in book.values:
                continue
            seen.add(key)
            value = book.values[key]
            if value.source:
                yield value.source
            elif value.derive:
                pending.extend(_VALUE_KEYS.findall(value.derive))

    def value_ref(node, key, relation, scope=None, path=None):
        found = [(name, book) for name, book in values.items()
                 if (scope is None or name == scope) and book is not None and key in book.values]
        if not found:
            graph.missing(node, f"value:{key}", relation, path)
        for name, book in found:
            source_path = cfg.paper[name].rel(cfg.paper[name].values)
            for source in value_sources(book, key):
                graph.ref(node, source, relation, path=source_path)
            if scope != name:
                graph.ref(node, name, relation, "paper", path=path)

    def claim_ref(node, key, relation, path=None):
        if key not in claims:
            graph.missing(node, f"claim:{key}", relation, path)
            return
        claim = claims[key]
        source_path = cfg.evidence.claims
        graph.ref(node, claim.source, relation, path=source_path)
        graph.ref(node, claim.contract, relation, "benchmark", path=source_path)
        for run in claim.runs:
            graph.ref(node, run, relation, "run", path=source_path)
        if claim.value_key:
            value_ref(node, claim.value_key, relation, path=source_path)

    def evidence_refs(node, refs, scope, display_path):
        displays = None
        if any(ref.startswith("display:") for ref in refs):
            displays = graph.record(display_path, DisplaysFile)

        for ref in refs:
            prefix, sep, target = ref.partition(":")
            if prefix == "value" and sep:
                value_ref(node, target, "value", scope)
            elif prefix == "display" and sep:
                if displays is None or target not in displays.displays:
                    graph.missing(node, ref, "display")
                else:
                    display = displays.displays[target]
                    for file in (display.output, display.script, *display.inputs):
                        graph.ref(node, file, "display", path=display_path)
            elif prefix == "claim" and sep:
                claim_ref(node, target, "claim")
            elif prefix in ("contract", "run", "paper", "study", "result") and sep:
                graph.ref(node, target, prefix, "benchmark" if prefix == "contract" else prefix)
            elif not sep or ref.startswith("./"):
                graph.ref(node, ref, "evidence")

    for name, paper in cfg.paper.items():
        path = paper.rel(paper.spec)
        spec = graph.record(path, PaperSpec)
        if spec is None:
            continue
        title = spec.title_candidates[0] if isinstance(spec.title_candidates, list) and spec.title_candidates else name
        node = graph.add("paper", name, title, path, paper.mode)
        for question in spec.questions:
            target = graph.add("question", f"paper:{name}:{question.id}", question.text, path, paper.mode)
            graph.edge(node, target, "question")
        for contribution in spec.contributions:
            if isinstance(contribution.evidence, list):
                evidence_refs(node, contribution.evidence, name, paper.rel(paper.displays))
        if values[name]:
            for key in values[name].values:
                value_ref(node, key, "value", name)
    for name, talk in cfg.talk.items():
        path = talk.rel(talk.plan)
        plan = graph.record(path, TalkPlan)
        if plan is None:
            continue
        node = graph.add("talk", name, name, path, plan.stage)
        graph.ref(node, talk.paper, "paper", "paper", path="steward.toml")
        paper = cfg.paper.get(talk.paper)
        display_path = paper.rel(paper.displays) if paper else talk.rel(talk.displays)
        evidence_refs(node, [*plan.evidence, *(ref for claim in plan.claims for ref in claim.evidence)],
                      talk.paper, display_path)

    for item in validation.load(graph.root, cfg).records:
        rec = item.rec
        node = graph.add("validation", rec.id, rec.claim.text, item.rel, rec.outcome, dated=rec.dated,
                         marks=("contradicts",) if rec.outcome == "contradicts" else ())
        if not item.current:
            graph.nodes[node]["marks"].append("superseded")
        if rec.evidence.file and graph.changed(rec.evidence.file, rec.evidence.sha256):
            graph.stale(node)
        graph.ref(node, rec.study, "study", "study")
        graph.ref(node, rec.supersedes, "supersedes", "validation")
        graph.ref(node, rec.evidence.file, "evidence")
        if rec.evidence.doi:
            for prior in bibliography.get(f"doi:{rec.evidence.doi}", ()):
                graph.edge(node, prior, "evidence")
        if rec.evidence.accession:
            for study in by_accession.get(rec.evidence.accession, ()):
                graph.edge(node, study, "evidence")
        graph.ref(node, rec.claim.paper, "claim", "paper")
        if rec.claim.claim_map:
            claim_ref(node, rec.claim.claim_map, "claim")
        if rec.claim.value:
            value_ref(node, rec.claim.value, "claim")


def document(root: Path, cfg: StewardConfig) -> dict:
    graph = _Map(root)
    claims = graph.record(cfg.evidence.claims, ClaimsFile) if cfg.evidence else None
    bibliography = _benchmarks(graph, cfg)
    _research(graph, cfg, bibliography)
    _run_records(graph, cfg)
    by_accession = _studies(graph, cfg)
    _publications(graph, cfg, {claim.id: claim for claim in claims.claims} if claims else {}, bibliography, by_accession)
    return graph.document()


def _printable(text: str) -> str:
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", text)


def render(doc: dict) -> str:
    out = ["Research map"]
    outgoing = defaultdict(list)
    for edge in doc["edges"]:
        outgoing[edge["from"]].append(edge)
    if not doc["nodes"]:
        out.append("No research records to map.")
    last = None
    for node in doc["nodes"]:
        if node["kind"] != last:
            last = node["kind"]
            out.extend(("", last.capitalize()))
        marks = f" [{', '.join(node['marks'])}]" if node["marks"] else ""
        out.append(f"  {node['id']}  {node['title']} ({node['state']}){marks}  {node['path']}")
        for edge in outgoing[node["id"]]:
            out.append(f"    → {edge['to']} ({edge['relation']})")
    if doc["dangling"]:
        out.extend(("", "Dangling references"))
        for ref in doc["dangling"]:
            out.append(f"  {ref['path']}  {ref['from']} → {ref['reference']} ({ref['relation']}, {ref['reason']})")
    return "\n".join(map(_printable, out)) + "\n"
