const TEXT_LIMITS = {
  purpose: 1000,
  current_phase: 240,
  current_focus: 500,
  reason: 500,
};

const LIST_FIELDS = ['open_loops', 'decisions', 'risks', 'next_actions'];
const TEXT_FIELDS = ['purpose', 'current_phase', 'current_focus'];
const REVIEW_FIELDS = [...TEXT_FIELDS, ...LIST_FIELDS, 'source_refs'];
const MAX_LIST_ITEMS = 10;
const MAX_ITEM_LENGTH = 500;
const REVIEW_STATUSES = new Set(['pending_review', 'applied', 'rejected', 'undone']);
const SENSITIVE_VALUE_RE = /(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)/i;
const ABSOLUTE_PATH_RE = /(^|\s)(?:\/Users\/|\/home\/|\/var\/|\/private\/|~\/)[^\s]+/g;
const PRIVATE_DATA_RE = /(?:\.env|\.ayex)(?:[/\\][^\s]*)?/gi;
const MUTATION_PRIVATE_PATH_RE = /(^|\s)(?:\/Users\/|\/home\/|\/var\/|\/private\/|~\/)[^\s]+/i;
const MUTATION_PRIVATE_DATA_RE = /(?:\.env|\.ayex)(?:[/\\][^\s]*)?/i;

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
  source_refs: 'kaynak referansları',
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

export function normalizeProjectStateProposalList(payload, expectedProjectId = '') {
  if (!payload || typeof payload !== 'object') return null;
  const projectId = boundedText(payload.project_id, 160);
  if (!projectId || (expectedProjectId && projectId !== expectedProjectId)) return null;

  const proposals = (Array.isArray(payload.proposals) ? payload.proposals : [])
    .slice(0, 100)
    .map((item) => normalizeProposalItem(item, projectId))
    .filter(Boolean);
  return {
    ok: payload.ok !== false,
    readOnly: payload.read_only === true,
    projectId,
    canonicalVersion: safeInteger(payload.canonical_version, 1),
    proposals,
  };
}

export function normalizeProjectStateProposalDecision(payload, expectedProjectId, expectedProposalId) {
  if (!payload || typeof payload !== 'object') return null;
  const projectId = boundedText(payload.project_id, 160);
  const proposalId = boundedText(payload.id, 160);
  const status = boundedText(payload.status, 32);
  if (
    !projectId
    || !proposalId
    || projectId !== expectedProjectId
    || proposalId !== expectedProposalId
    || (status !== 'applied' && status !== 'rejected')
  ) return null;
  const canonicalState = payload.canonical_state
    ? normalizeProjectState(payload.canonical_state, projectId)
    : null;
  if (status === 'applied' && (!canonicalState || canonicalState.readOnly !== true)) return null;
  return {
    projectId,
    proposalId,
    status,
    changedFields: safeChangedFields(payload.changed_fields),
    previousVersion: safeOptionalInteger(payload.previous_version),
    version: safeInteger(payload.version, 1),
    reviewedAt: boundedText(payload.reviewed_at, 80),
    canonicalState,
  };
}

export function normalizeProjectStateProposalUndo(
  payload,
  expectedProjectId,
  expectedProposalId,
  expectedVersion
) {
  if (!payload || typeof payload !== 'object') return null;
  const projectId = boundedText(payload.project_id, 160);
  const proposalId = boundedText(payload.id, 160);
  const status = boundedText(payload.status, 32);
  const version = strictPositiveInteger(payload.version);
  const previousVersion = strictPositiveInteger(payload.previous_version);
  const canonicalState = payload.canonical_state
    ? normalizeProjectState(payload.canonical_state, projectId)
    : null;
  if (
    !projectId
    || !proposalId
    || projectId !== expectedProjectId
    || proposalId !== expectedProposalId
    || status !== 'undone'
    || !Number.isInteger(expectedVersion)
    || expectedVersion < 1
    || previousVersion !== expectedVersion
    || !version
    || version <= expectedVersion
    || !canonicalState
    || canonicalState.readOnly !== true
    || canonicalState.projectId !== projectId
    || canonicalState.version !== version
  ) return null;
  return {
    projectId,
    proposalId,
    status,
    changedFields: safeChangedFields(payload.changed_fields),
    previousVersion,
    version,
    undoneAt: boundedText(payload.undone_at || payload.reviewed_at, 80),
    canonicalState,
  };
}

export async function fetchProjectStateProposals(api, projectId, options = {}) {
  const normalizedProjectId = requiredIdentifier(projectId, 'project');
  const payload = await api.get(
    `/projects/${encodeURIComponent(normalizedProjectId)}/state-proposals`,
    options
  );
  const result = normalizeProjectStateProposalList(payload, normalizedProjectId);
  if (!result || result.readOnly !== true) throw new Error('invalid project state proposal list');
  return result;
}

export async function fetchCanonicalProjectState(api, projectId, options = {}) {
  const normalizedProjectId = requiredIdentifier(projectId, 'project');
  const payload = await api.get(`/projects/${encodeURIComponent(normalizedProjectId)}/state`, options);
  const result = normalizeProjectState(payload, normalizedProjectId);
  if (!result || result.readOnly !== true) throw new Error('invalid canonical project state');
  return result;
}

export async function applyProjectStateProposal(api, projectId, proposalId, expectedVersion, options = {}) {
  const normalizedProjectId = requiredIdentifier(projectId, 'project');
  const normalizedProposalId = requiredIdentifier(proposalId, 'proposal');
  if (!Number.isInteger(expectedVersion) || expectedVersion < 1) {
    throw new Error('invalid expected project state version');
  }
  const payload = await api.post(
    `/projects/${encodeURIComponent(normalizedProjectId)}/state-proposals/${encodeURIComponent(normalizedProposalId)}/apply`,
    { confirm: true, expected_version: expectedVersion },
    options
  );
  const result = normalizeProjectStateProposalDecision(payload, normalizedProjectId, normalizedProposalId);
  if (!result || result.status !== 'applied') throw new Error('invalid project state apply response');
  return result;
}

export async function rejectProjectStateProposal(api, projectId, proposalId, options = {}) {
  const normalizedProjectId = requiredIdentifier(projectId, 'project');
  const normalizedProposalId = requiredIdentifier(proposalId, 'proposal');
  const payload = await api.post(
    `/projects/${encodeURIComponent(normalizedProjectId)}/state-proposals/${encodeURIComponent(normalizedProposalId)}/reject`,
    { confirm: true },
    options
  );
  const result = normalizeProjectStateProposalDecision(payload, normalizedProjectId, normalizedProposalId);
  if (!result || result.status !== 'rejected') throw new Error('invalid project state reject response');
  return result;
}

export async function undoProjectStateProposal(
  api,
  projectId,
  proposalId,
  expectedVersion,
  reason,
  options = {}
) {
  const normalizedProjectId = requiredIdentifier(projectId, 'project');
  const normalizedProposalId = requiredIdentifier(proposalId, 'proposal');
  if (!Number.isInteger(expectedVersion) || expectedVersion < 1) {
    throw new Error('invalid expected project state version');
  }
  const normalizedReason = boundedMutationReason(reason);
  const payload = await api.post(
    `/projects/${encodeURIComponent(normalizedProjectId)}/state-proposals/${encodeURIComponent(normalizedProposalId)}/undo`,
    { confirm: true, expected_version: expectedVersion, reason: normalizedReason },
    options
  );
  const result = normalizeProjectStateProposalUndo(
    payload,
    normalizedProjectId,
    normalizedProposalId,
    expectedVersion
  );
  if (!result) throw new Error('invalid project state undo response');
  return result;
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

function normalizeProposalItem(payload, expectedProjectId) {
  if (!payload || typeof payload !== 'object') return null;
  const proposalId = boundedText(payload.id, 160);
  const projectId = boundedText(payload.project_id, 160);
  const status = boundedText(payload.status, 32);
  if (!proposalId || projectId !== expectedProjectId || !REVIEW_STATUSES.has(status)) return null;

  const rawChanges = payload.changes && typeof payload.changes === 'object' ? payload.changes : {};
  const changedFields = safeChangedFields(payload.changed_fields)
    .filter((field) => Object.prototype.hasOwnProperty.call(rawChanges, field));
  const changes = {};
  changedFields.forEach((field) => {
    if (LIST_FIELDS.includes(field) || field === 'source_refs') {
      changes[field] = boundedReviewList(rawChanges[field], field === 'source_refs' ? 240 : MAX_ITEM_LENGTH);
    } else {
      changes[field] = boundedReviewText(rawChanges[field], TEXT_LIMITS[field]);
    }
  });
  return {
    id: proposalId,
    projectId,
    status,
    changedFields,
    changes,
    reason: boundedReviewText(payload.reason, TEXT_LIMITS.reason),
    source: boundedReviewText(payload.source, 80),
    createdAt: boundedText(payload.created_at, 80),
    reviewedAt: boundedText(payload.reviewed_at, 80),
    appliedVersion: safeOptionalInteger(payload.applied_version),
    undoAvailable: status === 'applied' && payload.undo_available === true,
    undoneAt: boundedText(payload.undone_at, 80),
  };
}

function safeChangedFields(value) {
  const fields = Array.isArray(value) ? value : [];
  return [...new Set(fields.map((field) => String(field || '')).filter((field) => REVIEW_FIELDS.includes(field)))].sort();
}

function boundedReviewList(value, limit) {
  return (Array.isArray(value) ? value : [])
    .map((item) => boundedReviewText(item, limit))
    .filter(Boolean)
    .slice(0, 50);
}

function boundedReviewText(value, limit) {
  const text = boundedText(value, limit);
  if (SENSITIVE_VALUE_RE.test(text)) return '[hassas görünümlü değer]';
  return text
    .replace(ABSOLUTE_PATH_RE, (match, prefix) => `${prefix}[özel_yol]`)
    .replace(PRIVATE_DATA_RE, '[özel_veri]');
}

function requiredIdentifier(value, label) {
  const identifier = boundedText(value, 160);
  if (!identifier) throw new Error(`invalid ${label} identifier`);
  return identifier;
}

function boundedMutationReason(value) {
  const reason = boundedText(value, TEXT_LIMITS.reason);
  if (!reason) throw new Error('project state undo reason is required');
  if (SENSITIVE_VALUE_RE.test(reason) || MUTATION_PRIVATE_PATH_RE.test(reason) || MUTATION_PRIVATE_DATA_RE.test(reason)) {
    throw new Error('project state undo reason contains private-looking data');
  }
  return reason;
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

function safeOptionalInteger(value) {
  const number = Number(value);
  return Number.isInteger(number) && number > 0 ? number : null;
}

function strictPositiveInteger(value) {
  const number = Number(value);
  return Number.isInteger(number) && number > 0 ? number : null;
}
