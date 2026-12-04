import { waitForDetection } from './detection';
import { strict as assert } from 'node:assert';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as vscode from 'vscode';
import { FeatureDetector } from '../../src/cli/features';
import { Project } from '../../src/project';
import type { TestApi } from '../../src/extension';
import { sidebarFiles } from '../../src/ui/cockpit';

describe('Project detection without visible panels', function () {
  let scratch: string;
  let project: Project;
  let log: vscode.LogOutputChannel;

  beforeEach(async function () {
    if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'toy') this.skip();
    this.timeout(20000);
    scratch = await mkdtemp(join(tmpdir(), 'steward-detection-'));
    const root = join(scratch, 'project');
    await mkdir(root);
    log = vscode.window.createOutputChannel('Detection test', { log: true });
    const versions = vscode.extensions.getExtension('MuizZer07.bio-steward')?.packageJSON.bioSteward;
    assert.ok(versions);
    project = new Project({
      root, storage: join(scratch, 'storage'), log,
      detector: new FeatureDetector(versions),
      minimumCli: versions.minimumCli, isTrusted: () => true, watch: false,
    });
    await project.detect();
    assert.equal(project.state.cli.kind, 'ready');
  });

  afterEach(async () => {
    project?.dispose();
    log?.dispose();
    if (scratch) await rm(scratch, { recursive: true, force: true });
  });

  it('test_AH7_exit_78_means_not_configured_for_full_and_scoped_checks_and_audit', async () => {
    assert.equal(await project.runCheck(), 'failed');
    assert.equal(project.state.run, 'not-configured');
    assert.equal(await project.runScopedCheck({ areas: ['tidy'] }), 'failed');
    assert.equal(project.state.run, 'not-configured');
    assert.equal((await project.refreshAudit())?.kind, 'not-configured');
  });

  it('uses local paper and talk declarations for sidebar visibility without a CLI read', async () => {
    const runs = project.recentRuns.length;
    assert.equal((await sidebarFiles(project.root, true)).project, false);
    await writeFile(join(project.root, 'steward.toml'), [
      '[steward]', 'project = "notes"', '[paper.main]', 'format = "markdown"', '[talk.preview]', 'format = "quarto"',
    ].join('\n'));
    const { paper, talk } = await sidebarFiles(project.root, true);
    assert.equal(paper, true);
    assert.equal(talk, true);
    assert.equal(project.recentRuns.length, runs);
    assert.equal(project.state.full, undefined);
  });

  it('test_AH5_detect_starts_only_five_cli_processes_on_a_cold_project', () => {
    assert.deepEqual(project.recentRuns.map(({ args }) => args).sort(), [
      '--version', 'interface --format json', 'notifications --format json',
      'timeline --format json', 'upgrade --check --format json',
    ]);
  });
});

it('test_AH5_shares_one_research_map_read_between_panels', async function () {
  if (process.env.BIO_STEWARD_TEST_EXAMPLE !== 'toy') this.skip();
  this.timeout(30000);
  const api = await vscode.extensions.getExtension<TestApi>('MuizZer07.bio-steward')?.activate();
  assert.ok(api);
  const { project } = api;
  await waitForDetection(api);
  const before = new Set(project.recentRuns);
  await Promise.all([project.refreshResearchMap(), project.refreshRecords()]);
  const reads = project.recentRuns.filter((run) => !before.has(run) && run.args === 'research map --format json');
  assert.equal(reads.length, 1);
  assert.equal(project.state.researchMap?.kind, 'ready');
  assert.equal(project.state.recordPaths?.kind, 'ready');
});
