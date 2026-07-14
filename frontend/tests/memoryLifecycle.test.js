import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const panelSource = readFileSync(
  new URL('../src/components/MemoryLifecyclePanel.jsx', import.meta.url),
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
    summarizeMemoryRefresh
  };
`);
const {
  normalizeMemoryLifecycleStatus,
  canUndoMemory,
  memoryCommandError,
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
