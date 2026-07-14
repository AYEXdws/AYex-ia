import assert from 'node:assert/strict';
import test from 'node:test';

import { ApiError } from '../src/lib/apiClient.js';
import { sendChatMessage } from '../src/lib/chatTransport.js';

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
