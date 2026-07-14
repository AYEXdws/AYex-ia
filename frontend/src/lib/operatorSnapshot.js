const SAFE_SOURCE_LABELS = Object.freeze({
  operator: 'Operatör durumu',
  today: 'Günlük özet',
  projects: 'Proje zemini',
  project_state: 'Proje zemini',
  memory: 'Hafıza incelemesi',
  actions: 'Aksiyon incelemesi',
  performance: 'Yanıt performansı',
});

export function createOperatorSnapshotViewModel(snapshot) {
  if (!snapshot || typeof snapshot !== 'object') return null;

  const health = objectValue(snapshot.health);
  const focus = objectValue(snapshot.focus);
  const pending = objectValue(snapshot.pending);
  const repo = objectValue(snapshot.repo);
  const freshness = buildFreshnessView(snapshot.freshness);

  return {
    operatorStatus: {
      ok: snapshot.ok,
      read_only: snapshot.read_only,
      branch: textValue(repo.branch),
      changed_entries: numberValue(repo.changed_entries),
      health_label: textValue(health.label, 'Bilinmiyor'),
      health_reason: textValue(health.reason),
      risk_level: textValue(health.risk_level, 'unknown'),
      recommended_next_step: textValue(focus.next_step),
      memory_review_pending_count: numberValue(pending.memory),
      action_approval_count: numberValue(pending.approvals),
      patch_proposal_count: numberValue(pending.patch_proposals),
      action_audit_count: numberValue(pending.audit_events),
    },
    insightOverview: {
      ok: snapshot.ok,
      read_only: snapshot.read_only,
      system_state: textValue(health.label, health.verdict),
      primary_focus: textValue(focus.today_focus, focus.active_project_name),
      top_risk: textValue(focus.top_risk, health.reason),
      next_best_step: textValue(focus.next_step),
      pending_attention: pendingLine(pending),
      today_focus: textValue(focus.today_focus),
      insight_cards: [],
    },
    operatorToday: {
      ok: snapshot.ok,
      read_only: snapshot.read_only,
      title: 'Bugünün operatör özeti',
      summary: textValue(focus.project_summary, health.reason),
      focus_items: focus.today_focus ? [String(focus.today_focus)] : [],
      blockers: focus.top_risk ? [String(focus.top_risk)] : [],
      recommended_sequence: focus.next_step ? [String(focus.next_step)] : [],
    },
    freshness,
  };
}

function buildFreshnessView(value) {
  const freshness = objectValue(value);
  const staleSources = safeSourceLabels(freshness.stale_sources);
  const degradedSources = safeSourceLabels(freshness.degraded_sources);
  const projectUpdatedAt = textValue(freshness.project_updated_at);
  const projectAgeDays = nullableNumber(freshness.project_age_days);
  const projectIsStale = staleSources.includes(SAFE_SOURCE_LABELS.project_state);
  const projectState = projectIsStale
    ? 'stale'
    : projectUpdatedAt || projectAgeDays !== null
      ? 'fresh'
      : 'unknown';

  return {
    generatedAt: textValue(freshness.generated_at),
    generatedLabel: formatDateTime(freshness.generated_at),
    projectUpdatedAt,
    projectUpdatedLabel: formatDateTime(projectUpdatedAt),
    projectAgeDays,
    projectState,
    projectStateLabel: {
      fresh: 'Güncel',
      stale: 'Güncel değil',
      unknown: 'Bilinmiyor',
    }[projectState],
    staleSources,
    degradedSources,
    degradedCount: degradedSources.length,
    warning: freshnessWarning(projectState, degradedSources.length),
  };
}

function freshnessWarning(projectState, degradedCount) {
  if (projectState === 'stale' && degradedCount) {
    return `Proje zemini güncel değil; ayrıca ${degradedCount} güvenli kaynak okunamadı.`;
  }
  if (projectState === 'stale') {
    return 'Proje zemini güncel değil; sonraki karardan önce proje durumunu gözden geçir.';
  }
  if (degradedCount) {
    return `${degradedCount} güvenli kaynak okunamadı; gösterilen özet kısmi olabilir.`;
  }
  if (projectState === 'unknown') {
    return 'Proje zemininin güncellik zamanı bilinmiyor.';
  }
  return '';
}

function safeSourceLabels(values) {
  if (!Array.isArray(values)) return [];
  return [...new Set(values.map((value) => SAFE_SOURCE_LABELS[String(value || '').trim()]).filter(Boolean))];
}

function pendingLine(pending) {
  const memory = numberValue(pending.memory);
  const approvals = numberValue(pending.approvals);
  const patches = numberValue(pending.patch_proposals);
  if (!memory && !approvals && !patches) return 'Bekleyen kritik kayıt yok.';
  return `${memory} hafıza, ${approvals} onay, ${patches} yama teklifi bekliyor.`;
}

function formatDateTime(value) {
  if (!value) return 'Bilinmiyor';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Bilinmiyor';
  return new Intl.DateTimeFormat('tr-TR', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}

function objectValue(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function textValue(primary, fallback = '') {
  const value = String(primary || '').trim();
  return value || String(fallback || '').trim();
}

function numberValue(value) {
  const number = Number(value ?? 0);
  return Number.isFinite(number) ? Math.max(0, number) : 0;
}

function nullableNumber(value) {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  return Number.isFinite(number) ? Math.max(0, number) : null;
}
