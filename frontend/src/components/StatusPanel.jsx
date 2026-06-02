import { motion } from 'framer-motion';

function Dot({ active, color }) {
  return (
    <motion.span
      className="inline-block h-2.5 w-2.5 rounded-full"
      style={{ backgroundColor: color, boxShadow: `0 0 14px ${color}` }}
      animate={{ opacity: active ? [0.4, 1, 0.4] : 0.35 }}
      transition={{ duration: 1.8, repeat: Infinity }}
    />
  );
}

export default function StatusPanel({
  status,
  intelBrief,
  insight,
  profile,
  selfOverview,
  personalDomains,
  voiceStatus,
  publicInsightPreview,
  selfRepoMap,
  selfSystemUnderstanding,
  selfImprovementPlan,
  selfReaderSummaries,
  selfArchitectReview,
  selfEditProposals,
  selfVerifiedApplyLoop,
  selfLearningCandidates,
  selfNextFivePhases,
  selfProposalPreview,
  operatorStatus,
  memoryReview,
  actionReview,
  projectCockpit,
  insightOverview,
  operatorToday,
  projects,
  grants,
  selectedProjectId,
  onMemoryReviewDecision,
  onActionApprovalReject,
  onLogout
}) {
  const { model = '-', latency = '-', mode = '-', source = '-', ready = false } = status;
  const decisionHistory = Array.isArray(intelBrief?.decision_history)
    ? intelBrief.decision_history
    : Array.isArray(selfOverview?.recent_decisions)
      ? selfOverview.recent_decisions
      : [];
  const selectedProject = Array.isArray(projects)
    ? projects.find((item) => item.id === selectedProjectId) || projects[0]
    : null;
  const directGrants = Array.isArray(grants) ? grants.filter((row) => !row.requires_approval) : [];
  const approvalGrants = Array.isArray(grants) ? grants.filter((row) => row.requires_approval) : [];
  const operator = operatorStatus || {};
  const review = memoryReview || {};
  const actionsReview = actionReview || {};
  const cockpitProjects = projectCockpit || {};
  const overview = insightOverview || {};

  return (
    <motion.aside
      className="glass-card h-full w-full p-5 md:p-6"
      initial={{ x: 20, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ delay: 0.15 }}
    >
      <div className="mb-6 flex items-center justify-between">
        <div>
          <div className="section-kicker">Operator</div>
          <h3 className="panel-title mt-2 text-2xl text-[var(--text)]">Durum</h3>
        </div>
        <button
          onClick={onLogout}
          className="rounded-xl border border-[var(--line)] px-3 py-2 text-[10px] tracking-[0.14em] text-[var(--muted)] transition-colors hover:border-[var(--line-strong)]"
        >
          CIKIS
        </button>
      </div>

      <div className="space-y-3">
        <StatusItem label="Model" value={model} />
        <StatusItem label="Latency" value={latency === '-' ? '-' : `${latency} ms`} />
        <StatusItem label="Response" value={mode} />
        <StatusItem label="Source" value={source} />
      </div>

      <section className="mt-8 rounded-[24px] border border-[var(--line)] bg-black/15 p-4">
        <div className="mb-2 text-[11px] tracking-[0.18em] text-[var(--muted)]">SERVIS</div>
        <div className="flex items-center gap-2 text-sm text-[var(--text)]">
          <Dot active={ready} color={ready ? '#b48a61' : '#6c736f'} />
          {ready ? 'Hazir' : 'Baslatiliyor'}
        </div>
        <p className="mt-3 text-sm leading-6 text-[var(--muted)]">
          Bu panel artik feed urunu degil. Profil, proje, karar ve action omurgasinin durumunu tasir.
        </p>
      </section>

      <Panel title="AYEX INSIGHT">
        <EndpointState loaded={Boolean(insightOverview)} ok={overview.ok} readOnly={overview.read_only} />
        <TodayLoopPanel operatorToday={operatorToday} />
        <InsightOverviewPanel insightOverview={overview} />
      </Panel>

      <Panel title="OPERATOR COCKPIT">
        <EndpointState loaded={Boolean(operatorStatus)} ok={operator.ok} readOnly={operator.read_only} />
        <OperatorMeaningCard operator={operator} />
        <MetricGrid
          items={[
            ['Branch', operator.branch || '-'],
            ['Changed entries', operator.changed_entries ?? '-'],
            ['Backend files', operator.backend_files ?? '-'],
            ['Frontend files', operator.frontend_files ?? '-'],
            ['Docs count', operator.docs_count ?? '-'],
            ['Test count', operator.test_count ?? '-'],
            ['Memory pending', operator.memory_review_pending_count ?? '-'],
            ['Approvals', operator.action_approval_count ?? '-'],
            ['Patch proposals', operator.patch_proposal_count ?? '-'],
            ['Health', operator.system_health_verdict || 'unknown'],
          ]}
        />
        <div className="mt-3 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--muted)]">
          Memory Review: {review.total_pending ?? operator.memory_review_pending_count ?? 0} pending candidate read-only gorunumde.
        </div>
        <div className="mt-2 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--muted)]">
          Action Review: {actionsReview.approvals_count ?? operator.action_approval_count ?? 0} approval, {actionsReview.patch_proposals_count ?? operator.patch_proposal_count ?? 0} patch proposal izleniyor.
        </div>
        <div className="mt-2 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--muted)]">
          Project Cockpit: {cockpitProjects.total_projects ?? projects?.length ?? 0} proje read-only gorunumde.
        </div>
        <ReasonList
          title="Action state"
          items={[
            `Audit events: ${operator.action_audit_count ?? '-'}`,
            `Patch apply events: ${operator.patch_apply_event_count ?? '-'}`,
            `Patch recovery events: ${operator.patch_recovery_event_count ?? '-'}`,
            `AYEX metadata files: ${operator.ayex_metadata_count ?? '-'}`,
          ]}
        />
      </Panel>

      <Panel title="PROJECT COCKPIT">
        <ProjectCockpitPanel projectCockpit={projectCockpit} fallbackProjects={projects} />
      </Panel>

      <Panel title="MEMORY REVIEW">
        <MemoryReviewPanel
          memoryReview={memoryReview}
          operatorPending={operator.memory_review_pending_count}
          onDecision={onMemoryReviewDecision}
        />
      </Panel>

      <Panel title="ACTION REVIEW">
        <ActionReviewPanel actionReview={actionReview} operator={operator} onApprovalReject={onActionApprovalReject} />
      </Panel>

      <Panel title="PROFIL">
        <DecisionCard
          label={profile?.assistant_name || 'AYEX'}
          summary={`${profile?.name || 'Ahmet'} icin calisan private operator.`}
          reasons={[
            `Ton: ${profile?.communication_tone || 'net'}`,
            `Risk modu: ${profile?.risk_mode || 'balanced'}`,
            `Zaman ufku: ${profile?.time_horizon || 'medium'}`,
          ]}
        />
      </Panel>

      <Panel title="AKTIF PROJE">
        <DecisionCard
          label={selectedProject?.name || 'Proje yok'}
          summary={selectedProject?.current_focus || selectedProject?.goal || 'Aktif proje odagi henuz tanimlanmadi.'}
          reasons={[
            selectedProject?.next_actions?.[0] ? `Sonraki adim: ${selectedProject.next_actions[0]}` : '',
            selectedProject?.blocked_by?.[0] ? `Bloke: ${selectedProject.blocked_by[0]}` : '',
          ].filter(Boolean)}
        />
      </Panel>

      <Panel title="SELF MODEL">
        <DecisionCard
          label="Genel Durum"
          summary={selfOverview?.summary || 'Self overview henuz yok.'}
          reasons={[
            `${selfOverview?.counts?.projects || 0} proje`,
            `${selfOverview?.counts?.decision_history || 0} karar`,
            `${selfOverview?.counts?.action_audit || 0} action kaydi`,
            `${selfOverview?.stale_project_count || 0} stale proje`,
          ]}
        />
        <ReasonList
          title="Model rolleri"
          items={Object.entries(selfOverview?.model_roles || {}).map(([key, value]) => `${key}: ${value}`)}
        />
        <PersonalDomainsPanel personalDomains={personalDomains} />
      </Panel>

      <Panel title="SELF OBSERVATION">
        <SelfObservationPanel
          selfRepoMap={selfRepoMap}
          selfSystemUnderstanding={selfSystemUnderstanding}
          selfImprovementPlan={selfImprovementPlan}
          selfReaderSummaries={selfReaderSummaries}
          selfArchitectReview={selfArchitectReview}
          selfEditProposals={selfEditProposals}
          selfVerifiedApplyLoop={selfVerifiedApplyLoop}
          selfLearningCandidates={selfLearningCandidates}
          selfNextFivePhases={selfNextFivePhases}
          selfProposalPreview={selfProposalPreview}
        />
      </Panel>

      <Panel title="VOICE / PHYSICAL">
        <VoiceStatusPanel voiceStatus={voiceStatus} />
      </Panel>

      <Panel title="PUBLIC INSIGHT">
        <PublicInsightPreviewPanel publicInsightPreview={publicInsightPreview} />
      </Panel>

      <Panel title="SON KARARLAR">
        {decisionHistory.length ? (
          <div className="space-y-3">
            {decisionHistory.slice(0, 4).map((row, index) => (
              <DecisionHistoryRow key={`${row.message_id || row.session_id || 'row'}-${index}`} row={row} />
            ))}
          </div>
        ) : (
          <EmptyCard text="Karar gecmisi henuz birikmedi." />
        )}
      </Panel>

      <Panel title="YETKILER">
        <DecisionCard
          label="Direct"
          summary={`${directGrants.length} scope dogrudan kullanilabilir.`}
          reasons={directGrants.map((row) => row.scope).slice(0, 4)}
        />
        <DecisionCard
          label="Approval"
          summary={`${approvalGrants.length} scope onay gerektiriyor.`}
          reasons={approvalGrants.map((row) => row.scope).slice(0, 4)}
        />
      </Panel>

      <Panel title="YARDIMCI CONTEXT">
        <DecisionCard
          label="Makro"
          summary={intelBrief?.market_focus?.macro?.summary || 'Makro context yok.'}
          reasons={intelBrief?.market_focus?.macro?.reasons || []}
        />
        <DecisionCard
          label="World / Cyber"
          summary={intelBrief?.domain_focus?.world?.summary || intelBrief?.domain_focus?.cyber?.summary || 'Context yok.'}
          reasons={[
            intelBrief?.domain_focus?.world?.summary || '',
            intelBrief?.domain_focus?.cyber?.summary || '',
          ].filter(Boolean)}
        />
      </Panel>

      <Panel title="SON CEVAP IZLERI">
        <p className="text-sm leading-6 text-[var(--muted)]">
          {insight?.decision || insight?.briefing || 'Yeni bir cevap geldiginde neden bu yone gittigini burada goreceksin.'}
        </p>
        {insight?.memory?.length ? <ReasonList title="Hafiza" items={insight.memory} /> : null}
        {insight?.intel?.length ? <ReasonList title="Context" items={insight.intel} /> : null}
        {insight?.reasons?.length ? <ReasonList title="Gerekce" items={insight.reasons} /> : null}
        {insight?.risks?.length ? <ReasonList title="Risk" items={insight.risks} /> : null}
      </Panel>
    </motion.aside>
  );
}

function Panel({ title, children }) {
  return (
    <div className="mt-4 rounded-[24px] border border-[var(--line)] bg-[var(--panel-strong)]/70 p-4">
      <div className="mb-3 text-[11px] tracking-[0.18em] text-[var(--muted)]">{title}</div>
      {children}
    </div>
  );
}

function StatusItem({ label, value }) {
  return (
    <div className="rounded-[22px] border border-[var(--line)] bg-white/[0.03] px-3 py-3">
      <div className="text-[11px] uppercase tracking-[0.13em] text-[var(--muted)]">{label}</div>
      <div className="mt-1 break-words text-[15px] font-medium text-[var(--text)]">{value}</div>
    </div>
  );
}

function ReasonList({ title, items }) {
  if (!items?.length) return null;
  return (
    <div className="mt-4">
      <div className="mb-2 text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">{title}</div>
      <div className="space-y-2">
        {items.slice(0, 4).map((item, index) => (
          <div key={`${title}-${index}`} className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--text)]">
            {item}
          </div>
        ))}
      </div>
    </div>
  );
}

function MetricGrid({ items }) {
  const rows = Array.isArray(items) ? items : [];
  return (
    <div className="grid grid-cols-2 gap-2">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-2.5">
          <div className="truncate text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">{label}</div>
          <div className="mt-1 break-words text-sm font-semibold text-[var(--text)]">{String(value)}</div>
        </div>
      ))}
    </div>
  );
}

function OperatorMeaningCard({ operator }) {
  return (
    <div className="mb-4 space-y-3 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label="Sistem Durumu" value={operator.health_label || 'Bilinmiyor'} />
      <MeaningRow label="Neden Önemli?" value={operator.health_reason || 'Operator status henuz anlamlandirilamadi.'} />
      <MeaningRow label="Sıradaki Mantıklı Adım" value={operator.recommended_next_step || 'Once read-only status kaynaklarini dogrula.'} />
      <MeaningRow label="Bekleyenler" value={operator.pending_summary || 'Bekleyen operator kaydi bilinmiyor.'} />
    </div>
  );
}

function EndpointState({ loaded, ok, readOnly }) {
  const label = !loaded
    ? 'Endpoint bekleniyor'
    : ok === false
      ? 'Endpoint fail-soft'
      : 'Endpoint ok';
  const boundary = readOnly ? 'read-only' : loaded ? 'read-only bilgisi yok' : 'read-only dogrulamasi bekleniyor';
  return (
    <div className="mb-3 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-xs leading-5 text-[var(--muted)]">
      {label} · {boundary}
    </div>
  );
}

function InsightOverviewPanel({ insightOverview }) {
  const cards = Array.isArray(insightOverview?.insight_cards) ? insightOverview.insight_cards.slice(0, 5) : [];
  return (
    <div className="space-y-3">
      <DecisionCard
        label={insightOverview?.decision_label || 'Decision surface'}
        summary={insightOverview?.decision_reason || 'AYEX henuz bugunku karar yuzeyini hesaplamadi.'}
        reasons={[
          insightOverview?.today_focus ? `Bugunku odak: ${insightOverview.today_focus}` : '',
          insightOverview?.avoid_now ? `Simdilik kacin: ${insightOverview.avoid_now}` : '',
        ].filter(Boolean)}
      />
      <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
        <MeaningRow label="System state" value={insightOverview?.system_state || 'Insight henuz yuklenmedi.'} />
        <div className="mt-3">
          <MeaningRow label="Primary focus" value={insightOverview?.primary_focus || 'Aktif odak bilinmiyor.'} />
        </div>
        <div className="mt-3">
          <MeaningRow label="Top risk" value={insightOverview?.top_risk || 'Risk ozeti yok.'} />
        </div>
        <div className="mt-3">
          <MeaningRow label="Next best step" value={insightOverview?.next_best_step || 'Siradaki adim henuz hesaplanmadi.'} />
        </div>
        <div className="mt-3">
          <MeaningRow label="Pending attention" value={insightOverview?.pending_attention || 'Bekleyen dikkat kaydi yok.'} />
        </div>
      </div>
      {cards.length ? (
        <div className="space-y-2">
          {cards.map((card) => (
            <InsightCard key={card.id || card.title} card={card} />
          ))}
        </div>
      ) : (
        <EmptyCard text="Insight card henuz yok." />
      )}
    </div>
  );
}

function TodayLoopPanel({ operatorToday }) {
  if (!operatorToday) {
    return <EmptyCard text="Daily operator loop henuz yuklenmedi." />;
  }
  return (
    <div className="mb-3 space-y-3 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label={operatorToday.title || 'Daily operator loop'} value={operatorToday.summary || 'Bugunku operator ozeti yok.'} />
      <ReasonList title="Bugunku odak" items={operatorToday.focus_items || []} />
      <ReasonList title="Engeller" items={operatorToday.blockers || ['Gorunur engel yok.']} />
      <ReasonList title="Onerilen sira" items={operatorToday.recommended_sequence || []} />
    </div>
  );
}

function InsightCard({ card }) {
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{card.title || 'Insight'}</div>
          <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
            {card.type || 'system'} · {card.severity || 'info'}
          </div>
        </div>
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">{card.summary || 'Ozet yok.'}</div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">
        {card.why_it_matters || 'Neden onemli oldugu henuz belirtilmedi.'}
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">
        {card.suggested_direction || 'Yon onerisi yok.'}
      </div>
    </div>
  );
}

function MemoryReviewPanel({ memoryReview, operatorPending, onDecision }) {
  const items = Array.isArray(memoryReview?.items) ? memoryReview.items.slice(0, 5) : [];
  const pending = memoryReview?.total_pending ?? operatorPending ?? 0;
  const loaded = Boolean(memoryReview);
  const emptyText = !loaded
    ? 'Memory Review endpoint henuz yuklenmedi; cockpit sayisi varsa sadece operator ozeti kullaniliyor.'
    : pending > 0
      ? 'Pending count var ama guvenli item preview su an donmedi.'
      : 'Bekleyen memory adayi yok.';
  return (
    <div className="space-y-3">
      <EndpointState loaded={loaded} ok={memoryReview?.ok} readOnly={memoryReview?.read_only} />
      <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
        <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--accent-strong)]">Pending count</div>
        <div className="mt-2 text-2xl font-semibold text-[var(--text)]">{pending}</div>
        <div className="mt-1 text-sm leading-6 text-[var(--muted)]">
          Adaylar sadece okunur; evidence, ham mesaj metni ve apply/approve/reject aksiyonlari gosterilmez.
        </div>
      </div>
      {items.length ? (
        <div className="space-y-2">
          {items.map((item) => (
            <MemoryReviewItem key={item.id} item={item} onDecision={onDecision} />
          ))}
        </div>
      ) : (
        <EmptyCard text={emptyText} />
      )}
    </div>
  );
}

function MemoryReviewItem({ item, onDecision }) {
  const canDecide = item.status === 'pending_review' && typeof onDecision === 'function';
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">
            {item.suggested_memory_type || 'memory_candidate'}
          </div>
          <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
            {item.status || 'pending_review'} · {item.source_type || 'unknown'}
          </div>
        </div>
        <div className="shrink-0 rounded-full border border-[var(--line)] px-2 py-1 text-[11px] text-[var(--accent-strong)]">
          {item.confidence ?? '-'}
        </div>
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">
        {item.redacted_summary || 'Redacted summary yok.'}
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">
        {item.reason || 'review_required_candidate'}
      </div>
      {canDecide ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => onDecision(item.id, 'approve')}
            className="rounded-xl border border-[var(--line)] px-3 py-2 text-[10px] uppercase tracking-[0.14em] text-[var(--accent-strong)] transition-colors hover:border-[var(--line-strong)]"
          >
            Approve
          </button>
          <button
            type="button"
            onClick={() => onDecision(item.id, 'reject')}
            className="rounded-xl border border-[var(--line)] px-3 py-2 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)] transition-colors hover:border-[var(--line-strong)]"
          >
            Reject
          </button>
        </div>
      ) : null}
    </div>
  );
}

function ActionReviewPanel({ actionReview, operator, onApprovalReject }) {
  const approvals = Array.isArray(actionReview?.approvals) ? actionReview.approvals.slice(0, 5) : [];
  const proposals = Array.isArray(actionReview?.patch_proposals) ? actionReview.patch_proposals.slice(0, 5) : [];
  const audits = Array.isArray(actionReview?.recent_audit_events) ? actionReview.recent_audit_events.slice(0, 5) : [];
  return (
    <div className="space-y-3">
      <EndpointState loaded={Boolean(actionReview)} ok={actionReview?.ok} readOnly={actionReview?.read_only} />
      <MetricGrid
        items={[
          ['Approval count', actionReview?.approvals_count ?? operator?.action_approval_count ?? 0],
          ['Patch proposals', actionReview?.patch_proposals_count ?? operator?.patch_proposal_count ?? 0],
          ['Recent audit', actionReview?.audit_events_count ?? operator?.action_audit_count ?? 0],
          ['Patch apply', actionReview?.patch_apply_events_count ?? operator?.patch_apply_event_count ?? 0],
          ['Patch recovery', actionReview?.patch_recovery_events_count ?? operator?.patch_recovery_event_count ?? 0],
        ]}
      />
      <ReviewGroup
        title="Approvals"
        items={approvals}
        emptyText="Bekleyen veya yakin tarihli approval gorunmuyor."
        onApprovalReject={onApprovalReject}
      />
      <ReviewGroup title="Patch proposals" items={proposals} emptyText="Patch proposal gorunmuyor." />
      <ReviewGroup title="Recent audit" items={audits} emptyText="Action audit eventi gorunmuyor." />
    </div>
  );
}

function ReviewGroup({ title, items, emptyText, onApprovalReject }) {
  return (
    <div className="space-y-2">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">{title}</div>
      {items.length ? (
        items.map((item, index) => (
          <ActionReviewItem
            key={`${title}-${item.id || item.created_at || index}`}
            item={item}
            onApprovalReject={onApprovalReject}
          />
        ))
      ) : (
        <EmptyCard text={emptyText} />
      )}
    </div>
  );
}

function ActionReviewItem({ item, onApprovalReject }) {
  const title = item.action_type || item.suggested_memory_type || item.event_type || item.status || 'review_item';
  const status = item.status || 'unknown';
  const risk = item.risk_level || 'unknown';
  const summary = item.redacted_summary || 'Redacted summary yok.';
  const reason = item.reason || item.created_at || '';
  const files = Number.isFinite(item.files_count) ? `${item.files_count} file` : '';
  const canReject = status === 'pending' && item.id && typeof onApprovalReject === 'function';
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{title}</div>
          <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
            {[status, risk, files].filter(Boolean).join(' · ')}
          </div>
        </div>
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">{summary}</div>
      {reason ? <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{reason}</div> : null}
      {canReject ? (
        <button
          type="button"
          onClick={() => onApprovalReject(item.id)}
          className="mt-3 w-full rounded-xl border border-[var(--line)] px-3 py-2 text-[10px] uppercase tracking-[0.14em] text-[var(--muted)] transition-colors hover:border-[var(--line-strong)]"
        >
          Reject approval
        </button>
      ) : null}
    </div>
  );
}

function ProjectCockpitPanel({ projectCockpit, fallbackProjects }) {
  const projects = Array.isArray(projectCockpit?.projects)
    ? projectCockpit.projects.slice(0, 5)
    : (Array.isArray(fallbackProjects) ? fallbackProjects.slice(0, 5).map((item) => ({
        id: item.id,
        name: item.name,
        status: item.status,
        priority: item.priority,
        updated_at: item.updated_at,
        summary: 'Project cockpit endpoint yuklenene kadar ham proje notu gosterilmiyor.',
        open_loops_count: 0,
        decisions_count: 0,
        risks_count: Array.isArray(item.blocked_by) ? item.blocked_by.length : 0,
        next_actions_count: Array.isArray(item.next_actions) ? item.next_actions.length : 0,
        redacted_note: 'Ham proje notu gosterilmiyor.',
      })) : []);
  const active = projectCockpit?.active_project || projects[0];
  const signal = buildProjectSignal(active, projectCockpit);
  return (
    <div className="space-y-3">
      <EndpointState loaded={Boolean(projectCockpit)} ok={projectCockpit?.ok} readOnly={projectCockpit?.read_only} />
      <MetricGrid
        items={[
          ['Total projects', projectCockpit?.total_projects ?? projects.length],
          ['Active project', active?.name || projects[0]?.name || '-'],
          ['Risk level', projectCockpit?.risk_level || 'unknown'],
        ]}
      />
      <DecisionCard
        label="Project summary"
        summary={projectCockpit?.project_summary || 'Project cockpit henuz yuklenmedi.'}
        reasons={[
          projectCockpit?.recommended_next_step ? `Sonraki adim: ${projectCockpit.recommended_next_step}` : '',
          active?.status ? `Aktif durum: ${active.status}` : '',
        ].filter(Boolean)}
      />
      <DecisionCard
        label="Operational signal"
        summary={signal.summary}
        reasons={signal.reasons}
      />
      {projects.length ? (
        <div className="space-y-2">
          {projects.map((project) => (
            <ProjectCockpitItem key={project.id || project.name} project={project} />
          ))}
        </div>
      ) : (
        <EmptyCard text="Gorunur proje kaydi yok." />
      )}
    </div>
  );
}

function buildProjectSignal(active, projectCockpit) {
  if (!active) {
    return {
      summary: 'Aktif proje gorunmuyor; next action, open loop ve risk sinyali hesaplanamadi.',
      reasons: ['Once project cockpit kaynagini ve aktif proje secimini dogrula.'],
    };
  }
  const openLoops = Number(active.open_loops_count || 0);
  const decisions = Number(active.decisions_count || 0);
  const risks = Number(active.risks_count || 0);
  const nextActions = Number(active.next_actions_count || 0);
  const summary = openLoops > 0
    ? `${active.name || 'Aktif proje'} icin ${openLoops} open loop gorunuyor; karar/sonraki adim netligi gerekiyor.`
    : nextActions === 0
      ? `${active.name || 'Aktif proje'} icin gorunur next action zayif.`
      : risks > 0
        ? `${active.name || 'Aktif proje'} icin risk sinyali var; next action korunmali.`
        : `${active.name || 'Aktif proje'} icin cockpit basinci dusuk; stabilize edip ilerlenebilir.`;
  return {
    summary,
    reasons: [
      `Open loops: ${openLoops}`,
      `Next actions: ${nextActions}`,
      `Risks: ${risks}`,
      `Decisions: ${decisions}`,
      projectCockpit?.recommended_next_step ? `Oneri: ${projectCockpit.recommended_next_step}` : '',
    ].filter(Boolean),
  };
}

function ProjectCockpitItem({ project }) {
  const openLoops = Number(project.open_loops_count || 0);
  const risks = Number(project.risks_count || 0);
  const nextActions = Number(project.next_actions_count || 0);
  const pressure = openLoops > 0
    ? `${openLoops} open loop netlestirme bekliyor.`
    : nextActions === 0
      ? 'Next action gorunmuyor.'
      : risks > 0
        ? `${risks} risk izlenmeli.`
        : 'Gorunur proje baskisi dusuk.';
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{project.name || 'Adsiz proje'}</div>
          <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
            {project.status || 'unknown'} · priority {project.priority ?? '-'} · {project.updated_at || 'no timestamp'}
          </div>
        </div>
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">
        {project.summary || 'Proje ozeti henuz zayif.'}
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2">
        <MiniMetric label="Open loops" value={project.open_loops_count ?? 0} />
        <MiniMetric label="Decisions" value={project.decisions_count ?? 0} />
        <MiniMetric label="Risks" value={project.risks_count ?? 0} />
        <MiniMetric label="Next actions" value={project.next_actions_count ?? 0} />
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--muted)]">
        {project.redacted_note || 'Ham proje notu gosterilmiyor.'}
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--accent-strong)]">
        {pressure}
      </div>
    </div>
  );
}

function MiniMetric({ label, value }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-2 py-2">
      <div className="text-[9px] uppercase tracking-[0.1em] text-[var(--muted)]">{label}</div>
      <div className="mt-1 text-sm font-semibold text-[var(--text)]">{value}</div>
    </div>
  );
}

function PersonalDomainsPanel({ personalDomains }) {
  const domains = Array.isArray(personalDomains?.domains) ? personalDomains.domains.slice(0, 5) : [];
  if (!domains.length) {
    return <EmptyCard text="Personal domain haritasi henuz yuklenmedi." />;
  }
  return (
    <div className="mt-4 space-y-2">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Personal domains</div>
      {domains.map((domain) => (
        <div key={domain.id || domain.title} className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="break-words text-sm font-medium text-[var(--text)]">{domain.title || domain.id}</div>
              <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
                {domain.status || 'unknown'} · {domain.current_count ?? 0}
              </div>
            </div>
          </div>
          <div className="mt-2 text-sm leading-6 text-[var(--text)]">{domain.summary || 'Ozet yok.'}</div>
          <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{domain.next_step || 'Siradaki adim yok.'}</div>
        </div>
      ))}
    </div>
  );
}

function SelfObservationPanel({
  selfRepoMap,
  selfSystemUnderstanding,
  selfImprovementPlan,
  selfReaderSummaries,
  selfArchitectReview,
  selfEditProposals,
  selfVerifiedApplyLoop,
  selfLearningCandidates,
  selfNextFivePhases,
  selfProposalPreview
}) {
  const priorities = Array.isArray(selfImprovementPlan?.priorities) ? selfImprovementPlan.priorities.slice(0, 5) : [];
  const centralFiles = Array.isArray(selfRepoMap?.central_files) ? selfRepoMap.central_files.slice(0, 4) : [];
  const readerItems = Array.isArray(selfReaderSummaries?.items) ? selfReaderSummaries.items.slice(0, 3) : [];
  const proposals = Array.isArray(selfEditProposals?.proposals) ? selfEditProposals.proposals.slice(0, 3) : [];
  const learningCandidates = Array.isArray(selfLearningCandidates?.candidates) ? selfLearningCandidates.candidates.slice(0, 3) : [];
  if (
    !selfRepoMap &&
    !selfSystemUnderstanding &&
    !selfImprovementPlan &&
    !selfReaderSummaries &&
    !selfArchitectReview &&
    !selfEditProposals &&
    !selfVerifiedApplyLoop &&
    !selfLearningCandidates &&
    !selfProposalPreview
  ) {
    return <EmptyCard text="Self-observation henuz yuklenmedi." />;
  }
  return (
    <div className="space-y-3">
      <MetricGrid
        items={[
          ['Indexed files', selfRepoMap?.total_files_indexed ?? '-'],
          ['Git state', selfRepoMap?.git?.working_tree_state || 'unknown'],
          ['Changed', selfRepoMap?.git?.changed_count ?? '-'],
          ['Confidence', selfSystemUnderstanding?.confidence || 'unknown'],
          ['Reader summaries', selfReaderSummaries?.summary_count ?? '-'],
          ['Self proposals', selfEditProposals?.proposals?.length ?? '-'],
          ['Apply enabled', selfVerifiedApplyLoop?.apply_enabled ? 'yes' : 'no'],
          ['Learning preview', selfLearningCandidates?.candidates?.length ?? '-'],
          ['Proposal preview', selfProposalPreview?.status || '-'],
        ]}
      />
      <DecisionCard
        label="System understanding"
        summary={selfSystemUnderstanding?.current_identity || selfRepoMap?.summary || 'Self-understanding ozeti yok.'}
        reasons={[
          selfSystemUnderstanding?.biggest_risk ? `Risk: ${selfSystemUnderstanding.biggest_risk}` : '',
          selfSystemUnderstanding?.next_best_step ? `Next: ${selfSystemUnderstanding.next_best_step}` : '',
        ].filter(Boolean)}
      />
      <DecisionCard
        label={selfArchitectReview?.architecture_label || 'Architect review'}
        summary={selfArchitectReview?.architecture_summary || 'Architect review henuz yuklenmedi.'}
        reasons={[
          selfArchitectReview?.strongest_layer ? `Strongest: ${selfArchitectReview.strongest_layer}` : '',
          selfArchitectReview?.weakest_layer ? `Weakest: ${selfArchitectReview.weakest_layer}` : '',
          selfArchitectReview?.next_architecture_move ? `Next: ${selfArchitectReview.next_architecture_move}` : '',
        ].filter(Boolean)}
      />
      <DecisionCard
        label="Verified apply gate"
        summary={
          selfVerifiedApplyLoop?.apply_enabled
            ? 'Apply yolu acik gorunuyor.'
            : 'Apply yolu kapali; sistem proposal-only ve approval-gated kalmali.'
        }
        reasons={[
          selfVerifiedApplyLoop?.current_gate ? `Gate: ${selfVerifiedApplyLoop.current_gate}` : '',
          ...(Array.isArray(selfVerifiedApplyLoop?.blocked_until) ? selfVerifiedApplyLoop.blocked_until.slice(0, 2) : []),
        ].filter(Boolean)}
      />
      <ProposalPreviewPanel proposalPreview={selfProposalPreview} />
      <NextFivePhasesPanel nextFivePhases={selfNextFivePhases} />
      <ReasonList
        title="Central files"
        items={centralFiles.map((item) => `${item.path} · ${item.reason || item.importance}`)}
      />
      <ReasonList
        title="Reader summaries"
        items={readerItems.map((item) => `${item.path} · ${item.purpose || item.change_sensitivity}`)}
      />
      <ReasonList
        title="Self-edit proposals"
        items={proposals.map((item) => `${item.title} · ${item.risk_level || 'unknown'} · apply ${item.apply_allowed ? 'allowed' : 'blocked'}`)}
      />
      <ReasonList
        title="Learning preview"
        items={learningCandidates.map((item) => `${item.candidate_type}: ${item.summary}`)}
      />
      <ReasonList
        title="Risk flags"
        items={selfRepoMap?.risk_flags || []}
      />
      <ReasonList
        title="Improvement plan"
        items={priorities.map((item) => `${item.priority}. ${item.title}`)}
      />
    </div>
  );
}

function ProposalPreviewPanel({ proposalPreview }) {
  if (!proposalPreview) {
    return <EmptyCard text="Proposal preview henuz yuklenmedi." />;
  }
  const affectedFiles = Array.isArray(proposalPreview.affected_files) ? proposalPreview.affected_files.slice(0, 5) : [];
  const blockers = Array.isArray(proposalPreview.blocked_by) ? proposalPreview.blocked_by.slice(0, 4) : [];
  const verification = Array.isArray(proposalPreview.verification_plan) ? proposalPreview.verification_plan.slice(0, 4) : [];
  return (
    <div className="space-y-3 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label="Next proposal" value={proposalPreview.title || 'Proposal preview'} />
      <div className="grid grid-cols-2 gap-2">
        <MiniMetric label="Risk" value={proposalPreview.risk_level || 'unknown'} />
        <MiniMetric label="Write" value={proposalPreview.write_enabled ? 'enabled' : 'blocked'} />
        <MiniMetric label="Apply" value={proposalPreview.apply_enabled ? 'enabled' : 'blocked'} />
        <MiniMetric label="Patch proposal" value={proposalPreview.patch_proposal_enabled ? 'enabled' : 'blocked'} />
      </div>
      <div className="text-sm leading-6 text-[var(--text)]">
        {proposalPreview.proposed_change_summary || 'Proposal summary yok.'}
      </div>
      <div className="text-sm leading-6 text-[var(--muted)]">
        {proposalPreview.why_now || 'Neden simdi bilgisi yok.'}
      </div>
      <ReasonList title="Affected files" items={affectedFiles} />
      <ReasonList title="Blocked by" items={blockers} />
      <ReasonList title="Verification" items={verification} />
    </div>
  );
}

function NextFivePhasesPanel({ nextFivePhases }) {
  const phases = Array.isArray(nextFivePhases?.phases) ? nextFivePhases.phases.slice(0, 5) : [];
  if (!nextFivePhases) {
    return <EmptyCard text="Next five phases henuz yuklenmedi." />;
  }
  return (
    <div className="space-y-3 rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label={nextFivePhases.title || 'Next five phases'} value={nextFivePhases.summary || 'Faz ozeti yok.'} />
      <div className="space-y-2">
        {phases.map((phase, index) => (
          <PhaseRow key={phase.phase || index} phase={phase} index={index} />
        ))}
      </div>
      <div className="text-sm leading-6 text-[var(--muted)]">
        {nextFivePhases.final_guardrail || 'Guardrail bilgisi yok.'}
      </div>
    </div>
  );
}

function PhaseRow({ phase, index }) {
  const status = phase.verdict || phase.status || phase.risk_level || 'planned';
  const summary = phase.summary || phase.recommended_next_step || 'Ozet yok.';
  return (
    <div className="rounded-xl border border-[var(--line)] bg-black/10 px-3 py-3">
      <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--accent-strong)]">
        Phase {index + 1} · {phase.phase || 'unnamed'} · {status}
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--text)]">{summary}</div>
      {phase.recommended_next_step ? (
        <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{phase.recommended_next_step}</div>
      ) : null}
    </div>
  );
}

function VoiceStatusPanel({ voiceStatus }) {
  if (!voiceStatus) {
    return <EmptyCard text="Voice/physical status henuz yuklenmedi." />;
  }
  return (
    <div className="space-y-3">
      <MetricGrid
        items={[
          ['Physical', voiceStatus.physical_axis_status || 'unknown'],
          ['Voice backend', voiceStatus.voice_backend_status || 'unknown'],
          ['ESP32 files', voiceStatus.esp32_files_count ?? 0],
          ['Read-only', voiceStatus.read_only ? 'true' : 'false'],
        ]}
      />
      <DecisionCard
        label="Recommended next step"
        summary={voiceStatus.recommended_next_step || 'Voice sonraki adimi henuz yok.'}
        reasons={[
          ...(voiceStatus.available_surfaces || []).map((item) => `Var: ${item}`),
          ...(voiceStatus.missing_pieces || []).slice(0, 2).map((item) => `Eksik: ${item}`),
        ]}
      />
    </div>
  );
}

function PublicInsightPreviewPanel({ publicInsightPreview }) {
  const cards = Array.isArray(publicInsightPreview?.cards) ? publicInsightPreview.cards.slice(0, 4) : [];
  if (!publicInsightPreview) {
    return <EmptyCard text="Public insight preview henuz yuklenmedi." />;
  }
  return (
    <div className="space-y-3">
      <DecisionCard
        label={publicInsightPreview.public_axis_status || 'public_axis'}
        summary={publicInsightPreview.summary || 'Public insight preview yok.'}
        reasons={[
          `Publish enabled: ${publicInsightPreview.publish_enabled ? 'true' : 'false'}`,
          publicInsightPreview.recommended_next_step || '',
        ].filter(Boolean)}
      />
      {cards.map((card) => (
        <div key={card.id || card.title} className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
          <div className="text-sm font-medium text-[var(--text)]">{card.title || 'Insight'}</div>
          <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
            {card.status || 'draft'} · publish {card.publish_ready ? 'ready' : 'blocked'}
          </div>
          <div className="mt-2 text-sm leading-6 text-[var(--text)]">{card.summary || 'Ozet yok.'}</div>
          <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{card.blocker || 'Publish gate bekliyor.'}</div>
        </div>
      ))}
    </div>
  );
}

function MeaningRow({ label, value }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">{label}</div>
      <div className="mt-1 text-sm leading-6 text-[var(--text)]">{value}</div>
    </div>
  );
}

function DecisionCard({ label, summary, reasons }) {
  const rows = Array.isArray(reasons) ? reasons.filter(Boolean).slice(0, 4) : [];
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--accent-strong)]">{label}</div>
      <div className="mt-2 text-sm leading-6 text-[var(--text)]">{summary || 'Veri yok.'}</div>
      {rows.length ? (
        <div className="mt-2 space-y-2">
          {rows.map((item, index) => (
            <div key={`${label}-${index}`} className="text-sm leading-6 text-[var(--muted)]">
              {item}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function EmptyCard({ text }) {
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm text-[var(--muted)]">
      {text}
    </div>
  );
}

function DecisionHistoryRow({ row }) {
  const title = row?.asset ? `${row.asset} · ${row.stance || 'watch'}` : row?.decision_type || row?.stance || 'karar';
  const summary = row?.summary || row?.verdict || 'Karar ozeti yok.';
  const reasons = Array.isArray(row?.reasons) ? row.reasons.slice(0, 1) : [];
  const session = row?.session_title || 'Oturum';
  const age = row?.age_label || 'unknown';
  const status = row?.outcome_status || row?.status || 'unknown';
  const outcomeNote = row?.outcome_note || '';
  return (
    <div className="rounded-xl border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-center justify-between gap-3">
        <div className="text-sm font-medium text-[var(--text)]">{title}</div>
        <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">{session}</div>
      </div>
      <div className="mt-2 flex items-center justify-between gap-3 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
        <span>{status}</span>
        <span>{age}</span>
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--text)]">{summary}</div>
      {reasons.length ? <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{reasons[0]}</div> : null}
      {outcomeNote ? <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{outcomeNote}</div> : null}
    </div>
  );
}
