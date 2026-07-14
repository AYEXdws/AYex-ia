import { motion } from 'framer-motion';

function Dot({ active, color }) {
  return (
    <motion.span
      className="inline-block h-2.5 w-2.5 rounded-full"
      style={{ backgroundColor: color, boxShadow: 'inset 0 0 0 1px rgba(244, 241, 234, 0.18)' }}
      animate={{ opacity: active ? [0.58, 0.92, 0.58] : 0.35 }}
      transition={{ duration: 2.8, repeat: Infinity }}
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
  onLogout
}) {
  const { latency = '-', ready = false } = status;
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
      className="glass-card flex h-full min-h-0 w-full flex-col overflow-hidden"
      initial={{ x: 20, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ delay: 0.15 }}
    >
      <div className="shrink-0 border-b border-[var(--line)] px-4 py-4 md:px-5">
        <div className="flex items-center justify-between gap-3">
        <div>
          <div className="section-kicker">Kontrol Defteri</div>
            <h3 className="panel-title mt-1 text-2xl text-[var(--text)]">Sinyaller</h3>
        </div>
        <button
          onClick={onLogout}
          className="rounded-lg border border-[var(--line)] px-3 py-2 text-[10px] tracking-[0.14em] text-[var(--muted)] transition-colors hover:border-[var(--line-strong)]"
        >
          ÇIKIŞ
        </button>
        </div>
      </div>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-4 pb-4 pt-4 md:px-5">
      <div className="grid grid-cols-2 gap-2">
        <StatusItem label="Yanıt" value={buildResponsePaceLabel(latency)} />
        <StatusItem label="Süre" value={latency === '-' ? '-' : `${latency} ms`} />
        <StatusItem label="Akış" value={ready ? 'Hazır' : 'Yükleniyor'} />
        <StatusItem label="Yüzey" value="Operator" />
      </div>

      <section className="mt-4 rounded-lg border border-[var(--line)] bg-black/15 p-4">
        <div className="mb-2 text-[11px] tracking-[0.18em] text-[var(--muted)]">CANLI DURUM</div>
        <div className="flex items-center gap-2 text-sm text-[var(--text)]">
          <Dot active={ready} color={ready ? '#4fa7a2' : '#6c736f'} />
          {ready ? 'Hazır' : 'Başlatılıyor'}
        </div>
        <p className="mt-3 text-sm leading-6 text-[var(--muted)]">
          Profil, proje, karar ve aksiyon omurgasının kısa kontrol özeti.
        </p>
      </section>

      <Panel title="AYEX INSIGHT">
        <EndpointState loaded={Boolean(insightOverview)} ok={overview.ok} readOnly={overview.read_only} label="Insight" />
        <TodayLoopPanel operatorToday={operatorToday} />
        <InsightOverviewPanel insightOverview={overview} />
      </Panel>

      <Panel title="OPERATOR COCKPIT">
        <EndpointState loaded={Boolean(operatorStatus)} ok={operator.ok} readOnly={operator.read_only} label="Operator" />
        <OperatorMeaningCard operator={operator} />
        <MetricGrid
          items={[
            ['Branch', operator.branch || '-'],
            ['Değişen kayıt', operator.changed_entries ?? '-'],
            ['Backend', operator.backend_files ?? '-'],
            ['Frontend', operator.frontend_files ?? '-'],
            ['Doküman', operator.docs_count ?? '-'],
            ['Test', operator.test_count ?? '-'],
            ['Hafıza bekleyen', operator.memory_review_pending_count ?? '-'],
            ['Onay bekleyen', operator.action_approval_count ?? '-'],
            ['Kod teklifi', operator.patch_proposal_count ?? '-'],
            ['Sağlık', humanizeTechnicalValue(operator.system_health_verdict || 'bilinmiyor')],
          ]}
        />
        <div className="mt-3 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--muted)]">
          Hafıza: {review.total_pending ?? operator.memory_review_pending_count ?? 0} aday sadece izleniyor; ham içerik gösterilmiyor.
        </div>
        <div className="mt-2 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--muted)]">
          Aksiyon: {actionsReview.approvals_count ?? operator.action_approval_count ?? 0} onay, {actionsReview.patch_proposals_count ?? operator.patch_proposal_count ?? 0} kod teklifi izleniyor.
        </div>
        <div className="mt-2 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--muted)]">
          Proje: {cockpitProjects.total_projects ?? projects?.length ?? 0} kayıt güvenli özet halinde izleniyor.
        </div>
        <ReasonList
          title="Güvenlik izleri"
          items={[
            `Denetim kaydı: ${operator.action_audit_count ?? '-'}`,
            `Kod değişikliği olayı: ${operator.patch_apply_event_count ?? '-'}`,
            `Geri dönüş kaydı: ${operator.patch_recovery_event_count ?? '-'}`,
            `AYEX metadata: ${operator.ayex_metadata_count ?? '-'}`,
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
        />
      </Panel>

      <Panel title="ACTION REVIEW">
        <ActionReviewPanel actionReview={actionReview} operator={operator} />
      </Panel>

      <details className="mt-4 rounded-lg border border-[var(--line)] bg-[var(--panel-strong)]/50">
        <summary className="cursor-pointer px-4 py-3 text-[11px] uppercase tracking-[0.18em] text-[var(--muted)]">
          Sistem arşivi
        </summary>
        <div className="border-t border-[var(--line)] px-3 pb-3">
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
        </div>
      </details>

      </div>
    </motion.aside>
  );
}

function Panel({ title, children }) {
  return (
    <div className="mt-4 rounded-lg border border-[var(--line)] bg-[var(--panel-strong)]/70 p-4">
      <div className="mb-3 text-[11px] tracking-[0.18em] text-[var(--muted)]">{title}</div>
      {children}
    </div>
  );
}

function StatusItem({ label, value }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.03] px-3 py-3">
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
            <div key={`${title}-${index}`} className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-6 text-[var(--text)]">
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
        <div key={label} className="min-w-0 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2.5">
          <div className="truncate text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">{label}</div>
          <div className="mt-1 break-words text-sm font-semibold text-[var(--text)]">{String(value)}</div>
        </div>
      ))}
    </div>
  );
}

function OperatorMeaningCard({ operator }) {
  return (
    <div className="mb-4 space-y-3 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label="Sistem Durumu" value={operator.health_label || 'Bilinmiyor'} />
      <MeaningRow label="Neden Önemli?" value={operator.health_reason || 'Operator status henuz anlamlandirilamadi.'} />
      <MeaningRow label="Sıradaki Mantıklı Adım" value={operator.recommended_next_step || 'Önce güvenli durum kaynaklarını doğrula.'} />
      <MeaningRow label="Bekleyenler" value={humanizeTechnicalValue(operator.pending_summary || 'Bekleyen operator kaydı bilinmiyor.')} />
    </div>
  );
}

function EndpointState({ loaded, ok, readOnly, label = 'Yüzey' }) {
  const stateLabel = !loaded
    ? `${label} hazırlanıyor`
    : ok === false
      ? `${label} yedek modda`
      : `${label} hazır`;
  const boundary = readOnly ? 'sadece izleme' : loaded ? 'sınır belirsiz' : 'güvenli sınır bekleniyor';
  return (
    <div className="mb-3 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-xs leading-5 text-[var(--muted)]">
      {stateLabel} · {boundary}
    </div>
  );
}

function buildResponsePaceLabel(latency) {
  const numeric = Number(latency);
  if (!Number.isFinite(numeric) || numeric <= 0) return 'Beklemede';
  if (numeric < 900) return 'Hızlı';
  if (numeric < 2600) return 'Normal';
  return 'Derin';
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
      <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
        <MeaningRow label="Sistem" value={humanizeTechnicalValue(insightOverview?.system_state || 'Insight henüz yüklenmedi.')} />
        <div className="mt-3">
          <MeaningRow label="Ana odak" value={humanizeTechnicalValue(insightOverview?.primary_focus || 'Aktif odak bilinmiyor.')} />
        </div>
        <div className="mt-3">
          <MeaningRow label="En büyük risk" value={humanizeTechnicalValue(insightOverview?.top_risk || 'Risk özeti yok.')} />
        </div>
        <div className="mt-3">
          <MeaningRow label="Sıradaki hamle" value={humanizeTechnicalValue(insightOverview?.next_best_step || 'Sıradaki adım henüz hesaplanmadı.')} />
        </div>
        <div className="mt-3">
          <MeaningRow label="Bekleyen dikkat" value={humanizeTechnicalValue(insightOverview?.pending_attention || 'Bekleyen dikkat kaydı yok.')} />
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
    <div className="mb-3 space-y-3 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label={operatorToday.title || 'Daily operator loop'} value={operatorToday.summary || 'Bugunku operator ozeti yok.'} />
      <ReasonList title="Bugunku odak" items={operatorToday.focus_items || []} />
      <ReasonList title="Engeller" items={operatorToday.blockers || ['Gorunur engel yok.']} />
      <ReasonList title="Onerilen sira" items={operatorToday.recommended_sequence || []} />
    </div>
  );
}

function InsightCard({ card }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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

function MemoryReviewPanel({ memoryReview, operatorPending }) {
  const items = Array.isArray(memoryReview?.items) ? memoryReview.items.slice(0, 5) : [];
  const pending = memoryReview?.total_pending ?? operatorPending ?? 0;
  const loaded = Boolean(memoryReview);
  const emptyText = !loaded
    ? 'Hafıza izleme yüzeyi henüz yüklenmedi; varsa sadece operator özeti kullanılıyor.'
    : pending > 0
      ? 'Bekleyen aday var ama güvenli özet henüz dönmedi.'
      : 'Bekleyen hafıza adayı yok.';
  return (
    <div className="space-y-3">
      <EndpointState loaded={loaded} ok={memoryReview?.ok} readOnly={memoryReview?.read_only} label="Hafıza" />
      <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
        <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--accent-strong)]">Bekleyen hafıza</div>
        <div className="mt-2 text-2xl font-semibold text-[var(--text)]">{pending}</div>
        <div className="mt-1 text-sm leading-6 text-[var(--muted)]">
          Adaylar sadece izlenir; ham mesaj, kanıt metni ve kalıcı yazım bu ekranda gösterilmez.
        </div>
      </div>
      {items.length ? (
        <div className="space-y-2">
          {items.map((item) => (
            <MemoryReviewItem key={item.id} item={item} />
          ))}
        </div>
      ) : (
        <EmptyCard text={emptyText} />
      )}
    </div>
  );
}

function MemoryReviewItem({ item }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">
            {humanizeMemoryType(item.suggested_memory_type)}
          </div>
          <div className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">
            {humanizeTechnicalValue(item.status || 'inceleme bekliyor')} · {humanizeTechnicalValue(item.source_type || 'kaynak bilinmiyor')}
          </div>
        </div>
        <div className="shrink-0 rounded-full border border-[var(--line)] px-2 py-1 text-[11px] text-[var(--accent-strong)]">
          {item.confidence ?? '-'}
        </div>
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">
        {humanizeTechnicalValue(item.redacted_summary || 'Güvenli özet yok.')}
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">
        {humanizeTechnicalValue(item.reason || 'İnceleme gerekiyor.')}
      </div>
    </div>
  );
}

function ActionReviewPanel({ actionReview, operator }) {
  const approvals = Array.isArray(actionReview?.approvals) ? actionReview.approvals.slice(0, 5) : [];
  const proposals = Array.isArray(actionReview?.patch_proposals) ? actionReview.patch_proposals.slice(0, 5) : [];
  const audits = Array.isArray(actionReview?.recent_audit_events) ? actionReview.recent_audit_events.slice(0, 5) : [];
  return (
    <div className="space-y-3">
      <EndpointState loaded={Boolean(actionReview)} ok={actionReview?.ok} readOnly={actionReview?.read_only} label="Aksiyon" />
      <MetricGrid
        items={[
          ['Onay bekleyen', actionReview?.approvals_count ?? operator?.action_approval_count ?? 0],
          ['Kod teklifi', actionReview?.patch_proposals_count ?? operator?.patch_proposal_count ?? 0],
          ['Denetim kaydı', actionReview?.audit_events_count ?? operator?.action_audit_count ?? 0],
          ['Kod olayı', actionReview?.patch_apply_events_count ?? operator?.patch_apply_event_count ?? 0],
          ['Geri dönüş', actionReview?.patch_recovery_events_count ?? operator?.patch_recovery_event_count ?? 0],
        ]}
      />
      <ReviewGroup
        title="Onay Bekleyenler"
        items={approvals}
        emptyText="Bekleyen veya yakın tarihli onay görünmüyor."
      />
      <ReviewGroup title="Kod Teklifleri" items={proposals} emptyText="Kod değişikliği teklifi görünmüyor." />
      <ReviewGroup title="Denetim İzleri" items={audits} emptyText="Yakın tarihli aksiyon denetimi görünmüyor." />
    </div>
  );
}

function ReviewGroup({ title, items, emptyText }) {
  return (
    <div className="space-y-2">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">{title}</div>
      {items.length ? (
        items.map((item, index) => (
          <ActionReviewItem key={`${title}-${item.id || item.created_at || index}`} item={item} />
        ))
      ) : (
        <EmptyCard text={emptyText} />
      )}
    </div>
  );
}

function ActionReviewItem({ item }) {
  const title = humanizeTechnicalValue(item.action_type || item.suggested_memory_type || item.event_type || item.status || 'inceleme kaydı');
  const status = humanizeTechnicalValue(item.status || 'bilinmiyor');
  const risk = humanizeTechnicalValue(item.risk_level || 'bilinmiyor');
  const summary = humanizeTechnicalValue(item.redacted_summary || 'Güvenli özet yok.');
  const reason = humanizeTechnicalValue(item.reason || item.created_at || '');
  const files = Number.isFinite(item.files_count) ? `${item.files_count} dosya` : '';
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
      <EndpointState loaded={Boolean(projectCockpit)} ok={projectCockpit?.ok} readOnly={projectCockpit?.read_only} label="Proje" />
      <MetricGrid
        items={[
          ['Toplam proje', projectCockpit?.total_projects ?? projects.length],
          ['Aktif proje', active?.name || projects[0]?.name || '-'],
          ['Risk seviyesi', humanizeTechnicalValue(projectCockpit?.risk_level || 'bilinmiyor')],
        ]}
      />
      <DecisionCard
        label="Proje özeti"
        summary={humanizeTechnicalValue(projectCockpit?.project_summary || 'Project cockpit henüz yüklenmedi.')}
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
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
        <div key={domain.id || domain.title} className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
          ['Code execution', selfVerifiedApplyLoop?.apply_enabled ? 'enabled' : 'blocked'],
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
        label="Verified code gate"
        summary={
          selfVerifiedApplyLoop?.apply_enabled
            ? 'Kod uygulama yolu acik gorunuyor.'
            : 'Kod uygulama yolu kapali; sistem proposal-only ve approval-gated kalmali.'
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
        items={proposals.map((item) => `${item.title} · ${item.risk_level || 'unknown'} · code ${item.apply_allowed ? 'allowed' : 'blocked'}`)}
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
    <div className="space-y-3 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <MeaningRow label="Next proposal" value={proposalPreview.title || 'Proposal preview'} />
      <div className="grid grid-cols-2 gap-2">
        <MiniMetric label="Risk" value={proposalPreview.risk_level || 'unknown'} />
        <MiniMetric label="Write" value={proposalPreview.write_enabled ? 'enabled' : 'blocked'} />
        <MiniMetric label="Code gate" value={proposalPreview.apply_enabled ? 'enabled' : 'blocked'} />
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
    <div className="space-y-3 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
    <div className="rounded-lg border border-[var(--line)] bg-black/10 px-3 py-3">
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
        <div key={card.id || card.title} className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm text-[var(--muted)]">
      {humanizeTechnicalValue(text)}
    </div>
  );
}

function humanizeMemoryType(value) {
  const raw = String(value || '').trim().toLowerCase();
  if (!raw) return 'Hafıza adayı';
  if (raw.includes('profile')) return 'Profil hafızası';
  if (raw.includes('project')) return 'Proje hafızası';
  if (raw.includes('decision')) return 'Karar hafızası';
  if (raw.includes('preference')) return 'Tercih hafızası';
  if (raw.includes('behavior')) return 'Davranış örüntüsü';
  return humanizeTechnicalValue(value);
}

function humanizeTechnicalValue(value) {
  return String(value || '')
    .replace(/patch proposals/gi, 'kod teklifleri')
    .replace(/patch proposal/gi, 'kod teklifi')
    .replace(/memory candidates/gi, 'hafıza adayları')
    .replace(/memory candidate/gi, 'hafıza adayı')
    .replace(/memory_candidate/gi, 'hafıza adayı')
    .replace(/pending count/gi, 'bekleyen sayı')
    .replace(/pending review/gi, 'inceleme bekliyor')
    .replace(/pending_review/gi, 'inceleme bekliyor')
    .replace(/review required candidate/gi, 'inceleme gerekiyor')
    .replace(/review_required_candidate/gi, 'inceleme gerekiyor')
    .replace(/user message/gi, 'kullanıcı mesajı')
    .replace(/user_message/gi, 'kullanıcı mesajı')
    .replace(/redacted summary/gi, 'güvenli özet')
    .replace(/action safety/gi, 'aksiyon güvenliği')
    .replace(/risk level/gi, 'risk seviyesi')
    .replace(/unknown/gi, 'bilinmiyor')
    .replace(/approvals/gi, 'onaylar')
    .replace(/approval/gi, 'onay')
    .replace(/patch execution/gi, 'kod değişikliği olayı')
    .replace(/patch recovery/gi, 'geri dönüş kaydı')
    .replace(/audit event/gi, 'denetim kaydı')
    .replace(/audit events/gi, 'denetim kayıtları')
    .replace(/read-only/gi, 'sadece izleme')
    .replace(/read only/gi, 'sadece izleme')
    .replace(/endpoint/gi, 'yüzey')
    .replace(/fail-soft/gi, 'yedek mod')
    .replace(/\bproposal\b/gi, 'teklif')
    .replace(/\bcandidate\b/gi, 'aday')
    .replace(/\bexecution\b/gi, 'çalışma')
    .replace(/\bapply\b/gi, 'çalıştırma')
    .replace(/\brestore\b/gi, 'geri dönüş')
    .replace(/_/g, ' ')
    .replace(/\s{2,}/g, ' ')
    .trim();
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
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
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
