import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const panelSource = readFileSync(
  new URL('../src/components/RepoIntelligencePanel.jsx', import.meta.url),
  'utf8'
);
const helperStart = panelSource.indexOf('export const REPO_READER_LIMIT');

assert.notEqual(helperStart, -1, 'Repo Intelligence helpers must remain exportable');

const helperSource = panelSource
  .slice(helperStart)
  .replace(/^export /gm, '');
const loadHelpers = new Function(`
  ${helperSource}
  return {
    REPO_READER_LIMIT,
    REPO_RISK_LIMIT,
    REPO_AREA_LIMIT,
    normalizeRepoObservation,
    normalizeRepoProposal,
    normalizeFreshness,
    normalizeScanBudget,
    normalizeAreaCounts,
    normalizeReaderItems,
    safeDisplayText,
    safeArea,
    uniqueAreas
  };
`);
const {
  REPO_READER_LIMIT,
  REPO_RISK_LIMIT,
  REPO_AREA_LIMIT,
  normalizeRepoObservation,
  normalizeRepoProposal,
  normalizeFreshness,
  normalizeScanBudget,
  normalizeAreaCounts,
  normalizeReaderItems,
  safeDisplayText,
  safeArea,
  uniqueAreas,
} = loadHelpers();

const NOW = Date.parse('2026-07-14T12:00:00.000Z');

test('missing observation data fails softly without inventing freshness or coverage', () => {
  const observation = normalizeRepoObservation(null, NOW);

  assert.equal(observation.readOnly, false);
  assert.equal(observation.freshness, 'unknown');
  assert.equal(observation.freshnessLabel, 'Belirsiz');
  assert.equal(observation.coverageLabel, 'Belirsiz');
  assert.equal(observation.budgetLabel, 'Bilgi yok');
  assert.equal(observation.totalFiles, 0);
  assert.deepEqual(observation.readers, []);
  assert.deepEqual(observation.areas, []);
});

test('freshness is explicit when available and otherwise derived from bounded age windows', () => {
  assert.equal(normalizeFreshness('stale', '', NOW).state, 'stale');
  assert.equal(normalizeFreshness({ state: 'fresh' }, '', NOW).state, 'fresh');
  assert.equal(normalizeFreshness('', '2026-07-14T11:30:00.000Z', NOW).state, 'fresh');
  assert.equal(normalizeFreshness('', '2026-07-14T08:00:00.000Z', NOW).state, 'aging');
  assert.equal(normalizeFreshness('', '2026-07-12T08:00:00.000Z', NOW).state, 'stale');
});

test('naive backend timestamps are interpreted as UTC', () => {
  const normalized = normalizeRepoObservation({
    read_only: true,
    created_at: '2026-07-14T12:00:00',
    freshness_status: 'fresh',
  }, Date.parse('2026-07-14T12:00:30Z'));

  assert.equal(normalized.observedAtLabel, 'Az önce gözlemlendi.');
});

test('known safe repo risks are shown in Turkish', () => {
  const normalized = normalizeRepoObservation({
    read_only: true,
    freshness_status: 'fresh',
    risk_flags: [
      '.env exists but is not read',
      '.ayex exists; raw runtime content is not read',
      'working tree has 11 changed entries',
    ],
  });

  assert.deepEqual(normalized.risks, [
    'Yerel ortam dosyası var; içeriği okunmuyor.',
    'Yerel çalışma verisi var; ham içerik okunmuyor.',
    'Çalışma alanında 11 değişiklik var.',
  ]);
});

test('partial and exhausted observations are never presented as complete', () => {
  const observation = normalizeRepoObservation({
    read_only: true,
    observation_id: 'obs_safe_1',
    status: 'completed',
    created_at: '2026-07-14T11:55:00.000Z',
    partial: true,
    freshness_status: 'partial',
    partial_reasons: ['duration_limit'],
    scan_budget: {
      exhausted: true,
      files_seen: 180,
      max_files: 180,
      elapsed_ms: 750,
      max_duration_ms: 750,
    },
  }, NOW);

  assert.equal(observation.readOnly, true);
  assert.equal(observation.freshness, 'partial');
  assert.equal(observation.freshnessLabel, 'Kısmi gözlem');
  assert.equal(observation.partial, true);
  assert.equal(observation.proposalReady, false);
  assert.equal(observation.coverageLabel, 'Kısmi gözlem');
  assert.equal(observation.coverageReason, 'duration limit');
  assert.equal(observation.budgetExhausted, true);
  assert.equal(observation.budgetLabel, 'Sınıra ulaştı');
  assert.match(observation.budgetDetail, /180\/180 dosya/);
  assert.match(observation.budgetDetail, /750\/750 ms/);
});

test('change proposal requires a fresh complete read-only observation', () => {
  const ready = normalizeRepoObservation({
    read_only: true,
    observation_id: 'obs_ready_1',
    freshness_status: 'fresh',
    partial: false,
    scan_budget: { files_seen: 10, max_files: 100, exhausted: false },
  }, NOW);
  const stale = normalizeRepoObservation({
    read_only: true,
    observation_id: 'obs_stale_1',
    freshness_status: 'stale',
    partial: false,
    scan_budget: { files_seen: 10, max_files: 100, exhausted: false },
  }, NOW);

  assert.equal(ready.proposalReady, true);
  assert.equal(ready.proposalUnavailableReason, '');
  assert.equal(stale.proposalReady, false);
  assert.match(stale.proposalUnavailableReason, /güncel, tam ve salt okunur/);
});

test('backend freshness_status is the canonical freshness field', () => {
  const observation = normalizeRepoObservation({
    freshness_status: 'stale',
    freshness: 'fresh',
    created_at: '2026-07-14T11:59:00.000Z',
  }, NOW);

  assert.equal(observation.freshness, 'stale');
  assert.equal(observation.freshnessLabel, 'Eski gözlem');
});

test('completed job status alone does not claim full scan coverage', () => {
  const observation = normalizeRepoObservation({
    read_only: true,
    observation_id: 'obs_without_budget_contract',
    status: 'completed',
    created_at: '2026-07-14T11:55:00.000Z',
  }, NOW);

  assert.equal(observation.coverageLabel, 'Belirsiz');
  assert.equal(observation.coverageReason, 'Backend kapsam bilgisi sağlamadı.');
  assert.equal(observation.budgetLabel, 'Bilgi yok');
});

test('sensitive-looking text and raw paths are replaced instead of rendered', () => {
  assert.equal(
    safeDisplayText('AYEX_JWT_SECRET=sensitive-looking value', 'kapalı'),
    'kapalı'
  );
  assert.equal(
    safeDisplayText('Inspect backend/src/private.py for details', 'kapalı'),
    'kapalı'
  );
  assert.equal(safeDisplayText('const privateValue = readSource()', 'kapalı'), 'kapalı');
  assert.equal(safeDisplayText('diff --git a/private b/private', 'kapalı'), 'kapalı');
  assert.equal(
    safeDisplayText('Mimari görünürlük güncel ve sınırlandırılmıştır.', 'kapalı'),
    'Mimari görünürlük güncel ve sınırlandırılmıştır.'
  );

  const observation = normalizeRepoObservation({
    summary: 'Read /Users/operator/private/source.py now',
    risk_flags: [
      'Credential token may be present',
      'Mimari katmanlar arasında sözleşme riski var.',
    ],
  }, NOW);
  assert.equal(observation.summary, 'Güvenli repo özeti bulunamadı.');
  assert.equal(observation.risks.length, 2);
  assert.doesNotMatch(observation.risks.join(' '), /credential|token|private|\/users/i);
});

test('area and reader normalization expose safe product areas, never full file paths', () => {
  assert.deepEqual(safeArea('backend/src/routes/chat.py'), { key: 'backend', label: 'Backend' });
  assert.deepEqual(safeArea('.env'), { key: 'protected', label: 'Korunan alan' });
  assert.deepEqual(safeArea('.ayex/private/state.json'), { key: 'protected', label: 'Korunan alan' });

  const areas = normalizeAreaCounts({
    backend: 12,
    frontend: 9,
    docs: 3,
    '.env': 1,
    '.ayex': 8,
    malformed: -2,
  });
  assert.deepEqual(areas.map((area) => area.label), ['Backend', 'Frontend', 'Dokümantasyon']);
  assert.ok(areas.length <= REPO_AREA_LIMIT);

  const readers = normalizeReaderItems(Array.from({ length: REPO_READER_LIMIT + 3 }, (_, index) => ({
    path: index === 0 ? 'frontend/src/App.jsx' : 'backend/src/routes/chat.py',
    purpose: 'Sınırlandırılmış mimari amaç özeti.',
    risks: ['one', 'two'],
    change_sensitivity: 'high',
    confidence: 'medium',
  })));
  assert.equal(readers.length, REPO_READER_LIMIT);
  assert.equal(readers[0].areaLabel, 'Frontend');
  assert.equal(Object.hasOwn(readers[0], 'path'), false);
  assert.equal(readers[0].riskCount, 2);
});

test('risk and reader collections remain bounded under oversized responses', () => {
  const observation = normalizeRepoObservation({
    risk_flags: Array.from({ length: 20 }, (_, index) => `Güvenli risk ${index}`),
    reader_items: Array.from({ length: 20 }, () => ({ path: 'backend/src/index.py' })),
    total_files_indexed: Number.MAX_SAFE_INTEGER,
  }, NOW);

  assert.equal(observation.risks.length, REPO_RISK_LIMIT);
  assert.equal(observation.readers.length, REPO_READER_LIMIT);
  assert.equal(observation.totalFiles, 999999);
});

test('proposal normalization keeps only safe areas and counts verification steps', () => {
  const proposal = normalizeRepoProposal({
    title: 'Repo gözlem sözleşmesini güçlendir',
    intent: 'repo_stabilization',
    risk_level: 'medium',
    proposed_change_summary: 'Güncellik ve tarama bütçesini görünür yap.',
    why_now: 'Kısmi tarama tam sonuç gibi görünmemeli.',
    affected_files: [
      'backend/src/self_observation/service.py',
      'frontend/src/components/RepoIntelligencePanel.jsx',
      '.env',
      '.ayex/private.json',
    ],
    verification_plan: ['private command one', 'private command two'],
    proposal_only: true,
    apply_enabled: false,
  });

  assert.equal(proposal.proposalOnly, true);
  assert.deepEqual(proposal.affectedAreas.map((area) => area.label), ['Backend', 'Frontend']);
  assert.equal(proposal.verificationCount, 2);
  assert.doesNotMatch(JSON.stringify(proposal), /service\.py|RepoIntelligencePanel|\.env|\.ayex|private command/);

  const uncertain = normalizeRepoProposal({ proposal_only: true, apply_enabled: true });
  assert.equal(uncertain.proposalOnly, false);
  assert.ok(uniqueAreas(['tests/a.py', 'tests/b.py']).length === 1);
});

test('budget normalization fails softly for malformed counters and reasons', () => {
  const budget = normalizeScanBudget({
    budget_exhausted: false,
    scan_budget: {
      files_seen: 'not-a-number',
      reason: 'backend/src/private.py',
    },
  });

  assert.equal(budget.known, true);
  assert.equal(budget.exhausted, false);
  assert.doesNotMatch(budget.detail, /backend|private\.py/);

  const legacyEmptyBudget = normalizeScanBudget({
    scan_budget: {
      files_seen: 0,
      files_indexed: 0,
      max_files: 0,
      elapsed_ms: 0,
      max_duration_ms: 0,
      exhausted: false,
      truncated: false,
    },
  });
  assert.equal(legacyEmptyBudget.known, false);
  assert.equal(legacyEmptyBudget.label, 'Bilgi yok');
  assert.doesNotMatch(legacyEmptyBudget.detail, /0\/0/);
});
