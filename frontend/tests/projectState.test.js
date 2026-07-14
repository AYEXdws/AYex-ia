import assert from 'node:assert/strict';
import test from 'node:test';

import {
  applyProjectStateProposal,
  fetchProjectStateProposals,
  normalizeProjectStateProposalDecision,
  normalizeProjectStateProposalList,
  rejectProjectStateProposal,
} from '../src/lib/projectState.js';

test('project state proposal list is bounded and redacts private-looking values', () => {
  const result = normalizeProjectStateProposalList({
    read_only: true,
    project_id: 'project-1',
    canonical_version: 4,
    proposals: [{
      id: 'proposal-1',
      project_id: 'project-1',
      status: 'pending_review',
      changed_fields: ['current_focus', 'next_actions', 'private_payload'],
      changes: {
        current_focus: '/Users/example/private',
        next_actions: ['Inspect .ayex/private.json'],
        private_payload: 'must not render',
      },
      reason: 'Review .env before continuing',
    }],
  }, 'project-1');

  assert.equal(result.readOnly, true);
  assert.equal(result.canonicalVersion, 4);
  assert.deepEqual(result.proposals[0].changedFields, ['current_focus', 'next_actions']);
  assert.equal(result.proposals[0].changes.current_focus, '[özel_yol]');
  assert.equal(result.proposals[0].changes.next_actions[0], 'Inspect [özel_veri]');
  assert.doesNotMatch(JSON.stringify(result), /\/Users|\.ayex|\.env|must not render/);
});

test('project state apply sends explicit confirmation and expected version', async () => {
  const calls = [];
  const api = {
    post: async (path, body) => {
      calls.push({ path, body });
      return {
        id: 'proposal-1',
        project_id: 'project-1',
        status: 'applied',
        changed_fields: ['current_focus'],
        previous_version: 4,
        version: 5,
        reviewed_at: '2026-07-15T00:00:00',
        canonical_state: {
          read_only: true,
          project_id: 'project-1',
          version: 5,
        },
      };
    },
  };

  const result = await applyProjectStateProposal(api, 'project-1', 'proposal-1', 4);

  assert.equal(result.status, 'applied');
  assert.equal(result.canonicalState.version, 5);
  assert.deepEqual(calls[0].body, { confirm: true, expected_version: 4 });
  assert.match(calls[0].path, /\/apply$/);
});

test('project state reject is explicit and proposal responses fail closed on identity mismatch', async () => {
  const calls = [];
  const api = {
    get: async () => ({ read_only: true, project_id: 'project-1', canonical_version: 1, proposals: [] }),
    post: async (path, body) => {
      calls.push({ path, body });
      return {
        id: 'proposal-1',
        project_id: 'project-1',
        status: 'rejected',
        version: 1,
        reviewed_at: '2026-07-15T00:00:00',
      };
    },
  };

  const list = await fetchProjectStateProposals(api, 'project-1');
  const result = await rejectProjectStateProposal(api, 'project-1', 'proposal-1');

  assert.equal(list.readOnly, true);
  assert.equal(result.status, 'rejected');
  assert.deepEqual(calls[0].body, { confirm: true });
  assert.equal(
    normalizeProjectStateProposalDecision(
      { id: 'other', project_id: 'project-1', status: 'rejected', version: 1 },
      'project-1',
      'proposal-1'
    ),
    null
  );
});
