export class ApiError extends Error {
  constructor(message, { status = 0, details = null, code = '' } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
    this.code = code;
  }
}

const MAX_STREAM_BUFFER_LENGTH = 1_000_000;
const MAX_STREAM_EVENTS = 10_000;
export const DEFAULT_REQUEST_DEADLINE_MS = 15_000;
export const DEFAULT_STREAM_DEADLINE_MS = 90_000;

export function createApiClient({
  baseUrl = '',
  getToken = () => '',
  onUnauthorized,
  deadlineMs = DEFAULT_REQUEST_DEADLINE_MS,
  streamDeadlineMs = DEFAULT_STREAM_DEADLINE_MS,
} = {}) {
  async function request(path, options = {}) {
    const token = getToken?.() || '';
    const headers = new Headers(options.headers || {});
    const deadline = createDeadline(options.signal, options.deadlineMs, deadlineMs);
    const { deadlineMs: _deadlineMs, ...fetchOptions } = options;
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    try {
      const response = await fetch(`${baseUrl}${path}`, {
        ...fetchOptions,
        headers,
        signal: deadline.signal,
      });
      if (!response.ok) {
        const details = await readResponseBody(response);
        if (response.status === 401 || response.status === 403) {
          onUnauthorized?.(response.status);
        }
        throw new ApiError(errorMessage(details), { status: response.status, details });
      }
      return await readResponseBody(response);
    } catch (error) {
      throw deadline.toError(error);
    } finally {
      deadline.dispose();
    }
  }

  async function stream(path, options = {}, onEvent = () => {}) {
    const token = getToken?.() || '';
    const headers = new Headers(options.headers || {});
    const deadline = createDeadline(options.signal, options.deadlineMs, streamDeadlineMs);
    const { deadlineMs: _deadlineMs, ...fetchOptions } = options;
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    if (!headers.has('Accept')) {
      headers.set('Accept', 'application/x-ndjson');
    }

    try {
      const response = await fetch(`${baseUrl}${path}`, {
        ...fetchOptions,
        headers,
        signal: deadline.signal,
      });
      if (!response.ok) {
        const details = await readResponseBody(response);
        if (response.status === 401 || response.status === 403) {
          onUnauthorized?.(response.status);
        }
        throw new ApiError(errorMessage(details), { status: response.status, details });
      }
      if (!response.body) {
        throw new ApiError('Streaming response body is unavailable.', { status: response.status });
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let eventCount = 0;
      const signal = deadline.signal;
      const abortReader = () => {
        reader.cancel().catch(() => {});
      };
      signal.addEventListener('abort', abortReader, { once: true });

      try {
        while (true) {
          throwIfAborted(signal);
          const { value, done } = await reader.read();
          throwIfAborted(signal);
          buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
          if (buffer.length > MAX_STREAM_BUFFER_LENGTH) {
            throw new ApiError('Streaming response exceeded the safe buffer limit.');
          }

          const lines = buffer.split('\n');
          buffer = lines.pop() || '';
          for (const line of lines) {
            eventCount = emitNdjsonEvent(line, eventCount, onEvent);
          }
          if (done) break;
        }

        buffer += decoder.decode();
        if (buffer.trim()) {
          eventCount = emitNdjsonEvent(buffer, eventCount, onEvent);
        }
        return { eventCount };
      } finally {
        signal.removeEventListener('abort', abortReader);
        reader.releaseLock();
      }
    } catch (error) {
      throw deadline.toError(error);
    } finally {
      deadline.dispose();
    }
  }

  return {
    request,
    get: (path, options = {}) => request(path, { ...options, method: 'GET' }),
    post: (path, body, options = {}) =>
      request(path, {
        ...options,
        method: 'POST',
        headers: jsonHeaders(options.headers),
        body: JSON.stringify(body)
      }),
    patch: (path, body, options = {}) =>
      request(path, {
        ...options,
        method: 'PATCH',
        headers: jsonHeaders(options.headers),
        body: JSON.stringify(body)
      }),
    stream
  };
}

export function parseNdjsonLine(line) {
  const value = String(line || '').trim();
  if (!value) return null;
  try {
    return JSON.parse(value);
  } catch {
    throw new ApiError('Invalid streaming event received.');
  }
}

function emitNdjsonEvent(line, eventCount, onEvent) {
  const event = parseNdjsonLine(line);
  if (!event) return eventCount;
  const nextCount = eventCount + 1;
  if (nextCount > MAX_STREAM_EVENTS) {
    throw new ApiError('Streaming response exceeded the safe event limit.');
  }
  onEvent(event);
  return nextCount;
}

function throwIfAborted(signal) {
  if (!signal?.aborted) return;
  if (signal.reason instanceof Error) throw signal.reason;
  throw new DOMException('The request was aborted.', 'AbortError');
}

function createDeadline(callerSignal, requestedMs, fallbackMs) {
  const controller = new AbortController();
  const durationMs = normalizeDeadline(requestedMs, fallbackMs);
  let timedOut = false;
  const forwardCallerAbort = () => controller.abort(callerSignal?.reason);

  if (callerSignal?.aborted) {
    forwardCallerAbort();
  } else {
    callerSignal?.addEventListener('abort', forwardCallerAbort, { once: true });
  }

  const timer = globalThis.setTimeout(() => {
    if (controller.signal.aborted) return;
    timedOut = true;
    controller.abort(new DOMException('Request deadline exceeded.', 'TimeoutError'));
  }, durationMs);

  return {
    signal: controller.signal,
    toError(error) {
      if (!timedOut) return error;
      const details = { code: 'timeout', deadline_ms: durationMs };
      return new ApiError('İstek zaman aşımına uğradı. Lütfen yeniden dene.', {
        details,
        code: 'timeout',
      });
    },
    dispose() {
      globalThis.clearTimeout(timer);
      callerSignal?.removeEventListener('abort', forwardCallerAbort);
    },
  };
}

function normalizeDeadline(value, fallback) {
  const requested = Number(value);
  if (Number.isFinite(requested) && requested > 0) return Math.max(1, Math.round(requested));
  const safeFallback = Number(fallback);
  if (Number.isFinite(safeFallback) && safeFallback > 0) {
    return Math.max(1, Math.round(safeFallback));
  }
  return DEFAULT_REQUEST_DEADLINE_MS;
}

function jsonHeaders(input) {
  const headers = new Headers(input || {});
  if (!headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  return headers;
}

async function readResponseBody(response) {
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return response.json();
  }
  const text = await response.text();
  return text ? { detail: text } : {};
}

function errorMessage(details) {
  if (typeof details?.detail === 'string' && details.detail.trim()) {
    return details.detail.trim();
  }
  return 'Request failed.';
}
