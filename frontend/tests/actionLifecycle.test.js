import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const panelSource = readFileSync(
  new URL('../src/components/ActionLifecyclePanel.jsx', import.meta.url),
  'utf8'
);
const helperStart = panelSource.indexOf('export const ACTION_BINDING_STORAGE_KEY');

assert.notEqual(helperStart, -1, 'Action lifecycle helpers must remain exportable');

const helperSource = panelSource
  .slice(helperStart)
  .replace(/^export /gm, '');
const loadHelpers = new Function(`
  ${helperSource}
  return {
    ACTION_BINDING_STORAGE_KEY,
    MAX_ACTION_BINDINGS,
    sanitizeActionIdentifier,
    parseActionBindings,
    serializeActionBindings,
    readActionBindings,
    writeActionBindings,
    updateActionBinding,
    reconcileActionBindings,
    actionCommandError,
    summarizeActionRefresh
  };
`);
const {
  ACTION_BINDING_STORAGE_KEY,
  MAX_ACTION_BINDINGS,
  sanitizeActionIdentifier,
  parseActionBindings,
  serializeActionBindings,
  readActionBindings,
  writeActionBindings,
  updateActionBinding,
  reconcileActionBindings,
  actionCommandError,
  summarizeActionRefresh,
} = loadHelpers();

const NOW = Date.parse('2026-07-14T12:00:00.000Z');
const EXPIRES = '2026-07-14T12:15:00.000Z';

function approvalBinding(index = 1) {
  return {
    proposalId: `actprop_${index}`,
    approvalId: `appr_${index}`,
    sessionId: `session-${index}`,
    executionId: '',
    approvalExpiresAt: EXPIRES,
    updatedAt: NOW - index,
  };
}

function memoryStorage() {
  const values = new Map();
  return {
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: (key) => values.delete(key),
  };
}

test('identifiers are bounded and prefix checked', () => {
  assert.equal(sanitizeActionIdentifier('actprop_123', 'actprop_'), 'actprop_123');
  assert.equal(sanitizeActionIdentifier('appr_123', 'actprop_'), '');
  assert.equal(sanitizeActionIdentifier('../private', 'actprop_'), '');
  assert.equal(sanitizeActionIdentifier('x'.repeat(121)), '');
});

test('malformed, oversized, expired, and sensitive-looking storage values fail closed', () => {
  assert.deepEqual(parseActionBindings('{broken', NOW), {});
  assert.deepEqual(parseActionBindings('x'.repeat(16_385), NOW), {});

  const raw = JSON.stringify({
    version: 1,
    entries: [{
      ...approvalBinding(),
      approvalExpiresAt: '2026-07-14T11:59:59.000Z',
      payload: { content: 'private document content' },
      credential: 'sensitive-looking value',
    }],
  });
  assert.deepEqual(parseActionBindings(raw, NOW), {});
  assert.doesNotMatch(serializeActionBindings({ actprop_1: approvalBinding() }, NOW), /payload|content|credential/);
});

test('storage remains per-tab compatible, content-free, and bounded', () => {
  const storage = memoryStorage();
  const bindings = Object.fromEntries(
    Array.from({ length: MAX_ACTION_BINDINGS + 5 }, (_, index) => {
      const entry = approvalBinding(index + 1);
      return [entry.proposalId, entry];
    })
  );

  assert.equal(writeActionBindings(storage, bindings, NOW), true);
  const stored = storage.getItem(ACTION_BINDING_STORAGE_KEY);
  assert.ok(stored);
  assert.equal(JSON.parse(stored).entries.length, MAX_ACTION_BINDINGS);
  assert.equal(Object.keys(readActionBindings(storage, NOW)).length, MAX_ACTION_BINDINGS);
});

test('approval and execution bindings survive reload without payload data', () => {
  let bindings = updateActionBinding({}, {
    proposalId: 'actprop_alpha',
    approvalId: 'appr_alpha',
    sessionId: 'session-alpha',
    approvalExpiresAt: EXPIRES,
    payload: { hidden: true },
  }, NOW);
  bindings = updateActionBinding(bindings, {
    proposalId: 'actprop_alpha',
    executionId: 'actexec_alpha',
    documentContent: 'must not persist',
  }, NOW + 1);

  const serialized = serializeActionBindings(bindings, NOW + 1);
  assert.doesNotMatch(serialized, /payload|hidden|documentContent|must not persist/);
  assert.equal(parseActionBindings(serialized, NOW + 1).actprop_alpha.executionId, 'actexec_alpha');
});

test('backend proposal state clears stale or mismatched bindings', () => {
  const approval = approvalBinding();
  const approvalState = reconcileActionBindings(
    { [approval.proposalId]: approval },
    [{ id: approval.proposalId, status: 'approval_pending' }],
    NOW
  );
  assert.equal(approvalState[approval.proposalId].approvalId, approval.approvalId);

  const resetState = reconcileActionBindings(
    { [approval.proposalId]: approval },
    [{ id: approval.proposalId, status: 'pending_approval' }],
    NOW
  );
  assert.deepEqual(resetState, {});

  const execution = {
    ...approval,
    executionId: 'actexec_1',
  };
  const executedState = reconcileActionBindings(
    { [approval.proposalId]: execution },
    [{ id: approval.proposalId, status: 'executed' }],
    NOW
  );
  assert.equal(executedState[approval.proposalId].executionId, 'actexec_1');
  assert.equal(executedState[approval.proposalId].approvalId, '');

  assert.deepEqual(reconcileActionBindings(
    { [approval.proposalId]: approval },
    [],
    NOW
  ), {});
});

test('action errors are operation-specific and never expose backend details', () => {
  assert.match(actionCommandError('execute', { status: 404, details: { detail: 'private-value' } }), /Çalıştırma/);
  assert.match(actionCommandError('approve', { status: 409, details: { detail: 'private-value' } }), /güvenlik durumu/);
  assert.match(actionCommandError('undo', { status: 0 }), /otomatik tekrar yapılmadı/);
  assert.doesNotMatch(actionCommandError('propose', { status: 500, details: { detail: 'private-value' } }), /private-value/);
});

test('refresh summary distinguishes lifecycle failure from snapshot-only failure', () => {
  assert.deepEqual(summarizeActionRefresh([
    { status: 'fulfilled' },
    { status: 'fulfilled' },
    { status: 'fulfilled' },
  ]), {
    complete: true,
    partial: false,
    lifecycleComplete: true,
    failedSources: [],
  });

  const snapshotOnly = summarizeActionRefresh([
    { status: 'fulfilled' },
    { status: 'fulfilled' },
    { status: 'rejected' },
  ]);
  assert.equal(snapshotOnly.partial, true);
  assert.equal(snapshotOnly.lifecycleComplete, true);
  assert.deepEqual(snapshotOnly.failedSources, ['snapshot']);

  const proposalsFailed = summarizeActionRefresh([
    { status: 'rejected' },
    { status: 'fulfilled' },
    { status: 'fulfilled' },
  ]);
  assert.equal(proposalsFailed.lifecycleComplete, false);
});
