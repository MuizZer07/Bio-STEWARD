import { strict as assert } from 'node:assert';
import { commands, isAllowed, type ValidationDraft } from '../../src/cli/commands';
import { parseValidations } from '../../src/model/full';
import { validationNodes } from '../../src/model/validation';

describe('Validation (W03)', () => {
  const project = { root: '/workspace', name: 'Workspace', supported: true };
  const draft = {
    claim: 'Sample IDs are unique', location: { kind: 'paper', ref: 'sample-report', section: 'Results' },
    study: 'STUDY-001', kind: 'other', note: 'Check a second export', by: 'Fixture author',
  } satisfies ValidationDraft;

  it('reads a versioned document and reports unreadable and unsupported CLI states', () => {
    assert.equal(parseValidations('{"schema":"steward.validations/9","records":[],"invalid":[]}'), undefined);
    assert.equal(parseValidations('{"schema":"steward.validations/0.1","records":[{}],"invalid":[]}'), undefined);
    const doc = parseValidations('{"schema":"steward.validations/0.1","records":[],"invalid":[]}');
    assert.ok(doc);
    assert.match(validationNodes([{ ...project, supported: false }])[0].label, /0\.25 or newer/);
    assert.match(validationNodes([{ ...project, validations: { kind: 'unreadable' } }])[0].label, /no readable answer/);
    assert.match(validationNodes([{ ...project, validations: { kind: 'ready', doc } }])[0].label, /No validation records/);
  });

  it('builds an allow-listed read and a confirmed write with only fixed CLI options', () => {
    const list = commands.validationList();
    assert.deepEqual(list.args, ['validation', 'list', '--format', 'json']);
    assert.equal(list.confirmation, false);
    const create = commands.validationNew(draft);
    assert.ok(isAllowed(list) && isAllowed(create));
    assert.deepEqual(create.args, ['validation', 'new', '--claim', draft.claim, '--paper', draft.location.ref,
      '--section', draft.location.section, '--study', draft.study, '--kind', 'other', '--by', draft.by, '--note', draft.note]);
    assert.equal(create.confirmation, true);
    assert.throws(() => commands.validationNew({ ...draft, by: '--yes' }), /Invalid CLI argument/);
    assert.throws(() => commands.validationNew({ ...draft, note: undefined }), /Invalid CLI argument/);
  });
});
