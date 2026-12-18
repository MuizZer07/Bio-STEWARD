"""Sprint 9: adoption rollback and batched task history."""
from pathlib import Path
import datetime as dt
import subprocess

from steward import cockpit
from steward.models import load_config


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def test_existing_project_adoption_removal_preserves_files(cli, tmp_path):
    root = tmp_path / 'project'; root.mkdir()
    original = {'AGENTS.md': '# Existing agent instructions\n', '.gitignore': '*.cache\n',
                '.github/workflows/ci.yml': 'name: Existing CI\n', 'src/main.py': 'print(1)\n'}
    for name, text in original.items():
        path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
    code, _, err = cli('init', '--repo', root, '--agents-md', '--skills', '.agents/skills')
    assert code == 0, err
    for path in list(root.rglob('*')):
        if path.is_file() and path.relative_to(root).as_posix() not in original:
            assert path.relative_to(root).as_posix().startswith(('.agents/skills/', 'development/', 'steward.toml'))
            path.unlink()
    for path in sorted(root.rglob('*'), key=lambda p: len(p.parts), reverse=True):
        if path.is_dir() and not any(path.iterdir()): path.rmdir()
    for name in ['AGENTS.md', '.gitignore']:
        path = root / name
        marker = '<!-- >>> steward -->' if name == 'AGENTS.md' else '# >>> steward'
        path.write_text(path.read_text().split(marker, 1)[0].rstrip() + '\n')
    assert {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob('*') if p.is_file()} == original


def test_batched_commit_times_match_per_path(tmp_path):
    root = tmp_path
    git(root, 'init', '-q', '-b', 'main')
    git(root, 'config', 'user.name', 'fixture'); git(root, 'config', 'user.email', 'fixture@example.invalid')
    paths = [f'task-{i}.md' for i in range(30)]
    for name in paths: (root / name).write_text(name)
    git(root, 'add', '-f', '.'); git(root, 'commit', '-qm', 'fixture')
    (root / paths[0]).write_text('updated'); git(root, 'add', '.'); git(root, 'commit', '-qm', 'update')
    uncached = cockpit._Git(root); expected = {name: uncached.commit_time(name) for name in paths}
    cached = cockpit._Git(root); cached.prime_commit_times(paths)
    assert {name: cached.commit_time(name) for name in paths} == expected
    # RA4: a path changed inside a merge (a conflict resolution) has the merge's time, as `git log -1 -- path` gives
    git(root, 'checkout', '-qb', 'side')
    (root / paths[1]).write_text('side'); git(root, 'commit', '-qam', 'side')
    git(root, 'checkout', '-q', 'main')
    (root / paths[1]).write_text('main'); git(root, 'commit', '-qam', 'main')
    subprocess.run(['git', '-C', str(root), 'merge', '-q', 'side', '-m', 'merge'], capture_output=True)
    (root / paths[1]).write_text('resolved'); git(root, 'add', paths[1])
    subprocess.run(['git', '-C', str(root), 'commit', '-qm', 'merge'], check=True, capture_output=True,
                   env={**__import__('os').environ, 'GIT_COMMITTER_DATE': '2030-01-01T00:00:00Z'})
    uncached = cockpit._Git(root); expected = {name: uncached.commit_time(name) for name in paths}
    assert expected[paths[1]] == dt.datetime(2030, 1, 1, tzinfo=dt.timezone.utc)
    cached = cockpit._Git(root); cached.prime_commit_times(paths)
    assert {name: cached.commit_time(name) for name in paths} == expected
