// 1.4.0 (D0): the host tests start about 25 VS Code windows, one after another, and each takes the focus. On a Mac
// they therefore refuse to start: `tools/host_tests_docker.sh` runs them on a virtual display in a container.
// Only a person overrides this, in their own terminal, when their screen is free. Agents and workers never do.
export const OVERRIDE = 'BIO_STEWARD_HOST_TESTS_ON_MY_SCREEN';

export function screenRefusal(platform = process.platform, env = process.env, tty = Boolean(process.stdin.isTTY)) {
  if (platform !== 'darwin') return undefined;
  if (env[OVERRIDE] === 'yes' && tty) return undefined;
  return 'test:host: refused on macOS: these tests open VS Code windows and take the focus.\n'
    + 'Run tools/host_tests_docker.sh from the repository root instead (it needs Docker).\n'
    + `A person whose screen is free can run them here from a terminal with ${OVERRIDE}=yes.`;
}
