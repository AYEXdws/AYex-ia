import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const panelSource = readFileSync(
  new URL('../src/components/MemoryLifecyclePanel.jsx', import.meta.url),
  'utf8'
);
const systemPageSource = readFileSync(
  new URL('../src/pages/SystemPage.jsx', import.meta.url),
  'utf8'
);
const helperStart = panelSource.indexOf('export function normalizeMemoryLifecycleStatus');

assert.notEqual(helperStart, -1, 'Memory lifecycle helpers must remain exportable');

const helperSource = panelSource
  .slice(helperStart)
  .replace(/^export /gm, '');
const loadHelpers = new Function(`
  ${helperSource}
  return {
    normalizeMemoryLifecycleStatus,
    canUndoMemory,
    memoryCommandError,
    evaluateMemoryCommandResponse,
    memoryRecoveryNotice,
    summarizeMemoryRefresh
  };
`);
const {
  normalizeMemoryLifecycleStatus,
  canUndoMemory,
  memoryCommandError,
  evaluateMemoryCommandResponse,
  memoryRecoveryNotice,
  summarizeMemoryRefresh,
} = loadHelpers();

test('lifecycle_status takes precedence over legacy status', () => {
  assert.equal(
    normalizeMemoryLifecycleStatus({ lifecycle_status: 'rolled_back', status: 'active' }),
    'rolled_back'
  );
  assert.equal(normalizeMemoryLifecycleStatus({ status: 'APPLIED-TO-MEMORY' }), 'applied_to_memory');
});

test('only active lifecycle records can be undone', () => {
  assert.equal(canUndoMemory({ lifecycle_status: 'active' }), true);
  assert.equal(canUndoMemory({ lifecycle_status: 'applied' }), true);
  assert.equal(canUndoMemory({ lifecycle_status: 'applied_to_memory' }), true);
  assert.equal(canUndoMemory({ lifecycle_status: 'rolled_back', status: 'active' }), false);
  assert.equal(canUndoMemory({ lifecycle_status: 'unknown' }), false);
});

test('memory command errors are operation-specific and do not expose backend details', () => {
  assert.match(memoryCommandError('undo', { status: 404, details: { detail: 'private-value' } }), /artık bulunamadı/);
  assert.match(memoryCommandError('apply', { status: 409, details: { detail: 'private-value' } }), /güvenlik kuralı/);
  assert.match(memoryCommandError('approve', { status: 0 }), /sunucudan onay alınmadığı/);
  assert.doesNotMatch(memoryCommandError('reject', { status: 500, details: { detail: 'private-value' } }), /private-value/);
});

test('apply and undo require a fully synchronized response before reporting success', () => {
  const synchronized = {
    ok: true,
    reconciliation_required: false,
    reconciliation_status: 'synchronized',
    queue_synchronized: true,
  };
  assert.deepEqual(evaluateMemoryCommandResponse('apply', synchronized), {
    complete: true,
    recovery: '',
  });
  assert.equal(evaluateMemoryCommandResponse('undo', synchronized).complete, true);

  const uncertainResponses = [
    { ...synchronized, ok: false },
    { ...synchronized, reconciliation_required: true },
    { ...synchronized, reconciliation_status: 'queue_sync_required' },
    { ...synchronized, reconciliation_status: 'state_sync_required' },
    { ...synchronized, queue_synchronized: false },
  ];
  for (const response of uncertainResponses) {
    const outcome = evaluateMemoryCommandResponse('apply', response);
    assert.equal(outcome.complete, false);
    assert.ok(outcome.recovery);
    assert.doesNotMatch(outcome.recovery, /queue_sync_required|state_sync_required/);
  }
});

test('reconciliation recovery explains refresh state without claiming success', () => {
  const outcome = evaluateMemoryCommandResponse('undo', {
    ok: false,
    reconciliation_required: true,
    reconciliation_status: 'queue_sync_required',
  });
  const refreshed = memoryRecoveryNotice(outcome, { complete: true });
  const partial = memoryRecoveryNotice(outcome, { complete: false });

  assert.match(refreshed, /Güncel görünüm yenilendi/);
  assert.match(refreshed, /son durumunu kontrol et/);
  assert.doesNotMatch(refreshed, /başarı|geri alındı|uygulandı/i);
  assert.match(partial, /yalnızca kısmen yenilendi/);
});

test('memory command handler refreshes and gates success on the response body', () => {
  assert.match(systemPageSource, /const response = await api\.post\(definition\.path, definition\.body\)/);
  assert.match(systemPageSource, /const outcome = evaluateMemoryCommandResponse\(command, response\)/);
  assert.match(systemPageSource, /if \(!outcome\.complete\)/);
  assert.match(systemPageSource, /recovery: memoryRecoveryNotice\(outcome, refreshed\)/);
});

test('refresh summary marks every failed source as partial', () => {
  const complete = summarizeMemoryRefresh([
    { status: 'fulfilled' },
    { status: 'fulfilled' },
    { status: 'fulfilled' },
  ]);
  assert.deepEqual(complete, {
    complete: true,
    partial: false,
    lifecycleComplete: true,
    failedSources: [],
  });

  const partial = summarizeMemoryRefresh([
    { status: 'fulfilled' },
    { status: 'rejected' },
    { status: 'fulfilled' },
  ]);
  assert.equal(partial.partial, true);
  assert.equal(partial.lifecycleComplete, false);
  assert.deepEqual(partial.failedSources, ['records']);

  const snapshotOnly = summarizeMemoryRefresh([
    { status: 'fulfilled' },
    { status: 'fulfilled' },
    { status: 'rejected' },
  ]);
  assert.equal(snapshotOnly.partial, true);
  assert.equal(snapshotOnly.lifecycleComplete, true);
  assert.deepEqual(snapshotOnly.failedSources, ['snapshot']);
});
