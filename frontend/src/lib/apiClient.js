export class ApiError extends Error {
  constructor(message, { status = 0, details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
  }
}

const MAX_STREAM_BUFFER_LENGTH = 1_000_000;
const MAX_STREAM_EVENTS = 10_000;

export function createApiClient({ baseUrl = '', getToken = () => '', onUnauthorized } = {}) {
  async function request(path, options = {}) {
    const token = getToken?.() || '';
    const headers = new Headers(options.headers || {});
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    const response = await fetch(`${baseUrl}${path}`, { ...options, headers });
    if (!response.ok) {
      const details = await readResponseBody(response);
      if (response.status === 401 || response.status === 403) {
        onUnauthorized?.(response.status);
      }
      throw new ApiError(errorMessage(details), { status: response.status, details });
    }
    return readResponseBody(response);
  }

  async function stream(path, options = {}, onEvent = () => {}) {
    const token = getToken?.() || '';
    const headers = new Headers(options.headers || {});
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }
    if (!headers.has('Accept')) {
      headers.set('Accept', 'application/x-ndjson');
    }

    const response = await fetch(`${baseUrl}${path}`, { ...options, headers });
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
    const signal = options.signal;
    const abortReader = () => {
      reader.cancel().catch(() => {});
    };
    signal?.addEventListener('abort', abortReader, { once: true });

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
      signal?.removeEventListener('abort', abortReader);
      reader.releaseLock();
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
  throw new DOMException('The request was aborted.', 'AbortError');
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
