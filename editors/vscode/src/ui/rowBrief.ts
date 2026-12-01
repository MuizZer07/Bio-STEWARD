import * as vscode from 'vscode';
import { boundedBrief } from '../model/agent';
import { copyText } from './clipboard';

export async function copyBriefText(stdout: string): Promise<string> {
  const text = boundedBrief(stdout);
  await copyText(text);
  const shortened = text === stdout ? '' : ', shortened';
  void vscode.window.showInformationMessage(`Bio-STEWARD: Copied agent brief (${Buffer.byteLength(text)} bytes${shortened}).`);
  return text;
}
