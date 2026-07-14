import { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock3,
  FolderKanban,
  Gauge,
  Pencil,
  Plus,
  RefreshCw,
  Target,
} from 'lucide-react';
import ActionLifecyclePanel from './ActionLifecyclePanel';
import MemoryLifecyclePanel from './MemoryLifecyclePanel';
import RepoIntelligencePanel from './RepoIntelligencePanel';
import {
  buildProjectStateProposal,
  EMPTY_PROJECT_STATE_PROPOSAL,
  PROJECT_STATE_FIELD_LABELS,
  projectStateFreshnessLabel,
  projectStateFreshnessTone,
} from '../lib/projectState';

export function DailyCommandStrip({ snapshot, insight, operatorToday, activeProject, onNavigate }) {
  const focus = firstText(operatorToday?.focus_items)
    || snapshot?.focus?.today_focus
    || insight?.primary_focus
    || activeProject?.current_focus
    || activeProject?.name
    || 'Bugünkü odak henüz belirlenmedi.';
  const risk = snapshot?.focus?.top_risk
    || insight?.top_risk
    || firstText(operatorToday?.blockers)
    || 'Kritik risk sinyali yok.';
  const next = snapshot?.focus?.next_step
    || insight?.next_best_step
    || firstText(operatorToday?.recommended_sequence)
    || firstText(activeProject?.next_actions)
    || 'Sıradaki hamle henüz belirlenmedi.';
  const pending = snapshot?.pending || {};
  const pendingCount = numberValue(pending.memory)
    + numberValue(pending.approvals)
    + numberValue(pending.patch_proposals);
  const pendingView = numberValue(pending.approvals) || numberValue(pending.patch_proposals)
    ? 'actions'
    : numberValue(pending.memory)
      ? 'memory'
      : 'system';

  const signals = [
    { id: 'focus', label: 'Bugünkü odak', value: focus, icon: Target, view: inferWorkspaceView(focus, 'projects') },
    { id: 'risk', label: 'En büyük risk', value: risk, icon: AlertTriangle, tone: 'risk', view: inferWorkspaceView(risk, 'system') },
    { id: 'next', label: 'Tek sonraki hamle', value: next, icon: ArrowRight, view: inferWorkspaceView(next, 'projects') },
    {
      id: 'pending',
      label: 'Bekleyen karar',
      value: pendingCount
        ? `${numberValue(pending.memory)} hafıza, ${numberValue(pending.approvals)} onay, ${numberValue(pending.patch_proposals)} yama teklifi`
        : 'Bekleyen kritik karar yok.',
      icon: Clock3,
      view: pendingView,
    },
  ];

  return (
    <section className="command-strip" aria-label="Günlük operator özeti">
      {signals.map(({ id, label, value, icon: Icon, tone, view }) => (
        <button
          key={id}
          type="button"
          className={`command-signal ${tone ? `is-${tone}` : ''}`}
          onClick={() => onNavigate?.(view)}
          title={cleanText(value)}
        >
          <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
          <span>
            <small>{label}</small>
            <strong>{cleanText(value)}</strong>
          </span>
        </button>
      ))}
    </section>
  );
}

export function ProjectWorkspace({
  projects,
  projectCockpit,
  selectedProjectId,
  canonicalProjectState,
  onSelectProject,
  onCreateProject,
  onCreateStateProposal,
}) {
  const cockpitProjects = Array.isArray(projectCockpit?.projects) ? projectCockpit.projects : [];
  const mergedProjects = useMemo(
    () => mergeProjectSources(projects, cockpitProjects),
    [projects, cockpitProjects]
  );
  const canonicalActiveId = projectCockpit?.active_project?.id || projectCockpit?.active_project_id || '';
  const selected = mergedProjects.find((item) => item.id === selectedProjectId)
    || mergedProjects.find((item) => item.id === canonicalActiveId)
    || mergedProjects[0]
    || null;

  return (
    <WorkspacePage
      eyebrow="Proje Zemini"
      title="Projeler"
      summary="Amaç, mevcut faz, risk ve sıradaki hamle tek zeminde."
      action={(
        <button type="button" className="icon-text-button" onClick={onCreateProject}>
          <Plus size={17} aria-hidden="true" />
          <span>Yeni proje</span>
        </button>
      )}
    >
      <div className="project-layout">
        <section className="project-list" aria-label="Projeler">
          <div className="section-line">
            <span>{mergedProjects.length} proje</span>
            <small>{projectCockpit?.read_only === true ? 'Ana proje zemini salt okunur · değişiklikler teklif edilir' : 'güncel kayıtlar'}</small>
          </div>
          {mergedProjects.length ? mergedProjects.map((project) => (
            <button
              type="button"
              key={project.id}
              className={`project-row ${project.id === selected?.id ? 'is-active' : ''}`}
              onClick={() => onSelectProject?.(project.id)}
            >
              <span className="project-row-mark" aria-hidden="true" />
              <span className="project-row-copy">
                <strong>{project.name || 'Adsız proje'}</strong>
                <small>{cleanText(project.current_focus || project.summary || project.goal || 'Odak tanımlanmadı.')}</small>
              </span>
              <span className="status-word">{statusLabel(project.status)}</span>
            </button>
          )) : (
            <EmptyState title="Henüz proje yok" text="İlk çalışma zeminini oluşturduğunda AYEX-IA odağını buraya bağlar." />
          )}
        </section>

        <ProjectDetail
          project={selected}
          cockpit={projectCockpit}
          canonicalState={canonicalProjectState}
          onCreateProposal={onCreateStateProposal}
        />
      </div>
    </WorkspacePage>
  );
}

export function MemoryWorkspace({ memoryReview, memoryRecords, operatorStatus, commandState, onCommand }) {
  return (
    <WorkspacePage
      eyebrow="Kontrollü Hafıza"
      title="Hafıza"
      summary="Kalıcı bilgi yalnızca açık inceleme ve onay zinciriyle ilerler."
    >
      <div className="workspace-narrow">
        <MemoryLifecyclePanel
          memoryReview={memoryReview}
          memoryRecords={memoryRecords}
          operatorPending={operatorStatus?.memory_review_pending_count}
          commandState={commandState}
          onCommand={onCommand}
        />
      </div>
    </WorkspacePage>
  );
}

export function ActionWorkspace({
  api,
  actionReview,
  actionProposals,
  selectedSessionId,
  onRefresh,
}) {
  const patchCount = numberValue(actionReview?.patch_proposals_count);
  const actionCount = numberValue(actionProposals?.total ?? actionReview?.low_risk_proposals_count);
  const patchProposals = safeItems(actionReview?.patch_proposals);
  const recentAuditEvents = safeItems(actionReview?.recent_audit_events);

  return (
    <WorkspacePage
      eyebrow="Güven Kapısı"
      title="Aksiyonlar"
      summary="Yama teklifleri ile çalıştırılabilir düşük riskli aksiyonlar birbirinden ayrıdır."
    >
      <div className="metric-band" aria-label="Aksiyon özeti">
        <Metric label="Yama teklifi" value={patchCount} detail="Kod içeriği gösterilmez" />
        <Metric label="Aksiyon teklifi" value={actionCount} detail="Düşük riskli işlem" />
        <Metric label="Bekleyen onay" value={actionReview?.approvals_count} detail="Açık karar gerekir" />
        <Metric label="Denetim olayı" value={actionReview?.audit_events_count} detail="Güvenli kayıt" />
      </div>
      <div className="workspace-narrow">
        <SafeReviewSection
          title="Yama teklifleri"
          description="Yalnızca güvenli özetler gösterilir; kod farkı ve yama içeriği kapalıdır."
          items={patchProposals}
          emptyText="Bekleyen yama teklifi yok."
        />
        <SafeReviewSection
          title="Son denetim olayları"
          description="Son beş güvenli denetim özeti."
          items={recentAuditEvents}
          emptyText="Henüz denetim olayı yok."
        />
        <ActionLifecyclePanel
          api={api}
          proposals={actionProposals}
          selectedSessionId={selectedSessionId}
          onRefresh={onRefresh}
        />
      </div>
    </WorkspacePage>
  );
}

export function SystemWorkspace({
  api,
  status,
  snapshot,
  operatorStatus,
  insight,
  freshness,
  surfaceState,
  onRefresh,
}) {
  const cards = Array.isArray(insight?.insight_cards) ? insight.insight_cards.slice(0, 3) : [];
  const health = snapshot?.health || {};
  const repo = snapshot?.repo || {};
  const usesCompatibility = surfaceState?.truthSource === 'compatibility';
  const freshnessWarning = freshness?.warning
    || (usesCompatibility ? 'Birleşik sistem özeti okunamadı; geçici uyumluluk görünümü kullanılıyor.' : '');
  const freshnessAttention = Boolean(freshnessWarning || surfaceState?.truthSource === 'unavailable');
  const truthSourceLabel = {
    snapshot: 'Birleşik snapshot',
    compatibility: 'Uyumluluk görünümü',
    unavailable: 'Kaynak bekleniyor',
  }[surfaceState?.truthSource] || 'Kaynak bekleniyor';

  return (
    <WorkspacePage
      eyebrow="Sistem Kontrolü"
      title="Sistem"
      summary="Sağlık, çalışma alanı ve repo farkındalığı için teknik kontrol yüzeyi."
      action={(
        <button type="button" className="icon-button" onClick={onRefresh} title="Sinyalleri yenile" aria-label="Sinyalleri yenile">
          <RefreshCw size={17} aria-hidden="true" />
        </button>
      )}
    >
      <section className="system-verdict">
        <div className={`health-emblem risk-${riskClass(health.risk_level || operatorStatus?.risk_level)}`}>
          <Gauge size={24} strokeWidth={1.7} aria-hidden="true" />
        </div>
        <div>
          <small>Sistem hükmü</small>
          <h3>{cleanText(health.label || operatorStatus?.health_label || 'Durum hesaplanıyor')}</h3>
          <p>{cleanText(health.reason || operatorStatus?.health_reason || 'Sistem sinyalleri yükleniyor.')}</p>
        </div>
        <span className={`health-state ${status?.ready ? 'is-ready' : ''}`}>
          {status?.ready ? <CheckCircle2 size={15} aria-hidden="true" /> : <Clock3 size={15} aria-hidden="true" />}
          {status?.ready ? 'Hazır' : 'Bağlanıyor'}
        </span>
      </section>

      <div className="metric-band system-metrics" aria-label="Sistem metrikleri">
        <Metric label="Dal" value={repo.branch || operatorStatus?.branch || '-'} detail="Git çalışma dalı" textValue />
        <Metric label="Değişen kayıt" value={repo.changed_entries ?? operatorStatus?.changed_entries} detail="Worktree özeti" />
        <Metric label="Model" value={status?.model || '-'} detail={status?.source || 'yanıt kaynağı'} textValue />
        <Metric label="Gecikme" value={formatLatency(status?.latency)} detail="Son yanıt" textValue />
      </div>

      <section className={`freshness-panel ${freshnessAttention ? 'is-attention' : ''}`} aria-label="Snapshot güncelliği">
        <div className="section-line">
          <span>Veri güncelliği</span>
          <small>{truthSourceLabel}</small>
        </div>
        <div className="freshness-grid">
          <FreshnessItem
            label="Son üretim"
            value={freshness?.generatedLabel || 'Bilinmiyor'}
            detail="Güvenli operator özeti"
          />
          <FreshnessItem
            label="Proje zemini"
            value={freshness?.projectStateLabel || 'Bilinmiyor'}
            detail={freshness?.projectUpdatedAt ? `Son güncelleme: ${freshness.projectUpdatedLabel}` : 'Güncelleme zamanı yok'}
            tone={freshness?.projectState === 'stale' ? 'warning' : freshness?.projectState}
          />
          <FreshnessItem
            label="Kaynak durumu"
            value={!freshness ? 'Bilinmiyor' : freshness.degradedCount ? `${freshness.degradedCount} kaynak eksik` : 'Kaynaklar hazır'}
            detail={!freshness ? 'Snapshot güncelliği alınamadı' : freshness.degradedSources.length ? freshness.degradedSources.join(', ') : 'Eksik güvenli kaynak yok'}
            tone={!freshness ? 'unknown' : freshness.degradedCount ? 'warning' : 'fresh'}
          />
        </div>
        {freshnessWarning ? <p className="freshness-warning">{freshnessWarning}</p> : null}
      </section>

      {surfaceState?.partial ? (
        <div className="inline-notice is-warning">Bazı sinyaller yenilenemedi; mevcut güvenli özet korunuyor.</div>
      ) : null}

      {cards.length ? (
        <section className="insight-list" aria-label="AYEX içgörüleri">
          <div className="section-line"><span>AYEX içgörüleri</span><small>{cards.length} öncelikli sinyal</small></div>
          {cards.map((card, index) => (
            <article key={card.id || `${card.title}-${index}`} className="insight-row">
              <span className={`severity-dot risk-${riskClass(card.severity)}`} aria-hidden="true" />
              <div>
                <strong>{card.title || 'İçgörü'}</strong>
                <p>{cleanText(card.summary || card.why_it_matters || 'Özet yok.')}</p>
                {card.suggested_direction ? <small>{cleanText(card.suggested_direction)}</small> : null}
              </div>
            </article>
          ))}
        </section>
      ) : null}

      <details className="repo-section rounded-lg border border-[var(--line)] bg-[var(--surface)]">
        <summary className="flex cursor-pointer items-center justify-between gap-3 px-4 py-3 text-xs font-semibold text-[var(--text)]">
          <span>Repo zekâsı</span>
          <small className="font-normal text-[var(--muted)]">Özel içerik gösterilmez</small>
        </summary>
        <div className="border-t border-[var(--line)] p-3">
          <RepoIntelligencePanel api={api} />
        </div>
      </details>
    </WorkspacePage>
  );
}

function WorkspacePage({ eyebrow, title, summary, action, children }) {
  return (
    <div className="workspace-page">
      <header className="workspace-heading">
        <div>
          <span>{eyebrow}</span>
          <h2>{title}</h2>
          <p>{summary}</p>
        </div>
        {action}
      </header>
      <div className="workspace-scroll">{children}</div>
    </div>
  );
}

function FreshnessItem({ label, value, detail, tone = 'unknown' }) {
  return (
    <article className={`freshness-item is-${tone}`}>
      <small>{label}</small>
      <strong>{value}</strong>
      <span>{detail}</span>
    </article>
  );
}

function ProjectDetail({ project, cockpit, canonicalState, onCreateProposal }) {
  const [proposing, setProposing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [draft, setDraft] = useState(EMPTY_PROJECT_STATE_PROPOSAL);

  useEffect(() => {
    setDraft(EMPTY_PROJECT_STATE_PROPOSAL);
    setProposing(false);
    setError('');
    setNotice('');
  }, [project?.id]);

  if (!project) {
    return <section className="project-detail"><EmptyState title="Proje seçilmedi" text="Durum zeminini görmek için bir proje seç." /></section>;
  }

  async function submitProposal() {
    if (!onCreateProposal || saving) return;
    const proposal = buildProjectStateProposal(draft);
    if (!proposal.payload) {
      setError(proposal.error);
      setNotice('');
      return;
    }
    const labels = proposal.changedFields.map((field) => PROJECT_STATE_FIELD_LABELS[field]).join(', ');
    if (!window.confirm(`${labels} için bir değişiklik teklifi oluşturulsun mu? Ana proje zemini hemen değişmeyecek.`)) return;

    setSaving(true);
    setError('');
    setNotice('');
    try {
      const response = await onCreateProposal(project.id, proposal.payload);
      if (response?.proposal_only !== true) throw new Error('proposal contract mismatch');
      setDraft(EMPTY_PROJECT_STATE_PROPOSAL);
      setProposing(false);
      setNotice(`Teklif inceleme kuyruğuna alındı. Ana kayıt değişmedi. ${proposal.changedFields.length} alan önerildi.`);
    } catch {
      setError('Değişiklik teklifi oluşturulamadı. Ana proje zemini değiştirilmedi.');
    } finally {
      setSaving(false);
    }
  }

  const stateMatchesProject = canonicalState?.projectId === project.id;
  const state = stateMatchesProject ? canonicalState?.data : null;
  const stateLoading = stateMatchesProject && canonicalState?.loading;
  const stateError = stateMatchesProject ? canonicalState?.error : '';
  const summary = state?.purpose || project.summary || cockpit?.project_summary || project.goal || 'Proje özeti henüz oluşturulmadı.';
  return (
    <section className="project-detail" aria-label={`${project.name} proje durumu`}>
      <div className="project-detail-head">
        <div>
          <span className="status-word">{statusLabel(state?.status || project.status)}</span>
          <h3>{state?.projectName || project.name || 'Adsız proje'}</h3>
          <p>{cleanText(summary)}</p>
        </div>
        <button
          type="button"
          className="icon-button"
          disabled={!state || stateLoading}
          onClick={() => {
            setProposing((value) => !value);
            setError('');
            setNotice('');
          }}
          title="Proje zemini için değişiklik öner"
          aria-label="Proje zemini için değişiklik öner"
        >
          <Pencil size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="project-counts">
        <Metric label="Açık döngü" value={state ? state.openLoops.length : project.open_loops_count} />
        <Metric label="Karar" value={state ? state.decisions.length : project.decisions_count} />
        <Metric label="Risk" value={state ? state.risks.length : project.risks_count ?? listLength(project.blocked_by)} />
        <Metric label="Sıradaki aksiyon" value={state ? state.nextActions.length : project.next_actions_count ?? listLength(project.next_actions)} />
      </div>

      {stateLoading ? <div className="inline-notice">Ana proje zemini yükleniyor.</div> : null}
      {stateError ? <div className="inline-notice is-warning">{stateError}</div> : null}
      {notice ? <div className="inline-notice is-success" role="status">{notice}</div> : null}

      {state ? (
        <>
          <div className="project-state-meta" aria-label="Proje zemini güncelliği">
            <FreshnessItem
              label="Güncellik"
              value={projectStateFreshnessLabel(state.freshness)}
              detail={`Ana kayıt v${state.version}`}
              tone={projectStateFreshnessTone(state.freshness)}
            />
            <FreshnessItem
              label="Son gözden geçirme"
              value={formatProjectStateDate(state.lastReviewedAt)}
              detail={state.updatedAt ? `Kayıt: ${formatProjectStateDate(state.updatedAt)}` : 'Kayıt zamanı yok'}
              tone={state.lastReviewedAt ? 'fresh' : 'unknown'}
            />
          </div>
          <div className="project-state-lines">
            <StateLine icon={Target} label="Amaç" value={state.purpose} />
            <StateLine icon={Gauge} label="Mevcut faz" value={state.currentPhase} />
            <StateLine icon={Target} label="Mevcut odak" value={state.currentFocus} />
            <StateLine icon={Clock3} label="Açık döngüler" values={state.openLoops} />
            <StateLine icon={CheckCircle2} label="Kararlar" values={state.decisions} />
            <StateLine icon={AlertTriangle} label="Riskler" values={state.risks} risk />
            <StateLine icon={ArrowRight} label="Sıradaki aksiyonlar" values={state.nextActions} />
          </div>
        </>
      ) : !stateLoading ? (
        <div className="project-state-lines">
          <StateLine icon={Target} label="Amaç" value={project.goal || summary} />
          <StateLine icon={Target} label="Mevcut odak" value={project.current_focus || project.goal} />
          <StateLine icon={ArrowRight} label="Sıradaki aksiyonlar" values={project.next_actions} />
          <StateLine icon={AlertTriangle} label="Riskler ve blokajlar" values={project.blocked_by} value={project.redacted_note} risk />
        </div>
      ) : null}

      {proposing && state ? (
        <ProjectStateProposalForm
          draft={draft}
          saving={saving}
          error={error}
          onChange={setDraft}
          onCancel={() => {
            setDraft(EMPTY_PROJECT_STATE_PROPOSAL);
            setProposing(false);
            setError('');
          }}
          onSubmit={submitProposal}
        />
      ) : null}
    </section>
  );
}

function ProjectStateProposalForm({ draft, saving, error, onChange, onCancel, onSubmit }) {
  return (
    <section className="project-proposal" aria-label="Proje zemini değişiklik teklifi">
      <div className="project-proposal-head">
        <div>
          <small>İnceleme teklifi</small>
          <strong>Değişiklik önerisi</strong>
          <p>Yalnızca değiştirmek istediğin alanları doldur. Bu teklif ana proje zeminini hemen değiştirmez.</p>
        </div>
      </div>
      <div className="project-editor">
        <Field label="Amaç" value={draft.purpose} maxLength={1000} onChange={(purpose) => onChange((current) => ({ ...current, purpose }))} />
        <Field label="Mevcut faz" value={draft.currentPhase} maxLength={240} rows={1} onChange={(currentPhase) => onChange((current) => ({ ...current, currentPhase }))} />
        <Field label="Mevcut odak" value={draft.currentFocus} maxLength={500} onChange={(currentFocus) => onChange((current) => ({ ...current, currentFocus }))} />
        <Field label="Açık döngüler · en fazla 10, her satıra bir madde" value={draft.openLoops} maxLength={5000} rows={3} onChange={(openLoops) => onChange((current) => ({ ...current, openLoops }))} />
        <Field label="Kararlar · en fazla 10, her satıra bir madde" value={draft.decisions} maxLength={5000} rows={3} onChange={(decisions) => onChange((current) => ({ ...current, decisions }))} />
        <Field label="Riskler · en fazla 10, her satıra bir madde" value={draft.risks} maxLength={5000} rows={3} onChange={(risks) => onChange((current) => ({ ...current, risks }))} />
        <Field label="Sıradaki aksiyonlar · en fazla 10, her satıra bir madde" value={draft.nextActions} maxLength={5000} rows={3} onChange={(nextActions) => onChange((current) => ({ ...current, nextActions }))} />
        <Field label="Teklif gerekçesi" value={draft.reason} maxLength={500} onChange={(reason) => onChange((current) => ({ ...current, reason }))} />
        {error ? <div className="inline-notice is-error" role="alert">{error}</div> : null}
        <div className="project-proposal-actions">
          <button type="button" className="secondary-button" disabled={saving} onClick={onCancel}>Vazgeç</button>
          <button type="button" className="primary-button" disabled={saving} onClick={onSubmit}>
            {saving ? 'Teklif oluşturuluyor' : 'İncelemeye gönder'}
          </button>
        </div>
      </div>
    </section>
  );
}

function Field({ label, value, onChange, rows = 2, maxLength }) {
  return (
    <label className="form-field">
      <span>{label}</span>
      <textarea rows={rows} maxLength={maxLength} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function StateLine({ icon: Icon, label, value, values, risk }) {
  const items = stringList(values).slice(0, 5);
  return (
    <div className={`state-line ${risk ? 'is-risk' : ''}`}>
      <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
      <span>
        <small>{label}</small>
        {items.length ? (
          <ul className="mt-1 grid gap-1 text-xs font-semibold leading-5 text-[var(--text)]">
            {items.map((item, index) => <li key={`${item}-${index}`}>• {cleanText(item)}</li>)}
          </ul>
        ) : <strong>{cleanText(value || 'Henüz tanımlanmadı.')}</strong>}
      </span>
    </div>
  );
}

function SafeReviewSection({ title, description, items, emptyText }) {
  return (
    <section className="mb-5" aria-label={title}>
      <div className="section-line">
        <span>{title}</span>
        <small>{items.length ? `${items.length} güvenli özet` : 'kayıt yok'}</small>
      </div>
      <p className="mb-2 mt-0 text-xs leading-5 text-[var(--muted)]">{description}</p>
      {items.length ? items.map((item, index) => (
        <article key={safeReviewKey(item, index)} className="border-t border-[var(--line)] px-1 py-3 last:border-b">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--muted)]">
            <span>{reviewStatusLabel(item.status)}</span>
            <span aria-hidden="true">·</span>
            <span className={`risk-${riskClass(item.risk_level)}`}>{reviewRiskLabel(item.risk_level)}</span>
            {item.created_at ? <><span aria-hidden="true">·</span><time dateTime={item.created_at}>{formatDate(item.created_at)}</time></> : null}
          </div>
          <p className="mb-0 mt-2 break-words text-sm leading-6 text-[var(--text)]">
            {cleanText(item.redacted_summary || 'Güvenli özet bulunmuyor.')}
          </p>
        </article>
      )) : <div className="inline-notice">{emptyText}</div>}
    </section>
  );
}

function Metric({ label, value, detail, textValue = false }) {
  const display = textValue ? String(value || '-') : numberValue(value);
  return (
    <div className="metric-item">
      <small>{label}</small>
      <strong className={textValue ? 'is-text' : ''}>{display}</strong>
      {detail ? <span>{detail}</span> : null}
    </div>
  );
}

function EmptyState({ title, text }) {
  return (
    <div className="empty-state">
      <FolderKanban size={22} strokeWidth={1.6} aria-hidden="true" />
      <strong>{title}</strong>
      <p>{text}</p>
    </div>
  );
}

function mergeProjectSources(projects, cockpitProjects) {
  const map = new Map();
  (Array.isArray(projects) ? projects : []).forEach((item) => map.set(item.id, { ...item }));
  cockpitProjects.forEach((item) => map.set(item.id, { ...(map.get(item.id) || {}), ...item }));
  return [...map.values()].slice(0, 20);
}

function firstText(value) {
  return Array.isArray(value) && value.length ? String(value[0] || '').trim() : '';
}

function stringList(value) {
  return Array.isArray(value)
    ? value.map((item) => String(item || '').trim()).filter(Boolean)
    : [];
}

function safeItems(value) {
  return Array.isArray(value) ? value.slice(0, 5) : [];
}

function inferWorkspaceView(value, fallback) {
  const text = String(value || '').toLocaleLowerCase('tr-TR');
  if (/aksiyon|action|patch|onay|approval|proposal/.test(text)) return 'actions';
  if (/hafıza|memory/.test(text)) return 'memory';
  if (/repo|worktree|commit|sistem|system|git|dal\b/.test(text)) return 'system';
  if (/proje|project|faz|odak/.test(text)) return 'projects';
  return fallback;
}

function safeReviewKey(item, index) {
  return String(item?.id || `${item?.created_at || 'review'}-${index}`);
}

function reviewStatusLabel(value) {
  const status = String(value || '').toLowerCase().replace(/[\s-]+/g, '_');
  const labels = {
    proposed: 'teklif edildi',
    pending: 'inceleme bekliyor',
    pending_approval: 'onay bekliyor',
    approval_pending: 'onay hazır',
    approved: 'onaylandı',
    executed: 'uygulandı',
    applied: 'uygulandı',
    rejected: 'reddedildi',
    failed: 'başarısız',
    error: 'hata',
    ok: 'başarılı',
    undone: 'geri alındı',
  };
  return labels[status] || (status ? humanize(status) : 'durum bilinmiyor');
}

function reviewRiskLabel(value) {
  const risk = riskClass(value);
  if (risk === 'high') return 'yüksek risk';
  if (risk === 'warning') return 'dikkat';
  return 'düşük risk';
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'tarih bilinmiyor';
  return new Intl.DateTimeFormat('tr-TR', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

function formatProjectStateDate(value) {
  if (!value) return 'Henüz gözden geçirilmedi';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Tarih bilinmiyor';
  return new Intl.DateTimeFormat('tr-TR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

function listLength(value) {
  return Array.isArray(value) ? value.length : 0;
}

function numberValue(value) {
  const number = Number(value ?? 0);
  return Number.isFinite(number) ? number : 0;
}

function cleanText(value) {
  return String(value || '')
    .replace(/proposed patch proposal/gi, 'yama teklifi')
    .replace(
      /verify stale memory suppression with an injected test case if needed/gi,
      'Gerekirse hazırlanmış bir test vakasıyla eski hafıza etkisinin bastırıldığını doğrula'
    )
    .replace(
      /continue improving answer specificity with richer project-state details/gi,
      'Daha zengin proje zemini ayrıntılarıyla cevapların somutluğunu geliştirmeyi sürdür'
    )
    .replace(
      /prepare next phase:\s*tool\/action boundary or UI planning/gi,
      'Sıradaki fazı hazırla: araç ve aksiyon güvenlik sınırı veya arayüz planlaması'
    )
    .replace(
      /project-state still requires explicit update after each checkpoint/gi,
      'Proje zemini her kontrol noktasından sonra açıkça güncellenmeli'
    )
    .replace(
      /Memory Relevance v0\.2 is rule-based and may miss new contamination phrases/gi,
      'Hafıza Uygunluğu v0.2 kural tabanlıdır ve yeni kirletici ifadeleri kaçırabilir'
    )
    .replace(/Action Review/gi, 'Aksiyon incelemesi')
    .replace(/changed entr(?:y|ies)/gi, 'değişen kayıt')
    .replace(/repo hygiene/gi, 'repo düzeni')
    .replace(/apply patch/gi, 'patch uygula')
    .replace(/apply approval/gi, 'uygulama onayı')
    .replace(/apply onay/gi, 'uygulama onayı')
    .replace(/\bproposed\b/gi, 'teklif edildi')
    .replace(/find_replace/gi, 'bul ve değiştir')
    .replace(/operation=/gi, 'işlem=')
    .replace(/(\d+)\s+files?\b/gi, '$1 dosya')
    .replace(/Memory Relevance/gi, 'Hafıza Uygunluğu')
    .replace(/live verification/gi, 'canlı doğrulama')
    .replace(/ranking\/filtering sanitizer/gi, 'sıralama ve filtre temizliği')
    .replace(/project-state freshness/gi, 'proje zemini güncelliği')
    .replace(/project state/gi, 'proje zemini')
    .replace(/stabilization/gi, 'kararlılık')
    .replace(/rule-based and may miss new contamination phrases/gi, 'kural tabanlıdır ve yeni kirletici ifadeleri kaçırabilir')
    .replace(/validation/gi, 'doğrulaması')
    .replace(/checkpoint/gi, 'kontrol noktası')
    .replace(/^document\b/gi, 'belgele')
    .replace(/Memory review/gi, 'Hafıza incelemesi')
    .replace(/Action safety/gi, 'Aksiyon güvenliği')
    .replace(/\bmemory\b/gi, 'hafıza')
    .replace(/\bapproval\b/gi, 'onay')
    .replace(/\bpending\b/gi, 'inceleme bekliyor')
    .replace(/\bexecution\b/gi, 'çalıştırma')
    .replace(/Adaylari/gi, 'Adayları')
    .replace(/sayi/gi, 'sayı')
    .replace(/yazimi/gi, 'yazımı')
    .replace(/kalsin/gi, 'kalsın')
    .replace(/gorunuyor/gi, 'görünüyor')
    .replace(/Ozetleri/gi, 'Özetleri')
    .replace(/butonlarini/gi, 'butonlarını')
    .replace(/ayri/gi, 'ayrı')
    .replace(/birak/gi, 'bırak')
    .replace(/odagi/gi, 'odağı')
    .replace(/acik dongu/gi, 'açık döngü')
    .replace(/siradaki/gi, 'sıradaki')
    .replace(/kayitli/gi, 'kayıtlı')
    .replace(/guncel degil/gi, 'güncel değil')
    .replace(/sayaclarini/gi, 'sayaçlarını')
    .replace(/roadmap/gi, 'yol haritası')
    .replace(/once/gi, 'önce')
    .replace(/patch proposals/gi, 'patch teklifleri')
    .replace(/patch proposal/gi, 'patch teklifi')
    .replace(/\bapply\b/gi, 'uygulama')
    .replace(/\bpatch\b/gi, 'yama')
    .replace(/memory candidates/gi, 'hafıza adayları')
    .replace(/memory candidate/gi, 'hafıza adayı')
    .replace(/read-only/gi, 'salt okunur')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function statusLabel(value) {
  const status = String(value || 'active').toLowerCase().replaceAll('_', ' ');
  const labels = {
    active: 'aktif',
    completed: 'tamamlandı',
    archived: 'arşivde',
    paused: 'beklemede',
    planned: 'planlandı',
  };
  return labels[status] || status;
}

function humanize(value) {
  return String(value || '').replaceAll('_', ' ').trim();
}

function riskClass(value) {
  const risk = String(value || '').toLowerCase();
  if (risk.includes('high') || risk.includes('critical') || risk.includes('yüksek')) return 'high';
  if (risk.includes('warn') || risk.includes('medium') || risk.includes('dikkat')) return 'warning';
  return 'low';
}

function formatLatency(value) {
  const number = Number(value);
  return Number.isFinite(number) && number > 0 ? `${Math.round(number)} ms` : '-';
}
