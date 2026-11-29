import type { TestApi } from '../../src/extension';

// Wait for the CLI and the status probes before asking the panels to read.
export async function waitForDetection(api: TestApi): Promise<void> {
  const deadline = Date.now() + 60000;
  while (!api.projects.length || api.projects.some(({ state }) =>
    state.cli.kind !== 'ready' || [state.timeline, state.notifications, state.upgrade].some((probe) => !probe || probe.kind === 'loading'))) {
    if (Date.now() >= deadline) throw new Error('CLI detection did not finish');
    await new Promise((done) => setTimeout(done, 50));
  }
}
