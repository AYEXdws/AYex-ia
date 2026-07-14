export class ApiError extends Error {
  constructor(message, { status = 0, details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
  }
}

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

    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const lines = buffer.split('\n');
      buffer = done ? '' : lines.pop() || '';

      for (const line of lines) {
        const event = parseNdjsonLine(line);
        if (!event) continue;
        eventCount += 1;
        onEvent(event);
      }
      if (done) break;
    }

    const trailingEvent = parseNdjsonLine(buffer);
    if (trailingEvent) {
      eventCount += 1;
      onEvent(trailingEvent);
    }
    return { eventCount };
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
