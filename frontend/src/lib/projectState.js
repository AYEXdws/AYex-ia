const TEXT_LIMITS = {
  purpose: 1000,
  current_phase: 240,
  current_focus: 500,
  reason: 500,
};

const LIST_FIELDS = ['open_loops', 'decisions', 'risks', 'next_actions'];
const TEXT_FIELDS = ['purpose', 'current_phase', 'current_focus'];
const MAX_LIST_ITEMS = 10;
const MAX_ITEM_LENGTH = 500;

export const EMPTY_PROJECT_STATE_PROPOSAL = Object.freeze({
  purpose: '',
  currentPhase: '',
  currentFocus: '',
  openLoops: '',
  decisions: '',
  risks: '',
  nextActions: '',
  reason: '',
});

export const PROJECT_STATE_FIELD_LABELS = Object.freeze({
  purpose: 'amaç',
  current_phase: 'mevcut faz',
  current_focus: 'mevcut odak',
  open_loops: 'açık döngüler',
  decisions: 'kararlar',
  risks: 'riskler',
  next_actions: 'sıradaki aksiyonlar',
});

export function normalizeProjectState(payload, expectedProjectId = '') {
  if (!payload || typeof payload !== 'object') return null;
  const projectId = boundedText(payload.project_id, 160);
  if (!projectId || (expectedProjectId && projectId !== expectedProjectId)) return null;

  return {
    ok: payload.ok !== false,
    readOnly: payload.read_only === true,
    projectId,
    projectName: boundedText(payload.project_name, 120),
    status: boundedText(payload.status, 40),
    purpose: boundedText(payload.purpose, TEXT_LIMITS.purpose),
    currentPhase: boundedText(payload.current_phase, TEXT_LIMITS.current_phase),
    currentFocus: boundedText(payload.current_focus, TEXT_LIMITS.current_focus),
    openLoops: boundedList(payload.open_loops),
    decisions: boundedList(payload.decisions),
    risks: boundedList(payload.risks),
    nextActions: boundedList(payload.next_actions),
    freshness: normalizeFreshness(payload.freshness),
    lastReviewedAt: boundedText(payload.last_reviewed_at, 80),
    updatedAt: boundedText(payload.updated_at, 80),
    version: safeInteger(payload.version, 1),
  };
}

export function buildProjectStateProposal(draft) {
  const payload = {};
  const textValues = {
    purpose: draft?.purpose,
    current_phase: draft?.currentPhase,
    current_focus: draft?.currentFocus,
  };

  TEXT_FIELDS.forEach((field) => {
    const value = boundedText(textValues[field], TEXT_LIMITS[field]);
    if (value) payload[field] = value;
  });

  const listValues = {
    open_loops: draft?.openLoops,
    decisions: draft?.decisions,
    risks: draft?.risks,
    next_actions: draft?.nextActions,
  };
  LIST_FIELDS.forEach((field) => {
    const items = editorTextToList(listValues[field]);
    if (items.length) payload[field] = items;
  });

  const changedFields = [...TEXT_FIELDS, ...LIST_FIELDS].filter((field) => field in payload);
  if (!changedFields.length) {
    return { payload: null, changedFields: [], error: 'En az bir değişiklik alanı doldurulmalı.' };
  }

  const reason = boundedText(draft?.reason, TEXT_LIMITS.reason);
  return {
    payload: { ...payload, reason, source: 'project_workspace' },
    changedFields,
    error: '',
  };
}

export function projectStateFreshnessLabel(value) {
  const labels = {
    fresh: 'Güncel',
    aging: 'Yakında gözden geçirilmeli',
    stale: 'Gözden geçirilmeli',
    unknown: 'Bilinmiyor',
  };
  return labels[normalizeFreshness(value)];
}

export function projectStateFreshnessTone(value) {
  const freshness = normalizeFreshness(value);
  return freshness === 'fresh' ? 'fresh' : freshness === 'aging' || freshness === 'stale' ? 'warning' : 'unknown';
}

function editorTextToList(value) {
  return String(value || '')
    .split(/\r?\n/)
    .map((item) => boundedText(item, MAX_ITEM_LENGTH))
    .filter(Boolean)
    .slice(0, MAX_LIST_ITEMS);
}

function boundedList(value) {
  return (Array.isArray(value) ? value : [])
    .map((item) => boundedText(item, MAX_ITEM_LENGTH))
    .filter(Boolean)
    .slice(0, 50);
}

function boundedText(value, limit) {
  return String(value || '').replace(/\s+/g, ' ').trim().slice(0, limit);
}

function normalizeFreshness(value) {
  const freshness = String(value || '').toLowerCase();
  return freshness === 'fresh' || freshness === 'aging' || freshness === 'stale' ? freshness : 'unknown';
}

function safeInteger(value, fallback) {
  const number = Number(value);
  return Number.isInteger(number) && number > 0 ? number : fallback;
}
