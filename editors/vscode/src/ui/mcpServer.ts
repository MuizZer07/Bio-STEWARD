// 1.4.0 (D4): offer the command-line tool's read-only MCP server (`steward mcp`) to the AI agents in VS Code. Off until
// the person turns it on in their user settings, and never in an untrusted workspace.
import * as vscode from 'vscode';
import { mcpServers, MCP_PROVIDER, MCP_SETTING, type McpProject } from '../model/mcpServer';

// The API arrived in VS Code 1.101; the extension supports 1.100, so it is looked up, not assumed.
interface McpApi {
  registerMcpServerDefinitionProvider?(id: string, provider: {
    onDidChangeMcpServerDefinitions: vscode.Event<void>;
    provideMcpServerDefinitions(): unknown[];
  }): vscode.Disposable;
}
type StdioServer = new (label: string, command: string, args: string[], env?: Record<string, string>, version?: string) => { cwd?: vscode.Uri };

export function registerMcpServer(projects: () => readonly McpProject[], trusted: () => boolean): vscode.Disposable & { changed(): void } {
  const changed = new vscode.EventEmitter<void>();
  const api = (vscode as unknown as { lm?: McpApi }).lm;
  const Server = (vscode as unknown as { McpStdioServerDefinition?: StdioServer }).McpStdioServerDefinition;
  const subscriptions: vscode.Disposable[] = [changed, vscode.workspace.onDidChangeConfiguration((event) => {
    if (event.affectsConfiguration(MCP_SETTING)) changed.fire();
  })];
  if (api?.registerMcpServerDefinitionProvider && Server) {
    subscriptions.push(api.registerMcpServerDefinitionProvider(MCP_PROVIDER, {
      onDidChangeMcpServerDefinitions: changed.event,
      provideMcpServerDefinitions: () => mcpServers(projects(), trusted(), vscode.workspace.getConfiguration().get(MCP_SETTING) === true)
        .map(({ label, command, args, cwd, version }) => Object.assign(new Server(label, command, [...args], {}, version), { cwd: vscode.Uri.file(cwd) })),
    }));
  }
  return { changed: () => changed.fire(), dispose: () => vscode.Disposable.from(...subscriptions).dispose() };
}
