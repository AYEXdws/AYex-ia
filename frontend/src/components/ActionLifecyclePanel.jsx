import { useRef, useState } from 'react';

const MAX_VISIBLE = 5;

export default function ActionLifecyclePanel({
  api,
  proposals,
  actionReview,
  selectedSessionId,
  onRefresh
}) {
  const [draft, setDraft] = useState({ title: '', content: '' });
  const [commandState, setCommandState] = useState({ busyKey: '', error: '', notice: '' });
  const [approvalBindings, setApprovalBindings] = useState({});
  const [executionBindings, setExecutionBindings] = useState({});
  const busyRef = useRef('');
  const items = Array.isArray(proposals?.items) ? proposals.items.slice(0, MAX_VISIBLE) : [];

  async function runCommand(busyKey, command, successNotice) {
    if (!api || busyRef.current) return null;
    busyRef.current = busyKey;
    setCommandState({ busyKey, error: '', notice: '' });
    try {
      const result = await command();
      const refreshed = await onRefresh?.();
      setCommandState({
        busyKey: '',
        error: refreshed === false ? 'İşlem tamamlandı; bazı sayaçlar henüz yenilenemedi.' : '',
        notice: successNotice
      });
      return result;
    } catch {
      setCommandState({
        busyKey: '',
        error: 'Aksiyon komutu tamamlanamadı. Güvenli durum korunuyor; yeniden denemeden önce güncel özeti kontrol et.',
        notice: ''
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
      () => api.post('/actions/proposals', { operation: 'document.create', title, content }),
      'Belge teklifi oluşturuldu; henüz hiçbir dosya yazılmadı.'
    );
    if (result) setDraft({ title: '', content: '' });
  }

  async function approveProposal(item) {
    const proposalId = safeId(item?.id);
    const sessionId = safeId(selectedSessionId);
    if (!proposalId || !sessionId || busyRef.current) return;
    if (!window.confirm('Bu düşük riskli teklifi yalnızca aktif oturuma bağlı olarak onaylıyor musun? Henüz çalıştırılmayacak.')) return;
    const result = await runCommand(
      `approve:${proposalId}`,
      () => api.post(`/actions/proposals/${encodeURIComponent(proposalId)}/approve`, { session_id: sessionId }),
      'Teklif aktif oturuma bağlandı. Çalıştırma için ayrıca açık onay gerekiyor.'
    );
    if (result?.approval_id) {
      setApprovalBindings((current) => ({
        ...current,
        [proposalId]: { approvalId: result.approval_id, sessionId }
      }));
    }
  }

  async function executeProposal(item) {
    const proposalId = safeId(item?.id);
    const binding = approvalBindings[proposalId];
    if (!proposalId || !binding || busyRef.current) return;
    if (binding.sessionId !== safeId(selectedSessionId)) {
      setCommandState({
        busyKey: '',
        error: 'Bu onay başka bir oturuma bağlı. Onayın verildiği aktif oturuma dönmeden çalıştırma yapılamaz.',
        notice: ''
      });
      return;
    }
    if (!window.confirm('Bu onaylı teklif şimdi çalıştırılacak ve güvenli hedefte yeni bir belge oluşturacak. Devam edilsin mi?')) return;
    const result = await runCommand(
      `execute:${proposalId}`,
      () => api.post(`/actions/proposals/${encodeURIComponent(proposalId)}/execute`, {
        approval_id: binding.approvalId,
        session_id: binding.sessionId,
        confirm: true
      }),
      'Onaylı belge oluşturuldu. Bu tarayıcı oturumunda geri alma bağı hazır.'
    );
    if (result?.id) {
      setExecutionBindings((current) => ({ ...current, [proposalId]: result.id }));
    }
  }

  async function undoExecution(item) {
    const proposalId = safeId(item?.id);
    const executionId = safeId(executionBindings[proposalId]);
    if (!proposalId || !executionId || busyRef.current) return;
    if (!window.confirm('Bu operator belgesi geri alınacak. İşlem dosyayı kaldırır ve denetim kaydı oluşturur. Devam edilsin mi?')) return;
    const result = await runCommand(
      `undo:${proposalId}`,
      () => api.post(`/actions/executions/${encodeURIComponent(executionId)}/undo`, { confirm: true }),
      'Operator belgesi güvenli biçimde geri alındı.'
    );
    if (result) {
      setExecutionBindings((current) => {
        const next = { ...current };
        delete next[proposalId];
        return next;
      });
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-2">
        <LifecycleMetric label="Teklif" value={proposals?.total ?? actionReview?.low_risk_proposals_count ?? items.length} />
        <LifecycleMetric label="Onay" value={actionReview?.approvals_count ?? 0} />
        <LifecycleMetric label="Denetim" value={actionReview?.audit_events_count ?? 0} />
      </div>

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
            approvalBinding={approvalBindings[item.id]}
            executionId={executionBindings[item.id]}
            onApprove={approveProposal}
            onExecute={executeProposal}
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
  approvalBinding,
  executionId,
  onApprove,
  onExecute,
  onUndo
}) {
  const proposalId = safeId(item?.id);
  const status = normalizeStatus(item?.status);
  const approvalMatchesSession = approvalBinding?.sessionId === safeId(selectedSessionId);
  const canApprove = status === 'pending_approval' && Boolean(selectedSessionId);
  const canExecute = status === 'approval_pending' && Boolean(approvalBinding) && approvalMatchesSession;
  const canUndo = status === 'executed' && Boolean(executionId);

  return (
    <article className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{operationLabel(item?.operation)}</div>
          <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
            {statusLabel(status)} · {riskLabel(item?.risk_level)}
          </div>
        </div>
      </div>
      <div className="mt-3 break-words text-sm leading-6 text-[var(--text)]">
        {safeText(item?.redacted_summary, 'Güvenli teklif özeti yok.')}
      </div>
      <div className="mt-2 break-all text-xs leading-5 text-[var(--muted)]">
        Hedef: {safeText(item?.target, 'Güvenli hedef henüz belirlenmedi.')}
      </div>
      {status === 'pending_approval' && !selectedSessionId ? (
        <div className="mt-2 text-xs leading-5 text-[var(--muted)]">Onay için önce aktif bir sohbet oturumu seçilmeli.</div>
      ) : null}
      {status === 'approval_pending' && !approvalBinding ? (
        <div className="mt-2 text-xs leading-5 text-[var(--muted)]">Onay bağı bu tarayıcı oturumunda yok; güvenli çalıştırma devre dışı.</div>
      ) : null}
      {approvalBinding && !approvalMatchesSession ? (
        <div className="mt-2 text-xs leading-5 text-[var(--red-strong)]">Onay farklı bir aktif oturuma bağlı.</div>
      ) : null}
      {status === 'executed' && !executionId ? (
        <div className="mt-2 text-xs leading-5 text-[var(--muted)]">Geri alma bağı bu tarayıcı oturumunda yok; otomatik tahmin yapılmıyor.</div>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2 border-t border-[var(--line)] pt-3">
        {status === 'pending_approval' ? (
          <LifecycleButton
            label="ONAYLA"
            busy={busyKey === `approve:${proposalId}`}
            disabled={Boolean(busyKey) || !canApprove}
            onClick={() => onApprove(item)}
          />
        ) : null}
        {status === 'approval_pending' ? (
          <LifecycleButton
            label="ÇALIŞTIR"
            busy={busyKey === `execute:${proposalId}`}
            disabled={Boolean(busyKey) || !canExecute}
            onClick={() => onExecute(item)}
          />
        ) : null}
        {status === 'executed' ? (
          <LifecycleButton
            label="GERİ AL"
            busy={busyKey === `undo:${proposalId}`}
            disabled={Boolean(busyKey) || !canUndo}
            onClick={() => onUndo(item)}
            muted
          />
        ) : null}
        {!['pending_approval', 'approval_pending', 'executed'].includes(status) ? (
          <span className="text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">Komut gerekmiyor</span>
        ) : null}
      </div>
    </article>
  );
}

function LifecycleButton({ label, busy, disabled, onClick, muted = false }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={`rounded-lg border px-3 py-2 text-[10px] font-semibold tracking-[0.12em] transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
        muted
          ? 'border-[var(--line)] text-[var(--muted)] hover:border-[var(--line-strong)] hover:text-[var(--text)]'
          : 'border-[var(--accent)]/45 bg-[var(--accent-soft)] text-[var(--accent-strong)] hover:border-[var(--accent)]'
      }`}
    >
      {busy ? 'İŞLENİYOR' : label}
    </button>
  );
}

function LifecycleMetric({ label, value }) {
  return (
    <div className="min-w-0 rounded-lg border border-[var(--line)] bg-white/[0.02] px-2 py-3">
      <div className="truncate text-[9px] uppercase tracking-[0.1em] text-[var(--muted)]">{label}</div>
      <div className="mt-1 text-lg font-semibold text-[var(--text)]">{Number(value || 0)}</div>
    </div>
  );
}

function operationLabel(value) {
  return String(value || '') === 'document.create' ? 'Operator belgesi oluştur' : 'Düşük riskli aksiyon';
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

function safeId(value) {
  return String(value || '').trim();
}

function safeText(value, fallback) {
  const text = String(value || '').trim();
  return text || fallback;
}
