"""1.3 candidate review (STW-082): batched task history with merges and subdirectory projects, the reference-notice
agent row, sprint decision defaults, and the R-95 / R-96 document checks."""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
from pathlib import Path

import pytest

from steward import cockpit
from steward.models import FigureQualitySection
from test_v130_references import linked, world  # noqa: F401  (fixtures)


def git(root, *args, date=None):
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull)
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    return subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()


def _repo(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    git(root, 'init', '-q', '-b', 'main')
    git(root, 'config', 'user.name', 'fixture'); git(root, 'config', 'user.email', 'fixture@example.invalid')
    return root


def _write(root: Path, name: str, text: str) -> None:
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def _parity(project: Path, paths: list[str]) -> dict:
    uncached = cockpit._Git(project)
    expected = {name: uncached.commit_time(name) for name in paths}
    cached = cockpit._Git(project)
    cached.prime_commit_times(paths)
    assert {name: cached.commit_time(name) for name in paths} == expected
    return expected


def _merge_fixture(root: Path, resolve: str) -> None:
    """f.txt edited on a branch (02-01) and on main (03-01), merged on 04-01 with `resolve` for f.txt."""
    _write(root, 'f.txt', 'base\n'); _write(root, 'g.txt', 'base\n'); _write(root, 'h.txt', 'base\n')
    git(root, 'add', '-A'); git(root, 'commit', '-qm', 'base', date='2026-01-01T00:00:00Z')
    git(root, 'checkout', '-qb', 'side')
    _write(root, 'f.txt', 'side\n'); _write(root, 'g.txt', 'side\n')
    git(root, 'commit', '-qam', 'side', date='2026-02-01T00:00:00Z')
    git(root, 'checkout', '-q', 'main')
    _write(root, 'f.txt', 'main\n')
    git(root, 'commit', '-qam', 'main', date='2026-03-01T00:00:00Z')
    subprocess.run(['git', '-C', str(root), 'merge', '-q', 'side', '-m', 'merge'], capture_output=True,
                   env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))
    if resolve == 'new':
        _write(root, 'f.txt', 'resolved\n')
    else:
        git(root, 'checkout', f'--{resolve}', 'f.txt')
    git(root, 'add', 'f.txt'); git(root, 'commit', '-qm', 'merge', date='2026-04-01T00:00:00Z')


# ------------------------------------------------------------------------------------------- RA4 batched history
def test_batched_commit_times_see_a_conflict_resolution_in_a_merge(tmp_path):
    root = _repo(tmp_path / 'g')
    _merge_fixture(root, 'new')
    got = _parity(root, ['f.txt', 'g.txt', 'h.txt'])
    assert got['f.txt'] == dt.datetime(2026, 4, 1, tzinfo=dt.timezone.utc)  # changed inside the merge
    assert got['g.txt'] == dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)  # merged in unchanged
    assert got['h.txt'] == dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)


def test_batched_commit_times_when_the_merge_keeps_one_side(tmp_path):
    root = _repo(tmp_path / 'g')
    _merge_fixture(root, 'ours')
    _parity(root, ['f.txt', 'g.txt', 'h.txt'])


def test_batched_commit_times_in_a_subdirectory_project(tmp_path):
    top = _repo(tmp_path / 'g')
    _write(top, 'outside.txt', 'x\n'); _write(top, 'sub/task-1.md', 'one\n'); _write(top, 'sub/task-2.md', 'two\n')
    git(top, 'add', '-f', '-A'); git(top, 'commit', '-qm', 'one', date='2026-01-01T00:00:00Z')
    _write(top, 'sub/task-2.md', 'changed\n')
    git(top, 'add', '-f', '-A'); git(top, 'commit', '-qm', 'two', date='2026-02-01T00:00:00Z')
    project = top / 'sub'
    got = _parity(project, ['task-1.md', 'task-2.md'])
    assert got == {'task-1.md': dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
                   'task-2.md': dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)}
    _write(top, 'sub/task-1.md', 'edited, not committed\n')
    assert cockpit._Git(project).dirty() == {'task-1.md'}


# ------------------------------------------------------------------------------------------- AK2 the agent row
def test_reference_row_ends_when_we_closed_the_notice_whatever_the_consumer_observed(cli, linked, monkeypatch):
    from steward import exchange as xc
    from steward.models import load_config

    reg = linked['reg']
    code, _, err = cli('exchange', 'state', 'REG-REF-001', 'closed', '--note', 'notice retired', '--repo', reg)
    assert code == 0, err
    real = xc.observations
    monkeypatch.setattr(xc, 'observations', lambda root: real(root) | {
        'REG-REF-001': [{'kind': 'observed', 'item': 'REG-REF-001', 'state': 'acknowledged'}]})
    doc = cockpit.next_doc(reg, load_config(reg), dt.datetime.now(dt.timezone.utc))
    ids = {row['id'] for row in doc['waiting_on_agents']}
    assert 'REG-REF-001' not in ids and 'REG-REF-002' in ids


# ------------------------------------------------------------------------------------------- AK4 the default step
def test_decision_default_step_is_labelled_as_steward_and_fits_the_schema():
    import jsonschema
    from steward import sprint_decisions as sd

    step = sd._default_step('failed')
    assert step == {'by': 'steward default',
                    'text': 'Suggested next step (Steward default): inspect the evidence and recheck before ordering a retry'}
    assert sd._default_step('review')['text'].startswith('Suggested next step (Steward default): ')
    assert sd._default_step('done') is None
    assert not any('Agent' in v for s in ('failed', 'refused', 'review') for v in sd._default_step(s).values())
    schema = json.loads((Path(__file__).parents[1] / 'schemas/steward.researcher_decisions-0.1.schema.json').read_text())
    rec = schema['$defs']['SprintDecision']['properties']['recommendation']
    jsonschema.validate(step, rec)


# ------------------------------------------------------------------------------------------- R-95 / R-96
def _pdf(path: Path, labels: list[tuple[str, int, int]], width=345, height=345, size=12):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=width, height=height)
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({
        NameObject('/F1'): DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                                            NameObject('/Subtype'): NameObject('/Type1'),
                                            NameObject('/BaseFont'): NameObject('/Helvetica')})})})
    content = DecodedStreamObject()
    content.set_data(''.join(f'BT /F1 {size} Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET\n' for t, x, y in labels).encode())
    page[NameObject('/Contents')] = writer._add_object(content)
    writer.write(path)


def _doc(example, tex: str, settings=None):
    from steward.paper_quality import document
    from steward.rules import Ctx, r01

    (example / 'figures.tex').write_text(tex)
    ctx = Ctx(example)
    r01(ctx)
    return document(ctx, 'figures.tex', settings or FigureQualitySection(max_empty=1))


LONG = 'with enough words to meet the caption minimum for this figure'


def test_axis_letters_are_not_panels(example):
    _pdf(example / 'axes.pdf', [('X', 150, 20), ('Y', 10, 150)])
    rows = _doc(example, r'\begin{figure}\includegraphics{axes.pdf}\caption{Expression over time ' + LONG + r'.}\end{figure}')
    assert not any(r['code'] == 'R-95.caption' for r in rows), rows


def test_a_lone_letter_is_not_a_panel(example):
    _pdf(example / 'one.pdf', [('A', 50, 100)])
    rows = _doc(example, r'\begin{figure}\includegraphics{one.pdf}\caption{Expression over time ' + LONG + r'.}\end{figure}')
    assert not any(r['code'] == 'R-95.caption' for r in rows), rows


def test_the_article_a_does_not_name_panel_a(example):
    _pdf(example / 'two.pdf', [('A', 50, 100), ('B', 200, 100)])
    bad = r'\begin{figure}\includegraphics{two.pdf}\caption{A comparison of two conditions; (B) shows the second ' + LONG + r'.}\end{figure}'
    rows = _doc(example, bad)
    assert any(r['code'] == 'R-95.caption' and "missing panels ['A']" in r['message'] for r in rows), rows


@pytest.mark.parametrize('caption', [
    '(A) the first and (B) the second condition',
    '(a) the first and (b) the second condition',
    'Panels A and B compare the two conditions',
    'Two conditions (A, B) are compared',
    'Two conditions (A–B) are compared',
    'Two conditions. A, the first condition. B, the second condition',
    'Two conditions. A: the first. B: the second',
])
def test_caption_forms_that_name_panels(example, caption):
    _pdf(example / 'two.pdf', [('A', 50, 100), ('B', 200, 100)])
    rows = _doc(example, r'\begin{figure}\includegraphics{two.pdf}\caption{' + caption + ' ' + LONG + r'.}\end{figure}')
    assert not any(r['code'] == 'R-95.caption' for r in rows), rows


def test_caption_ranges_expand():
    from steward.paper_quality import caption_panels, panel_letters

    assert caption_panels('Panels A–C show the series') == {'A', 'B', 'C'}
    assert caption_panels('A large effect is shown') == set()
    assert panel_letters({'A', 'B', 'D', 'X'}) == {'A', 'B'}


def test_scale_option_sets_the_printed_width(example):
    _pdf(example / 'fig.pdf', [('A', 50, 100)], size=12)
    full = _doc(example, r'\begin{figure}\includegraphics{fig.pdf}\caption{Expression ' + LONG + r'.}\end{figure}')
    assert not any(r['code'] == 'R-95.font' for r in full), full
    half = _doc(example, r'\begin{figure}\includegraphics[scale=0.5]{fig.pdf}\caption{Expression ' + LONG + r'.}\end{figure}')
    assert any(r['code'] == 'R-95.font' and r['status'] == 'FAIL' for r in half), half  # 12 pt printed at 6 pt


def test_height_option_keeps_the_aspect_ratio(example):
    from steward.paper_quality import placed_width

    _pdf(example / 'tall.pdf', [('A', 50, 100)], width=200, height=400)
    assert placed_width('height=200pt', example / 'tall.pdf', FigureQualitySection()) == pytest.approx(100)
    assert placed_width('width=\\textwidth', example / 'tall.pdf', FigureQualitySection()) == 345
    assert placed_width('', example / 'tall.pdf', FigureQualitySection()) is None


def test_unreadable_placement_claims_no_font_pass(example):
    _pdf(example / 'fig.pdf', [('A', 50, 100)], size=12)
    rows = _doc(example, r'\begin{figure}\includegraphics[width=0.5\paperwidth]{fig.pdf}\caption{Expression ' + LONG + r'.}\end{figure}')
    assert any(r['code'] == 'R-95.placement' and r['status'] == 'UNKNOWN' for r in rows), rows
    assert not any(r['code'] == 'R-95.font' for r in rows), rows


def test_latin1_tex_is_unknown_not_a_crash(cli, example):
    (example / 'latin.tex').write_bytes('\\section{R\xe9sum\xe9}\n'.encode('latin-1'))
    code, out, err = cli('paper', 'figures', '--check', 'latin.tex', '--repo', example)
    assert code != 70 and 'UNKNOWN' in out and 'latin.tex' in out and 'UTF-8' in out, (code, out, err)


def _draft_project(cli, tmp_path, sub: bool):
    from conftest import append

    top = _repo(tmp_path / 'g')
    root = top / 'sub' if sub else top
    root.mkdir(exist_ok=True)
    code, _, err = cli('init', '--repo', root)
    assert code == 0, err
    append(root, 'steward.toml', '\n[paper.research_draft]\npath = "draft.md"\nresults = []\n')
    return top, root


DRAFT = '# Status\nStatus: in progress. Draft 1 2026-12-17. Scope: synthetic. Development results only.\n'


@pytest.mark.parametrize('sub', [False, True])
def test_draft_number_compared_with_head_in_a_subdirectory_project(cli, tmp_path, sub):
    from steward.engine import run_check

    top, root = _draft_project(cli, tmp_path, sub)
    (root / 'draft.md').write_text(DRAFT)
    git(top, 'add', '-f', '-A'); git(top, 'commit', '-qm', 'draft 1')
    (root / 'draft.md').write_text(DRAFT + '\nMore text.\n')
    rows = next(r for r in run_check(root, areas=['paper'], rule='R-96')['verdict']['results'] if r['rule'] == 'R-96')
    assert any(d['code'] == 'R-96.version' and 'increment' in d['message'] for d in rows['details']), rows
    (root / 'draft.md').write_text(DRAFT.replace('Draft 1', 'Draft 2') + '\nMore text.\n')
    rows = next(r for r in run_check(root, areas=['paper'], rule='R-96')['verdict']['results'] if r['rule'] == 'R-96')
    assert not any(d['code'] == 'R-96.version' for d in rows['details']), rows


def test_draft_git_timeout_is_unknown(cli, tmp_path, monkeypatch):
    from steward import paper_quality as q
    from steward.engine import run_check

    top, root = _draft_project(cli, tmp_path, False)
    (root / 'draft.md').write_text(DRAFT)

    def slow(*a, **k):
        raise subprocess.TimeoutExpired('git', 10)
    monkeypatch.setattr(q, 'git_run', slow)
    rows = next(r for r in run_check(root, areas=['paper'], rule='R-96')['verdict']['results'] if r['rule'] == 'R-96')
    assert any(d['code'] == 'R-96.version' and d['status'] == 'UNKNOWN' for d in rows['details']), rows


def test_latin1_draft_and_bibliography_are_unknown(cli, tmp_path):
    from steward.engine import run_check

    top, root = _draft_project(cli, tmp_path, False)
    (root / 'draft.md').write_text(DRAFT + '\\cite{k}\n\\bibliography{refs}\n')
    (root / 'refs.bib').write_bytes('@article{k, title={R\xe9sum\xe9}}\n'.encode('latin-1'))
    rows = next(r for r in run_check(root, areas=['paper'], rule='R-96')['verdict']['results'] if r['rule'] == 'R-96')
    codes = {(d['code'], d['status']) for d in rows['details']}
    assert ('R-96.encoding', 'UNKNOWN') in codes and not any(c == 'R-96.citation' for c, _ in codes), rows
    (root / 'draft.md').write_bytes('# Status\nR\xe9sum\xe9\n'.encode('latin-1'))
    rows = next(r for r in run_check(root, areas=['paper'], rule='R-96')['verdict']['results'] if r['rule'] == 'R-96')
    assert rows['status'] == 'UNKNOWN' and rows['details'][0]['code'] == 'R-96.encoding', rows
