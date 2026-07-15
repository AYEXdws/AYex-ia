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
  const daily = buildDailyOperatorModel({ snapshot });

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
    daily,
    freshness,
  };
}

export function buildDailyOperatorModel({
  snapshot,
  insight,
  operatorToday,
  activeProject,
  snapshotState,
} = {}) {
  const sourceState = snapshotState || (snapshot ? 'ready' : 'idle');
  const sourceLoading = sourceState === 'idle' || sourceState === 'loading';
  const sourceUnavailable = !snapshot && sourceState !== 'ready';
  const focusData = objectValue(snapshot?.focus);
  const pending = objectValue(snapshot?.pending);
  const personalItemId = textValue(focusData.personal_item_id);
  const personalItemType = personalItemTypeValue(focusData.personal_item_type);
  const snapshotFocus = textValue(focusData.today_focus);
  const personalNextStep = textValue(focusData.personal_next_step);
  const focus = snapshotFocus
    || firstText(operatorToday?.focus_items)
    || textValue(insight?.primary_focus)
    || textValue(activeProject?.current_focus)
    || textValue(activeProject?.name)
    || unavailableText(sourceLoading, sourceUnavailable, {
      loading: 'Bugünkü odak yükleniyor.',
      unavailable: 'Bugünkü odak bilinmiyor.',
      empty: 'Bugünkü odak henüz belirlenmedi.',
    });
  const whyItMatters = textValue(focusData.why_it_matters)
    || unavailableText(sourceLoading, sourceUnavailable, {
      loading: 'Önemi yükleniyor.',
      unavailable: 'Neden önemli olduğu bilinmiyor.',
      empty: 'Bu odağın önemi henüz açıklanmadı.',
    });
  const risk = textValue(focusData.top_risk)
    || textValue(insight?.top_risk)
    || firstText(operatorToday?.blockers)
    || unavailableText(sourceLoading, sourceUnavailable, {
      loading: 'Risk durumu yükleniyor.',
      unavailable: 'Risk durumu bilinmiyor.',
      empty: 'Kritik risk bildirilmedi.',
    });
  const next = personalNextStep
    || textValue(focusData.next_step)
    || textValue(insight?.next_best_step)
    || firstText(operatorToday?.recommended_sequence)
    || firstText(activeProject?.next_actions)
    || unavailableText(sourceLoading, sourceUnavailable, {
      loading: 'Sıradaki hamle yükleniyor.',
      unavailable: 'Sıradaki hamle bilinmiyor.',
      empty: 'Sıradaki hamle henüz belirlenmedi.',
    });

  const pendingAvailable = hasNumericKeys(pending, [
    'due_tasks',
    'due_routines',
    'personal_proposals',
  ]);
  const dueTasks = pendingAvailable ? numberValue(pending.due_tasks) : 0;
  const dueRoutines = pendingAvailable ? numberValue(pending.due_routines) : 0;
  const personalProposals = pendingAvailable ? numberValue(pending.personal_proposals) : 0;
  const personalPendingCount = dueTasks + dueRoutines + personalProposals;
  const pendingVerified = pendingAvailable
    && (!hasDegradedSnapshotTruth(snapshot) || personalPendingCount > 0);
  const focusView = personalItemId ? 'plan' : inferWorkspaceView(focus, 'projects');

  return {
    source: textValue(focusData.source, 'none'),
    pinned: focusData.source === 'user_pinned' && Boolean(snapshotFocus),
    personalBinding: personalItemId && personalItemType
      ? { id: personalItemId, type: personalItemType }
      : null,
    signals: [
      {
        id: 'focus',
        label: 'Bugünkü odak',
        value: cleanOperatorText(focus),
        view: focusView,
      },
      {
        id: 'why',
        label: 'Neden önemli',
        value: cleanOperatorText(whyItMatters),
        view: focusView,
      },
      {
        id: 'risk',
        label: 'En büyük risk',
        value: cleanOperatorText(risk),
        tone: 'risk',
        view: inferWorkspaceView(risk, 'system'),
      },
      {
        id: 'pending',
        label: 'Bekleyen kişisel işler',
        value: !pendingVerified
          ? sourceLoading ? 'Kişisel işler yükleniyor.' : 'Bekleyen kişisel iş sayısı bilinmiyor.'
          : personalPendingCount
            ? `${dueTasks} görev, ${dueRoutines} rutin, ${personalProposals} teklif`
            : 'Bekleyen kişisel iş yok.',
        tone: pendingVerified ? '' : 'unknown',
        view: 'plan',
      },
      {
        id: 'next',
        label: 'Tek sonraki hamle',
        value: cleanOperatorText(next),
        view: personalNextStep || personalItemId ? 'plan' : inferWorkspaceView(next, 'projects'),
      },
    ],
    secondaryPending: secondaryPendingLinks(pending, snapshot),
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

function secondaryPendingLinks(pending, snapshot) {
  const memoryAvailable = hasNumericKeys(pending, ['memory']);
  const actionsAvailable = hasNumericKeys(pending, [
    'approvals',
    'patch_proposals',
    'low_risk_action_proposals',
  ]);
  const memory = memoryAvailable ? numberValue(pending.memory) : 0;
  const actions = actionsAvailable
    ? numberValue(pending.approvals)
      + numberValue(pending.patch_proposals)
      + numberValue(pending.low_risk_action_proposals)
    : 0;
  const degraded = hasDegradedSnapshotTruth(snapshot);
  const links = [];
  if (memoryAvailable && (memory > 0 || !degraded)) {
    links.push({ id: 'memory', label: `Hafıza: ${memory}`, view: 'memory' });
  }
  if (actionsAvailable && (actions > 0 || !degraded)) {
    links.push({ id: 'actions', label: `Aksiyonlar: ${actions}`, view: 'actions' });
  }
  return links;
}

function hasDegradedSnapshotTruth(snapshot) {
  if (!snapshot || typeof snapshot !== 'object') return false;
  if (snapshot.ok === false) return true;
  return Array.isArray(snapshot.freshness?.degraded_sources)
    && snapshot.freshness.degraded_sources.length > 0;
}

function unavailableText(loading, unavailable, values) {
  if (loading) return values.loading;
  if (unavailable) return values.unavailable;
  return values.empty;
}

function firstText(value) {
  return Array.isArray(value) && value.length ? String(value[0] || '').trim() : '';
}

function hasNumericKeys(value, keys) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  return keys.every((key) => Object.prototype.hasOwnProperty.call(value, key)
    && Number.isFinite(Number(value[key])));
}

function personalItemTypeValue(value) {
  const itemType = String(value || '').trim().toLowerCase();
  return ['goal', 'task', 'routine'].includes(itemType) ? itemType : '';
}

function inferWorkspaceView(value, fallback) {
  const text = String(value || '').toLocaleLowerCase('tr-TR');
  if (/aksiyon|action|patch|onay|approval|proposal/.test(text)) return 'actions';
  if (/hafıza|memory/.test(text)) return 'memory';
  if (/repo|worktree|commit|sistem|system|git|dal\b/.test(text)) return 'system';
  if (/plan|görev|rutin|hedef/.test(text)) return 'plan';
  if (/proje|project|faz|odak/.test(text)) return 'projects';
  return fallback;
}

function cleanOperatorText(value) {
  return String(value || '')
    .replace(/^document\b/gi, 'belgele')
    .replace(/Memory Relevance/gi, 'Hafıza Uygunluğu')
    .replace(/live verification/gi, 'canlı doğrulama')
    .replace(/\bvalidation\b/gi, 'doğrulama')
    .replace(/\bcheckpoint\b/gi, 'kontrol noktası')
    .replace(/ranking\/filtering sanitizer/gi, 'sıralama ve filtre temizliği')
    .replace(/project-state freshness/gi, 'proje zemini güncelliği')
    .replace(/Action Review/gi, 'Aksiyon incelemesi')
    .replace(/repo hygiene/gi, 'repo düzeni')
    .replace(/Memory review/gi, 'Hafıza incelemesi')
    .replace(/Action safety/gi, 'Aksiyon güvenliği')
    .replace(/project state/gi, 'proje zemini')
    .replace(/patch proposals?/gi, 'yama teklifleri')
    .replace(/memory candidates?/gi, 'hafıza adayları')
    .replace(/read-only/gi, 'salt okunur')
    .replace(/\s{2,}/g, ' ')
    .trim();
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
