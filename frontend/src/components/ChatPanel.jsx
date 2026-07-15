import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Archive, ArrowUp, MessageSquareText, RotateCcw, Sparkles, Square, Trash2 } from 'lucide-react';
import MessageBubble from './MessageBubble';
import TypingDots from './TypingDots';
import {
  classifySessionHistory,
  createChatIdempotencyKey,
  sendChatMessage,
  SESSION_HISTORY_STATES,
} from '../lib/chatTransport';

const INITIAL_MESSAGE = {
  role: 'assistant',
  text: 'Buradayım. Bugünkü odağını, bir projeyi veya çözmemiz gereken tek sorunu yaz.',
  meta: 'AYEX-IA hazır',
  messageId: 'welcome',
  sessionId: '',
  feedback: null,
  responseMode: '',
};

const PROMPTS = [
  'Şu an nerede duruyoruz?',
  'Bugünkü ana odağım ne?',
  'Önce hangi riski çözmeliyim?',
  'Sıradaki en doğru hamle ne?',
];

const NEW_SESSION_STATE = Object.freeze({
  kind: SESSION_HISTORY_STATES.NEW,
  message: '',
  retryable: false,
});
const LOADING_SESSION_STATE = Object.freeze({
  kind: SESSION_HISTORY_STATES.LOADING,
  message: '',
  retryable: false,
});
const READY_SESSION_STATE = Object.freeze({
  kind: SESSION_HISTORY_STATES.READY,
  message: '',
  retryable: false,
});
const EMPTY_DELETE_STATE = Object.freeze({ sessionId: '', busy: false, error: '' });

export default function ChatPanel({
  api,
  selectedSessionId,
  activeProjectId,
  activeProjectName,
  serviceReady,
  onSessionChange,
  onDeleteSession,
  onStatus,
  onRefreshSurface,
}) {
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const [drafts, setDrafts] = useState({});
  const [typing, setTyping] = useState(false);
  const [chatStage, setChatStage] = useState('');
  const [retryRequest, setRetryRequest] = useState(null);
  const [sessionLoadState, setSessionLoadState] = useState(
    selectedSessionId ? LOADING_SESSION_STATE : NEW_SESSION_STATE
  );
  const [sessionLoadAttempt, setSessionLoadAttempt] = useState(0);
  const [deleteState, setDeleteState] = useState(EMPTY_DELETE_STATE);
  const scrollRef = useRef(null);
  const textareaRef = useRef(null);
  const sessionLoadIdRef = useRef(0);
  const sessionLoadControllerRef = useRef(null);
  const skipSessionLoadIdRef = useRef('');
  const requestControllerRef = useRef(null);
  const stickToBottomRef = useRef(true);
  const draftKey = draftKeyForSession(selectedSessionId);
  const text = drafts[draftKey] || '';
  const loadingSession = sessionLoadState.kind === SESSION_HISTORY_STATES.LOADING;
  const sessionError = sessionLoadState.message;
  const sessionHasError = Boolean(sessionError);

  const canSend = useMemo(
    () => text.trim().length > 0 && !typing && !loadingSession && !sessionError,
    [loadingSession, sessionError, text, typing]
  );
  const hasHistoricalAssistant = useMemo(
    () => messages.some((message) => message.historical === true && message.role === 'assistant'),
    [messages]
  );

  useLayoutEffect(() => {
    resizeComposer();
  }, [draftKey]);

  useLayoutEffect(() => {
    const panel = scrollRef.current;
    if (!panel || !stickToBottomRef.current) return;
    panel.scrollTop = panel.scrollHeight;
  }, [messages, typing, chatStage]);

  useEffect(() => {
    const loadId = sessionLoadIdRef.current + 1;
    sessionLoadIdRef.current = loadId;
    sessionLoadControllerRef.current?.abort('session-change');
    sessionLoadControllerRef.current = null;
    requestControllerRef.current?.abort('session-change');
    setRetryRequest(null);
    setDeleteState((current) => (
      current.sessionId && current.sessionId !== selectedSessionId ? EMPTY_DELETE_STATE : current
    ));
    stickToBottomRef.current = true;

    if (!selectedSessionId) {
      setMessages([INITIAL_MESSAGE]);
      setSessionLoadState(NEW_SESSION_STATE);
      return undefined;
    }

    if (skipSessionLoadIdRef.current === selectedSessionId) {
      skipSessionLoadIdRef.current = '';
      setSessionLoadState(READY_SESSION_STATE);
      return undefined;
    }

    const controller = new AbortController();
    sessionLoadControllerRef.current = controller;
    setMessages([]);
    setSessionLoadState(LOADING_SESSION_STATE);

    async function loadSession() {
      try {
        const safeSessionId = encodeURIComponent(String(selectedSessionId).trim());
        const data = await api.get(
          `/sessions/${safeSessionId}/messages?limit=250`,
          { signal: controller.signal }
        );
        if (controller.signal.aborted || sessionLoadIdRef.current !== loadId) return;
        const historyState = classifySessionHistory({ data });
        if (historyState.kind !== SESSION_HISTORY_STATES.READY) {
          setMessages([]);
          setSessionLoadState(historyState);
          return;
        }
        const mapped = data.messages.map((message) => ({
              messageId: message.id,
              sessionId: message.session_id,
              role: message.role,
              text: cleanVisibleMessageText(message.text),
              meta: buildMeta(message.metrics, message.source),
              responseMode: message.metrics?.response_mode || '',
              feedback: message.metrics?.decision_feedback || null,
              timestamp: message.ts || message.created_at || '',
              historical: true,
            }));
        setMessages(mapped.length ? mapped : [emptySessionMessage(selectedSessionId)]);
        setSessionLoadState(READY_SESSION_STATE);
        const latestAssistant = [...data.messages]
          .reverse()
          .find((message) => message?.role === 'assistant');
        if (latestAssistant) {
          onStatus?.((current) => ({ ...current, ...statusFromMessage(latestAssistant) }));
        }
      } catch (error) {
        if (controller.signal.aborted || error?.name === 'AbortError' || sessionLoadIdRef.current !== loadId) {
          return;
        }
        setMessages([]);
        setSessionLoadState(classifySessionHistory({ error }));
      } finally {
        if (sessionLoadControllerRef.current === controller) {
          sessionLoadControllerRef.current = null;
        }
      }
    }

    loadSession();
    return () => controller.abort('session-change');
  }, [api, onStatus, selectedSessionId, sessionLoadAttempt]);

  useEffect(() => () => {
    sessionLoadControllerRef.current?.abort('unmount');
    requestControllerRef.current?.abort('unmount');
  }, []);

  function resizeComposer() {
    const field = textareaRef.current;
    if (!field) return;
    field.style.height = 'auto';
    field.style.height = `${Math.min(field.scrollHeight, 132)}px`;
  }

  function selectPrompt(prompt) {
    setDraftText(prompt);
    window.requestAnimationFrame(() => {
      resizeComposer();
      textareaRef.current?.focus();
    });
  }

  async function sendMessage(event) {
    event?.preventDefault();
    if (!canSend) return;

    const payloadText = text.trim();
    setDraftText('');
    window.requestAnimationFrame(resizeComposer);
    await runRequest({
      text: payloadText,
      session_id: selectedSessionId || undefined,
      project_id: activeProjectId || undefined,
    });
  }

  async function runRequest(payload, { appendUser = true, idempotencyKey: retryKey = '' } = {}) {
    if (typing || loadingSession || sessionError || !String(payload?.text || '').trim()) return;

    const idempotencyKey = retryKey || createChatIdempotencyKey();
    sessionLoadIdRef.current += 1;
    sessionLoadControllerRef.current?.abort('conversation-write');
    sessionLoadControllerRef.current = null;
    stickToBottomRef.current = true;
    setRetryRequest(null);
    if (appendUser) {
      setMessages((current) => [...current, {
        role: 'user',
        text: payload.text,
        meta: '',
        messageId: `user-${Date.now()}`,
        sessionId: payload.session_id || '',
        feedback: null,
        responseMode: '',
        timestamp: new Date().toISOString(),
        historical: false,
      }]);
    }
    setTyping(true);
    setChatStage('Yanıt hazırlanıyor');
    const started = performance.now();
    const streamMessageId = `stream-${Date.now()}`;
    const controller = new AbortController();
    requestControllerRef.current = controller;

    try {
      const { data } = await sendChatMessage({
        api,
        signal: controller.signal,
        payload,
        idempotencyKey,
        onStatus: (streamEvent) => setChatStage(streamStageLabel(streamEvent)),
        onDelta: (streamedText) => {
          upsertStreamingMessage(setMessages, streamMessageId, {
            role: 'assistant',
            text: cleanVisibleMessageText(streamedText),
            meta: 'Yanıt geliyor',
            messageId: streamMessageId,
            sessionId: payload.session_id || '',
            feedback: null,
            responseMode: '',
            timestamp: '',
            historical: false,
          });
        },
      });
      const latency = Math.max(1, Math.round(performance.now() - started));
      if (typeof data?.session_id === 'string' && data.session_id.trim()) {
        const nextSessionId = data.session_id.trim();
        if (nextSessionId !== selectedSessionId) {
          skipSessionLoadIdRef.current = nextSessionId;
          onSessionChange?.(nextSessionId);
        }
      }
      const metrics = data?.metrics || {};
      onStatus?.((current) => ({
        ...current,
        model: metrics.used_model || '-',
        latency: metrics.latency_ms || latency,
        mode: metrics.response_style || '-',
        source: metrics.source || '-',
      }));
      upsertStreamingMessage(setMessages, streamMessageId, {
        messageId: String(metrics.message_id || streamMessageId),
        sessionId: data?.session_id || selectedSessionId || '',
        role: 'assistant',
        text: cleanVisibleMessageText(data?.reply || 'Yanıt tamamlandı.'),
        meta: buildMeta(metrics, metrics.source),
        responseMode: metrics.response_mode || '',
        feedback: null,
        timestamp: new Date().toISOString(),
        historical: false,
      });
      onRefreshSurface?.();
    } catch (error) {
      const stoppedByUser = controller.signal.aborted && controller.signal.reason === 'user-stop';
      if (controller.signal.aborted && !stoppedByUser) return;
      const clientTimedOut = error?.code === 'timeout';
      const serverTimedOut = error?.code === 'server_timeout';
      const streamFailed = error?.code === 'chat_stream_error';
      upsertStreamingMessage(setMessages, streamMessageId, {
        role: 'assistant',
        text: stoppedByUser
          ? 'Yanıtı durdurdun. İstersen aynı mesajı yeniden deneyebilirsin.'
          : serverTimedOut
            ? 'Yanıt sunucunun zaman sınırında tamamlanamadı. Mesajın kaybolmadı; yeniden deneyebilirsin.'
            : clientTimedOut
              ? 'Yanıt bekleme süresi doldu. Mesajın kaybolmadı; hazır olduğunda yeniden deneyebilirsin.'
              : 'Yanıt tamamlanamadı. Mesajın kaybolmadı; hazır olduğunda yeniden deneyebilirsin.',
        meta: stoppedByUser
          ? 'Yanıt durduruldu'
          : serverTimedOut
            ? 'Sunucu zaman aşımı'
            : clientTimedOut
              ? 'Bekleme süresi doldu'
              : streamFailed
                ? 'Yanıt tamamlanamadı'
                : 'Bağlantı kesildi',
        messageId: streamMessageId,
        sessionId: payload.session_id || '',
        feedback: null,
        responseMode: '',
        timestamp: new Date().toISOString(),
        historical: false,
      });
      setRetryRequest({
        payload,
        idempotencyKey: stoppedByUser ? '' : idempotencyKey,
      });
    } finally {
      if (requestControllerRef.current === controller) requestControllerRef.current = null;
      setTyping(false);
      setChatStage('');
    }
  }

  function stopResponse() {
    requestControllerRef.current?.abort('user-stop');
  }

  function retryLastRequest() {
    if (!retryRequest?.payload || typing || loadingSession || sessionError) return;
    runRequest(retryRequest.payload, {
      appendUser: false,
      idempotencyKey: retryRequest.idempotencyKey,
    });
  }

  function retrySessionLoad() {
    if (loadingSession || !sessionLoadState.retryable) return;
    setSessionLoadState(LOADING_SESSION_STATE);
    setSessionLoadAttempt((current) => current + 1);
  }

  function startNewConversation() {
    sessionLoadIdRef.current += 1;
    sessionLoadControllerRef.current?.abort('new-conversation');
    sessionLoadControllerRef.current = null;
    setMessages([INITIAL_MESSAGE]);
    setSessionLoadState(NEW_SESSION_STATE);
    setDeleteState(EMPTY_DELETE_STATE);
    setRetryRequest(null);
    onSessionChange?.('');
    window.requestAnimationFrame(() => textareaRef.current?.focus());
  }

  async function deleteSelectedConversation({ confirm = true } = {}) {
    const sessionId = String(selectedSessionId || '').trim();
    if (!sessionId || !onDeleteSession || deleteState.busy || typing) return;
    if (confirm && !window.confirm('Bu konuşmayı kalıcı olarak silmek istiyor musun?')) return;
    setDeleteState({ sessionId, busy: true, error: '' });
    try {
      const deleted = await onDeleteSession(sessionId);
      if (deleted !== true) throw new Error('session deletion was not confirmed');
      setDeleteState((current) => (
        current.sessionId === sessionId ? EMPTY_DELETE_STATE : current
      ));
    } catch {
      setDeleteState((current) => (
        current.sessionId === sessionId
          ? {
              sessionId,
              busy: false,
              error: 'Konuşma silinemedi. Seçimin korunuyor; yeniden deneyebilirsin.',
            }
          : current
      ));
    }
  }

  function setDraftText(value) {
    setDrafts((current) => ({ ...current, [draftKey]: value }));
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  return (
    <section
      className={`chat-surface ${hasHistoricalAssistant ? 'has-history' : ''}`}
      aria-label="AYEX-IA konuşma alanı"
    >
      <header className="chat-header">
        <div className="chat-heading">
          <span className="chat-symbol"><MessageSquareText size={18} strokeWidth={1.7} aria-hidden="true" /></span>
          <div>
            <h1>{selectedSessionId ? 'Konuşma' : 'Yeni konuşma'}</h1>
            <p>{activeProjectName ? `Aktif proje: ${activeProjectName}` : 'Genel operatör alanı'}</p>
          </div>
        </div>
        <span className={`chat-presence ${sessionHasError || !serviceReady ? 'is-error' : ''}`}>
          <i /> {sessionPresenceLabel(sessionLoadState, serviceReady)}
        </span>
        {selectedSessionId && onDeleteSession ? (
          <button
            type="button"
            className="icon-button"
            onClick={() => deleteSelectedConversation()}
            disabled={deleteState.busy || typing}
            title={deleteState.busy ? 'Konuşma siliniyor' : 'Konuşmayı sil'}
            aria-label={deleteState.busy ? 'Konuşma siliniyor' : 'Konuşmayı sil'}
          >
            <Trash2 size={16} strokeWidth={1.8} aria-hidden="true" />
          </button>
        ) : null}
      </header>

      <div className="prompt-row" aria-label="Hızlı sorular">
        <Sparkles size={15} strokeWidth={1.7} aria-hidden="true" />
        {PROMPTS.map((prompt) => (
          <button
            type="button"
            key={prompt}
            onClick={() => selectPrompt(prompt)}
            disabled={loadingSession || Boolean(sessionError)}
          >
            {prompt}
          </button>
        ))}
      </div>

      {hasHistoricalAssistant ? (
        <aside className="historical-context-notice" aria-label="Konuşma geçmişi bilgisi">
          <Archive size={15} strokeWidth={1.7} aria-hidden="true" />
          <p>
            <strong>Bu konuşma geçmişten geliyor.</strong>
            Eski yanıtlar verildiği anın kaydıdır; güncel durum için yeni bir soru sor.
          </p>
        </aside>
      ) : null}

      <div
        ref={scrollRef}
        className="chat-scroll"
        aria-live="polite"
        onScroll={(event) => {
          const panel = event.currentTarget;
          const distanceFromBottom = panel.scrollHeight - panel.scrollTop - panel.clientHeight;
          stickToBottomRef.current = distanceFromBottom <= 72;
        }}
      >
        {loadingSession ? <div className="session-loading"><span /> Konuşma yükleniyor</div> : null}
        {sessionHasError ? (
          <div className="session-error-notice" role="alert">
            <span>{sessionError}</span>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
              {sessionLoadState.retryable ? (
                <button type="button" className="icon-text-button" onClick={retrySessionLoad}>
                  <RotateCcw size={15} strokeWidth={1.8} aria-hidden="true" />
                  Yeniden dene
                </button>
              ) : null}
              {sessionLoadState.kind !== SESSION_HISTORY_STATES.UNAUTHORIZED ? (
                <button type="button" className="icon-text-button" onClick={startNewConversation}>
                  <MessageSquareText size={15} strokeWidth={1.8} aria-hidden="true" />
                  Yeni konuşma
                </button>
              ) : null}
            </div>
          </div>
        ) : null}
        {deleteState.error ? (
          <div className="session-error-notice" role="alert">
            <span>{deleteState.error}</span>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
              <button
                type="button"
                className="icon-text-button"
                onClick={() => deleteSelectedConversation({ confirm: false })}
              >
                <RotateCcw size={15} strokeWidth={1.8} aria-hidden="true" />
                Silmeyi yeniden dene
              </button>
            </div>
          </div>
        ) : null}
        <div className="message-stack">
          {messages.map((message, index) => (
            <MessageBubble
              key={message.messageId || `${message.role}-${index}`}
              role={message.role}
              text={message.text}
              meta={message.meta}
              timestamp={message.timestamp}
              historical={message.historical}
            />
          ))}
          <AnimatePresence>{typing ? <TypingDots key="typing" /> : null}</AnimatePresence>
          {typing && chatStage ? <div className="chat-stage" role="status">{chatStage}</div> : null}
          {!typing && retryRequest ? (
            <div className="chat-stage">
              <button type="button" className="icon-text-button" onClick={retryLastRequest}>
                <RotateCcw size={15} strokeWidth={1.8} aria-hidden="true" />
                Yeniden dene
              </button>
            </div>
          ) : null}
        </div>
      </div>

      <motion.form
        className="chat-composer"
        onSubmit={sendMessage}
        aria-busy={loadingSession}
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
      >
        <textarea
          ref={textareaRef}
          value={text}
          rows={1}
          disabled={loadingSession || Boolean(sessionError)}
          onChange={(event) => {
            setDraftText(event.target.value);
            resizeComposer();
          }}
          onKeyDown={handleKeyDown}
          placeholder={composerPlaceholder(sessionLoadState)}
          aria-label="Mesaj"
        />
        <div className="composer-foot">
          <span>
            {typing
              ? 'İstersen yanıtı durdurabilirsin'
              : loadingSession
                ? 'Geçmiş yüklenirken gönderim kapalı'
                : sessionError
                  ? 'Bu geçmiş doğrulanamadı'
                  : 'Enter gönderir · Shift + Enter yeni satır'}
          </span>
          {typing ? (
            <button type="button" onClick={stopResponse} title="Yanıtı durdur" aria-label="Yanıtı durdur">
              <Square size={15} strokeWidth={2} aria-hidden="true" />
            </button>
          ) : (
            <button type="submit" disabled={!canSend} title="Gönder" aria-label="Gönder">
              <ArrowUp size={19} strokeWidth={2} aria-hidden="true" />
            </button>
          )}
        </div>
      </motion.form>
    </section>
  );
}

function upsertStreamingMessage(setMessages, streamMessageId, message) {
  setMessages((current) => {
    const index = current.findIndex((item) => item.messageId === streamMessageId);
    if (index === -1) return [...current, message];
    return current.map((item, itemIndex) => (itemIndex === index ? { ...item, ...message } : item));
  });
}

function emptySessionMessage(sessionId) {
  return {
    ...INITIAL_MESSAGE,
    text: 'Bu konuşmada henüz mesaj yok. Buradan devam edebilirsin.',
    meta: 'Konuşma hazır',
    messageId: `empty-${sessionId}`,
    sessionId,
  };
}

function sessionPresenceLabel(state, serviceReady) {
  if (!serviceReady && (
    state.kind === SESSION_HISTORY_STATES.NEW
    || state.kind === SESSION_HISTORY_STATES.READY
  )) {
    return 'Bağlantı doğrulanıyor';
  }
  const labels = {
    [SESSION_HISTORY_STATES.NEW]: 'Yeni konuşma hazır',
    [SESSION_HISTORY_STATES.LOADING]: 'Konuşma yükleniyor',
    [SESSION_HISTORY_STATES.NOT_FOUND]: 'Konuşma bulunamadı',
    [SESSION_HISTORY_STATES.UNAUTHORIZED]: 'Yeniden giriş gerekli',
    [SESSION_HISTORY_STATES.RETRYABLE_ERROR]: 'Bağlantı kesildi',
  };
  return labels[state.kind] || (serviceReady ? 'AYEX-IA hazır' : 'Bağlantı doğrulanıyor');
}

function composerPlaceholder(state) {
  if (state.kind === SESSION_HISTORY_STATES.LOADING) return 'Konuşma yükleniyor...';
  if (state.kind === SESSION_HISTORY_STATES.NOT_FOUND) return 'Yeni konuşmaya geçmek için yukarıdaki seçeneği kullan...';
  if (state.kind === SESSION_HISTORY_STATES.UNAUTHORIZED) return 'Yeniden giriş yapman gerekiyor...';
  if (state.kind === SESSION_HISTORY_STATES.RETRYABLE_ERROR) return 'Geçmişi yeniden dene...';
  return 'AYEX-IA’ya yaz...';
}

function streamStageLabel(event) {
  const value = String(
    event?.phase || event?.stage || event?.status || event?.message || ''
  ).toLowerCase();
  if (value.includes('context') || value.includes('bağlam')) return 'Bilgiler hazırlanıyor';
  if (value.includes('save') || value.includes('persist')) return 'Yanıt tamamlanıyor';
  return 'Yanıt hazırlanıyor';
}

function buildMeta(metrics, source) {
  const safeMetrics = metrics || {};
  const labelSource = safeMetrics.source || source || '-';
  if (labelSource === 'local_fast') return 'Hızlı yanıt';
  if (labelSource === 'cockpit_status') return 'Operatör durumu';
  if (labelSource === 'self_observation') return 'Repo gözlemi';
  return 'AYEX-IA';
}

function statusFromMessage(message) {
  const metrics = message?.metrics || {};
  return {
    model: metrics.used_model || metrics.model || '-',
    latency: metrics.latency_ms ?? message?.latency_ms ?? '-',
    mode: metrics.response_style || metrics.response_mode || '-',
    source: metrics.source || message?.source || '-',
  };
}

function draftKeyForSession(sessionId) {
  const value = String(sessionId || '').trim();
  return value ? `session:${value}` : 'session:new';
}

function cleanVisibleMessageText(value) {
  const text = String(value || '');
  if (!text.trim()) return text;
  const noisyLineMarkers = [
    'Not: Bu cevap sadece read-only',
    'Güvenlik sınırı:',
    'Guvenlik siniri:',
    'Kaynak durumu:',
  ];
  return text
    .split('\n')
    .filter((line) => !noisyLineMarkers.some((marker) => line.trim().startsWith(marker)))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}
