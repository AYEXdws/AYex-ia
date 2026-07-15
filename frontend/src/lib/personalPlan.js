const ITEM_TYPES = new Set(['goal', 'task', 'routine']);
const PROPOSAL_STATUSES = new Set(['pending_review', 'applied', 'rejected', 'undone']);
const PROPOSAL_OPERATIONS = new Set(['create', 'update']);
const MAX_ITEMS = 200;
const MAX_PROPOSALS = 50;
const MAX_CHANGE_FIELDS = 14;

const FIELD_LIMITS = Object.freeze({
  id: 160,
  item_type: 24,
  title: 160,
  status: 40,
  summary: 1000,
  project_id: 160,
  goal_id: 160,
  horizon: 120,
  success_criteria: 500,
  due_at: 80,
  blocker: 500,
  cadence: 160,
  next_occurrence: 80,
  created_at: 80,
  updated_at: 80,
});

export const PERSONAL_PLAN_FIELDS = Object.freeze([
  'id',
  'item_type',
  'title',
  'status',
  'priority',
  'summary',
  'project_id',
  'goal_id',
  'horizon',
  'success_criteria',
  'due_at',
  'blocker',
  'cadence',
  'next_occurrence',
  'completion_count',
  'version',
  'created_at',
  'updated_at',
]);

export const PERSONAL_PLAN_CHANGE_FIELDS = Object.freeze([
  'item_type',
  'title',
  'status',
  'priority',
  'summary',
  'project_id',
  'goal_id',
  'horizon',
  'success_criteria',
  'due_at',
  'blocker',
  'cadence',
  'next_occurrence',
  'completion_count',
]);

const CHANGE_FIELD_SET = new Set(PERSONAL_PLAN_CHANGE_FIELDS);
const SENSITIVE_VALUE_RE = /(authorization\s*:\s*bearer|api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)/i;
const ABSOLUTE_PATH_RE = /(^|\s)(?:\/Users\/|\/home\/|\/var\/|\/private\/|~\/)[^\s]+/g;
const PRIVATE_DATA_RE = /(?:\.env|\.ayex)(?:[/\\][^\s]*)?/gi;
const MUTATION_PRIVATE_PATH_RE = /(^|\s)(?:\/Users\/|\/home\/|\/var\/|\/private\/|~\/)[^\s]+/i;
const MUTATION_PRIVATE_DATA_RE = /(?:\.env|\.ayex)(?:[/\\][^\s]*)?/i;

export function emptyPersonalPlanDraft() {
  return {
    title: '',
    priority: '3',
    summary: '',
    projectId: '',
    goalId: '',
    horizon: '',
    successCriteria: '',
    dueAt: '',
    blocker: '',
    cadence: '',
    nextOccurrence: '',
  };
}

export function normalizePersonalState(payload) {
  if (!payload || typeof payload !== 'object' || payload.read_only === false) return null;
  const rawItems = Array.isArray(payload.items)
    ? payload.items
    : ['goals', 'tasks', 'routines'].flatMap((key) => (Array.isArray(payload[key]) ? payload[key] : []));
  const items = rawItems
    .slice(0, MAX_ITEMS)
    .map((item) => normalizePersonalItem(item))
    .filter(Boolean);
  return {
    ok: payload.ok !== false,
    readOnly: payload.read_only !== false,
    items,
  };
}

export function normalizePersonalItem(payload, expectedType = '', expectedId = '') {
  if (!payload || typeof payload !== 'object') return null;
  const id = boundedText(payload.id, FIELD_LIMITS.id);
  const itemType = normalizeItemType(payload.item_type);
  const version = strictPositiveInteger(payload.version);
  if (
    !id
    || !itemType
    || !version
    || (expectedType && itemType !== expectedType)
    || (expectedId && id !== expectedId)
  ) return null;

  return {
    id,
    itemType,
    title: safeReviewText(payload.title, FIELD_LIMITS.title) || 'Adsız kayıt',
    status: safeReviewText(payload.status, FIELD_LIMITS.status),
    priority: boundedInteger(payload.priority, 1, 5, 3),
    summary: safeReviewText(payload.summary, FIELD_LIMITS.summary),
    projectId: safeReviewText(payload.project_id, FIELD_LIMITS.project_id),
    goalId: safeReviewText(payload.goal_id, FIELD_LIMITS.goal_id),
    horizon: safeReviewText(payload.horizon, FIELD_LIMITS.horizon),
    successCriteria: safeReviewText(payload.success_criteria, FIELD_LIMITS.success_criteria),
    dueAt: safeReviewText(payload.due_at, FIELD_LIMITS.due_at),
    blocker: safeReviewText(payload.blocker, FIELD_LIMITS.blocker),
    cadence: safeReviewText(payload.cadence, FIELD_LIMITS.cadence),
    nextOccurrence: safeReviewText(payload.next_occurrence, FIELD_LIMITS.next_occurrence),
    completionCount: boundedInteger(payload.completion_count, 0, 1_000_000, 0),
    version,
    createdAt: boundedText(payload.created_at, FIELD_LIMITS.created_at),
    updatedAt: boundedText(payload.updated_at, FIELD_LIMITS.updated_at),
  };
}

export function normalizePersonalStateProposalList(payload) {
  if (!payload || typeof payload !== 'object' || payload.read_only === false) return null;
  const proposals = (Array.isArray(payload.proposals) ? payload.proposals : [])
    .slice(0, MAX_PROPOSALS)
    .map((item) => normalizeProposalItem(item))
    .filter(Boolean);
  return {
    ok: payload.ok !== false,
    readOnly: payload.read_only !== false,
    proposals,
  };
}

export function normalizeProposalItem(payload) {
  if (!payload || typeof payload !== 'object') return null;
  const id = boundedText(payload.id, FIELD_LIMITS.id);
  const status = boundedText(payload.status, 32);
  const operation = normalizeOperation(payload.operation || 'create');
  const rawChanges = objectValue(payload.changes || payload.item || payload.proposal);
  const itemType = normalizeItemType(payload.item_type || rawChanges.item_type);
  const itemId = boundedText(payload.item_id || rawChanges.id, FIELD_LIMITS.id);
  const rawExpectedVersion = payload.expected_version ?? payload.base_version;
  const expectedVersion = rawExpectedVersion == null && operation === 'create'
    ? 0
    : strictNonNegativeInteger(rawExpectedVersion);

  if (
    !id
    || !itemType
    || !PROPOSAL_STATUSES.has(status)
    || !operation
    || expectedVersion == null
    || (operation !== 'create' && !itemId)
    || (rawChanges.item_type && normalizeItemType(rawChanges.item_type) !== itemType)
    || (payload.item_id && rawChanges.id && boundedText(rawChanges.id, FIELD_LIMITS.id) !== itemId)
    || (rawChanges.version != null && strictNonNegativeInteger(rawChanges.version) !== expectedVersion)
  ) return null;

  const requestedFields = Array.isArray(payload.changed_fields)
    ? payload.changed_fields
    : Object.keys(rawChanges);
  const changedFields = [...new Set(requestedFields.map((field) => String(field || '').trim()))]
    .filter((field) => CHANGE_FIELD_SET.has(field) && Object.prototype.hasOwnProperty.call(rawChanges, field))
    .slice(0, MAX_CHANGE_FIELDS);
  const changes = {};
  changedFields.forEach((field) => {
    const value = normalizeChangeValue(field, rawChanges[field]);
    if (value !== null) changes[field] = value;
  });
  const safeChangedFields = changedFields.filter((field) => Object.prototype.hasOwnProperty.call(changes, field));
  if (!safeChangedFields.length) return null;

  const appliedVersion = strictPositiveInteger(payload.applied_version);
  return {
    id,
    itemId,
    itemType,
    operation,
    status,
    expectedVersion,
    appliedVersion,
    undoAvailable: status === 'applied' && payload.undo_available === true && Boolean(itemId && appliedVersion),
    changedFields: safeChangedFields,
    changes,
    createdAt: boundedText(payload.created_at, FIELD_LIMITS.created_at),
    reviewedAt: boundedText(payload.reviewed_at, FIELD_LIMITS.updated_at),
    undoneAt: boundedText(payload.undone_at, FIELD_LIMITS.updated_at),
  };
}

export function buildPersonalStateProposal(itemType, draft) {
  const normalizedType = normalizeItemType(itemType);
  if (!normalizedType) return { payload: null, error: 'Geçerli bir plan türü seçilmeli.' };
  const title = boundedMutationText(draft?.title, FIELD_LIMITS.title);
  if (!title) return { payload: null, error: 'Başlık gerekli.' };

  const payload = { item_type: normalizedType, title };
  const priority = boundedInteger(draft?.priority, 1, 5, null);
  if (priority != null) payload.priority = priority;
  assignMutationText(payload, 'summary', draft?.summary);

  if (normalizedType === 'goal') {
    assignMutationText(payload, 'horizon', draft?.horizon);
    assignMutationText(payload, 'success_criteria', draft?.successCriteria);
  } else if (normalizedType === 'task') {
    assignMutationText(payload, 'project_id', draft?.projectId);
    assignMutationText(payload, 'goal_id', draft?.goalId);
    assignMutationText(payload, 'due_at', draft?.dueAt);
    assignMutationText(payload, 'blocker', draft?.blocker);
  } else {
    assignMutationText(payload, 'cadence', draft?.cadence);
    assignMutationText(payload, 'next_occurrence', draft?.nextOccurrence);
  }
  return { payload, error: '' };
}

export async function fetchPersonalState(api, options = {}) {
  const payload = await api.get('/personal/state', options);
  const result = normalizePersonalState(payload);
  if (!result || result.readOnly !== true) throw new Error('invalid personal state response');
  return result;
}

export async function fetchPersonalStateProposals(api, options = {}) {
  const payload = await api.get('/personal/state-proposals', options);
  const result = normalizePersonalStateProposalList(payload);
  if (!result || result.readOnly !== true) throw new Error('invalid personal proposal response');
  return result;
}

export async function loadPersonalPlanData(api, options = {}) {
  const [stateResult, proposalResult] = await Promise.allSettled([
    fetchPersonalState(api, options),
    fetchPersonalStateProposals(api, options),
  ]);
  return {
    state: stateResult.status === 'fulfilled' ? stateResult.value : null,
    proposals: proposalResult.status === 'fulfilled' ? proposalResult.value : null,
    stateError: stateResult.status === 'rejected',
    proposalError: proposalResult.status === 'rejected',
    partial: stateResult.status === 'rejected' || proposalResult.status === 'rejected',
  };
}

export async function createPersonalStateProposal(api, itemType, draft, options = {}) {
  const built = buildPersonalStateProposal(itemType, draft);
  if (!built.payload) throw new Error(built.error || 'invalid personal state proposal');
  const payload = await api.post('/personal/state-proposals', built.payload, options);
  const proposalId = boundedText(payload?.id, FIELD_LIMITS.id);
  const responseType = normalizeItemType(payload?.item_type);
  const status = boundedText(payload?.status, 32);
  const expectedVersion = payload?.expected_version == null
    ? 0
    : strictNonNegativeInteger(payload.expected_version);
  if (
    payload?.proposal_only !== true
    || !proposalId
    || responseType !== built.payload.item_type
    || status !== 'pending_review'
    || expectedVersion !== 0
  ) throw new Error('invalid personal proposal creation response');
  return { id: proposalId, itemType: responseType, status, expectedVersion };
}

export async function applyPersonalStateProposal(api, proposal, options = {}) {
  const binding = requiredProposalBinding(proposal, { allowApplied: false });
  const payload = await api.post(
    `/personal/state-proposals/${encodeURIComponent(binding.id)}/apply`,
    { confirm: true, expected_version: binding.expectedVersion },
    options
  );
  const result = normalizeProposalDecision(payload, binding, 'applied');
  if (!result) throw new Error('invalid personal proposal apply response');
  return result;
}

export async function rejectPersonalStateProposal(api, proposal, options = {}) {
  const binding = requiredProposalBinding(proposal, { allowApplied: false });
  const payload = await api.post(
    `/personal/state-proposals/${encodeURIComponent(binding.id)}/reject`,
    { confirm: true },
    options
  );
  const result = normalizeProposalDecision(payload, binding, 'rejected');
  if (!result) throw new Error('invalid personal proposal reject response');
  return result;
}

export async function undoPersonalStateProposal(api, proposal, reason, options = {}) {
  const binding = requiredProposalBinding(proposal, { allowApplied: true });
  const expectedVersion = strictPositiveInteger(proposal?.appliedVersion);
  if (!proposal?.itemId || !expectedVersion || proposal?.undoAvailable !== true) {
    throw new Error('personal proposal is not safely undoable');
  }
  const normalizedReason = boundedMutationText(reason, 500);
  if (normalizedReason.length < 3) throw new Error('personal proposal undo reason is required');
  const undoBinding = { ...binding, expectedVersion, itemId: proposal.itemId };
  const payload = await api.post(
    `/personal/state-proposals/${encodeURIComponent(binding.id)}/undo`,
    { confirm: true, expected_version: expectedVersion, reason: normalizedReason },
    options
  );
  const result = normalizeProposalDecision(payload, undoBinding, 'undone');
  if (!result) throw new Error('invalid personal proposal undo response');
  return result;
}

export function personalPlanErrorMessage(error, action = '') {
  if (error?.status === 409) {
    return 'Plan kaydı değişmiş. Bilgiler yenilendi; işlem yapılmadı.';
  }
  if (action === 'create') return 'Teklif oluşturulamadı. Plan kaydı değiştirilmedi.';
  return 'İşlem doğrulanamadı. Plan görünümü korunuyor.';
}

function normalizeProposalDecision(payload, binding, expectedStatus) {
  if (!payload || typeof payload !== 'object') return null;
  const proposalId = boundedText(payload.id, FIELD_LIMITS.id);
  const itemType = normalizeItemType(payload.item_type);
  const status = boundedText(payload.status, 32);
  const responseItemId = boundedText(payload.item_id, FIELD_LIMITS.id);
  const responseExpectedVersion = payload.expected_version == null
    ? null
    : strictNonNegativeInteger(payload.expected_version);
  if (
    proposalId !== binding.id
    || itemType !== binding.itemType
    || status !== expectedStatus
    || (binding.itemId && responseItemId && responseItemId !== binding.itemId)
    || (responseExpectedVersion != null && responseExpectedVersion !== binding.expectedVersion)
  ) return null;

  if (expectedStatus === 'rejected') {
    return { proposalId, itemId: responseItemId || binding.itemId, itemType, status };
  }

  const previousVersion = strictNonNegativeInteger(payload.previous_version);
  const version = strictPositiveInteger(payload.version);
  if (previousVersion !== binding.expectedVersion || !version || version <= binding.expectedVersion) return null;

  const rawItem = objectValue(payload.item || payload.canonical_item);
  const itemId = responseItemId || boundedText(rawItem.id, FIELD_LIMITS.id);
  if (!itemId || (binding.itemId && itemId !== binding.itemId)) return null;
  const item = Object.keys(rawItem).length
    ? normalizePersonalItem(rawItem, binding.itemType, itemId)
    : null;
  if (item && item.version !== version) return null;
  if (expectedStatus === 'applied' && !item) return null;
  return { proposalId, itemId, itemType, status, previousVersion, version, item };
}

function requiredProposalBinding(proposal, { allowApplied }) {
  const id = boundedText(proposal?.id, FIELD_LIMITS.id);
  const itemId = boundedText(proposal?.itemId, FIELD_LIMITS.id);
  const itemType = normalizeItemType(proposal?.itemType);
  const expectedVersion = strictNonNegativeInteger(proposal?.expectedVersion);
  const expectedStatus = allowApplied ? 'applied' : 'pending_review';
  if (!id || !itemType || expectedVersion == null || proposal?.status !== expectedStatus) {
    throw new Error('invalid personal proposal binding');
  }
  return { id, itemId, itemType, expectedVersion };
}

function normalizeChangeValue(field, value) {
  if (field === 'item_type') return normalizeItemType(value);
  if (field === 'priority') return boundedInteger(value, 1, 5, null);
  if (field === 'completion_count') return boundedInteger(value, 0, 1_000_000, null);
  return safeReviewText(value, FIELD_LIMITS[field] || 500);
}

function assignMutationText(payload, field, value) {
  const text = boundedMutationText(value, FIELD_LIMITS[field] || 500);
  if (text) payload[field] = text;
}

function boundedMutationText(value, limit) {
  const text = boundedText(value, limit);
  if (
    SENSITIVE_VALUE_RE.test(text)
    || MUTATION_PRIVATE_PATH_RE.test(text)
    || MUTATION_PRIVATE_DATA_RE.test(text)
  ) throw new Error('plan input contains private-looking data');
  return text;
}

function safeReviewText(value, limit) {
  const text = boundedText(value, limit);
  if (SENSITIVE_VALUE_RE.test(text)) return '[hassas görünümlü değer]';
  return text
    .replace(ABSOLUTE_PATH_RE, (match, prefix) => `${prefix}[özel_yol]`)
    .replace(PRIVATE_DATA_RE, '[özel_veri]');
}

function normalizeItemType(value) {
  const itemType = String(value || '').trim().toLowerCase();
  return ITEM_TYPES.has(itemType) ? itemType : '';
}

function normalizeOperation(value) {
  const operation = String(value || '').trim().toLowerCase();
  return PROPOSAL_OPERATIONS.has(operation) ? operation : '';
}

function objectValue(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function boundedText(value, limit) {
  return String(value ?? '').replace(/\s+/g, ' ').trim().slice(0, limit);
}

function boundedInteger(value, minimum, maximum, fallback) {
  const number = Number(value);
  return Number.isInteger(number) && number >= minimum && number <= maximum ? number : fallback;
}

function strictPositiveInteger(value) {
  return boundedInteger(value, 1, Number.MAX_SAFE_INTEGER, null);
}

function strictNonNegativeInteger(value) {
  return boundedInteger(value, 0, Number.MAX_SAFE_INTEGER, null);
}
