import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  CalendarClock,
  Check,
  ListTodo,
  Plus,
  RefreshCw,
  RotateCcw,
  Target,
  X,
} from 'lucide-react';
import {
  applyPersonalStateProposal,
  createPersonalStateProposal,
  emptyPersonalPlanDraft,
  loadPersonalPlanData,
  personalPlanErrorMessage,
  rejectPersonalStateProposal,
  undoPersonalStateProposal,
} from '../lib/personalPlan';

const PLAN_TABS = [
  { id: 'goal', label: 'Hedefler', singular: 'hedef', icon: Target },
  { id: 'task', label: 'Görevler', singular: 'görev', icon: ListTodo },
  { id: 'routine', label: 'Rutinler', singular: 'rutin', icon: CalendarClock },
];

const CHANGE_LABELS = Object.freeze({
  item_type: 'Tür',
  title: 'Başlık',
  status: 'Durum',
  priority: 'Öncelik',
  summary: 'Özet',
  project_id: 'Proje bağlantısı',
  goal_id: 'Hedef bağlantısı',
  horizon: 'Ufuk',
  success_criteria: 'Başarı ölçütü',
  due_at: 'Bitiş zamanı',
  blocker: 'Engel',
  cadence: 'Tekrar',
  next_occurrence: 'Sıradaki tekrar',
  completion_count: 'Tamamlanma',
});

export default function PlanWorkspace({ api }) {
  const [activeType, setActiveType] = useState('goal');
  const [formOpen, setFormOpen] = useState(false);
  const [draft, setDraft] = useState(() => emptyPersonalPlanDraft());
  const [data, setData] = useState({
    state: null,
    proposals: null,
    loading: true,
    partial: false,
    stateError: false,
    proposalError: false,
  });
  const [busyKey, setBusyKey] = useState('');
  const [notice, setNotice] = useState('');
  const [warning, setWarning] = useState('');
  const [error, setError] = useState('');
  const [undoReasons, setUndoReasons] = useState({});
  const requestRef = useRef(0);

  const refreshPlan = useCallback(async ({ quiet = false, signal } = {}) => {
    const requestId = requestRef.current + 1;
    requestRef.current = requestId;
    if (!quiet) setData((current) => ({ ...current, loading: true }));
    const result = await loadPersonalPlanData(api, { signal });
    if (signal?.aborted || requestId !== requestRef.current) return { ...result, superseded: true };
    setData((current) => ({
      state: result.state || current.state,
      proposals: result.proposals || current.proposals,
      loading: false,
      partial: result.partial,
      stateError: result.stateError,
      proposalError: result.proposalError,
    }));
    return result;
  }, [api]);

  useEffect(() => {
    const controller = new AbortController();
    refreshPlan({ signal: controller.signal });
    return () => controller.abort();
  }, [refreshPlan]);

  const tab = PLAN_TABS.find((item) => item.id === activeType) || PLAN_TABS[0];
  const items = useMemo(
    () => (data.state?.items || []).filter((item) => item.itemType === activeType),
    [activeType, data.state]
  );
  const proposals = useMemo(
    () => (data.proposals?.proposals || [])
      .filter((item) => item.itemType === activeType)
      .filter((item) => item.status === 'pending_review' || item.undoAvailable),
    [activeType, data.proposals]
  );

  function changeTab(itemType) {
    setActiveType(itemType);
    setFormOpen(false);
    setDraft(emptyPersonalPlanDraft());
    setNotice('');
    setWarning('');
    setError('');
  }

  async function submitProposal(event) {
    event.preventDefault();
    if (busyKey) return;
    setBusyKey('create');
    clearMessages();
    try {
      await createPersonalStateProposal(api, activeType, draft);
      const refreshed = await refreshPlan({ quiet: true });
      setDraft(emptyPersonalPlanDraft());
      setFormOpen(false);
      if (refreshed.partial || refreshed.superseded) {
        setWarning('Teklif oluşturuldu ancak listeler bütünüyle yenilenemedi. Mevcut görünüm kısmi.');
      } else {
        setNotice('Teklif oluşturuldu. Plan kaydı değişmedi; inceleme bekliyor.');
      }
    } catch (submitError) {
      setError(personalPlanErrorMessage(submitError, 'create'));
    } finally {
      setBusyKey('');
    }
  }

  async function reviewProposal(proposal, action) {
    if (!proposal?.id || busyKey) return;
    if (data.partial) {
      setError('Plan ve teklif sürümü birlikte doğrulanamadı. Önce planı yenile.');
      return;
    }
    const reason = String(undoReasons[proposal.id] || '').replace(/\s+/g, ' ').trim().slice(0, 500);
    if (action === 'undo' && reason.length < 3) {
      setError('Geri alma nedeni en az 3 karakter olmalı.');
      return;
    }
    const prompt = action === 'apply'
      ? `Bu ${typeLabel(proposal.itemType)} teklifi v${proposal.expectedVersion} üzerinden uygulansın mı?`
      : action === 'reject'
        ? `Bu ${typeLabel(proposal.itemType)} teklifi reddedilsin mi? Plan kaydı değişmeyecek.`
        : `Bu ${typeLabel(proposal.itemType)} kaydı v${proposal.appliedVersion} üzerinden geri alınsın mı?`;
    if (!window.confirm(prompt)) return;

    setBusyKey(`${action}:${proposal.id}`);
    clearMessages();
    try {
      if (action === 'apply') await applyPersonalStateProposal(api, proposal);
      else if (action === 'reject') await rejectPersonalStateProposal(api, proposal);
      else await undoPersonalStateProposal(api, proposal, reason);

      const refreshed = await refreshPlan({ quiet: true });
      if (refreshed.partial || refreshed.superseded) {
        setWarning('İşlem yanıtı alındı ancak güncel plan bütünüyle doğrulanamadı. Görünüm kısmi.');
      } else if (action === 'apply') {
        setNotice('Teklif uygulandı ve güncel plan doğrulandı.');
      } else if (action === 'reject') {
        setNotice('Teklif reddedildi. Plan kaydı değişmedi.');
      } else {
        setUndoReasons((current) => ({ ...current, [proposal.id]: '' }));
        setNotice('Kayıt geri alındı ve güncel plan doğrulandı.');
      }
    } catch (commandError) {
      try {
        await refreshPlan({ quiet: true });
      } catch {
        setData((current) => ({ ...current, partial: true }));
      }
      setError(personalPlanErrorMessage(commandError, action));
    } finally {
      setBusyKey('');
    }
  }

  function clearMessages() {
    setNotice('');
    setWarning('');
    setError('');
  }

  return (
    <div className="workspace-page plan-workspace">
      <header className="workspace-heading plan-heading">
        <div>
          <span>Kişisel Plan</span>
          <h2>Plan</h2>
          <p>Hedefler, günlük görevler ve tekrar eden rutinler.</p>
        </div>
        <button
          type="button"
          className="icon-button"
          onClick={() => {
            clearMessages();
            refreshPlan();
          }}
          disabled={data.loading || Boolean(busyKey)}
          title="Planı yenile"
          aria-label="Planı yenile"
        >
          <RefreshCw size={17} aria-hidden="true" />
        </button>
      </header>

      <div className="workspace-scroll plan-scroll">
        <div className="plan-toolbar">
          <div className="plan-tabs" role="tablist" aria-label="Plan türleri">
            {PLAN_TABS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={activeType === id}
                className={activeType === id ? 'is-active' : ''}
                onClick={() => changeTab(id)}
              >
                <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
                <span>{label}</span>
              </button>
            ))}
          </div>
          <button
            type="button"
            className="icon-text-button"
            onClick={() => {
              setFormOpen((current) => !current);
              clearMessages();
            }}
          >
            {formOpen ? <X size={16} aria-hidden="true" /> : <Plus size={16} aria-hidden="true" />}
            <span>{formOpen ? 'Kapat' : 'Yeni teklif'}</span>
          </button>
        </div>

        {notice ? <div className="inline-notice" role="status">{notice}</div> : null}
        {warning ? <div className="inline-notice is-warning" role="status">{warning}</div> : null}
        {error ? <div className="inline-notice is-error" role="alert">{error}</div> : null}
        {data.partial ? (
          <div className="plan-partial-state" role="status">
            Plan görünümünün bir bölümü yenilenemedi. Son doğrulanmış kayıtlar korunuyor.
          </div>
        ) : null}

        {formOpen ? (
          <PlanProposalForm
            itemType={activeType}
            singular={tab.singular}
            draft={draft}
            onChange={setDraft}
            onSubmit={submitProposal}
            saving={busyKey === 'create'}
          />
        ) : null}

        <div className="plan-layout">
          <section className="plan-section" aria-labelledby="plan-items-title">
            <div className="plan-section-heading">
              <div>
                <span id="plan-items-title">{tab.label}</span>
                <small>{data.stateError ? 'Plan kayıtları yenilenemedi' : `${items.length} kayıt`}</small>
              </div>
            </div>
            {data.loading && !data.state ? (
              <PlanLoading text="Plan kayıtları yükleniyor" />
            ) : data.stateError && !data.state ? (
              <PlanEmpty text="Plan kayıtları şu an doğrulanamıyor." />
            ) : items.length ? (
              <div className="plan-item-list">
                {items.map((item) => <PlanItemRow key={item.id} item={item} />)}
              </div>
            ) : (
              <PlanEmpty text={`Henüz ${tab.singular} kaydı yok.`} />
            )}
          </section>

          <section className="plan-section plan-review-section" aria-labelledby="plan-proposals-title">
            <div className="plan-section-heading">
              <div>
                <span id="plan-proposals-title">İnceleme</span>
                <small>{data.proposalError ? 'Teklifler yenilenemedi' : `${proposals.length} açık kayıt`}</small>
              </div>
            </div>
            {data.loading && !data.proposals ? (
              <PlanLoading text="Teklifler yükleniyor" />
            ) : data.proposalError && !data.proposals ? (
              <PlanEmpty text="İnceleme kayıtları şu an doğrulanamıyor." />
            ) : proposals.length ? (
              <div className="plan-proposal-list">
                {proposals.map((proposal) => (
                  <PlanProposalPreview
                    key={proposal.id}
                    proposal={proposal}
                    busyKey={busyKey}
                    decisionsDisabled={data.partial}
                    undoReason={undoReasons[proposal.id] || ''}
                    onUndoReasonChange={(value) => setUndoReasons((current) => ({
                      ...current,
                      [proposal.id]: value,
                    }))}
                    onApply={() => reviewProposal(proposal, 'apply')}
                    onReject={() => reviewProposal(proposal, 'reject')}
                    onUndo={() => reviewProposal(proposal, 'undo')}
                  />
                ))}
              </div>
            ) : (
              <PlanEmpty text={`İnceleme bekleyen ${tab.singular} teklifi yok.`} />
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

function PlanProposalForm({ itemType, singular, draft, onChange, onSubmit, saving }) {
  const update = (field) => (event) => onChange((current) => ({ ...current, [field]: event.target.value }));
  return (
    <form className="plan-create-panel" onSubmit={onSubmit}>
      <div className="plan-create-heading">
        <span>Yeni {singular} teklifi</span>
        <small>İnceleme bekleyecek</small>
      </div>
      <div className="plan-form-grid">
        <label className="form-field plan-title-field">
          <span>Başlık</span>
          <input value={draft.title} onChange={update('title')} maxLength={160} required />
        </label>
        <label className="form-field">
          <span>Öncelik</span>
          <select value={draft.priority} onChange={update('priority')}>
            <option value="1">1 · En yüksek</option>
            <option value="2">2 · Yüksek</option>
            <option value="3">3 · Normal</option>
            <option value="4">4 · Düşük</option>
            <option value="5">5 · En düşük</option>
          </select>
        </label>
        <label className="form-field plan-wide-field">
          <span>Özet</span>
          <textarea value={draft.summary} onChange={update('summary')} maxLength={1000} rows={2} />
        </label>
        {itemType === 'goal' ? (
          <>
            <label className="form-field">
              <span>Ufuk</span>
              <input value={draft.horizon} onChange={update('horizon')} maxLength={120} placeholder="Bu çeyrek" />
            </label>
            <label className="form-field">
              <span>Başarı ölçütü</span>
              <input value={draft.successCriteria} onChange={update('successCriteria')} maxLength={500} />
            </label>
          </>
        ) : null}
        {itemType === 'task' ? (
          <>
            <label className="form-field">
              <span>Bitiş zamanı</span>
              <input type="datetime-local" value={draft.dueAt} onChange={update('dueAt')} />
            </label>
            <label className="form-field">
              <span>Engel</span>
              <input value={draft.blocker} onChange={update('blocker')} maxLength={500} />
            </label>
          </>
        ) : null}
        {itemType === 'routine' ? (
          <>
            <label className="form-field">
              <span>Tekrar</span>
              <input value={draft.cadence} onChange={update('cadence')} maxLength={160} placeholder="Hafta içi her gün" />
            </label>
            <label className="form-field">
              <span>Sıradaki tekrar</span>
              <input type="datetime-local" value={draft.nextOccurrence} onChange={update('nextOccurrence')} />
            </label>
          </>
        ) : null}
      </div>
      <div className="plan-form-actions">
        <span>Plan kaydı doğrudan değişmez.</span>
        <button type="submit" className="primary-button" disabled={saving}>
          {saving ? 'Oluşturuluyor' : 'Teklif oluştur'}
        </button>
      </div>
    </form>
  );
}

function PlanItemRow({ item }) {
  const detail = item.horizon || item.dueAt || item.cadence || item.nextOccurrence;
  return (
    <article className="plan-item-row">
      <div className="plan-item-main">
        <strong>{item.title}</strong>
        {item.summary ? <p>{item.summary}</p> : null}
        {item.blocker ? <small className="plan-blocker">Engel: {item.blocker}</small> : null}
      </div>
      <div className="plan-item-meta">
        <span>{statusLabel(item.status)}</span>
        <span>Öncelik {item.priority}</span>
        {detail ? <time>{formatPlanDate(detail)}</time> : null}
        {item.itemType === 'routine' ? <small>{item.completionCount} tamamlanma</small> : null}
      </div>
    </article>
  );
}

function PlanProposalPreview({
  proposal,
  busyKey,
  decisionsDisabled,
  undoReason,
  onUndoReasonChange,
  onApply,
  onReject,
  onUndo,
}) {
  const busy = decisionsDisabled || busyKey.endsWith(`:${proposal.id}`);
  return (
    <article className="plan-proposal-row">
      <div className="plan-proposal-head">
        <div>
          <span>{proposal.status === 'pending_review' ? 'Bekleyen teklif' : 'Uygulanan teklif'}</span>
          <strong>{String(proposal.changes.title || `${typeLabel(proposal.itemType)} kaydı`)}</strong>
        </div>
        <small>v{proposal.status === 'applied' ? proposal.appliedVersion : proposal.expectedVersion}</small>
      </div>
      <dl className="plan-change-list">
        {proposal.changedFields.slice(0, 8).map((field) => (
          <div key={field}>
            <dt>{CHANGE_LABELS[field] || 'Değişiklik'}</dt>
            <dd>{formatChangeValue(field, proposal.changes[field])}</dd>
          </div>
        ))}
      </dl>
      {proposal.status === 'pending_review' ? (
        <div className="plan-proposal-actions">
          <button type="button" className="plan-apply-button" onClick={onApply} disabled={busy}>
            <Check size={15} aria-hidden="true" />
            Uygula
          </button>
          <button type="button" className="plan-reject-button" onClick={onReject} disabled={busy}>
            <X size={15} aria-hidden="true" />
            Reddet
          </button>
        </div>
      ) : null}
      {proposal.undoAvailable ? (
        <div className="plan-undo-block">
          <label className="form-field">
            <span>Geri alma nedeni</span>
            <input
              value={undoReason}
              onChange={(event) => onUndoReasonChange(event.target.value)}
              maxLength={500}
            />
          </label>
          <button type="button" className="plan-undo-button" onClick={onUndo} disabled={busy}>
            <RotateCcw size={15} aria-hidden="true" />
            Geri al
          </button>
        </div>
      ) : null}
    </article>
  );
}

function PlanLoading({ text }) {
  return <div className="plan-empty" role="status">{text}</div>;
}

function PlanEmpty({ text }) {
  return <div className="plan-empty">{text}</div>;
}

function typeLabel(value) {
  return value === 'goal' ? 'hedef' : value === 'routine' ? 'rutin' : 'görev';
}

function statusLabel(value) {
  const labels = {
    active: 'Aktif',
    planned: 'Planlandı',
    pending: 'Bekliyor',
    in_progress: 'Sürüyor',
    blocked: 'Engelli',
    paused: 'Duraklatıldı',
    completed: 'Tamamlandı',
    done: 'Tamamlandı',
  };
  return labels[String(value || '').toLowerCase()] || 'Durum bilinmiyor';
}

function formatChangeValue(field, value) {
  if (field === 'item_type') return typeLabel(value);
  if (field === 'project_id' || field === 'goal_id') return value ? 'Bağlantı güncellenecek' : 'Bağlantı yok';
  if (field === 'due_at' || field === 'next_occurrence') return formatPlanDate(value);
  if (field === 'status') return statusLabel(value);
  if (field === 'completion_count') return `${Number(value) || 0} kez`;
  return String(value ?? '').slice(0, 500) || 'Boş';
}

function formatPlanDate(value) {
  const text = String(value || '').trim();
  const date = new Date(text);
  if (Number.isNaN(date.getTime())) return text.slice(0, 120);
  return new Intl.DateTimeFormat('tr-TR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}
