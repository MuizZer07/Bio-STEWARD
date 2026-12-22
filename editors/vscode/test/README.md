# VS Code test profiles

From `editors/vscode`, install the test dependencies with `npm ci --ignore-scripts` and the pinned CLI with
`npm run cli:install`. Run `npm run check` for lint, the build and unit tests. Run `npm run fixtures -- --verify`
to compare generated fixtures and the report schema with CLI 1.2.0. The supported minimum CLI is 1.0.0.

## Host tests never use your screen

The host tests open real VS Code windows. On macOS `npm run test:host` and `npm run test:host:direct` refuse to start.
Run `tools/host_tests_docker.sh [CHECKOUT [LABEL...]]` from the repository root: it uses a virtual display in a
container. A person whose screen is free can override this from a terminal with
`BIO_STEWARD_HOST_TESTS_ON_MY_SCREEN=yes`. Agents and workers never set it.

## Walk the rows

- `trusted-walk-real` opens scratch copies of opted-in projects. The profile is off unless
  `BIOSTEWARD_WALK_PROJECTS` is set. Give it one project directory or several directories separated by the
  platform's path-list separator (`:` on macOS and Linux, `;` on Windows). Each directory needs a
  `steward.toml`. Copies skip symlinks, Git worktree pointer files and special files.
- `trusted-walk-sprint` builds a dedicated live sprint workspace and also walks its recorded acceptance checks.
- `trusted-walk-cockpit` uses its own copy of the cockpit fixture and its local peer.

Each walk profile runs `walkRows.test.js` alone with separate workspace and user settings. The walk invokes
the commands emitted by the mounted trees and webview links. It checks readable content and source location,
and observes clipboard contents, picker choices and terminal arguments when applicable. Test prompts decline
writes such as replies and approvals. Checks and notification reads can change the scratch workspace or test
profile state.

```sh
npm run test:host:direct -- --label trusted-walk-sprint --label trusted-walk-cockpit
BIOSTEWARD_WALK_PROJECTS="/path/to/project:/path/to/another" npm run test:host:direct -- --label trusted-walk-real
```

For headless runs of the fixture profiles, pass the same labels to `tools/host_tests_docker.sh` after the
checkout path. The opt-in profile needs its source directories visible to the process that runs VS Code's test CLI.
