import assert from 'node:assert/strict';
import test from 'node:test';

import {
  applyPersonalStateProposal,
  buildPersonalStateProposal,
  createPersonalStateProposal,
  loadPersonalPlanData,
  normalizePersonalState,
  normalizePersonalStateProposalList,
  personalPlanErrorMessage,
  rejectPersonalStateProposal,
  undoPersonalStateProposal,
} from '../src/lib/personalPlan.js';

const TASK_ITEM = {
  id: 'task-1',
  item_type: 'task',
  title: 'Haftalık planı bitir',
  status: 'active',
  priority: 2,
  summary: 'Tek odak',
  project_id: 'project-1',
  goal_id: 'goal-1',
  horizon: '',
  success_criteria: '',
  due_at: '2026-07-16T10:00:00Z',
  blocker: '',
  cadence: '',
  next_occurrence: '',
  completion_count: 0,
  version: 1,
  created_at: '2026-07-15T10:00:00Z',
  updated_at: '2026-07-15T10:00:00Z',
};

test('personal state normalization is bounded and exposes only frozen safe fields', () => {
  const payload = {
    read_only: true,
    items: [
      { ...TASK_ITEM, summary: 'Inspect /Users/example/private and .env', private_payload: 'must not render' },
      { ...TASK_ITEM, id: 'bad-version', version: 0 },
      { ...TASK_ITEM, id: 'bad-type', item_type: 'note' },
    ],
  };

  const result = normalizePersonalState(payload);

  assert.equal(result.readOnly, true);
  assert.equal(result.items.length, 1);
  assert.equal(result.items[0].itemType, 'task');
  assert.equal(result.items[0].version, 1);
  assert.doesNotMatch(JSON.stringify(result), /\/Users|\.env|private_payload|must not render/);
  assert.match(result.items[0].summary, /\[özel_yol\]|\[özel_veri\]/);
});

test('proposal normalization fails closed on ID, type and version mismatches', () => {
  const proposal = {
    id: 'proposal-1',
    item_id: 'task-1',
    item_type: 'task',
    operation: 'update',
    status: 'pending_review',
    expected_version: 1,
    changed_fields: ['title', 'summary'],
    changes: { id: 'task-1', item_type: 'task', version: 1, title: 'Yeni başlık', summary: 'Güvenli özet' },
  };
  const result = normalizePersonalStateProposalList({ read_only: true, proposals: [proposal] });

  assert.equal(result.proposals.length, 1);
  assert.deepEqual(result.proposals[0].changedFields, ['title', 'summary']);

  const mismatches = [
    { ...proposal, item_id: 'task-2' },
    { ...proposal, item_type: 'goal' },
    { ...proposal, expected_version: 2 },
  ];
  const rejected = normalizePersonalStateProposalList({ read_only: true, proposals: mismatches });
  assert.equal(rejected.proposals.length, 0);
});

test('personal plan form builds only the frozen proposal payload', () => {
  const result = buildPersonalStateProposal('task', {
    title: '  Haftalık planı bitir  ',
    priority: '2',
    summary: 'Tek odak',
    projectId: 'project-1',
    goalId: 'goal-1',
    dueAt: '2026-07-16T10:00',
    blocker: '',
    cadence: 'ignored',
  });

  assert.deepEqual(result.payload, {
    item_type: 'task',
    title: 'Haftalık planı bitir',
    priority: 2,
    summary: 'Tek odak',
    project_id: 'project-1',
    goal_id: 'goal-1',
    due_at: '2026-07-16T10:00',
  });
  assert.equal(result.error, '');
});

test('form submission creates a proposal only and never calls an apply path', async () => {
  const calls = [];
  const api = {
    post: async (path, body) => {
      calls.push({ path, body });
      return {
        proposal_only: true,
        id: 'proposal-1',
        item_type: 'goal',
        status: 'pending_review',
        expected_version: 0,
      };
    },
  };

  const result = await createPersonalStateProposal(api, 'goal', {
    title: 'Yıl sonu hedefi',
    priority: '1',
    horizon: '2026 sonu',
    successCriteria: 'Üç ölçülebilir çıktı',
  });

  assert.equal(result.status, 'pending_review');
  assert.deepEqual(calls, [{
    path: '/personal/state-proposals',
    body: {
      item_type: 'goal',
      title: 'Yıl sonu hedefi',
      priority: 1,
      horizon: '2026 sonu',
      success_criteria: 'Üç ölçülebilir çıktı',
    },
  }]);
  assert.doesNotMatch(calls[0].path, /apply|undo/);
});

test('apply reject and undo use explicit confirmation bodies', async () => {
  const calls = [];
  const api = {
    post: async (path, body) => {
      calls.push({ path, body });
      if (path.endsWith('/apply')) {
        return {
          id: 'proposal-1',
          item_id: 'task-1',
          item_type: 'task',
          status: 'applied',
          previous_version: 0,
          version: 1,
          item: TASK_ITEM,
        };
      }
      if (path.endsWith('/reject')) {
        return {
          id: 'proposal-1',
          item_type: 'task',
          status: 'rejected',
          expected_version: 0,
        };
      }
      return {
        id: 'proposal-1',
        item_id: 'task-1',
        item_type: 'task',
        status: 'undone',
        previous_version: 1,
        version: 2,
      };
    },
  };
  const pending = {
    id: 'proposal-1',
    itemId: '',
    itemType: 'task',
    status: 'pending_review',
    expectedVersion: 0,
  };

  await applyPersonalStateProposal(api, pending);
  await rejectPersonalStateProposal(api, pending);
  await undoPersonalStateProposal(api, {
    ...pending,
    itemId: 'task-1',
    status: 'applied',
    appliedVersion: 1,
    undoAvailable: true,
  }, 'Yanlış görev kaydı');

  assert.deepEqual(calls, [
    {
      path: '/personal/state-proposals/proposal-1/apply',
      body: { confirm: true, expected_version: 0 },
    },
    {
      path: '/personal/state-proposals/proposal-1/reject',
      body: { confirm: true },
    },
    {
      path: '/personal/state-proposals/proposal-1/undo',
      body: { confirm: true, expected_version: 1, reason: 'Yanlış görev kaydı' },
    },
  ]);
});

test('apply response rejects stale type and version bindings', async () => {
  const pending = {
    id: 'proposal-1',
    itemId: '',
    itemType: 'task',
    status: 'pending_review',
    expectedVersion: 0,
  };
  const api = {
    post: async () => ({
      id: 'proposal-1',
      item_id: 'task-1',
      item_type: 'goal',
      status: 'applied',
      previous_version: 1,
      version: 2,
      item: { ...TASK_ITEM, item_type: 'goal', version: 2 },
    }),
  };

  await assert.rejects(applyPersonalStateProposal(api, pending), /invalid personal proposal apply response/);
  assert.equal(
    personalPlanErrorMessage({ status: 409 }, 'apply'),
    'Plan kaydı değişmiş. Bilgiler yenilendi; işlem yapılmadı.'
  );
});

test('failed refresh returns partial verified state without inventing missing data', async () => {
  const api = {
    get: async (path) => {
      if (path === '/personal/state') return { read_only: true, items: [TASK_ITEM] };
      throw Object.assign(new Error('unavailable'), { status: 503 });
    },
  };

  const result = await loadPersonalPlanData(api);

  assert.equal(result.partial, true);
  assert.equal(result.state.items.length, 1);
  assert.equal(result.proposals, null);
  assert.equal(result.stateError, false);
  assert.equal(result.proposalError, true);
});

test('private-looking form input is blocked before any request', async () => {
  let calls = 0;
  const api = { post: async () => { calls += 1; } };

  await assert.rejects(
    createPersonalStateProposal(api, 'routine', {
      title: 'Inspect .env',
      priority: '3',
      cadence: 'Her gün',
    }),
    /private-looking data/
  );
  assert.equal(calls, 0);
});
