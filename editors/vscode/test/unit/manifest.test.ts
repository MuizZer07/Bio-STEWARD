import { legacyFocusCommands, MERGED_VIEWS, TOOLS, toolCommand, toolContext, toolView } from '../../src/model/cockpit';
// Unit suite (plain Node, mocha). T01 holds the manifest's safety-relevant declarations; T02 onwards add the model,
// the builders, the allow-list and freshness here.
import { strict as assert } from 'node:assert';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { PANELS } from '../../src/model/panels';

interface Setting {
  scope?: string;
  default?: unknown;
}

const root = join(__dirname, '..', '..', '..');
const manifest = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const settings: Record<string, Setting> = manifest.contributes.configuration.properties;

describe('manifest', () => {
  it('test_s3_keeps_the_supported_minimum_and_pins_the_1_4_fixtures', () => {
    assert.equal(manifest.name, 'bio-steward');
    assert.equal(manifest.publisher, 'MuizZer07');
    // The pinned CLI is the one the fixtures were generated from (scripts/fixtures.mjs checks it reports that version).
    const fixtures = JSON.parse(readFileSync(join(root, 'test', 'fixtures', 'manifest.json'), 'utf8'));
    assert.deepEqual(manifest.bioSteward, { minimumCli: '1.0.0', testedWithCli: '1.8.1' });
    assert.equal(fixtures.cli.version, manifest.bioSteward.testedWithCli);
  });

  // F5 numbered the builds before the first public release 0.0.x; the roadmap to v1.0 made 0.3.0 the MVP. Each
  // version is sideloaded, not published, until the Marketplace step after v1.0.
  it('is version 1.8.1, with a CHANGELOG entry that names the CLI it requires (E03, R1 fix pass)', () => {
    assert.equal(manifest.version, '1.8.1');
    const changelog = readFileSync(join(root, 'CHANGELOG.md'), 'utf8');
    const entries = [...changelog.matchAll(/^## (\d+\.\d+\.\d+) \((?!unreleased\))/gm)].map((m) => m[1]); // an entry without a date is still being written
    assert.deepEqual(entries.slice(0, 16), ['1.8.1', '1.8.0', '1.7.0', '1.6.0', '1.5.0', '1.4.1', '1.4.0', '1.3.0', '1.2.0', '1.1.0', '1.0.3', '1.0.2', '1.0.1', '1.0.0', '0.7.0', '0.6.0'], 'the newest entry comes first');
    assert.match(changelog, /^## 1\.0\.0 \(stable, /m);
    const top = changelog.slice(changelog.indexOf('## 1.8.1 ('), changelog.indexOf('## 1.8.0 ('));
    assert.ok(top.includes(`requires \`bio-steward\` ${manifest.bioSteward.minimumCli}`), 'the entry names the CLI it requires');
    const stable = changelog.slice(changelog.indexOf('## 1.0.0 ('), changelog.indexOf('## 0.7.0 ('));
    assert.ok(stable.includes('### What 1.0 promises'), 'the 1.0.0 entry says what 1.0 promises');
    const lock = JSON.parse(readFileSync(join(root, 'package-lock.json'), 'utf8'));
    assert.equal(lock.version, manifest.version);
    assert.equal(lock.packages[''].version, manifest.version);
  });

  it('activates on a steward.toml in the workspace', () => {
    assert.deepEqual(manifest.activationEvents, ['workspaceContains:**/steward.toml']);
  });

  it('runs where the workspace is', () => {
    assert.deepEqual(manifest.extensionKind, ['workspace']);
  });

  it('test_AH20_restricts_workspace_settings: is limited in untrusted workspaces, with a reason and the workspace settings it ignores there', () => {
    const trust = manifest.capabilities.untrustedWorkspaces;
    assert.equal(trust.supported, 'limited');
    assert.ok(trust.description.length > 0);
    const workspaceSettings = Object.keys(settings).filter((k) => ['resource', 'window'].includes(settings[k].scope ?? ''));
    assert.deepEqual([...trust.restrictedConfigurations].sort(), workspaceSettings.sort());
  });

  it('declares that virtual workspaces are not supported', () => {
    assert.equal(manifest.capabilities.virtualWorkspaces.supported, false);
  });

  it('has the settings of design v0.1 §5.8 with their defaults and scopes', () => {
    const expected: Record<string, [unknown, string]> = {
      'bioSteward.cliPath': ['', 'machine'],
      // 1.4.0 (D4): the read-only MCP server for agents; off, and only the person's own settings turn it on.
      'bioSteward.agents.mcpServer': [false, 'machine'],
      'bioSteward.gate': ['default', 'resource'],
      'bioSteward.check.onSave': [false, 'resource'],
      'bioSteward.report.location': ['auto', 'resource'],
      'bioSteward.diagnostics.unknownSeverity': ['information', 'resource'],
      'bioSteward.timeoutSeconds': [120, 'machine'],
      'bioSteward.registry': ['respect', 'machine'],
      // 0.2.0 P2 (U02): Where am I? on reopening, on by default, with an off switch, after N days.
      'bioSteward.whereAmI.showOnReopen': [true, 'window'],
      'bioSteward.whereAmI.reopenAfterDays': [3, 'window'],
      // 0.2.0 P4 (U03): the agent logs `tokens report` reads; machine-scoped, so a repository cannot point them.
      'bioSteward.tokens.claudeLogs': [[], 'machine'],
      'bioSteward.tokens.codexLogs': [[], 'machine'],
      'bioSteward.tokens.geminiLogs': [[], 'machine'],
      // E03: urgent notification toasts setting; machine-scoped so a repository cannot mute urgent alerts.
      'bioSteward.notifications.toasts': [true, 'machine'],
      // N03: where Open PDF and Open Export show a PDF: the built-in viewer, or VS Code's.
      'bioSteward.pdf.viewer': ['builtin', 'window'],
    };
    assert.deepEqual(Object.keys(settings).sort(), Object.keys(expected).sort());
    for (const [key, [def, scope]] of Object.entries(expected)) {
      assert.deepEqual(settings[key].default, def, `${key} default`);
      assert.equal(settings[key].scope, scope, `${key} scope`);
    }
  });

  it('has exactly one runtime dependency, pinned', () => {
    assert.deepEqual(Object.keys(manifest.dependencies), ['ajv']);
    for (const spec of Object.values({ ...manifest.dependencies, ...manifest.devDependencies })) {
      assert.match(String(spec), /^\d+\.\d+\.\d+$/, `exact version, got ${String(spec)}`);
    }
  });

  it('pins TypeScript to 6.0.x (F1)', () => {
    assert.match(manifest.devDependencies.typescript, /^6\.0\.\d+$/);
  });

  it('offers the setup guide only when no open folder is a Bio-STEWARD project (pilot finding, 0.0.3)', () => {
    const [walkthrough] = manifest.contributes.walkthroughs;
    assert.equal(walkthrough.when, 'isWorkspaceTrusted && !bioSteward.hasProject');
  });

  it('opens bundled help from the sidebar and every panel tool', () => {
    const titles: { command: string; when: string }[] = manifest.contributes.menus['view/title'];
    for (const panel of Object.keys(TOOLS) as (keyof typeof TOOLS)[]) {
      assert.ok(titles.some((m) => m.command === `bioSteward.help.${panel}` && m.when === `view == ${toolView(panel)}`), panel);
    }
    for (const panel of ['today', 'overview', 'tasks', 'approvals', 'papers']) {
      assert.ok(titles.some((m) => m.command === `bioSteward.help.${panel}` && m.when === `view == bioSteward.${panel}`), panel);
    }
    assert.match(readFileSync(join(root, '.vscodeignore'), 'utf8'), /^!media\/help\/panels\.md$/m);
  });

  it('shows the CLI 1.0 requirement, Release Readiness, the Research map and Agents groups and the PDF viewer as figures in the bundled help, shipped in the .vsix (N04, B03, E03)', () => {
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    const ignore = readFileSync(join(root, '.vscodeignore'), 'utf8');
    const images = [...help.matchAll(/!\[[^\]]+\]\(([^)]+)\)/g)].map((m) => m[1]);
    assert.deepEqual(images, ['../readme/cli-1.0.svg', '../readme/release-readiness.svg', '../readme/pdf-viewer.svg', '../readme/research-map.svg', '../readme/agents.svg']);
    for (const image of images) {
      const shipped = join('media', 'help', image).split('\\').join('/');
      assert.ok(existsSync(join(root, shipped)), shipped);
      assert.ok(ignore.split('\n').includes(`!${shipped}`), `${shipped} is packaged`);
      const svg = readFileSync(join(root, shipped), 'utf8');
      assert.doesNotMatch(svg, /<script|\son\w+=|href=|https?:\/\/(?!www\.w3\.org\/2000\/svg)/i, `${shipped} loads and runs nothing`);
    }
    for (const [heading, image] of [['## Requirements\n', 'cli-1.0.svg'], ['### Papers\n', 'pdf-viewer.svg'], ['### Map\n', 'research-map.svg'],
      ['### Handoffs\n', 'agents.svg'], ['### Release Readiness\n', 'release-readiness.svg']]) {
      const section = help.slice(help.indexOf(heading), help.indexOf('\n### ', help.indexOf(heading) + 1));
      assert.ok(section.includes(`(../readme/${image})`), `${heading.trim()} shows ${image}`);
    }
  });

  it('puts Today first, names its sources in its help, and gives the Where am I? page its help and brief buttons (U02)', () => {
    assert.equal(manifest.contributes.views.bioSteward[0].id, 'bioSteward.today');
    const editor: { command: string; when: string }[] = manifest.contributes.menus['editor/title'];
    for (const command of ['bioSteward.whereAmI.copyBrief', 'bioSteward.help.whereAmI']) {
      assert.ok(editor.some((m) => m.command === command && m.when.startsWith('resourceScheme == bio-steward-where')), command);
    }
    const commands: { command: string; enablement?: string }[] = manifest.contributes.commands;
    for (const command of ['bioSteward.today.refresh', 'bioSteward.whereAmI', 'bioSteward.whereAmI.copyBrief']) {
      assert.equal(commands.find((c) => c.command === command)?.enablement, 'isWorkspaceTrusted', command);
    }
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    const today = help.slice(help.indexOf('### Today'), help.indexOf('### Where am I?'));
    for (const source of ['`steward next --format json`', '`steward notifications --format json`', 'Run your first check']) {
      assert.ok(today.includes(source), source);
    }
  });

  it('has the Tasks and Tokens panels, Tasks read from the board, and window buttons only in trusted workspaces (U03)', () => {
    const views: { id: string }[] = [...manifest.contributes.views.bioSteward, ...manifest.contributes.views.bioStewardTools];
    for (const id of ['bioSteward.tasks', 'bioSteward.tool.tokens']) assert.ok(views.some((v) => v.id === id), id);
    const commands: { command: string; enablement?: string }[] = manifest.contributes.commands;
    for (const command of ['bioSteward.tasks.refresh', 'bioSteward.tokens.refresh', 'bioSteward.tokens.startWindow', 'bioSteward.tokens.doneWindow']) {
      assert.equal(commands.find((c) => c.command === command)?.enablement, 'isWorkspaceTrusted', command);
    }
    const menus: { command: string; when: string }[] = [...manifest.contributes.menus['view/title'], ...manifest.contributes.menus['view/item/context']];
    for (const menu of menus.filter((m) => m.command.startsWith('bioSteward.tokens.') && m.command.endsWith('Window'))) {
      assert.match(menu.when, /isWorkspaceTrusted/, menu.command);
    }
    const welcome: { view: string; when: string }[] = manifest.contributes.viewsWelcome;
    for (const [view, key] of [['bioSteward.tasks', 'tasksEmpty'], ['bioSteward.tool.tokens', 'tokensEmpty']]) {
      assert.ok(welcome.some((w) => w.view === view && w.when === `bioSteward.${key} == 'untrusted'`), view);
    }
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    const tasks = help.slice(help.indexOf('### Work'), help.indexOf('### Sprint'));
    assert.ok(tasks.includes('`steward task board --format json`'));
    for (const word of ['**owner**', '**implementer**', '**stale**']) assert.ok(tasks.includes(word), word);
    const tokens = help.slice(help.indexOf('### Tokens'), help.indexOf('## Direction'));
    for (const key of ['bioSteward.tokens.claudeLogs', 'bioSteward.tokens.codexLogs', 'bioSteward.tokens.geminiLogs', '`steward task start ID`']) {
      assert.ok(tokens.includes(key), key);
    }
  });

  it('has the Approvals panel after Today as a webview of cards, its links only in trusted workspaces (U04b)', () => {
    const view = manifest.contributes.views.bioSteward.find((item: { id: string }) => item.id === 'bioSteward.approvals');
    assert.deepEqual([view.id, view.type], ['bioSteward.approvals', 'webview']);
    const commands: { command: string; title: string; enablement?: string }[] = manifest.contributes.commands;
    for (const command of ['bioSteward.approvals.refresh', 'bioSteward.approvals.viewPayload', 'bioSteward.approvals.sign', 'bioSteward.approvals.signWithPasskey']) {
      assert.equal(commands.find((c) => c.command === command)?.enablement, 'isWorkspaceTrusted', command);
    }
    assert.equal(commands.some((c) => c.command === 'bioSteward.approvals.reviewAndSign'), false, 'the old typing path is gone');
    const palette: { command: string; when: string }[] = manifest.contributes.menus.commandPalette;
    for (const command of ['bioSteward.approvals.viewPayload', 'bioSteward.approvals.sign', 'bioSteward.approvals.signWithPasskey']) {
      assert.ok(palette.some((m) => m.command === command && m.when === 'false'), `${command} is a card link, not a palette command`);
    }
    const menus: { command: string }[] = Object.values(manifest.contributes.menus).flat() as { command: string }[];
    assert.equal(menus.filter((m) => m.command === 'bioSteward.approvals.sign' || m.command === 'bioSteward.approvals.viewPayload').length, 2);
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    const approvals = help.slice(help.indexOf('### Approvals'), help.indexOf('## Quality')).replace(/\s+/g, ' ');
    for (const words of ['`steward authorize pending --all-projects --format json`', '**See exactly what you approve**', '**Sign in terminal**', '**Sign with passkey**', '`steward authorize receive CODE\n--repo ROOT`'.replace('\n', ' '),
      'SHA-256', 'type the action\'s name', '`steward authorize sign NONCE --expect-sha256 HASH --repo ROOT`']) {
      assert.ok(approvals.includes(words), words);
    }
  });

  it('has the Decisions and Timeline panels, with their commands only in trusted workspaces (U05)', () => {
    const views: { id: string }[] = [...manifest.contributes.views.bioSteward, ...manifest.contributes.views.bioStewardTools];
    for (const id of ['bioSteward.tool.decisions', 'bioSteward.tool.timeline']) assert.ok(views.some((v) => v.id === id), id);
    const commands: { command: string; title: string; enablement?: string }[] = manifest.contributes.commands;
    for (const command of ['bioSteward.decisions.open', 'bioSteward.decisions.refresh', 'bioSteward.drift.refresh']) {
      assert.equal(commands.find((c) => c.command === command)?.enablement, 'isWorkspaceTrusted', command);
    }
    assert.equal(commands.find((c) => c.command === 'bioSteward.decisions.open')?.title, 'Open Decisions Log');
    const menus: { command: string; when: string }[] = [...manifest.contributes.menus['view/title'], ...manifest.contributes.menus['view/item/context']];
    for (const menu of menus.filter((m) => /^bioSteward\.(decisions|drift)\./.test(m.command))) assert.match(menu.when, /isWorkspaceTrusted/, menu.command);
    const welcome: { view: string; when: string }[] = manifest.contributes.viewsWelcome;
    for (const [view, key] of [['bioSteward.tool.decisions', 'decisionsEmpty'], ['bioSteward.tool.timeline', 'timelineEmpty']]) {
      assert.ok(welcome.some((w) => w.view === view && w.when === `bioSteward.${key} == 'untrusted'`), view);
    }
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    const decisions = help.slice(help.indexOf('### Decisions'), help.indexOf('## Agents')).replace(/\s+/g, ' ');
    for (const words of ['**Open Decisions Log**', '`[integrity] decisions`', '`development/DECISIONS.md`', '**Record Decision…** opens the log at the end and starts a dated entry.']) {
      assert.ok(decisions.includes(words), words);
    }
    const drift = help.slice(help.indexOf('### Milestones and Drift'), help.indexOf('### Decisions')).replace(/\s+/g, ' ');
    for (const words of ['**Open milestones:** soonest due first', "**in the CLI's own words**", '*on track*', '*at risk*', '*late*', '*due (record its outcome)*']) {
      assert.ok(drift.includes(words), words);
    }
  });

  it('has the Timeline panel in Direction, Show Schedule and refresh only in trusted workspaces, and its help (V01)', () => {
    const views: { id: string; name: string }[] = manifest.contributes.views.bioStewardTools;
    const at = views.findIndex((v) => v.id === 'bioSteward.tool.timeline');
    assert.equal(views[at].name, 'Timeline');
    const commands: { command: string; enablement?: string; icon?: string }[] = manifest.contributes.commands;
    for (const command of ['bioSteward.timeline.refresh', 'bioSteward.timeline.showSchedule']) {
      assert.equal(commands.find((c) => c.command === command)?.enablement, 'isWorkspaceTrusted', command);
    }
    const titles: { command: string; when: string }[] = manifest.contributes.menus['view/title'];
    for (const command of ['bioSteward.timeline.showSchedule', 'bioSteward.timeline.refresh']) {
      assert.ok(titles.some((m) => m.command === command && m.when === 'view == bioSteward.tool.timeline && isWorkspaceTrusted'), command);
    }
    assert.ok(titles.some((m) => m.command === 'bioSteward.help.timeline' && m.when === 'view == bioSteward.tool.timeline'));
    const welcome: { view: string; when: string }[] = manifest.contributes.viewsWelcome;
    for (const key of ['none', 'untrusted']) {
      assert.ok(welcome.some((w) => w.view === 'bioSteward.tool.timeline' && w.when === `bioSteward.timelineEmpty == '${key}'`), key);
    }
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    const timeline = help.slice(help.indexOf('### Timeline'), help.indexOf('## Agents')).replace(/\s+/g, ' ');
    for (const words of ['`steward timeline --events --format json`', '**Newest first, grouped by month:**',
      'Sprint and sprint task events open the relevant summary with the event time.', '**one timeline across them**', '`--all-projects`', '**Show Schedule**',
      '`steward timeline --events --format svg`', 'as an image, so nothing in it can run', 'text alternative']) {
      assert.ok(timeline.includes(words), words);
    }
  });

  it('contributes seven sidebar views and one context gate and close action per panel tool', () => {
    const { views, viewsContainers, menus } = manifest.contributes;
    assert.deepEqual(views.bioSteward.map((view: { name: string }) => view.name),
      ['Today', 'Preflight', 'Work', 'RTC Board', 'Clearances', 'Papers & Talks', 'Hangar']);
    assert.deepEqual(views.bioSteward.map((view: { when?: string }) => view.when),
      [undefined, 'bioSteward.shell.project', 'bioSteward.shell.work', 'bioSteward.shell.project', 'bioSteward.shell.approvals', 'bioSteward.shell.publication', 'bioSteward.shell.project']);
    assert.equal(viewsContainers.panel[0].title, 'Bio-STEWARD Tools');
    const entries = Object.keys(TOOLS) as (keyof typeof TOOLS)[];
    assert.deepEqual(views.bioStewardTools.map((view: { id: string; name: string; when: string }) => [view.id, view.name, view.when]),
      entries.map((tool) => [toolView(tool), TOOLS[tool], toolContext(tool)]));
    for (const tool of entries) {
      assert.ok(menus['view/title'].some((item: { command: string; when: string }) =>
        item.command === 'bioSteward.closeTool' && item.when === `view == ${toolView(tool)}`));
      assert.ok(menus.commandPalette.some((item: { command: string }) => item.command === toolCommand(tool)));
    }
    const more = menus['view/title'].filter((item: { command: string }) => item.command === 'bioSteward.moreTools');
    assert.deepEqual(more.map((item: { when: string }) => item.when), ['view == bioSteward.today', 'view == bioSteward.overview']);
  });

  it('offers Open PDF, Pin / Unpin and Open Export only on the rows that have them (W01)', () => {
    const items: { command: string; when: string }[] = manifest.contributes.menus['view/item/context'];
    const when = (command: string) => items.find((m) => m.command === command)?.when ?? '';
    const regex = (command: string) => new RegExp(/viewItem =~ \/(.+?)\/ &&/.exec(when(command))![1]);
    const pdf = regex('bioSteward.row.openPdf');
    assert.ok(pdf.test('paper unpinned pdf editor-file') && pdf.test('paper pinned pdf markdown-file') && pdf.test('paper-build pdf'));
    assert.ok(!pdf.test('paper unpinned editor-file') && !pdf.test('paper-build') && !pdf.test('paper-result'));
    assert.ok(regex('bioSteward.row.pinPaper').test('paper unpinned pdf editor-file'));
    assert.ok(!regex('bioSteward.row.pinPaper').test('paper pinned pdf editor-file'));
    assert.ok(regex('bioSteward.row.unpinPaper').test('paper pinned editor-file'));
    assert.ok(!regex('bioSteward.row.unpinPaper').test('paper unpinned editor-file'));
    const exported = regex('bioSteward.row.openExport');
    assert.ok(exported.test('talk export editor-file') && exported.test('talk-export export'));
    assert.ok(!exported.test('talk editor-file') && !exported.test('talk-export'));
    for (const command of ['bioSteward.row.openPdf', 'bioSteward.row.pinPaper', 'bioSteward.row.unpinPaper']) {
      assert.match(when(command), /^view == bioSteward\.papers && .* && isWorkspaceTrusted$/, command);
    }
    assert.match(when('bioSteward.row.openExport'), /^view == bioSteward\.papers && /);
  });

  it('keeps the trusted refresh commands and shows one check action', () => {
    const titles: { command: string; when: string; group?: string }[] = manifest.contributes.menus['view/title'];
    const commands: { command: string; icon?: string; enablement?: string }[] = manifest.contributes.commands;
    for (const panel of Object.values(PANELS)) {
      const command = commands.find((c) => c.command === panel.refresh);
      assert.equal(command?.icon, '$(refresh)', panel.refresh);
      assert.equal(command?.enablement, 'isWorkspaceTrusted', panel.refresh);
    }
    assert.deepEqual(titles.filter((item) => item.when.startsWith('view == bioSteward.overview') && item.group?.startsWith('navigation')).map((item) => item.command),
    ['bioSteward.runCheck']);
  });

  it('says "reduced" nowhere: manifest, bundled help, README and sources (E01)', () => {
    const files = [join(root, 'package.json'), join(root, 'media', 'help', 'panels.md'), join(root, 'README.md'),
      ...readdirSync(join(root, 'src'), { recursive: true, encoding: 'utf8' }).filter((f) => f.endsWith('.ts')).map((f) => join(root, 'src', f))];
    for (const file of files) assert.doesNotMatch(readFileSync(file, 'utf8'), /reduced/i, file);
  });

  it('keeps bundled help for each panel and its existing help command', () => {
    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8');
    for (const panel of Object.values(PANELS)) assert.ok(help.includes(`### ${panel.name}\n`), panel.name);
  });

  it('declares the notifications bell, read/unread actions, toasts setting, Upgrade CLI, and keeps help current (E03)', () => {
    const commands: { command: string; enablement?: string }[] = manifest.contributes.commands;
    for (const command of [
      'bioSteward.notifications.openBell',
      'bioSteward.notifications.markRead',
      'bioSteward.notifications.markUnread',
      'bioSteward.notifications.markAllRead',
      'bioSteward.notifications.openDetails',
      'bioSteward.upgradeCli',
    ]) {
      assert.equal(commands.find((c) => c.command === command)?.enablement, 'isWorkspaceTrusted', command);
    }
    const contextMenus: { command: string; when: string }[] = manifest.contributes.menus['view/item/context'];
    assert.ok(!contextMenus.some((m) => m.command.startsWith('bioSteward.notifications.') && m.when.includes('bioSteward.today')));
    assert.ok(contextMenus.some((m) => m.command === 'bioSteward.upgradeCli' && m.when.includes('viewItem == upgrade')));
    const titleMenus: { command: string; when: string }[] = manifest.contributes.menus['view/title'];
    assert.ok(commands.some((c) => c.command === 'bioSteward.upgradeCli'));
    assert.ok(titleMenus.some((m) => m.command === 'bioSteward.notifications.markAllRead' && m.when.includes('bioSteward.inboxUnread')));

    const help = readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8').replace(/\s+/g, ' ');
    for (const phrase of [
      '`steward notifications --format json`',
      '**Needs you**',
      'The bell opens this section',
      '**Mark all read**',
      '**See all…**',
      '`bioSteward.notifications.toasts`',
      '**Upgrade CLI**',
      '`steward upgrade --check --format json`',
      '`steward upgrade --to VERSION`',
    ]) {
      assert.ok(help.includes(phrase), phrase);
    }
  });
});

it('test_AH31_removes_stale_token_trend_copy', () => {
  assert.doesNotMatch(readFileSync(join(root, 'media', 'help', 'panels.md'), 'utf8'), /token trends of a later release/);
  assert.doesNotMatch(readFileSync(join(root, 'README.md'), 'utf8'), /come in a later release of the extension/);
});

it('test_AH26_dispatch_title_allows_agent_choice', () => {
  assert.equal(manifest.contributes.commands.find((c: { command: string }) =>
    c.command === 'bioSteward.row.dispatch')?.title, 'Dispatch…');
});

it('offers the trust action on each sidebar or tool welcome that is available in a restricted workspace', () => {
  const welcome: { view: string; contents: string; when: string }[] = manifest.contributes.viewsWelcome;
  for (const id of ['bioSteward.overview', ...(Object.keys(TOOLS) as (keyof typeof TOOLS)[]).map(toolView)]) {
    const entry = welcome.find((item) => item.view === id && item.when.includes("'untrusted'"));
    assert.ok(entry?.contents.split('\n').includes('[Manage Workspace Trust](command:workbench.trust.manage)'), id);
  }
});

it('D3 contributes 19 views and retains legacy commands', () => {
  const views = Object.values(manifest.contributes.views).flat() as { id: string }[];
  assert.equal(views.length, 19);
  assert.deepEqual(MERGED_VIEWS, { drift: 'timeline', sprintHistory: 'tasks', tokenTrends: 'tokens' });
  const commands = manifest.contributes.commands.map((c: { command: string }) => c.command);
  for (const old of ['drift', 'sprintHistory', 'tokenTrends']) {
    assert.ok(!views.some(({ id }) => id === `bioSteward.tool.${old}`));
    for (const action of ['focus', 'refresh']) assert.ok(commands.includes(`bioSteward.${old}.${action}`));
  }
  assert.ok(commands.includes('bioSteward.tokenTrends.groupBy'));
  for (const [old, destination] of Object.entries(MERGED_VIEWS)) {
    assert.deepEqual(legacyFocusCommands.filter((entry) => entry.destination === destination).map(({ id }) => id),
      [`bioSteward.${old}.focus`, `bioSteward.tool.${old}.focus`]);
  }
});
