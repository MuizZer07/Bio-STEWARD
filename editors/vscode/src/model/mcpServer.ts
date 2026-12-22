// 1.4.0 (D4): which MCP servers VS Code's agents are offered. Pure, so the rules are tested without VS Code.
export const MCP_SETTING = 'bioSteward.agents.mcpServer';
export const MCP_PROVIDER = 'bioSteward.records';

export interface McpProject {
  readonly root: string;
  readonly name: string;
  readonly cliPath?: string;
  readonly cliVersion?: string;
  readonly state: { readonly trusted: boolean };
}

export interface McpServer {
  readonly label: string;
  readonly command: string;
  readonly args: readonly string[];
  readonly cwd: string;
  readonly version?: string;
}

// None unless the person turned it on, the workspace is trusted, and the project's own command-line tool was found.
export function mcpServers(projects: readonly McpProject[], trusted: boolean, enabled: boolean): readonly McpServer[] {
  if (!trusted || !enabled) return [];
  return projects.flatMap(({ root, name, cliPath, cliVersion, state }) => state.trusted && cliPath
    ? [{ label: `Bio-STEWARD records (${name})`, command: cliPath, args: ['mcp', '--repo', root], cwd: root, version: cliVersion }] : []);
}
