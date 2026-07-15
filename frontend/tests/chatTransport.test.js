import assert from 'node:assert/strict';
import test from 'node:test';

import { ApiError } from '../src/lib/apiClient.js';
import {
  classifySessionHistory,
  createChatIdempotencyKey,
  sendChatMessage,
  SESSION_HISTORY_STATES,
} from '../src/lib/chatTransport.js';

test('classifies session history outcomes without exposing transport details', () => {
  const ready = classifySessionHistory({ data: { session: { id: 'session-1' }, messages: [] } });
  const missing = classifySessionHistory({ data: { session: null, messages: [] } });
  const unauthorized = classifySessionHistory({ error: new ApiError('private', { status: 401 }) });
  const transport = classifySessionHistory({ error: new TypeError('private network detail') });
  const malformed = classifySessionHistory({ data: {} });

  assert.deepEqual(ready, { kind: SESSION_HISTORY_STATES.READY, message: '', retryable: false });
  assert.equal(missing.kind, SESSION_HISTORY_STATES.NOT_FOUND);
  assert.equal(missing.retryable, false);
  assert.equal(unauthorized.kind, SESSION_HISTORY_STATES.UNAUTHORIZED);
  assert.equal(unauthorized.retryable, false);
  assert.equal(transport.kind, SESSION_HISTORY_STATES.RETRYABLE_ERROR);
  assert.equal(transport.retryable, true);
  assert.equal(malformed.kind, SESSION_HISTORY_STATES.RETRYABLE_ERROR);
  assert.doesNotMatch(`${missing.message} ${unauthorized.message} ${transport.message}`, /private|payload|trace/i);
});

test('creates a bounded idempotency key for each logical message', () => {
  const first = createChatIdempotencyKey();
  const second = createChatIdempotencyKey();

  assert.match(first, /^[A-Za-z0-9._:-]{8,128}$/);
  assert.match(second, /^[A-Za-z0-9._:-]{8,128}$/);
  assert.notEqual(first, second);
});

test('falls back once only for explicitly unsupported stream statuses', async () => {
  for (const status of [404, 405, 406, 415, 501]) {
    let postCount = 0;
    const api = {
      stream: async () => {
        throw new ApiError('Unsupported', { status });
      },
      post: async () => {
        postCount += 1;
        return { reply: 'Fallback yanıtı' };
      },
    };

    const result = await sendChatMessage({ api, payload: { text: 'Merhaba' } });

    assert.equal(postCount, 1);
    assert.equal(result.transport, 'request');
    assert.equal(result.data.reply, 'Fallback yanıtı');
  }
});

test('does not fall back for a server failure', async () => {
  let postCount = 0;
  const api = {
    stream: async () => {
      throw new ApiError('Server error', { status: 500 });
    },
    post: async () => {
      postCount += 1;
    },
  };

  await assert.rejects(sendChatMessage({ api, payload: { text: 'Tek gönderim' } }), ApiError);
  assert.equal(postCount, 0);
});

test('reuses the logical message idempotency key for request fallback', async () => {
  const logicalKey = 'chat-logical-message-001';
  let streamKey = '';
  let fallbackKey = '';
  const api = {
    stream: async (_path, options) => {
      streamKey = options.headers['X-Idempotency-Key'];
      throw new ApiError('Unsupported', { status: 404 });
    },
    post: async (_path, _payload, options) => {
      fallbackKey = options.headers['X-Idempotency-Key'];
      return { reply: 'Fallback yanıtı' };
    },
  };

  const result = await sendChatMessage({
    api,
    payload: { text: 'Tek mantıksal gönderim' },
    idempotencyKey: logicalKey,
  });

  assert.equal(streamKey, logicalKey);
  assert.equal(fallbackKey, logicalKey);
  assert.equal(result.idempotencyKey, logicalKey);
});

test('does not repeat the message after an uncertain network failure', async () => {
  let postCount = 0;
  const networkError = new TypeError('fetch failed');
  const api = {
    stream: async () => {
      throw networkError;
    },
    post: async () => {
      postCount += 1;
    },
  };

  await assert.rejects(
    sendChatMessage({ api, payload: { text: 'Tek kez gönder' } }),
    (error) => error === networkError,
  );
  assert.equal(postCount, 0);
});

test('does not fall back after a timeout-like API error without an unsupported status', async () => {
  let postCount = 0;
  const api = {
    stream: async () => {
      throw new ApiError('Timed out');
    },
    post: async () => {
      postCount += 1;
    },
  };

  await assert.rejects(sendChatMessage({ api, payload: { text: 'Bekle' } }), ApiError);
  assert.equal(postCount, 0);
});

test('assembles ordered status, delta and done events', async () => {
  const statuses = [];
  const deltas = [];
  const api = streamApi([
    { type: 'status', status: 'processing' },
    { type: 'delta', delta: 'AYEX ' },
    { type: 'delta', delta: 'hazır.' },
    { type: 'done', session_id: 'session-1', metrics: { source: 'test' } },
  ]);

  const result = await sendChatMessage({
    api,
    payload: { text: 'Durum ne?' },
    onStatus: (status) => statuses.push(status.status),
    onDelta: (fullText) => deltas.push(fullText),
  });

  assert.deepEqual(statuses, ['processing']);
  assert.deepEqual(deltas, ['AYEX ', 'AYEX hazır.']);
  assert.equal(result.data.reply, 'AYEX hazır.');
  assert.equal(result.data.session_id, 'session-1');
});

test('preserves heartbeat and phase details as chat progress', async () => {
  const statuses = [];
  const api = streamApi([
    { type: 'status', status: 'processing', mode: 'buffered' },
    {
      type: 'status',
      phase: 'waiting_for_model',
      heartbeat: true,
      data: { status: 'processing', mode: 'buffered' },
    },
    { type: 'delta', delta: 'Hazır.' },
    { type: 'done', session_id: 'session-heartbeat' },
  ]);

  await sendChatMessage({
    api,
    payload: { text: 'Bekle' },
    onStatus: (status) => statuses.push(status),
  });

  assert.equal(statuses.length, 2);
  assert.equal(statuses[1].status, 'processing');
  assert.equal(statuses[1].mode, 'buffered');
  assert.equal(statuses[1].heartbeat, true);
  assert.equal(statuses[1].phase, 'waiting_for_model');
});

test('keeps a server stream timeout distinct from a network failure', async () => {
  const api = streamApi([
    { type: 'status', status: 'processing' },
    {
      type: 'error',
      status: 'timeout',
      phase: 'waiting_for_model',
      error: 'Server deadline reached.',
    },
  ]);

  await assert.rejects(
    sendChatMessage({ api, payload: { text: 'Uzun yanıt' } }),
    (error) => error instanceof ApiError
      && error.code === 'server_timeout'
      && error.details?.status === 'timeout'
      && error.details?.phase === 'waiting_for_model'
      && error.details?.transport === 'stream',
  );
});

test('accepts a done-only response when done contains a reply', async () => {
  const api = streamApi([{ type: 'done', reply: 'Hazır cevap.' }]);

  const result = await sendChatMessage({ api, payload: { text: 'Kısa cevap' } });

  assert.equal(result.data.reply, 'Hazır cevap.');
});

test('fails safely when done arrives before later reply content', async () => {
  const api = streamApi([
    { type: 'done', reply: 'Erken tamamlandı.' },
    { type: 'delta', delta: 'Geç veri' },
  ]);

  await assert.rejects(
    sendChatMessage({ api, payload: { text: 'Sıra testi' } }),
    (error) => error instanceof ApiError && error.message.includes('after completion'),
  );
});

test('fails safely when completion has no reply', async () => {
  const api = streamApi([{ type: 'done', metrics: {} }]);

  await assert.rejects(
    sendChatMessage({ api, payload: { text: 'Boş cevap' } }),
    (error) => error instanceof ApiError && error.message.includes('without a reply'),
  );
});

test('rejects reply content that arrives before the stream is ready', async () => {
  const api = streamApi([
    { type: 'delta', delta: 'Başladı' },
    { type: 'done' },
  ]);

  await assert.rejects(
    sendChatMessage({ api, payload: { text: 'Sıra testi' } }),
    (error) => error instanceof ApiError && error.message.includes('before the stream was ready'),
  );
});

test('abort never triggers fallback', async () => {
  let postCount = 0;
  const controller = new AbortController();
  const api = {
    stream: async () => {
      controller.abort('user-stop');
      throw new DOMException('Aborted', 'AbortError');
    },
    post: async () => {
      postCount += 1;
    },
  };

  await assert.rejects(
    sendChatMessage({ api, payload: { text: 'Durdur' }, signal: controller.signal }),
    (error) => error?.name === 'AbortError',
  );
  assert.equal(postCount, 0);
});

function streamApi(events) {
  return {
    stream: async (_path, _options, onEvent) => {
      for (const event of events) onEvent(event);
    },
    post: async () => {
      throw new Error('Fallback should not run.');
    },
  };
}
