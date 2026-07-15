import assert from 'node:assert/strict';
import test from 'node:test';

import {
  ApiError,
  createApiClient,
  DEFAULT_STREAM_DEADLINE_MS,
} from '../src/lib/apiClient.js';

const encoder = new TextEncoder();

test('default chat stream deadline leaves a small margin above the server limit', () => {
  assert.ok(DEFAULT_STREAM_DEADLINE_MS > 90_000);
  assert.ok(DEFAULT_STREAM_DEADLINE_MS <= 100_000);
});

test('stream parses NDJSON split across arbitrary chunks', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async () => streamResponse([
    '{"type":"sta',
    'tus","status":"processing"}\n{"type":"del',
    'ta","delta":"Merhaba"}\n',
    '{"type":"done","reply":"Merhaba"}',
  ]);

  const events = [];
  const api = createApiClient();
  const result = await api.stream('/chat/stream', {}, (event) => events.push(event));

  assert.equal(result.eventCount, 3);
  assert.deepEqual(events.map((event) => event.type), ['status', 'delta', 'done']);
  assert.equal(events[1].delta, 'Merhaba');
});

test('stream rejects malformed NDJSON without emitting the malformed event', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async () => streamResponse([
    '{"type":"status"}\n',
    '{not-json}\n',
  ]);

  const events = [];
  const api = createApiClient();

  await assert.rejects(
    api.stream('/chat/stream', {}, (event) => events.push(event)),
    (error) => error instanceof ApiError && error.message === 'Invalid streaming event received.',
  );
  assert.deepEqual(events.map((event) => event.type), ['status']);
});

test('stream cancellation aborts the active reader', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  let readerCancelled = false;
  globalThis.fetch = async () => new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode('{"type":"status"}\n'));
    },
    cancel() {
      readerCancelled = true;
    },
  }), {
    status: 200,
    headers: { 'content-type': 'application/x-ndjson' },
  });

  const controller = new AbortController();
  const api = createApiClient();
  const pending = api.stream('/chat/stream', { signal: controller.signal });
  await new Promise((resolve) => setTimeout(resolve, 0));
  controller.abort('user-stop');

  await assert.rejects(pending, (error) => error?.name === 'AbortError');
  assert.equal(readerCancelled, true);
});

test('request applies a default deadline and returns a clear timeout error', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (_url, options) => new Promise((_resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(options.signal.reason), { once: true });
  });

  const api = createApiClient({ deadlineMs: 5 });
  await assert.rejects(
    api.get('/slow'),
    (error) => error instanceof ApiError
      && error.code === 'timeout'
      && error.details?.deadline_ms === 5
      && error.message === 'İstek zaman aşımına uğradı. Lütfen yeniden dene.',
  );
});

test('request merges caller cancellation without misreporting it as a timeout', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  let fetchSignal;
  globalThis.fetch = async (_url, options) => {
    fetchSignal = options.signal;
    return new Promise((_resolve, reject) => {
      options.signal.addEventListener('abort', () => reject(options.signal.reason), { once: true });
    });
  };

  const caller = new AbortController();
  const api = createApiClient({ deadlineMs: 1_000 });
  const pending = api.get('/cancelled', { signal: caller.signal });
  caller.abort(new DOMException('Kullanıcı iptal etti.', 'AbortError'));

  await assert.rejects(pending, (error) => error?.name === 'AbortError');
  assert.notEqual(fetchSignal, caller.signal);
  assert.equal(fetchSignal.aborted, true);
});

test('stream deadline cancels the reader and uses the timeout error contract', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  let readerCancelled = false;
  globalThis.fetch = async () => new Response(new ReadableStream({
    start(controller) {
      controller.enqueue(encoder.encode('{"type":"status"}\n'));
    },
    cancel() {
      readerCancelled = true;
    },
  }), {
    status: 200,
    headers: { 'content-type': 'application/x-ndjson' },
  });

  const api = createApiClient({ streamDeadlineMs: 5 });
  await assert.rejects(
    api.stream('/chat/stream'),
    (error) => error instanceof ApiError && error.code === 'timeout',
  );
  assert.equal(readerCancelled, true);
});

function streamResponse(chunks) {
  return new Response(new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  }), {
    status: 200,
    headers: { 'content-type': 'application/x-ndjson' },
  });
}
