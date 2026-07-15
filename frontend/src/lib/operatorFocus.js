export const OPERATOR_FOCUS_LIMITS = Object.freeze({
  focus: 240,
  whyItMatters: 500,
  personalItemId: 160,
});

const PERSONAL_ITEM_TYPES = new Set(['goal', 'task', 'routine']);
const SENSITIVE_VALUE_RE = /(authorization\s*:\s*bearer|bearer\s+[a-z0-9._-]+|api[_-]?key\s*[:=]|token\s*[:=]|password\s*[:=]|pass\s*[:=]|secret\s*[:=]|credential\s*[:=]|-----begin [a-z ]*private key-----)/i;
const PRIVATE_PATH_RE = /(^|[^\w:/])(?:\/|~\/)[^\s]+|(^|[^\w])[a-z]:[\\/][^\s]+/i;
const PRIVATE_DATA_RE = /(?:\.env|\.ayex)(?:[/\\][^\s]*)?/i;

export class OperatorFocusClientError extends Error {
  constructor(code) {
    super(code);
    this.name = 'OperatorFocusClientError';
    this.code = code;
  }
}

export function buildOperatorFocusPayload(draft) {
  const focus = mutationText(draft?.focus, OPERATOR_FOCUS_LIMITS.focus, 'focus_invalid');
  const whyItMatters = mutationText(
    draft?.whyItMatters,
    OPERATOR_FOCUS_LIMITS.whyItMatters,
    'why_invalid'
  );
  const personalItemId = optionalMutationText(
    draft?.personalItemId,
    OPERATOR_FOCUS_LIMITS.personalItemId
  );
  const personalItemType = String(draft?.personalItemType || '').trim().toLowerCase();

  if (Boolean(personalItemId) !== Boolean(personalItemType)) {
    throw new OperatorFocusClientError('personal_binding_invalid');
  }
  if (personalItemType && !PERSONAL_ITEM_TYPES.has(personalItemType)) {
    throw new OperatorFocusClientError('personal_binding_invalid');
  }

  const payload = { focus, why_it_matters: whyItMatters };
  if (personalItemId) {
    payload.personal_item_id = personalItemId;
    payload.personal_item_type = personalItemType;
  }
  return payload;
}

export async function pinOperatorFocus(api, draft, options = {}) {
  const payload = buildOperatorFocusPayload(draft);
  const response = await api.post('/operator/focus', payload, options);
  if (response?.pinned !== true || response?.source !== 'user_pinned') {
    throw new OperatorFocusClientError('mutation_unconfirmed');
  }

  const snapshot = await readCanonicalSnapshot(api, options);
  const focus = snapshot.focus;
  if (
    focus.source !== 'user_pinned'
    || normalizedText(focus.today_focus) !== payload.focus
    || normalizedText(focus.why_it_matters) !== payload.why_it_matters
  ) {
    throw new OperatorFocusClientError('snapshot_unconfirmed');
  }
  return snapshot;
}

export async function clearOperatorFocus(api, options = {}) {
  const response = await api.request('/operator/focus', { ...options, method: 'DELETE' });
  if (response?.pinned !== false || response?.source !== 'none') {
    throw new OperatorFocusClientError('mutation_unconfirmed');
  }

  const snapshot = await readCanonicalSnapshot(api, options);
  if (snapshot.focus.source === 'user_pinned') {
    throw new OperatorFocusClientError('snapshot_unconfirmed');
  }
  return snapshot;
}

export function operatorFocusErrorMessage(error, action = 'pin') {
  if (error?.code === 'private_input') {
    return 'Özel yol, .env/.ayex veya erişim bilgisi içeren metin sabitlenemez.';
  }
  if (error?.code === 'focus_invalid') return 'Bugünkü odak 1-240 karakter olmalı.';
  if (error?.code === 'why_invalid') return 'Neden önemli alanı 1-500 karakter olmalı.';
  if (error?.code === 'personal_binding_invalid') {
    return 'Plan kaydı bağlantısı doğrulanamadı. Bağlantıyı kaldırıp yeniden dene.';
  }
  if (error?.code === 'mutation_unconfirmed' || error?.code === 'snapshot_unconfirmed') {
    return 'Değişiklik güncel günlük özetle doğrulanamadı. Mevcut görünüm korunuyor.';
  }
  if (error?.status === 404 || error?.status === 409) {
    return 'Bağlı plan kaydı değişmiş olabilir. Odak değiştirilmedi; planı yenileyip tekrar dene.';
  }
  return action === 'clear'
    ? 'Sabit odak kaldırılamadı. Mevcut görünüm korunuyor.'
    : 'Odak sabitlenemedi. Mevcut görünüm korunuyor.';
}

async function readCanonicalSnapshot(api, options) {
  let snapshot;
  try {
    snapshot = await api.get('/operator/snapshot', options);
  } catch {
    throw new OperatorFocusClientError('snapshot_unconfirmed');
  }
  if (!snapshot || typeof snapshot !== 'object' || !isObject(snapshot.focus)) {
    throw new OperatorFocusClientError('snapshot_unconfirmed');
  }
  return snapshot;
}

function mutationText(value, limit, code) {
  const text = normalizedText(value);
  if (!text || text.length > limit) throw new OperatorFocusClientError(code);
  assertPublicText(text);
  return text;
}

function optionalMutationText(value, limit) {
  const text = normalizedText(value);
  if (text.length > limit) throw new OperatorFocusClientError('personal_binding_invalid');
  if (text) assertPublicText(text);
  return text;
}

function assertPublicText(text) {
  if (SENSITIVE_VALUE_RE.test(text) || PRIVATE_PATH_RE.test(text) || PRIVATE_DATA_RE.test(text)) {
    throw new OperatorFocusClientError('private_input');
  }
}

function normalizedText(value) {
  return String(value ?? '').replace(/\s+/g, ' ').trim();
}

function isObject(value) {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}
