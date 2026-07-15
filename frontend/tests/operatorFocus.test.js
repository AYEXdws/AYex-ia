import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildOperatorFocusPayload,
  clearOperatorFocus,
  operatorFocusErrorMessage,
  pinOperatorFocus,
} from '../src/lib/operatorFocus.js';

test('pin sends the bounded focus body and returns only the canonical snapshot', async () => {
  const calls = [];
  const canonical = {
    focus: {
      source: 'user_pinned',
      today_focus: 'Vergi randevusunu tamamla',
      why_it_matters: 'Son gün bugün.',
      personal_item_id: 'task-7',
      personal_item_type: 'task',
    },
  };
  const api = {
    async post(path, body) {
      calls.push({ method: 'POST', path, body });
      return { pinned: true, source: 'user_pinned' };
    },
    async get(path) {
      calls.push({ method: 'GET', path });
      return canonical;
    },
  };

  const result = await pinOperatorFocus(api, {
    focus: '  Vergi randevusunu   tamamla ',
    whyItMatters: ' Son gün bugün. ',
    personalItemId: 'task-7',
    personalItemType: 'task',
  });

  assert.equal(result, canonical);
  assert.deepEqual(calls, [
    {
      method: 'POST',
      path: '/operator/focus',
      body: {
        focus: 'Vergi randevusunu tamamla',
        why_it_matters: 'Son gün bugün.',
        personal_item_id: 'task-7',
        personal_item_type: 'task',
      },
    },
    { method: 'GET', path: '/operator/snapshot' },
  ]);
});

test('pin omits optional personal binding fields when no plan link is retained', () => {
  assert.deepEqual(
    buildOperatorFocusPayload({
      focus: 'Tek işi bitir',
      whyItMatters: 'Dağınıklığı azaltır.',
    }),
    {
      focus: 'Tek işi bitir',
      why_it_matters: 'Dağınıklığı azaltır.',
    }
  );
});

test('clear sends DELETE with no body and reloads the canonical snapshot', async () => {
  const calls = [];
  const canonical = { focus: { source: 'critical_task', today_focus: 'Önerilen görev' } };
  const api = {
    async request(path, options) {
      calls.push({ path, options });
      return { pinned: false, source: 'none' };
    },
    async get(path) {
      calls.push({ path, options: { method: 'GET' } });
      return canonical;
    },
  };

  const result = await clearOperatorFocus(api);

  assert.equal(result, canonical);
  assert.deepEqual(calls, [
    { path: '/operator/focus', options: { method: 'DELETE' } },
    { path: '/operator/snapshot', options: { method: 'GET' } },
  ]);
});

test('private-looking focus input is blocked before a request', async () => {
  let requested = false;
  const api = {
    async post() {
      requested = true;
      return {};
    },
  };

  await assert.rejects(
    pinOperatorFocus(api, {
      focus: 'Open /Users/example/private/todo.txt',
      whyItMatters: 'token=private-value',
    }),
    (error) => error?.code === 'private_input'
  );
  assert.equal(requested, false);
});

test('a successful mutation with a failed canonical reload remains fail-soft', async () => {
  let mutationCompleted = false;
  const api = {
    async post() {
      mutationCompleted = true;
      return { pinned: true, source: 'user_pinned' };
    },
    async get() {
      throw new Error('private transport detail');
    },
  };

  const error = await pinOperatorFocus(api, {
    focus: 'Tek işi bitir',
    whyItMatters: 'Bugünün önceliği.',
  }).then(() => null, (caught) => caught);

  assert.equal(mutationCompleted, true);
  assert.equal(error?.code, 'snapshot_unconfirmed');
  const message = operatorFocusErrorMessage(error, 'pin');
  assert.match(message, /doğrulanamadı/i);
  assert.doesNotMatch(message, /başarı|kaydedildi|sabitlendi|doğrulandı/i);
  assert.doesNotMatch(message, /private transport detail/i);
});
