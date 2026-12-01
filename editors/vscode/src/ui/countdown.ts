import * as vscode from 'vscode';
import { milestonesLatestFirst } from '../model/drift';
import { daysText, type TimelineState } from '../model/timeline';

export const TIMELINE_COMMAND = 'bioSteward.showTimeline';

// Every milestone, the latest due first (the status bar still names the nearest); choosing one opens the file.
export async function pickMilestone(timeline: TimelineState | undefined, milestonesFile: vscode.Uri): Promise<void> {
  if (!timeline || timeline.kind !== 'ready') {
    const why = !timeline || timeline.kind === 'none' || timeline.kind === 'loading'
      ? 'This project has no milestones (development/milestones.toml).'
      : timeline.kind === 'not-configured' ? 'This project is not set up.' : 'Could not read milestones. Open the log for details.';
    void vscode.window.showInformationMessage(`Bio-STEWARD: ${why}`);
    return;
  }
  const picked = await vscode.window.showQuickPick(milestonesLatestFirst(timeline.rows).map((row) => ({
    label: row.title,
    description: `${row.state} · ${row.kind}`,
    detail: `due ${row.due} · ${daysText(row.days_left)} · open work ${row.open_work} · ID ${row.id}`,
  })), { title: 'Milestones', matchOnDescription: true });
  if (picked) await vscode.window.showTextDocument(milestonesFile, { preview: true });
}
