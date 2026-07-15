import { ApiError } from './apiClient.js';

const STREAM_FALLBACK_STATUSES = new Set([404, 405, 406, 415, 501]);
const SERVER_TIMEOUT_STATUSES = new Set([408, 504]);
const IDEMPOTENCY_KEY_PATTERN = /^[A-Za-z0-9._:-]{8,128}$/;

export const SESSION_HISTORY_STATES = Object.freeze({
  NEW: 'new',
  LOADING: 'loading',
  READY: 'ready',
  NOT_FOUND: 'not-found',
  UNAUTHORIZED: 'unauthorized',
  RETRYABLE_ERROR: 'retryable-error',
});

export function classifySessionHistory({ data, error } = {}) {
  const status = Number(error?.status || 0);
  if (status === 401 || status === 403) {
    return sessionHistoryState(
      SESSION_HISTORY_STATES.UNAUTHORIZED,
      'Bu konuşmayı açmak için yeniden giriş yapman gerekiyor.'
    );
  }
  if (status === 404 || (!error && data?.session === null)) {
    return sessionHistoryState(
      SESSION_HISTORY_STATES.NOT_FOUND,
      'Bu konuşma bulunamadı. Seçimin korunuyor; yeni bir konuşmaya yalnızca sen geçebilirsin.'
    );
  }
  if (error || !validSessionHistoryPayload(data)) {
    return sessionHistoryState(
      SESSION_HISTORY_STATES.RETRYABLE_ERROR,
      'Konuşma geçmişi şu an okunamadı. Seçimin korunuyor; yeniden deneyebilirsin.',
      true
    );
  }
  return sessionHistoryState(SESSION_HISTORY_STATES.READY, '');
}

export function createChatIdempotencyKey() {
  const uuid = globalThis.crypto?.randomUUID?.();
  if (uuid) return `chat-${uuid}`;
  const random = Math.random().toString(36).slice(2, 14).padEnd(8, '0');
  return `chat-${Date.now().toString(36)}-${random}`;
}

export async function sendChatMessage({
  api,
  payload,
  signal,
  onStatus,
  onDelta,
  idempotencyKey,
}) {
  let receivedEvent = false;
  let streamedText = '';
  let completed = null;
  let phase = 'waiting';
  const requestKey = validIdempotencyKey(idempotencyKey)
    ? idempotencyKey
    : createChatIdempotencyKey();
  const requestHeaders = {
    'Content-Type': 'application/json',
    'X-Idempotency-Key': requestKey,
  };

  try {
    await api.stream(
      '/chat/stream',
      {
        method: 'POST',
        signal,
        headers: requestHeaders,
        body: JSON.stringify(payload)
      },
      (rawEvent) => {
        receivedEvent = true;
        const event = normalizeStreamEvent(rawEvent);
        if (event.type === 'status') {
          assertStreamPhase(phase === 'waiting' || phase === 'status', 'Status event arrived out of order.');
          phase = 'status';
          onStatus?.(event.data);
          return;
        }
        if (event.type === 'delta') {
          assertStreamPhase(
            phase === 'status' || phase === 'reply',
            phase === 'done'
              ? 'Reply content arrived after completion.'
              : 'Reply content arrived before the stream was ready.',
          );
          phase = 'reply';
          streamedText += event.text;
          onDelta?.(streamedText, event.text);
          return;
        }
        if (event.type === 'done') {
          assertStreamPhase(phase !== 'done', 'Completion event was received more than once.');
          completed = normalizeDonePayload(event.data, streamedText);
          phase = 'done';
          return;
        }
        if (event.type === 'error') {
          assertStreamPhase(phase !== 'done', 'Error event arrived after completion.');
          throw streamEventError(event);
        }
        throw new ApiError('Unexpected streaming event received.');
      }
    );

    if (!completed) {
      throw new ApiError('Chat stream ended before completion.');
    }
    if (!String(completed.reply || '').trim()) {
      throw new ApiError('Chat stream completed without a reply.');
    }
    return { data: completed, transport: 'stream', idempotencyKey: requestKey };
  } catch (error) {
    if (signal?.aborted) throw error;
    const canFallback = !receivedEvent && shouldFallback(error);
    if (!canFallback) throw normalizeTransportError(error);
    try {
      const data = await api.post('/chat', payload, {
        signal,
        headers: { 'X-Idempotency-Key': requestKey },
      });
      return { data, transport: 'request', idempotencyKey: requestKey };
    } catch (fallbackError) {
      throw normalizeTransportError(fallbackError);
    }
  }
}

export function normalizeStreamEvent(event) {
  if (!event || typeof event !== 'object' || Array.isArray(event)) {
    throw new ApiError('Invalid streaming event received.');
  }
  const type = String(event?.type || event?.event || '').trim().toLowerCase();
  const nested = event?.data && typeof event.data === 'object' ? event.data : event;
  if (type === 'delta') {
    return {
      type,
      text: String(event?.delta ?? event?.text ?? nested?.delta ?? nested?.text ?? '')
    };
  }
  if (type === 'status') {
    return {
      type,
      data: {
        ...nested,
        status: event?.status ?? nested?.status,
        phase: event?.phase ?? nested?.phase,
        heartbeat: event?.heartbeat ?? nested?.heartbeat,
      },
    };
  }
  if (type === 'error') {
    return {
      type,
      message: String(
        event?.message ?? event?.error ?? nested?.message ?? nested?.error ?? nested?.detail ?? ''
      ),
      status: String(event?.status ?? nested?.status ?? '').trim().toLowerCase(),
      phase: String(event?.phase ?? nested?.phase ?? '').trim().toLowerCase(),
      data: nested,
    };
  }
  return { type, data: nested };
}

function normalizeDonePayload(data, streamedText) {
  const payload = data && typeof data === 'object' ? { ...data } : {};
  if (!payload.reply && streamedText) {
    payload.reply = streamedText;
  }
  return payload;
}

function shouldFallback(error) {
  return error instanceof ApiError && STREAM_FALLBACK_STATUSES.has(error.status);
}

function streamEventError(event) {
  const timedOut = event.status === 'timeout';
  return new ApiError(event.message || 'Chat stream failed.', {
    details: {
      ...(event.data && typeof event.data === 'object' ? event.data : {}),
      status: event.status || event.data?.status || '',
      phase: event.phase || event.data?.phase || '',
      transport: 'stream',
    },
    code: timedOut ? 'server_timeout' : 'chat_stream_error',
  });
}

function normalizeTransportError(error) {
  if (!(error instanceof ApiError) || error.code) return error;
  const detailStatus = String(error.details?.status || error.details?.code || '').toLowerCase();
  if (SERVER_TIMEOUT_STATUSES.has(error.status) || detailStatus === 'timeout') {
    return new ApiError(error.message, {
      status: error.status,
      details: error.details,
      code: 'server_timeout',
    });
  }
  return error;
}

function validSessionHistoryPayload(data) {
  return Boolean(
    data
    && typeof data === 'object'
    && !Array.isArray(data)
    && data.session
    && typeof data.session === 'object'
    && Array.isArray(data.messages)
  );
}

function sessionHistoryState(kind, message, retryable = false) {
  return { kind, message, retryable };
}

function validIdempotencyKey(value) {
  return IDEMPOTENCY_KEY_PATTERN.test(String(value || ''));
}

function assertStreamPhase(condition, message) {
  if (!condition) throw new ApiError(message);
}
