import { ApiError } from './apiClient.js';

const STREAM_FALLBACK_STATUSES = new Set([404, 405, 406, 415, 501]);

export async function sendChatMessage({ api, payload, signal, onStatus, onDelta }) {
  let receivedEvent = false;
  let streamedText = '';
  let completed = null;

  try {
    await api.stream(
      '/chat/stream',
      {
        method: 'POST',
        signal,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      },
      (rawEvent) => {
        receivedEvent = true;
        const event = normalizeStreamEvent(rawEvent);
        if (event.type === 'status') {
          onStatus?.(event.data);
          return;
        }
        if (event.type === 'delta') {
          streamedText += event.text;
          onDelta?.(streamedText, event.text);
          return;
        }
        if (event.type === 'done') {
          completed = normalizeDonePayload(event.data, streamedText);
          return;
        }
        if (event.type === 'error') {
          throw new ApiError(event.message || 'Chat stream failed.');
        }
      }
    );

    if (!completed) {
      throw new ApiError('Chat stream ended before completion.');
    }
    return { data: completed, transport: 'stream' };
  } catch (error) {
    if (signal?.aborted) throw error;
    const canFallback = !receivedEvent && shouldFallback(error);
    if (!canFallback) throw error;
    const data = await api.post('/chat', payload, { signal });
    return { data, transport: 'request' };
  }
}

export function normalizeStreamEvent(event) {
  const type = String(event?.type || event?.event || '').trim().toLowerCase();
  const nested = event?.data && typeof event.data === 'object' ? event.data : event;
  if (type === 'delta') {
    return {
      type,
      text: String(event?.delta ?? event?.text ?? nested?.delta ?? nested?.text ?? '')
    };
  }
  if (type === 'error') {
    return {
      type,
      message: String(event?.message ?? event?.error ?? nested?.message ?? nested?.detail ?? '')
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
  return !(error instanceof ApiError) || error.status === 0 || STREAM_FALLBACK_STATUSES.has(error.status);
}
