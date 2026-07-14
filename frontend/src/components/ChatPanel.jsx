import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import MessageBubble from './MessageBubble';
import TypingDots from './TypingDots';

const API_BASE = import.meta.env.VITE_API_BASE || '';
const INITIAL_MESSAGE = {
  role: 'assistant',
  text: 'AYEX-IA hazır. Bugünkü ağırlığı, riski ve en doğru hamleyi birlikte netleştirebiliriz.',
  meta: 'kontrol masası hazır',
  messageId: '',
  sessionId: '',
  feedback: null,
  responseMode: ''
};

export default function ChatPanel({
  token,
  selectedSessionId,
  selectedProjectId,
  selectedProjectName,
  activeProject,
  operatorToday,
  insightOverview,
  projectCockpit,
  onSessionChange,
  onStatus,
  onRefreshSurface,
  onInsight
}) {
  const [messages, setMessages] = useState([INITIAL_MESSAGE]);
  const [text, setText] = useState('');
  const [typing, setTyping] = useState(false);
  const [loadingSession, setLoadingSession] = useState(false);
  const bottomRef = useRef(null);
  const sessionLoadIdRef = useRef(0);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, typing]);

  useEffect(() => {
    async function loadSession() {
      const loadId = sessionLoadIdRef.current + 1;
      sessionLoadIdRef.current = loadId;
      if (!selectedSessionId) {
        setMessages([INITIAL_MESSAGE]);
        onInsight?.(null);
        return;
      }
      setLoadingSession(true);
      try {
        const safeSessionId = encodeURIComponent(String(selectedSessionId).trim());
        const res = await fetch(`${API_BASE}/sessions/${safeSessionId}/messages?limit=250`, {
          headers: { Authorization: `Bearer ${token}` }
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data?.detail || 'Session load failed');
        }
        if (sessionLoadIdRef.current !== loadId) return;
        const mapped = Array.isArray(data?.messages)
          ? data.messages.map((message) => ({
              messageId: message.id,
              sessionId: message.session_id,
              role: message.role,
              text: cleanVisibleMessageText(message.text),
              meta: buildMeta(message.metrics, message.source, message.latency_ms),
              responseMode: message.metrics?.response_mode || '',
              feedback: message.metrics?.decision_feedback || null
            }))
          : [];
        setMessages(mapped.length ? mapped : [INITIAL_MESSAGE]);
        const latestAssistant = [...(data?.messages || [])].reverse().find((message) => message.role === 'assistant');
        onInsight?.(latestAssistant?.metrics?.explainability || null);
      } catch (err) {
        if (sessionLoadIdRef.current !== loadId) return;
        setMessages([
          {
            role: 'assistant',
            text: `Oturum yuklenemedi: ${err.message}`,
            meta: 'session error'
          }
        ]);
      } finally {
        if (sessionLoadIdRef.current === loadId) {
          setLoadingSession(false);
        }
      }
    }

    loadSession();
  }, [selectedSessionId, token, onInsight]);

  const canSend = useMemo(() => text.trim().length > 0 && !typing, [text, typing]);
  const promptPresets = [
    'şu an nerede duruyoruz',
    'bugünkü ana odağım ne',
    'önce hangi risk',
    'sıradaki en doğru hamle ne',
  ];

  function applyPreset(value) {
    setText(value);
  }

  async function sendMessage(e) {
    e.preventDefault();
    if (!canSend) return;

    const payloadText = text.trim();
    setText('');
    setMessages((prev) => [
      ...prev,
      {
        role: 'user',
        text: payloadText,
        meta: 'you',
        messageId: '',
        sessionId: selectedSessionId || '',
        feedback: null,
        responseMode: ''
      }
    ]);
    setTyping(true);
    const started = performance.now();

    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          text: payloadText,
          session_id: selectedSessionId || undefined,
          project_id: selectedProjectId || undefined
        })
      });

      const data = await res.json();
      const latency = Math.max(1, Math.round(performance.now() - started));

      if (!res.ok) {
        throw new Error(data?.detail || 'Request failed');
      }
      if (typeof data?.session_id === 'string' && data.session_id.trim()) {
        onSessionChange?.(data.session_id.trim());
      }

      const metrics = data?.metrics || {};
      const model = metrics.used_model || '-';
      const source = metrics.source || '-';
      const mode = metrics.response_style || '-';
      const explainability = metrics.explainability || null;

      onStatus({
        model,
        latency: metrics.latency_ms || latency,
        mode,
        source,
        ready: true
      });
      onInsight?.(explainability);
      onRefreshSurface?.();

      setMessages((prev) => [
        ...prev,
        {
          messageId: String(metrics.message_id || ''),
          sessionId: data.session_id || selectedSessionId || '',
          role: 'assistant',
          text: cleanVisibleMessageText(data.reply || 'No response'),
          meta: buildMeta(metrics, source, metrics.latency_ms || latency),
          responseMode: metrics.response_mode || '',
          feedback: null
        }
      ]);
    } catch (err) {
      onStatus((prev) => ({ ...prev, ready: true, latency: '-' }));
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: `System error: ${err.message}`,
          meta: 'error'
        }
      ]);
    } finally {
      setTyping(false);
    }
  }

  return (
    <div className="glass-card command-desk relative flex h-full min-h-0 w-full flex-col overflow-hidden">
      <div className="shrink-0 border-b border-[var(--line)] px-4 py-4 md:px-5">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="section-kicker">Karar Masası</div>
            <h2 className="panel-title mt-1 text-2xl text-[var(--text)]">Bugünün Netliği</h2>
            <p className="mt-1 truncate text-xs leading-5 text-[var(--accent-strong)]">
              Aktif proje: {selectedProjectName || 'seçilmedi'}
            </p>
          </div>
          <div className="control-badge">
            AYEX-IA
          </div>
        </div>

        <DailyBriefingStrip
          activeProject={activeProject}
          operatorToday={operatorToday}
          insightOverview={insightOverview}
          projectCockpit={projectCockpit}
        />

        <div className="mt-3 flex flex-wrap gap-2">
          {promptPresets.map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => applyPreset(preset)}
              className="prompt-chip max-w-full truncate px-3 py-1.5 text-[11px]"
            >
              {preset}
            </button>
          ))}
        </div>
      </div>

      <div className="scroll-thin min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-4 md:px-5">
        {loadingSession ? (
          <div className="rounded-lg border border-[var(--line)] bg-black/10 px-4 py-3 text-sm text-[var(--muted)]">
            Oturum yukleniyor...
          </div>
        ) : null}
        {messages.map((m, i) => (
          <MessageBubble
            key={m.messageId || `${m.role}-${i}`}
            role={m.role}
            text={m.text}
            meta={m.meta}
            messageId={m.messageId}
            sessionId={m.sessionId}
            feedback={m.feedback}
            responseMode={m.responseMode}
          />
        ))}
        <AnimatePresence>{typing ? <TypingDots key="typing" /> : null}</AnimatePresence>
        <div ref={bottomRef} />
      </div>

      <motion.form
        onSubmit={sendMessage}
        className="shrink-0 border-t border-[var(--line)] bg-[rgba(8,10,12,0.72)] px-4 py-3 md:px-5"
        initial={{ y: 8, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ delay: 0.2 }}
      >
        <div className="flex flex-col gap-3 md:flex-row md:items-end">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={2}
            placeholder="Ne netleşsin? AYEX-IA bunu odak, risk ve hamle olarak toparlar."
            className="soft-input min-h-[64px] max-h-[136px] flex-1 resize-none px-4 py-3 text-sm leading-6"
          />
          <button
            type="submit"
            disabled={!canSend}
            className="soft-button h-12 rounded-lg px-6 text-xs font-semibold tracking-[0.16em] md:min-w-[140px]"
          >
            NETLEŞTİR
          </button>
        </div>
      </motion.form>
    </div>
  );
}

function DailyBriefingStrip({ activeProject, operatorToday, insightOverview, projectCockpit }) {
  const focus =
    firstText(operatorToday?.focus_items) ||
    insightOverview?.today_focus ||
    insightOverview?.primary_focus ||
    activeProject?.current_focus ||
    activeProject?.name ||
    'Bugünkü odak henüz net değil.';
  const risk =
    insightOverview?.top_risk ||
    firstText(operatorToday?.blockers) ||
    firstText(activeProject?.blocked_by) ||
    'Kritik risk sinyali henüz yok.';
  const next =
    firstText(operatorToday?.recommended_sequence) ||
    insightOverview?.next_best_step ||
    projectCockpit?.recommended_next_step ||
    firstText(activeProject?.next_actions) ||
    'Tek sonraki hamle henüz seçilmedi.';

  return (
    <div className="daily-briefing mt-4">
      <BriefingCell label="Bugün" value={focus} tone="focus" />
      <BriefingCell label="Risk" value={risk} tone="risk" />
      <BriefingCell label="Tek Hamle" value={next} tone="next" />
    </div>
  );
}

function BriefingCell({ label, value, tone }) {
  return (
    <div className={`briefing-cell briefing-cell-${tone}`}>
      <span>{label}</span>
      <strong>{cleanOperatorPhrase(value)}</strong>
    </div>
  );
}

function firstText(value) {
  return Array.isArray(value) && value.length ? String(value[0] || '').trim() : '';
}

function buildMeta(metrics, source, latency) {
  const safeMetrics = metrics || {};
  const labelSource = safeMetrics.source || source || '-';
  const labelLatency = safeMetrics.latency_ms || latency;
  if (labelSource === 'local_fast') return 'hızlı yanıt';
  if (labelSource === 'cockpit_status') return 'operator özeti';
  if (labelSource === 'self_observation') return 'self-observation özeti';
  if (labelLatency && Number(labelLatency) > 2500) return 'derin yanıt';
  return 'yanıt hazır';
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

function cleanOperatorPhrase(value) {
  return String(value || '')
    .replace(/patch proposals/gi, 'kod teklifleri')
    .replace(/patch proposal/gi, 'kod teklifi')
    .replace(/memory candidates/gi, 'hafıza adayları')
    .replace(/memory candidate/gi, 'hafıza adayı')
    .replace(/approval records/gi, 'onay kayıtları')
    .replace(/approvals/gi, 'onaylar')
    .replace(/approval/gi, 'onay')
    .replace(/action safety/gi, 'aksiyon güvenliği')
    .replace(/read-only/gi, 'sadece izleme')
    .replace(/read only/gi, 'sadece izleme')
    .replace(/apply\/restore/gi, 'yan etkili çalışma')
    .replace(/approve\/reject/gi, 'review kararı')
    .replace(/approve\/apply/gi, 'kalıcı yazım')
    .replace(/\bexecution\b/gi, 'çalışma')
    .replace(/\bapply\b/gi, 'çalıştırma')
    .replace(/\brestore\b/gi, 'geri dönüş')
    .replace(/\bapprove\b/gi, 'onay')
    .replace(/\breject\b/gi, 'ret')
    .replace(/\bproposal\b/gi, 'teklif')
    .replace(/\bcandidate\b/gi, 'aday')
    .replace(/\bozetlerini\b/gi, 'özetlerini')
    .replace(/\bakisini\b/gi, 'akışını')
    .replace(/\bbirak\b/gi, 'bırak')
    .replace(/\s{2,}/g, ' ')
    .trim();
}
