import { fullProblem, type FullRead, type ValidationsDocument } from './full';
import type { ViewNode } from './views';

export const VALIDATION_SOURCE = 'steward validation list --format json';

interface ValidationInput {
  readonly root: string;
  readonly name: string;
  readonly supported: boolean;
  readonly validations?: FullRead<ValidationsDocument>;
}

export function validationNodes(inputs: readonly ValidationInput[]): ViewNode[] {
  return inputs.flatMap(({ root, name, supported, validations }) => {
    const note = (label: string): ViewNode => ({ id: `${root}/validation/note`, kind: 'validation-note', label, root });
    let children: ViewNode[];
    if (!supported) children = [note('Validation needs a CLI that offers steward validation list (0.25 or newer).')];
    else if (validations?.kind !== 'ready') children = [note(fullProblem(validations?.kind ?? 'none', VALIDATION_SOURCE))];
    else {
      // The CLI orders records by date, then by natural ID, newest first.
      children = validations.doc.records.map((record): ViewNode => ({
        id: JSON.stringify([root, record.path]), kind: 'validation-record', root,
        label: record.claim.text,
        description: [record.outcome === 'contradicts' ? 'Contradicts claim' : record.outcome,
          record.current ? 'current' : 'superseded', record.dated, record.id].join(' · '),
        tooltip: `${record.claim.where}\n${record.path}`,
        icon: record.outcome === 'contradicts' ? { codicon: 'warning', tone: 'warning' } : undefined,
        source: VALIDATION_SOURCE, path: record.path, command: 'openFile',
      }));
      children.push(...validations.doc.invalid.map(({ path, error }): ViewNode => ({
        id: JSON.stringify([root, path]), kind: 'validation-record', root, label: path,
        description: 'Invalid record', tooltip: error, icon: { codicon: 'warning', tone: 'warning' },
        source: VALIDATION_SOURCE, path, command: 'openFile',
      })));
      if (!children.length) children.push(note('No validation records. Use New validation… to start one.'));
    }
    return inputs.length === 1 ? children : [{
      id: `${root}/validation`, kind: 'validation-project' as const, label: name, root, children, expanded: true,
    }];
  });
}
