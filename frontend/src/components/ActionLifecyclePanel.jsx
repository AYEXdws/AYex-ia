import { useEffect, useRef, useState } from 'react';
import { Check, Play, RefreshCw, RotateCcw } from 'lucide-react';

const MAX_VISIBLE = 5;

export default function ActionLifecyclePanel({
  api,
  proposals,
  selectedSessionId,
  onRefresh
}) {
  const [draft, setDraft] = useState({ title: '', content: '' });
  const [commandState, setCommandState] = useState({ busyKey: '', error: '', notice: '', partial: false });
  const [bindings, setBindings] = useState(() => readActionBindings(browserSessionStorage()));
  const busyRef = useRef('');
  const allItems = Array.isArray(proposals?.items) ? proposals.items : [];
  const items = allItems.slice(0, MAX_VISIBLE);

  useEffect(() => {
    writeActionBindings(browserSessionStorage(), bindings);
  }, [bindings]);

  useEffect(() => {
    if (!Array.isArray(proposals?.items)) return;
    setBindings((current) => reconcileActionBindings(current, proposals.items));
  }, [proposals?.items]);

  async function runCommand(busyKey, operation, command, successNotice) {
    if (!api || busyRef.current) return null;
    busyRef.current = busyKey;
    setCommandState({ busyKey, error: '', notice: '', partial: false });
    try {
      const result = await command();
      const refreshed = await onRefresh?.();
      const refreshState = normalizeActionRefreshResult(refreshed);
      setCommandState({
        busyKey: '',
        error: '',
        notice: successNotice,
        partial: refreshState.partial,
      });
      return result;
    } catch (error) {
      let refreshState = { partial: false };
      try {
        refreshState = normalizeActionRefreshResult(await onRefresh?.());
      } catch {
        refreshState = { partial: true };
      }
      setCommandState({
        busyKey: '',
        error: actionCommandError(operation, error),
        notice: '',
        partial: refreshState.partial,
      });
      return null;
    } finally {
      busyRef.current = '';
    }
  }

  async function proposeDocument(event) {
    event.preventDefault();
    const title = draft.title.trim();
    const content = draft.content.trim();
    if (!title || !content || busyRef.current) return;
    const result = await runCommand(
      'proposal:new',
      'propose',
      () => api.post('/actions/proposals', { operation: 'document.create', title, content }),
      'Belge teklifi oluşturuldu; henüz hiçbir dosya yazılmadı.'
    );
    if (result) setDraft({ title: '', content: '' });
  }

  async function approveProposal(item) {
    const proposalId = sanitizeActionIdentifier(item?.id, 'actprop_');
    const sessionId = sanitizeActionIdentifier(selectedSessionId);
    if (!proposalId || !sessionId || busyRef.current) return;
    if (!window.confirm('Bu düşük riskli teklifi yalnızca aktif oturuma bağlı olarak onaylıyor musun? Henüz çalıştırılmayacak.')) return;
    const result = await runCommand(
      `approve:${proposalId}`,
      'approve',
      () => api.post(`/actions/proposals/${encodeURIComponent(proposalId)}/approve`, { session_id: sessionId }),
      'Teklif aktif oturuma bağlandı. Çalıştırma için ayrıca açık onay gerekiyor.'
    );
    if (result?.approval_id) {
      setBindings((current) => updateActionBinding(current, {
        proposalId,
        approvalId: result.approval_id,
        sessionId,
        approvalExpiresAt: result.expires_at,
      }));
    }
  }

  async function executeProposal(item) {
    const proposalId = sanitizeActionIdentifier(item?.id, 'actprop_');
    const binding = bindings[proposalId];
    if (!proposalId || !binding || busyRef.current) return;
    if (binding.sessionId !== sanitizeActionIdentifier(selectedSessionId)) {
      setCommandState({
        busyKey: '',
        error: 'Bu onay başka bir oturuma bağlı. Onayın verildiği aktif oturuma dönmeden çalıştırma yapılamaz.',
        notice: '',
        partial: false,
      });
      return;
    }
    if (!window.confirm('Bu onaylı teklif şimdi çalıştırılacak ve güvenli hedefte yeni bir belge oluşturacak. Devam edilsin mi?')) return;
    const result = await runCommand(
      `execute:${proposalId}`,
      'execute',
      () => api.post(`/actions/proposals/${encodeURIComponent(proposalId)}/execute`, {
        approval_id: binding.approvalId,
        session_id: binding.sessionId,
        confirm: true
      }),
      'Onaylı belge oluşturuldu. Bu tarayıcı oturumunda geri alma bağı hazır.'
    );
    if (result?.id) {
      setBindings((current) => updateActionBinding(current, {
        proposalId,
        executionId: result.id,
      }));
    }
  }

  async function retryExecution(item) {
    const proposalId = sanitizeActionIdentifier(item?.id, 'actprop_');
    const executionId = sanitizeActionIdentifier(item?.execution_id, 'actexec_');
    const sessionId = sanitizeActionIdentifier(selectedSessionId);
    if (!proposalId || !executionId || !sessionId || busyRef.current) return;
    if (!window.confirm('Yarım kalan işlem, aynı kullanıcı ve oturum onayı yeniden doğrulanarak güvenli biçimde tamamlanacak. Devam edilsin mi?')) return;
    await runCommand(
      `retry:${proposalId}`,
      'retry',
      () => api.post(`/actions/executions/${encodeURIComponent(executionId)}/retry`, {
        session_id: sessionId,
        confirm: true
      }),
      'İşlem aynı onay bağı doğrulanarak güvenli biçimde tamamlandı.'
    );
  }

  async function undoExecution(item) {
    const proposalId = sanitizeActionIdentifier(item?.id, 'actprop_');
    const executionId = sanitizeActionIdentifier(item?.execution_id, 'actexec_');
    const sessionId = sanitizeActionIdentifier(selectedSessionId);
    if (!proposalId || !executionId || !sessionId || busyRef.current) return;
    if (!window.confirm('Bu operatör belgesi, bağlı kullanıcı ve oturum yeniden doğrulanarak geri alınacak. Devam edilsin mi?')) return;
    const result = await runCommand(
      `undo:${proposalId}`,
      'undo',
      () => api.post(`/actions/executions/${encodeURIComponent(executionId)}/undo`, {
        session_id: sessionId,
        confirm: true
      }),
      'Operatör belgesi güvenli biçimde geri alındı.'
    );
    if (result) {
      setBindings((current) => {
        const next = { ...current };
        delete next[proposalId];
        return next;
      });
    }
  }

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm leading-6 text-[var(--muted)]">
        Yalnızca belge oluşturma pilotu açıktır. Teklif, oturuma bağlı onay ve açık çalıştırma kararı birbirinden ayrıdır.
      </div>

      {commandState.notice ? (
        <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent-soft)] px-3 py-2 text-sm text-[var(--accent-strong)]" role="status">
          {commandState.notice}
        </div>
      ) : null}
      {commandState.error ? (
        <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--red-soft)] px-3 py-2 text-sm text-[var(--red-strong)]" role="alert">
          {commandState.error}
        </div>
      ) : null}
      {commandState.partial ? (
        <div className="rounded-lg border border-amber-400/35 bg-amber-400/[0.07] px-3 py-2 text-sm leading-5 text-amber-200" role="status">
          İşlem sonucu alındı; aksiyon görünümünün bir bölümü yenilenemedi. Bazı sayaçlar eski olabilir.
        </div>
      ) : null}

      <details className="rounded-lg border border-[var(--line)] bg-white/[0.02]">
        <summary className="cursor-pointer px-3 py-3 text-[11px] font-semibold uppercase tracking-[0.15em] text-[var(--accent-strong)]">
          Yeni belge teklifi
        </summary>
        <form onSubmit={proposeDocument} className="space-y-2 border-t border-[var(--line)] p-3">
          <label className="block text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]" htmlFor="action-title">
            Başlık
          </label>
          <input
            id="action-title"
            value={draft.title}
            onChange={(event) => setDraft((current) => ({ ...current, title: event.target.value }))}
            maxLength={120}
            required
            className="soft-input h-10 px-3 text-sm"
            placeholder="Oluşturulacak belgenin başlığı"
          />
          <label className="block pt-1 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]" htmlFor="action-content">
            İçerik
          </label>
          <textarea
            id="action-content"
            value={draft.content}
            onChange={(event) => setDraft((current) => ({ ...current, content: event.target.value }))}
            maxLength={8000}
            required
            rows={4}
            className="soft-input resize-y px-3 py-2 text-sm leading-6"
            placeholder="Belgeye yazılacak içerik"
          />
          <button
            type="submit"
            disabled={Boolean(commandState.busyKey) || !draft.title.trim() || !draft.content.trim()}
            className="soft-button h-10 w-full rounded-lg text-[10px] tracking-[0.13em] disabled:cursor-not-allowed disabled:opacity-40"
          >
            {commandState.busyKey === 'proposal:new' ? 'HAZIRLANIYOR' : 'TEKLİF OLUŞTUR'}
          </button>
        </form>
      </details>

      <section className="space-y-2" aria-label="Düşük riskli aksiyon teklifleri">
        <div>
          <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Aksiyon akışı</div>
          <div className="mt-1 text-sm leading-5 text-[var(--muted)]">En fazla beş güvenli teklif özeti gösterilir.</div>
        </div>
        {items.length ? items.map((item) => (
          <ProposalItem
            key={item.id}
            item={item}
            busyKey={commandState.busyKey}
            selectedSessionId={selectedSessionId}
            binding={bindings[item.id]}
            onApprove={approveProposal}
            onExecute={executeProposal}
            onRetry={retryExecution}
            onUndo={undoExecution}
          />
        )) : (
          <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm text-[var(--muted)]">
            {proposals ? 'Düşük riskli aksiyon teklifi yok.' : 'Aksiyon teklifleri henüz yüklenmedi.'}
          </div>
        )}
      </section>
    </div>
  );
}

function ProposalItem({
  item,
  busyKey,
  selectedSessionId,
  binding,
  onApprove,
  onExecute,
  onRetry,
  onUndo
}) {
  const proposalId = sanitizeActionIdentifier(item?.id, 'actprop_');
  const status = normalizeStatus(item?.status);
  const lifecycle = deriveActionLifecycle(item);
  const executionId = sanitizeActionIdentifier(item?.execution_id, 'actexec_');
  const approvalMatchesSession = binding?.sessionId === sanitizeActionIdentifier(selectedSessionId);
  const supported = String(item?.operation || '') === 'document.create'
    && String(item?.risk_level || '').toLowerCase() === 'low';
  const canApprove = supported && status === 'pending_approval' && Boolean(selectedSessionId);
  const canExecute = supported && status === 'approval_pending' && Boolean(binding?.approvalId) && approvalMatchesSession;
  const canRetry = supported && lifecycle.recoveryAction === 'retry_execution'
    && Boolean(executionId) && Boolean(sanitizeActionIdentifier(selectedSessionId));
  const undoEligible = supported && Boolean(item?.undo_available) && Boolean(executionId);
  const canUndo = undoEligible && Boolean(sanitizeActionIdentifier(selectedSessionId));
  const hasCommand = status === 'pending_approval'
    || status === 'approval_pending'
    || lifecycle.recoveryAction === 'retry_execution'
    || undoEligible;
  const statusTone = lifecycle.tone === 'danger'
    ? 'text-[var(--red-strong)]'
    : lifecycle.tone === 'warning'
      ? 'text-amber-200'
      : lifecycle.tone === 'success'
        ? 'text-[var(--accent-strong)]'
        : 'text-[var(--muted)]';

  return (
    <article className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{operationLabel(item?.operation)}</div>
          <div className={`mt-1 text-[10px] uppercase tracking-[0.12em] ${statusTone}`}>
            {lifecycle.label} · {riskLabel(item?.risk_level)}
          </div>
        </div>
      </div>
      <div className="mt-3 break-words text-sm leading-6 text-[var(--text)]">
        {safeText(item?.redacted_summary, 'Güvenli teklif özeti yok.')}
      </div>
      <dl className="mt-3 grid gap-2 text-xs leading-5 text-[var(--muted)]">
        <div>
          <dt className="font-medium text-[var(--text)]">Kapsam</dt>
          <dd>Yalnızca izinli operatör belge alanı.</dd>
        </div>
        <div>
          <dt className="font-medium text-[var(--text)]">Etki</dt>
          <dd>Yeni bir operatör belgesi oluşturur; mevcut belgeyi veya kodu değiştirmez.</dd>
        </div>
        <div>
          <dt className="font-medium text-[var(--text)]">Risk</dt>
          <dd>{riskDescription(item?.risk_level)}</dd>
        </div>
      </dl>
      {status === 'approval_pending' && binding?.approvalId && approvalMatchesSession ? (
        <div className="mt-2 text-xs leading-5 text-[var(--accent-strong)]">Onay aktif oturuma bağlı; çalıştırma için ayrı karar gerekiyor.</div>
      ) : null}
      {lifecycle.message ? (
        <div className={`mt-2 text-xs leading-5 ${statusTone}`}>{lifecycle.message}</div>
      ) : null}
      {!supported ? (
        <div className="mt-2 text-xs leading-5 text-[var(--red-strong)]">Bu işlem düşük riskli belge pilotuna uymuyor; bütün komutlar kapalı.</div>
      ) : null}
      {status === 'pending_approval' && !selectedSessionId ? (
        <div className="mt-2 text-xs leading-5 text-[var(--muted)]">Onay için önce aktif bir sohbet oturumu seçilmeli.</div>
      ) : null}
      {status === 'approval_pending' && !binding?.approvalId ? (
        <div className="mt-2 text-xs leading-5 text-[var(--muted)]">Onay bağı bu sekmede doğrulanamadı; güvenli çalıştırma kapalı.</div>
      ) : null}
      {binding?.approvalId && !approvalMatchesSession ? (
        <div className="mt-2 text-xs leading-5 text-[var(--red-strong)]">Onay farklı bir aktif oturuma bağlı.</div>
      ) : null}
      {Boolean(item?.undo_available) && !selectedSessionId ? (
        <div className="mt-2 text-xs leading-5 text-[var(--muted)]">Geri alma için onayın bağlı olduğu sohbet oturumu seçilmeli.</div>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2 border-t border-[var(--line)] pt-3" aria-busy={Boolean(busyKey)}>
        {status === 'pending_approval' ? (
          <LifecycleButton
            label="ONAYLA"
            busy={busyKey === `approve:${proposalId}`}
            disabled={Boolean(busyKey) || !canApprove}
            onClick={() => onApprove(item)}
            icon={Check}
          />
        ) : null}
        {status === 'approval_pending' ? (
          <LifecycleButton
            label="ÇALIŞTIR"
            busy={busyKey === `execute:${proposalId}`}
            disabled={Boolean(busyKey) || !canExecute}
            onClick={() => onExecute(item)}
            icon={Play}
          />
        ) : null}
        {lifecycle.recoveryAction === 'retry_execution' ? (
          <LifecycleButton
            label="GÜVENLİ TAMAMLA"
            busy={busyKey === `retry:${proposalId}`}
            disabled={Boolean(busyKey) || !canRetry}
            onClick={() => onRetry(item)}
            icon={RefreshCw}
          />
        ) : null}
        {undoEligible ? (
          <LifecycleButton
            label={lifecycle.recoveryAction === 'retry_undo' ? 'GERİ ALMAYI TAMAMLA' : 'GERİ AL'}
            busy={busyKey === `undo:${proposalId}`}
            disabled={Boolean(busyKey) || !canUndo}
            onClick={() => onUndo(item)}
            icon={RotateCcw}
            muted
          />
        ) : null}
        {!hasCommand ? (
          <span className="text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">Komut gerekmiyor</span>
        ) : null}
      </div>
    </article>
  );
}

function LifecycleButton({ label, busy, disabled, onClick, icon: Icon, muted = false }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      aria-busy={busy}
      className={`rounded-lg border px-3 py-2 text-[10px] font-semibold tracking-[0.12em] transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
        muted
          ? 'border-[var(--line)] text-[var(--muted)] hover:border-[var(--line-strong)] hover:text-[var(--text)]'
          : 'border-[var(--accent)]/45 bg-[var(--accent-soft)] text-[var(--accent-strong)] hover:border-[var(--accent)]'
      }`}
    >
      <span className="inline-flex items-center gap-2">
        {Icon ? <Icon size={14} strokeWidth={1.8} aria-hidden="true" /> : null}
        {busy ? 'İŞLENİYOR' : label}
      </span>
    </button>
  );
}

function operationLabel(value) {
  return String(value || '') === 'document.create' ? 'Operatör belgesi oluştur' : 'Düşük riskli aksiyon';
}

function normalizeStatus(value) {
  return String(value || 'unknown').trim().toLowerCase().replace(/[\s-]+/g, '_');
}

function statusLabel(value) {
  const labels = {
    pending_approval: 'onay bekliyor',
    approval_pending: 'çalıştırma onayı hazır',
    executed: 'uygulandı',
    undone: 'geri alındı',
    rejected: 'reddedildi'
  };
  return labels[value] || 'durum bilinmiyor';
}

function riskLabel(value) {
  const risk = String(value || 'low').trim().toLowerCase();
  if (risk === 'low') return 'düşük risk';
  if (risk === 'warning' || risk === 'medium') return 'dikkat';
  if (risk === 'high' || risk === 'critical') return 'yüksek risk';
  return 'risk bilinmiyor';
}

function riskDescription(value) {
  const risk = String(value || 'low').trim().toLowerCase();
  if (risk === 'low') return 'Düşük. Yalnızca izinli belge alanında yeni kayıt oluşturabilir.';
  if (risk === 'warning' || risk === 'medium') return 'Dikkat. Etkiyi ve hedefi yeniden kontrol et.';
  if (risk === 'high' || risk === 'critical') return 'Yüksek. Bu yüzeyden çalıştırılamaz.';
  return 'Risk sınıfı doğrulanamadı; çalıştırma kapalı tutulmalı.';
}

function safeText(value, fallback) {
  const text = String(value || '').trim();
  return text || fallback;
}

export const ACTION_BINDING_STORAGE_KEY = 'ayex_action_lifecycle_v1';
export const MAX_ACTION_BINDINGS = 12;
const ACTION_BINDING_MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
const ACTION_BINDING_MAX_RAW_LENGTH = 16_384;
const ACTION_BINDING_INPUT_LIMIT = 48;
const ACTION_ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$/;

export function sanitizeActionIdentifier(value, prefix = '') {
  const identifier = String(value || '').trim();
  if (!identifier || !ACTION_ID_PATTERN.test(identifier)) return '';
  if (prefix && !identifier.startsWith(prefix)) return '';
  return identifier;
}

export function parseActionBindings(raw, now = Date.now()) {
  if (typeof raw !== 'string' || !raw || raw.length > ACTION_BINDING_MAX_RAW_LENGTH) return {};
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return {};
  }
  if (parsed?.version !== 1 || !Array.isArray(parsed.entries)) return {};

  const entries = parsed.entries
    .slice(0, ACTION_BINDING_INPUT_LIMIT)
    .map((entry) => normalizeStoredBinding(entry, now))
    .filter(Boolean)
    .sort((left, right) => right.updatedAt - left.updatedAt)
    .slice(0, MAX_ACTION_BINDINGS);

  return Object.fromEntries(entries.map((entry) => [entry.proposalId, entry]));
}

export function serializeActionBindings(bindings, now = Date.now()) {
  const entries = Object.values(bindings || {})
    .map((entry) => normalizeStoredBinding(entry, now))
    .filter(Boolean)
    .sort((left, right) => right.updatedAt - left.updatedAt)
    .slice(0, MAX_ACTION_BINDINGS);
  return JSON.stringify({ version: 1, entries });
}

export function readActionBindings(storage, now = Date.now()) {
  if (!storage?.getItem) return {};
  try {
    return parseActionBindings(storage.getItem(ACTION_BINDING_STORAGE_KEY), now);
  } catch {
    return {};
  }
}

export function writeActionBindings(storage, bindings, now = Date.now()) {
  if (!storage?.setItem || !storage?.removeItem) return false;
  try {
    const serialized = serializeActionBindings(bindings, now);
    const parsed = JSON.parse(serialized);
    if (!parsed.entries.length) storage.removeItem(ACTION_BINDING_STORAGE_KEY);
    else storage.setItem(ACTION_BINDING_STORAGE_KEY, serialized);
    return true;
  } catch {
    return false;
  }
}

export function updateActionBinding(bindings, update, now = Date.now()) {
  const proposalId = sanitizeActionIdentifier(update?.proposalId, 'actprop_');
  if (!proposalId) return { ...(bindings || {}) };
  const current = bindings?.[proposalId] || { proposalId };
  const nextEntry = {
    ...current,
    ...update,
    proposalId,
    updatedAt: now,
  };
  if (update?.approvalId) nextEntry.executionId = '';
  const normalized = normalizeStoredBinding(nextEntry, now);
  const next = { ...(bindings || {}) };
  if (normalized) next[proposalId] = normalized;
  else delete next[proposalId];
  return parseActionBindings(serializeActionBindings(next, now), now);
}

export function reconcileActionBindings(bindings, proposalItems, now = Date.now()) {
  if (!Array.isArray(proposalItems)) return { ...(bindings || {}) };
  const proposalsById = new Map();
  proposalItems.slice(0, 100).forEach((item) => {
    const proposalId = sanitizeActionIdentifier(item?.id, 'actprop_');
    if (proposalId) proposalsById.set(proposalId, item);
  });

  const next = {};
  proposalsById.forEach((item, proposalId) => {
    const executionId = sanitizeActionIdentifier(item?.execution_id, 'actexec_');
    if (executionId && (Boolean(item?.retry_available) || Boolean(item?.undo_available))) {
      next[proposalId] = {
        proposalId,
        approvalId: '',
        sessionId: '',
        executionId,
        approvalExpiresAt: '',
        updatedAt: now,
      };
    }
  });
  Object.values(bindings || {}).forEach((candidate) => {
    const entry = normalizeStoredBinding(candidate, now);
    if (!entry) return;
    const item = proposalsById.get(entry.proposalId);
    const status = normalizeActionStatus(item?.status);
    if (status === 'approval_pending' && entry.approvalId && entry.sessionId) {
      next[entry.proposalId] = { ...entry, executionId: '' };
    }
  });
  return parseActionBindings(serializeActionBindings(next, now), now);
}

export function deriveActionLifecycle(item) {
  const status = normalizeActionStatus(item?.status);
  const executionId = sanitizeActionIdentifier(item?.execution_id, 'actexec_');
  const executionStatus = normalizeActionStatus(item?.execution_status);
  const reconciliationStatus = normalizeActionStatus(item?.reconciliation_status);
  const retryAvailable = Boolean(item?.retry_available) && Boolean(executionId)
    && ['file_write_required', 'approval_sync_required'].includes(reconciliationStatus);
  const undoAvailable = Boolean(item?.undo_available) && Boolean(executionId);
  const reconciliationRequired = Boolean(item?.reconciliation_required)
    || (Boolean(executionId) && reconciliationStatus !== 'consistent');

  if (reconciliationStatus === 'undo_pending') {
    return {
      label: 'geri alma tamamlanıyor',
      tone: 'warning',
      recoveryAction: undoAvailable ? 'retry_undo' : 'manual_reconciliation',
      message: undoAvailable
        ? 'Geri alma sonucu ile kayıt durumu henüz eşleşmedi. Geri alma güvenle tamamlanabilir.'
        : 'Geri alma tamamlanmış sayılmıyor; manuel uzlaştırma gerekiyor.',
    };
  }
  if (retryAvailable) {
    const approvalSync = reconciliationStatus === 'approval_sync_required';
    return {
      label: approvalSync ? 'kayıt eşleşmesi bekliyor' : 'güvenli tamamlama bekliyor',
      tone: 'warning',
      recoveryAction: 'retry_execution',
      message: approvalSync
        ? 'İşlem sonucu ile güvenlik kaydı henüz eşleşmedi. Aynı oturumla kontrollü tamamlama yapılabilir.'
        : 'İşlemin güvenli tamamlanması yarıda kaldı. Aynı oturumla kontrollü tekrar yapılabilir.',
    };
  }
  if (reconciliationRequired) {
    return {
      label: 'uzlaştırma gerekiyor',
      tone: 'danger',
      recoveryAction: 'manual_reconciliation',
      message: 'Kayıt ve dosya durumu otomatik doğrulanamadı. Otomatik işlem kapalı; manuel uzlaştırma gerekiyor.',
    };
  }
  if (status === 'executing') {
    return {
      label: 'çalıştırma tamamlanıyor',
      tone: 'warning',
      recoveryAction: 'manual_reconciliation',
      message: 'Çalıştırma tamamlanmış sayılmıyor. Güncel durum doğrulanana kadar yeni komut kapalı.',
    };
  }
  if (status === 'executed') {
    if (executionId && executionStatus === 'executed' && reconciliationStatus === 'consistent') {
      return {
        label: 'uygulandı',
        tone: 'success',
        recoveryAction: undoAvailable ? 'undo' : 'none',
        message: undoAvailable ? 'Doğrulanmış geri alma komutu hazır.' : '',
      };
    }
    return {
      label: 'durum doğrulanamadı',
      tone: 'danger',
      recoveryAction: 'manual_reconciliation',
      message: 'Uygulama sonucu güvenli sunucu kaydıyla doğrulanamadı; geri alma kapalı.',
    };
  }
  return {
    label: statusLabel(status),
    tone: 'neutral',
    recoveryAction: 'none',
    message: '',
  };
}

export function actionCommandError(operation, error) {
  const status = Number(error?.status || 0);
  const labels = {
    propose: 'Belge teklifi',
    approve: 'Teklif onayı',
    execute: 'Çalıştırma',
    retry: 'Güvenli tamamlama',
    undo: 'Geri alma',
  };
  const label = labels[operation] || 'Aksiyon işlemi';
  if (status === 404) return `${label} için güncel kayıt bulunamadı. Liste yenilendi; yeniden karar vermeden önce durumu kontrol et.`;
  if (status === 409) return `${label} mevcut güvenlik durumu ile uyuşmuyor. Hiçbir ek işlem yapılmadı; güncel aşamayı kontrol et.`;
  if (status === 0) return `${label} sırasında sunucuya güvenilir biçimde ulaşılamadı. Sonucun belirsiz olabileceği varsayıldı; otomatik tekrar yapılmadı.`;
  return `${label} tamamlanamadı. Özel hata ayrıntıları gösterilmedi; güvenli durum korunuyor.`;
}

export function summarizeActionRefresh(results) {
  const names = ['proposals', 'review', 'snapshot'];
  const failedSources = names.filter((_, index) => results?.[index]?.status !== 'fulfilled');
  return {
    complete: failedSources.length === 0,
    partial: failedSources.length > 0,
    lifecycleComplete: !failedSources.includes('proposals') && !failedSources.includes('review'),
    failedSources,
  };
}

function normalizeActionRefreshResult(value) {
  if (value && typeof value === 'object' && 'partial' in value) {
    return { partial: Boolean(value.partial) };
  }
  return { partial: value === false };
}

function normalizeStoredBinding(entry, now) {
  const proposalId = sanitizeActionIdentifier(entry?.proposalId, 'actprop_');
  const updatedAt = Number(entry?.updatedAt || 0);
  if (!proposalId || !Number.isFinite(updatedAt) || updatedAt <= 0) return null;
  if (updatedAt > now + 5 * 60 * 1000 || now - updatedAt > ACTION_BINDING_MAX_AGE_MS) return null;

  let approvalId = sanitizeActionIdentifier(entry?.approvalId, 'appr_');
  let sessionId = sanitizeActionIdentifier(entry?.sessionId);
  let approvalExpiresAt = validFutureIso(entry?.approvalExpiresAt, now);
  const executionId = sanitizeActionIdentifier(entry?.executionId, 'actexec_');
  if (!approvalId || !sessionId || !approvalExpiresAt) {
    approvalId = '';
    sessionId = '';
    approvalExpiresAt = '';
  }
  if (!approvalId && !executionId) return null;
  return {
    proposalId,
    approvalId,
    sessionId,
    executionId,
    approvalExpiresAt,
    updatedAt,
  };
}

function validFutureIso(value, now) {
  const text = String(value || '').trim();
  const timestamp = Date.parse(text);
  if (!text || !Number.isFinite(timestamp) || timestamp <= now) return '';
  return new Date(timestamp).toISOString();
}

function normalizeActionStatus(value) {
  return String(value || 'unknown').trim().toLowerCase().replace(/[\s-]+/g, '_');
}

function browserSessionStorage() {
  try {
    return typeof window === 'undefined' ? null : window.sessionStorage;
  } catch {
    return null;
  }
}
