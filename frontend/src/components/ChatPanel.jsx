import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowUp, MessageSquareText, RotateCcw, Sparkles, Square } from 'lucide-react';
import MessageBubble from './MessageBubble';
import TypingDots from './TypingDots';
import { sendChatMessage } from '../lib/chatTransport';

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

export default function ChatPanel({
  api,
  selectedSessionId,
  selectedProjectId,
  selectedProjectName,
  onSessionChange,
  onStatus,
  onRefreshSurface,
}) {
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const [text, setText] = useState('');
  const [typing, setTyping] = useState(false);
  const [chatStage, setChatStage] = useState('');
  const [retryRequest, setRetryRequest] = useState(null);
  const [loadingSession, setLoadingSession] = useState(false);
  const scrollRef = useRef(null);
  const textareaRef = useRef(null);
  const sessionLoadIdRef = useRef(0);
  const requestControllerRef = useRef(null);
  const stickToBottomRef = useRef(true);

  const canSend = useMemo(() => text.trim().length > 0 && !typing, [text, typing]);

  useLayoutEffect(() => {
    const panel = scrollRef.current;
    if (!panel || !stickToBottomRef.current) return;
    panel.scrollTop = panel.scrollHeight;
  }, [messages, typing, chatStage]);

  useEffect(() => {
    async function loadSession() {
      const loadId = sessionLoadIdRef.current + 1;
      sessionLoadIdRef.current = loadId;
      requestControllerRef.current?.abort('session-change');
      setRetryRequest(null);
      stickToBottomRef.current = true;
      if (!selectedSessionId) {
        setMessages([INITIAL_MESSAGE]);
        setLoadingSession(false);
        return;
      }

      setLoadingSession(true);
      try {
        const safeSessionId = encodeURIComponent(String(selectedSessionId).trim());
        const data = await api.get(`/sessions/${safeSessionId}/messages?limit=250`);
        if (sessionLoadIdRef.current !== loadId) return;
        const mapped = Array.isArray(data?.messages)
          ? data.messages.map((message) => ({
              messageId: message.id,
              sessionId: message.session_id,
              role: message.role,
              text: cleanVisibleMessageText(message.text),
              meta: buildMeta(message.metrics, message.source, message.latency_ms),
              responseMode: message.metrics?.response_mode || '',
              feedback: message.metrics?.decision_feedback || null,
              timestamp: message.ts || message.created_at || '',
              historical: true,
            }))
          : [];
        setMessages(mapped.length ? mapped : [INITIAL_MESSAGE]);
        const latestAssistant = [...(Array.isArray(data?.messages) ? data.messages : [])]
          .reverse()
          .find((message) => message?.role === 'assistant');
        if (latestAssistant) onStatus?.(statusFromMessage(latestAssistant));
      } catch {
        if (sessionLoadIdRef.current !== loadId) return;
        setMessages([{
          ...INITIAL_MESSAGE,
          messageId: 'session-error',
          text: 'Bu konuşma şu an yüklenemedi. Diğer sistem alanları çalışmaya devam ediyor.',
          meta: 'Bağlantı bekleniyor',
        }]);
      } finally {
        if (sessionLoadIdRef.current === loadId) setLoadingSession(false);
      }
    }

    loadSession();
  }, [api, onStatus, selectedSessionId]);

  useEffect(() => () => requestControllerRef.current?.abort('unmount'), []);

  function resizeComposer() {
    const field = textareaRef.current;
    if (!field) return;
    field.style.height = 'auto';
    field.style.height = `${Math.min(field.scrollHeight, 132)}px`;
  }

  function selectPrompt(prompt) {
    setText(prompt);
    window.requestAnimationFrame(() => {
      resizeComposer();
      textareaRef.current?.focus();
    });
  }

  async function sendMessage(event) {
    event?.preventDefault();
    if (!canSend) return;

    const payloadText = text.trim();
    setText('');
    window.requestAnimationFrame(resizeComposer);
    await runRequest({
      text: payloadText,
      session_id: selectedSessionId || undefined,
      project_id: selectedProjectId || undefined,
    });
  }

  async function runRequest(payload, { appendUser = true } = {}) {
    if (typing || !String(payload?.text || '').trim()) return;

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
    setChatStage('Soruna bakıyorum');
    const started = performance.now();
    const streamMessageId = `stream-${Date.now()}`;
    const controller = new AbortController();
    requestControllerRef.current = controller;

    try {
      const { data } = await sendChatMessage({
        api,
        signal: controller.signal,
        payload,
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
        onSessionChange?.(data.session_id.trim());
      }
      const metrics = data?.metrics || {};
      onStatus?.({
        model: metrics.used_model || '-',
        latency: metrics.latency_ms || latency,
        mode: metrics.response_style || '-',
        source: metrics.source || '-',
        ready: true,
      });
      upsertStreamingMessage(setMessages, streamMessageId, {
        messageId: String(metrics.message_id || streamMessageId),
        sessionId: data?.session_id || selectedSessionId || '',
        role: 'assistant',
        text: cleanVisibleMessageText(data?.reply || 'Yanıt tamamlandı.'),
        meta: buildMeta(metrics, metrics.source, metrics.latency_ms || latency),
        responseMode: metrics.response_mode || '',
        feedback: null,
        timestamp: new Date().toISOString(),
        historical: false,
      });
      onRefreshSurface?.();
    } catch (error) {
      const stoppedByUser = controller.signal.aborted && controller.signal.reason === 'user-stop';
      if (controller.signal.aborted && !stoppedByUser) return;
      onStatus?.((current) => ({ ...current, ready: true, latency: '-' }));
      upsertStreamingMessage(setMessages, streamMessageId, {
        role: 'assistant',
        text: stoppedByUser
          ? 'Yanıtı durdurdun. İstersen aynı mesajı yeniden deneyebilirsin.'
          : 'Yanıt tamamlanamadı. Mesajın kaybolmadı; hazır olduğunda yeniden deneyebilirsin.',
        meta: stoppedByUser ? 'Yanıt durduruldu' : 'Bağlantı kesildi',
        messageId: streamMessageId,
        sessionId: payload.session_id || '',
        feedback: null,
        responseMode: '',
        timestamp: new Date().toISOString(),
        historical: false,
      });
      setRetryRequest(payload);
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
    if (!retryRequest || typing) return;
    runRequest(retryRequest, { appendUser: false });
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  return (
    <section className="chat-surface" aria-label="AYEX-IA konuşma alanı">
      <header className="chat-header">
        <div className="chat-heading">
          <span className="chat-symbol"><MessageSquareText size={18} strokeWidth={1.7} aria-hidden="true" /></span>
          <div>
            <h1>{selectedSessionId ? 'Konuşma' : 'Yeni konuşma'}</h1>
            <p>{selectedProjectName ? `${selectedProjectName} projesine bağlı` : 'Genel operator alanı'}</p>
          </div>
        </div>
        <span className="chat-presence"><i /> AYEX-IA hazır</span>
      </header>

      <div className="prompt-row" aria-label="Hızlı sorular">
        <Sparkles size={15} strokeWidth={1.7} aria-hidden="true" />
        {PROMPTS.map((prompt) => (
          <button type="button" key={prompt} onClick={() => selectPrompt(prompt)}>{prompt}</button>
        ))}
      </div>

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
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
      >
        <textarea
          ref={textareaRef}
          value={text}
          rows={1}
          onChange={(event) => {
            setText(event.target.value);
            resizeComposer();
          }}
          onKeyDown={handleKeyDown}
          placeholder="AYEX-IA’ya yaz..."
          aria-label="Mesaj"
        />
        <div className="composer-foot">
          <span>{typing ? 'İstersen yanıtı durdurabilirsin' : 'Enter gönderir · Shift + Enter yeni satır'}</span>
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

function streamStageLabel(event) {
  const value = String(event?.stage || event?.status || event?.message || '').toLowerCase();
  if (value.includes('context') || value.includes('bağlam')) return 'İlgili bilgiler toplanıyor';
  if (value.includes('model') || value.includes('generat')) return 'Yanıt düşünülüyor';
  if (value.includes('save') || value.includes('persist')) return 'Yanıt son haline getiriliyor';
  return 'Sorun üzerinde çalışılıyor';
}

function buildMeta(metrics, source, latency) {
  const safeMetrics = metrics || {};
  const labelSource = safeMetrics.source || source || '-';
  const labelLatency = Number(safeMetrics.latency_ms || latency || 0);
  if (labelSource === 'local_fast') return 'Hızlı yanıt';
  if (labelSource === 'cockpit_status') return 'Operator durumu';
  if (labelSource === 'self_observation') return 'Repo gözlemi';
  if (labelLatency > 2500) return 'Derin yanıt';
  return 'AYEX-IA';
}

function statusFromMessage(message) {
  const metrics = message?.metrics || {};
  return {
    model: metrics.used_model || metrics.model || '-',
    latency: metrics.latency_ms ?? message?.latency_ms ?? '-',
    mode: metrics.response_style || metrics.response_mode || '-',
    source: metrics.source || message?.source || '-',
    ready: true,
  };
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
