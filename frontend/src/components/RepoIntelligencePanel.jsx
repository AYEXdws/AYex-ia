import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Boxes,
  Clock3,
  FileSearch,
  Gauge,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';

export default function RepoIntelligencePanel({ api }) {
  const [observation, setObservation] = useState(null);
  const [proposal, setProposal] = useState(null);
  const [focus, setFocus] = useState('');
  const [state, setState] = useState({ loading: true, busy: '', error: '', notice: '' });
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    if (!api) {
      setState({ loading: false, busy: '', error: '', notice: '' });
      return () => {
        mountedRef.current = false;
      };
    }

    api.get('/self/observations/latest')
      .then((data) => {
        if (!mountedRef.current) return;
        setObservation(normalizeRepoObservation(data));
        setState({ loading: false, busy: '', error: '', notice: '' });
      })
      .catch((error) => {
        if (!mountedRef.current) return;
        setState({
          loading: false,
          busy: '',
          error: error?.status === 404 ? '' : 'Son repo gözlemi şu an okunamadı.',
          notice: ''
        });
      });

    return () => {
      mountedRef.current = false;
    };
  }, [api]);

  async function observeRepository() {
    if (!api || state.busy) return;
    setState({ loading: false, busy: 'observe', error: '', notice: '' });
    try {
      const data = await api.post('/self/observations', { max_reader_summaries: 8 });
      if (!mountedRef.current) return;
      setObservation(normalizeRepoObservation(data));
      setProposal(null);
      setState({
        loading: false,
        busy: '',
        error: '',
        notice: 'Repo güvenli sınırlar içinde yeniden gözlemlendi.'
      });
    } catch {
      if (!mountedRef.current) return;
      setState({
        loading: false,
        busy: '',
        error: 'Repo gözlemi tamamlanamadı. Önceki güvenli özet korunuyor.',
        notice: ''
      });
    }
  }

  async function createProposal(event) {
    event.preventDefault();
    if (!api || !observation?.proposalReady || state.busy) return;
    setState({ loading: false, busy: 'proposal', error: '', notice: '' });
    try {
      const data = await api.post('/self/change-proposals', {
        observation_id: observation.observationId,
        focus: focus.trim()
      });
      if (!mountedRef.current) return;
      setProposal(normalizeRepoProposal(data));
      setState({
        loading: false,
        busy: '',
        error: '',
        notice: 'Değişiklik yönü yalnızca öneri olarak hazırlandı; hiçbir dosya değiştirilmedi.'
      });
    } catch {
      if (!mountedRef.current) return;
      setState({
        loading: false,
        busy: '',
        error: 'Öneri hazırlanamadı. Gözlem güncelliğini yitirmiş olabilir; repo üzerinde değişiklik yapılmadı.',
        notice: ''
      });
    }
  }

  return (
    <div className="space-y-3">
      <ObservationHeader
        observation={observation}
        loading={state.loading}
        busy={state.busy === 'observe'}
        disabled={!api || Boolean(state.busy)}
        onObserve={observeRepository}
      />

      {state.notice ? (
        <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent-soft)] px-3 py-2 text-sm leading-5 text-[var(--accent-strong)]" role="status">
          {state.notice}
        </div>
      ) : null}
      {state.error ? (
        <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--red-soft)] px-3 py-2 text-sm leading-5 text-[var(--red-strong)]" role="alert">
          {state.error}
        </div>
      ) : null}

      {observation ? (
        <>
          <ObservationState observation={observation} />
          <MetricGrid observation={observation} />
          <RepoSummary observation={observation} />
          {observation.areas.length ? <AreaSummary areas={observation.areas} /> : null}
          {observation.risks.length ? <RiskSummary items={observation.risks} /> : null}
          <ReaderSummary items={observation.readers} />
          <ProposalBoundary />
          <ProposalCommand
            focus={focus}
            onFocusChange={setFocus}
            onSubmit={createProposal}
            busy={state.busy === 'proposal'}
            disabled={Boolean(state.busy) || !observation.proposalReady}
            unavailableReason={observation.proposalUnavailableReason}
          />
          {proposal ? <ProposalSummary proposal={proposal} /> : null}
        </>
      ) : (
        <EmptyObservation loading={state.loading} />
      )}
    </div>
  );
}

function ObservationHeader({ observation, loading, busy, disabled, onObserve }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">
            <FileSearch size={14} aria-hidden="true" />
            Sistem görünümü
          </div>
          <div className="mt-2 text-sm font-semibold leading-5 text-[var(--text)]">
            {loading ? 'Güvenli repo özeti yükleniyor.' : observation?.headline || 'Henüz kayıtlı repo gözlemi yok.'}
          </div>
          <div className="mt-1 text-xs leading-5 text-[var(--muted)]">
            Dosya içerikleri yerine sınırlandırılmış mimari metadata gösterilir.
          </div>
        </div>
        <BoundaryBadge readOnly={observation?.readOnly} />
      </div>
      <button
        type="button"
        onClick={onObserve}
        disabled={disabled}
        className="soft-button mt-3 flex h-10 w-full items-center justify-center gap-2 rounded-lg text-[10px] tracking-[0.13em] disabled:cursor-not-allowed disabled:opacity-40"
      >
        <RefreshCw size={14} className={busy ? 'animate-spin' : ''} aria-hidden="true" />
        {busy ? 'GÖZLEMLENİYOR' : 'GÜVENLİ GÖZLEMİ YENİLE'}
      </button>
    </div>
  );
}

function BoundaryBadge({ readOnly }) {
  const safe = readOnly === true;
  return (
    <div className="flex shrink-0 items-center gap-1.5 rounded-md border border-[var(--line)] px-2 py-1 text-[9px] uppercase tracking-[0.12em] text-[var(--muted)]">
      {safe ? <ShieldCheck size={12} aria-hidden="true" /> : <AlertTriangle size={12} aria-hidden="true" />}
      {safe ? 'Salt okunur' : 'Sınır belirsiz'}
    </div>
  );
}

function ObservationState({ observation }) {
  const cards = [
    {
      icon: Clock3,
      label: 'Güncellik',
      value: observation.freshnessLabel,
      detail: observation.observedAtLabel,
    },
    {
      icon: Boxes,
      label: 'Kapsam',
      value: observation.coverageLabel,
      detail: observation.coverageReason,
    },
    {
      icon: Gauge,
      label: 'Tarama sınırı',
      value: observation.budgetLabel,
      detail: observation.budgetDetail,
    },
  ];
  return (
    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3" aria-label="Repo gözlem durumu">
      {cards.map(({ icon: Icon, label, value, detail }) => (
        <div key={label} className="min-w-0 rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2.5">
          <div className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
            <Icon size={13} aria-hidden="true" />
            {label}
          </div>
          <div className="mt-1 truncate text-sm font-semibold text-[var(--text)]" title={value}>{value}</div>
          <div className="mt-0.5 line-clamp-2 text-[11px] leading-4 text-[var(--muted)]">{detail}</div>
        </div>
      ))}
    </div>
  );
}

function MetricGrid({ observation }) {
  const metrics = [
    ['İndekslenen', observation.totalFiles],
    ['Merkezi alan', observation.centralFiles],
    ['Güvenli özet', observation.readerCount],
    ['Risk sinyali', observation.riskCount]
  ];
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {metrics.map(([label, value]) => (
        <div key={label} className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2.5">
          <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">{label}</div>
          <div className="mt-1 text-sm font-semibold text-[var(--text)]">{value}</div>
        </div>
      ))}
    </div>
  );
}

function RepoSummary({ observation }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm leading-6">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Repo özeti</div>
      <p className="mt-2 text-[var(--text)]">{observation.summary}</p>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <KeyValue label="Mimari" value={observation.architectureLabel} />
        <KeyValue label="Risk seviyesi" value={observation.riskLevel} />
        <KeyValue label="Güçlü katman" value={observation.strongestLayer} />
        <KeyValue label="Zayıf katman" value={observation.weakestLayer} />
      </div>
      <div className="mt-3 border-t border-[var(--line)] pt-3">
        <KeyValue label="Sıradaki mimari hamle" value={observation.nextMove} />
      </div>
      <div className="mt-2 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
        {observation.reasoningLabel} · {observation.fingerprintLabel}
      </div>
    </div>
  );
}

function KeyValue({ label, value }) {
  return (
    <div className="min-w-0">
      <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">{label}</div>
      <div className="mt-0.5 break-words text-[var(--text)]">{value || 'Belirlenmedi.'}</div>
    </div>
  );
}

function AreaSummary({ areas }) {
  const maximum = Math.max(...areas.map((item) => item.count), 1);
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] p-3" aria-label="Repo alan dağılımı">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Merkezi alanlar</div>
      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        {areas.map((item) => (
          <div key={item.key} className="min-w-0">
            <div className="flex items-center justify-between gap-3 text-xs">
              <span className="truncate text-[var(--text)]">{item.label}</span>
              <span className="shrink-0 text-[var(--muted)]">{item.count}</span>
            </div>
            <div className="mt-1 h-1 overflow-hidden rounded-full bg-white/[0.05]">
              <div
                className="h-full rounded-full bg-[var(--accent)]/70"
                style={{ width: `${Math.max(8, Math.round((item.count / maximum) * 100))}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function RiskSummary({ items }) {
  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2 text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">
        <AlertTriangle size={14} aria-hidden="true" />
        Risk sinyalleri
      </div>
      {items.map((item, index) => (
        <div key={`${item}-${index}`} className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2 text-sm leading-5 text-[var(--muted)]">
          {item}
        </div>
      ))}
    </div>
  );
}

function ReaderSummary({ items }) {
  return (
    <details className="rounded-lg border border-[var(--line)] bg-white/[0.02]">
      <summary className="cursor-pointer px-3 py-3 text-[11px] uppercase tracking-[0.15em] text-[var(--muted)]">
        Merkezi alan değerlendirmeleri · {items.length}
      </summary>
      <div className="space-y-2 border-t border-[var(--line)] p-3">
        {items.length ? items.map((item, index) => (
          <article key={`${item.areaKey}-${index}`} className="rounded-lg border border-[var(--line)] px-3 py-3">
            <div className="text-xs font-semibold text-[var(--text)]">{item.areaLabel}</div>
            <div className="mt-2 text-sm leading-5 text-[var(--muted)]">{item.purpose}</div>
            <div className="mt-2 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
              {item.sensitivityLabel} · güven {item.confidenceLabel} · {item.riskCount} risk notu
            </div>
          </article>
        )) : (
          <div className="text-sm text-[var(--muted)]">Bu gözlemde merkezi alan özeti bulunamadı.</div>
        )}
      </div>
    </details>
  );
}

function ProposalBoundary() {
  return (
    <div className="rounded-lg border border-[var(--accent)]/30 bg-[var(--accent-soft)] px-3 py-3">
      <div className="flex items-start gap-2">
        <LockKeyhole size={15} className="mt-0.5 shrink-0 text-[var(--accent-strong)]" aria-hidden="true" />
        <div>
          <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Öneri sınırı</div>
          <p className="mt-1 text-sm leading-5 text-[var(--muted)]">
            Bu görünüm yalnızca yön, gerekçe ve doğrulama kapsamı üretir. Dosya değiştirme, patch uygulama, commit ve push kapalıdır.
          </p>
        </div>
      </div>
    </div>
  );
}

function ProposalCommand({ focus, onFocusChange, onSubmit, busy, disabled, unavailableReason }) {
  return (
    <form onSubmit={onSubmit} className="rounded-lg border border-[var(--line)] bg-white/[0.02] p-3">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Gelişim yönü</div>
      <p className="mt-2 text-sm leading-5 text-[var(--muted)]">
        {unavailableReason || 'İsteğe bağlı bir odak ver. AYEX-IA yalnızca değerlendirir; değişiklik uygulamaz.'}
      </p>
      <label className="sr-only" htmlFor="repo-intelligence-focus">Gelişim odağı</label>
      <input
        id="repo-intelligence-focus"
        value={focus}
        onChange={(event) => onFocusChange(event.target.value)}
        maxLength={160}
        className="soft-input mt-3 h-10 px-3 text-sm"
        placeholder="Örn. chat kalitesi veya repo güvenliği"
      />
      <button
        type="submit"
        disabled={disabled}
        className="soft-button mt-2 h-10 w-full rounded-lg text-[10px] tracking-[0.13em] disabled:cursor-not-allowed disabled:opacity-40"
      >
        {busy ? 'ÖNERİ HAZIRLANIYOR' : 'GÜVENLİ YÖN ÖNERİSİ HAZIRLA'}
      </button>
    </form>
  );
}

function ProposalSummary({ proposal }) {
  return (
    <div className="rounded-lg border border-[var(--accent)]/35 bg-[var(--accent-soft)] px-3 py-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 text-sm font-semibold text-[var(--text)]">{proposal.title}</div>
        <div className="shrink-0 text-[9px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">
          {proposal.proposalOnly ? 'Uygulama kapalı' : 'Sınır doğrulanamadı'}
        </div>
      </div>
      <div className="mt-2 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
        {proposal.intentLabel} · {proposal.riskLabel}
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">{proposal.summary}</div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{proposal.why}</div>
      <div className="mt-3 flex flex-wrap gap-2 text-xs text-[var(--muted)]">
        {proposal.affectedAreas.map((area) => (
          <span key={area.key} className="rounded-md border border-[var(--line)] px-2 py-1">{area.label}</span>
        ))}
        <span className="rounded-md border border-[var(--line)] px-2 py-1">
          {proposal.verificationCount} doğrulama adımı
        </span>
      </div>
    </div>
  );
}

function EmptyObservation({ loading }) {
  return (
    <div className="rounded-lg border border-dashed border-[var(--line)] px-3 py-3 text-sm leading-6 text-[var(--muted)]">
      {loading
        ? 'Gözlem yüklenirken mevcut ekran kullanılmaya devam edebilir.'
        : 'İlk gözlem çalıştırılana kadar sistem tahmin üretmez. Ham repo içeriği bu panelde gösterilmez.'}
    </div>
  );
}

export const REPO_READER_LIMIT = 5;
export const REPO_RISK_LIMIT = 4;
export const REPO_AREA_LIMIT = 6;
export const REPO_FRESH_MS = 60 * 60 * 1000;
export const REPO_AGING_MS = 24 * 60 * 60 * 1000;

const SENSITIVE_TEXT_PATTERN = /(?:\.env(?:\b|\/)|\.ayex(?:\b|\/)|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|bearer\s+|password|passwd|credential|private[_ -]?key|jwt[_ -]?secret|-----begin)/i;
const RAW_PATH_PATTERN = /(?:^|[\s'"`(])(?:\/users\/|\.\.\/|\.\/|backend\/|frontend\/|docs\/|scripts\/|tests\/)[^\s'"`)]+/i;
const RAW_CODE_PATTERN = /(?:```|=>|<\/?[a-z][^>]*>|\b(?:def|class|function|const|let|var)\s+[a-z_$][\w$]*(?:\s*\(|\s*=|\s*:))/i;
const RAW_DIFF_PATTERN = /(?:diff --git|@@\s*-\d+|\+\+\+\s+[ab]\/|---\s+[ab]\/)/i;
const SAFE_FRESHNESS = new Set(['fresh', 'aging', 'stale', 'partial', 'unknown']);
const SAFE_RISK = new Set(['low', 'medium', 'warning', 'high', 'critical', 'unknown']);
const AREA_LABELS = Object.freeze({
  backend: 'Backend',
  frontend: 'Frontend',
  docs: 'Dokümantasyon',
  scripts: 'Operasyon araçları',
  tests: 'Test güvenliği',
  test: 'Test güvenliği',
  config: 'Yapılandırma',
  root: 'Proje kökü',
  other: 'Diğer güvenli alanlar',
});

export function normalizeRepoObservation(value, now = Date.now()) {
  const source = safeObject(value);
  const createdAt = safeTimestamp(source.created_at || source.observed_at || source.completed_at);
  const freshness = normalizeFreshness(source.freshness_status || source.freshness, createdAt, now);
  const budget = normalizeScanBudget(source);
  const status = safeToken(source.status);
  const partial = Boolean(
    source.partial === true
    || source.is_partial === true
    || budget.exhausted
    || ['partial', 'degraded', 'budget_exhausted', 'timed_out'].includes(status)
  );
  const coverageKnown = typeof source.partial === 'boolean'
    || typeof source.is_partial === 'boolean'
    || budget.known
    || ['partial', 'degraded', 'budget_exhausted', 'timed_out'].includes(status);
  const readers = normalizeReaderItems(source.reader_items);
  const areas = normalizeAreaCounts(source.area_counts);
  const risks = normalizeRiskList(source.risk_flags);
  const readOnly = source.read_only === true;
  const proposalReady = Boolean(
    readOnly
    && safeIdentifier(source.observation_id)
    && freshness.state === 'fresh'
    && !partial
    && !budget.exhausted
  );

  return {
    observationId: safeIdentifier(source.observation_id),
    readOnly,
    proposalReady,
    proposalUnavailableReason: proposalReady
      ? ''
      : 'Yön önerisi için güncel, tam ve salt okunur bir repo gözlemi gerekli.',
    headline: safeDisplayText(
      source.system_state || source.headline || source.summary,
      'Repo durumu güvenli metadata üzerinden hazırlandı.',
      220
    ),
    summary: safeDisplayText(source.summary, 'Güvenli repo özeti bulunamadı.', 420),
    totalFiles: safeCount(source.total_files_indexed),
    centralFiles: safeCount(source.central_files_count),
    readerCount: safeCount(source.reader_summary_count ?? readers.length),
    riskCount: safeCount(source.risk_count ?? risks.length),
    architectureLabel: humanizeToken(source.architecture_label),
    strongestLayer: safeDisplayText(source.strongest_layer, 'Belirlenmedi.', 240),
    weakestLayer: safeDisplayText(source.weakest_layer, 'Belirlenmedi.', 240),
    nextMove: safeDisplayText(source.next_architecture_move, 'Yeni bir güvenli gözlem gerekli.', 320),
    riskLevel: riskLabel(source.risk_level),
    reasoningLabel: reasoningModeLabel(source.model_mode || source.architect_reasoning_mode),
    fingerprintLabel: shortFingerprint(source.repo_fingerprint),
    freshness: freshness.state,
    freshnessLabel: freshness.label,
    observedAtLabel: formatObservedAt(createdAt, now),
    coverageLabel: coverageKnown ? (partial ? 'Kısmi gözlem' : 'Tamamlandı') : 'Belirsiz',
    coverageReason: partial
      ? safeDisplayText(
        source.partial_reason
          || (Array.isArray(source.partial_reasons) ? source.partial_reasons[0] : '')
          || source.stop_reason
          || budget.reason,
        'Tarama güvenlik sınırında durdu.',
        120
      ).replaceAll('_', ' ')
      : (coverageKnown ? 'Güvenli kapsam tamamlandı.' : 'Backend kapsam bilgisi sağlamadı.'),
    budgetLabel: budget.label,
    budgetDetail: budget.detail,
    partial,
    budgetExhausted: budget.exhausted,
    readers,
    areas,
    risks,
  };
}

export function normalizeRepoProposal(value) {
  const source = safeObject(value);
  const files = Array.isArray(source.affected_files) ? source.affected_files : [];
  const affectedAreas = uniqueAreas(files).slice(0, REPO_AREA_LIMIT);
  return {
    title: safeDisplayText(source.title, 'Güvenli değişiklik yönü', 160),
    intentLabel: humanizeToken(source.intent),
    riskLabel: riskLabel(source.risk || source.risk_level),
    summary: safeDisplayText(
      source.summary || source.proposed_change_summary,
      'Güvenli öneri özeti bulunamadı.',
      500
    ),
    why: safeDisplayText(source.why || source.why_now, 'Öneri gerekçesi belirtilmedi.', 360),
    affectedAreas,
    verificationCount: Math.min(12, Array.isArray(source.verification_plan) ? source.verification_plan.length : 0),
    proposalOnly: source.proposal_only === true && source.apply_enabled === false,
  };
}

export function normalizeFreshness(value, createdAt, now = Date.now()) {
  const explicit = typeof value === 'object' && value !== null ? value.state : value;
  const token = safeToken(explicit);
  const state = SAFE_FRESHNESS.has(token) ? token : freshnessFromAge(createdAt, now);
  const labels = {
    fresh: 'Güncel',
    aging: 'Yaşlanıyor',
    stale: 'Eski gözlem',
    partial: 'Kısmi gözlem',
    unknown: 'Belirsiz',
  };
  return { state, label: labels[state] };
}

export function normalizeScanBudget(value) {
  const source = safeObject(value);
  const budget = safeObject(source.scan_budget || source.budget || source.limits);
  const exhausted = source.budget_exhausted === true
    || budget.exhausted === true
    || budget.exceeded === true;
  const reason = budget.reason || source.budget_reason || source.stop_reason || '';
  const filesSeen = safeOptionalCount(budget.files_seen ?? budget.files_scanned ?? source.files_scanned);
  const fileLimit = safeOptionalCount(budget.files_limit ?? budget.max_files ?? source.max_files);
  const elapsedMs = safeOptionalCount(budget.elapsed_ms ?? source.elapsed_ms);
  const timeLimitMs = safeOptionalCount(
    budget.time_limit_ms ?? budget.max_duration_ms ?? budget.max_elapsed_ms
  );
  const known = source.budget_exhausted === true
    || budget.exhausted === true
    || budget.exceeded === true
    || Boolean(reason)
    || [filesSeen, fileLimit, elapsedMs, timeLimitMs].some((item) => item !== null && item > 0);
  const details = [];
  if (known && filesSeen !== null) details.push(fileLimit !== null ? `${filesSeen}/${fileLimit} dosya` : `${filesSeen} dosya`);
  if (known && elapsedMs !== null) details.push(timeLimitMs !== null ? `${elapsedMs}/${timeLimitMs} ms` : `${elapsedMs} ms`);
  if (!details.length && reason) details.push(safeDisplayText(reason, 'Sınır ayrıntısı gizlendi.', 80));
  return {
    exhausted,
    known,
    reason,
    label: !known ? 'Bilgi yok' : (exhausted ? 'Sınıra ulaştı' : 'Sınır içinde'),
    detail: details.join(' · ') || (!known ? 'Backend bütçe bilgisi sağlamadı.' : 'Tarama güvenli limitler içinde kaldı.'),
  };
}

export function normalizeAreaCounts(value) {
  return Object.entries(safeObject(value))
    .map(([name, count]) => ({ ...safeArea(name), count: safeCount(count) }))
    .filter((item) => item.count > 0 && item.key !== 'protected')
    .sort((left, right) => right.count - left.count || left.label.localeCompare(right.label, 'tr'))
    .slice(0, REPO_AREA_LIMIT);
}

export function normalizeReaderItems(value) {
  if (!Array.isArray(value)) return [];
  return value.slice(0, REPO_READER_LIMIT).map((entry) => {
    const item = safeObject(entry);
    const area = safeArea(item.area || item.path);
    return {
      areaKey: area.key,
      areaLabel: area.label,
      purpose: safeDisplayText(item.purpose, 'Güvenli amaç özeti bulunamadı.', 300),
      sensitivityLabel: sensitivityLabel(item.change_sensitivity),
      confidenceLabel: confidenceLabel(item.confidence),
      riskCount: Math.min(6, Array.isArray(item.risks) ? item.risks.length : 0),
    };
  });
}

export function safeDisplayText(value, fallback = 'Ayrıntı gösterilemiyor.', maxLength = 320) {
  const text = String(value ?? '').replace(/\s+/g, ' ').trim();
  if (!text) return fallback;
  if (
    SENSITIVE_TEXT_PATTERN.test(text)
    || RAW_PATH_PATTERN.test(text)
    || RAW_CODE_PATTERN.test(text)
    || RAW_DIFF_PATTERN.test(text)
  ) return fallback;
  return text.slice(0, Math.max(1, maxLength));
}

export function safeArea(value) {
  const text = String(value ?? '').trim().toLowerCase().replaceAll('\\', '/');
  if (!text || SENSITIVE_TEXT_PATTERN.test(text)) return { key: 'protected', label: 'Korunan alan' };
  const first = text.replace(/^\.\//, '').split('/')[0].replace(/[^a-z0-9_-]/g, '');
  const key = Object.hasOwn(AREA_LABELS, first) ? first : (first ? 'other' : 'root');
  return { key, label: AREA_LABELS[key] };
}

export function uniqueAreas(values) {
  const output = new Map();
  for (const value of Array.isArray(values) ? values : []) {
    const area = safeArea(value);
    if (area.key === 'protected') continue;
    output.set(area.key, area);
  }
  return [...output.values()];
}

function normalizeSafeList(value, limit, fallback) {
  if (!Array.isArray(value)) return [];
  return value.slice(0, limit).map((item) => safeDisplayText(item, fallback, 240));
}

function normalizeRiskList(value) {
  if (!Array.isArray(value)) return [];
  return value.slice(0, REPO_RISK_LIMIT).map((item) => {
    const text = String(item ?? '').replace(/\s+/g, ' ').trim();
    if (text === '.env exists but is not read') return 'Yerel ortam dosyası var; içeriği okunmuyor.';
    if (text === '.ayex exists; raw runtime content is not read') return 'Yerel çalışma verisi var; ham içerik okunmuyor.';
    const changed = text.match(/^working tree has (\d+) changed entries$/i);
    if (changed) return `Çalışma alanında ${changed[1]} değişiklik var.`;
    if (text === 'tmp_patch_test local artifact present') return 'Yerel test çıktısı bulunuyor.';
    return safeDisplayText(text, 'Risk ayrıntısı güvenlik sınırı nedeniyle gösterilmiyor.', 240);
  });
}

function safeObject(value) {
  return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
}

function safeIdentifier(value) {
  const text = String(value ?? '').trim();
  return /^[a-zA-Z0-9_-]{1,80}$/.test(text) ? text : '';
}

function safeToken(value) {
  return String(value ?? '').trim().toLowerCase().replace(/[^a-z0-9_-]/g, '').slice(0, 40);
}

function safeCount(value) {
  const count = Number(value);
  return Number.isFinite(count) && count >= 0 ? Math.min(999999, Math.floor(count)) : 0;
}

function safeOptionalCount(value) {
  if (value === null || value === undefined || value === '') return null;
  const count = Number(value);
  return Number.isFinite(count) && count >= 0 ? Math.min(999999, Math.floor(count)) : null;
}

function safeTimestamp(value) {
  const text = String(value ?? '').trim();
  if (!text || text.length > 40) return '';
  const normalized = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?$/.test(text)
    ? `${text}Z`
    : text;
  const timestamp = Date.parse(normalized);
  return Number.isFinite(timestamp) ? new Date(timestamp).toISOString() : '';
}

function freshnessFromAge(createdAt, now) {
  if (!createdAt) return 'unknown';
  const age = Math.max(0, Number(now) - Date.parse(createdAt));
  if (!Number.isFinite(age)) return 'unknown';
  if (age <= REPO_FRESH_MS) return 'fresh';
  if (age <= REPO_AGING_MS) return 'aging';
  return 'stale';
}

function formatObservedAt(createdAt, now) {
  if (!createdAt) return 'Gözlem zamanı yok.';
  const ageMs = Math.max(0, Number(now) - Date.parse(createdAt));
  if (!Number.isFinite(ageMs)) return 'Gözlem zamanı belirsiz.';
  const minutes = Math.floor(ageMs / 60000);
  if (minutes < 1) return 'Az önce gözlemlendi.';
  if (minutes < 60) return `${minutes} dk önce gözlemlendi.`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} sa önce gözlemlendi.`;
  return `${Math.floor(hours / 24)} gün önce gözlemlendi.`;
}

function humanizeToken(value) {
  const text = safeToken(value);
  if (!text) return 'Belirsiz';
  return text.replaceAll('_', ' ');
}

function riskLabel(value) {
  const token = safeToken(value);
  const risk = SAFE_RISK.has(token) ? token : 'unknown';
  return {
    low: 'Düşük',
    medium: 'Orta',
    warning: 'Dikkat',
    high: 'Yüksek',
    critical: 'Kritik',
    unknown: 'Belirsiz',
  }[risk];
}

function reasoningModeLabel(value) {
  const token = safeToken(value);
  if (token.includes('model')) return 'Model destekli özet';
  if (token.includes('deterministic')) return 'Yerel güvenli özet';
  return 'Güvenli özet';
}

function sensitivityLabel(value) {
  const token = safeToken(value);
  return {
    low: 'düşük hassasiyet',
    medium: 'orta hassasiyet',
    high: 'yüksek hassasiyet',
    critical: 'kritik hassasiyet',
  }[token] || 'hassasiyet belirsiz';
}

function confidenceLabel(value) {
  const token = safeToken(value);
  return {
    low: 'düşük',
    medium: 'orta',
    high: 'yüksek',
  }[token] || 'belirsiz';
}

function shortFingerprint(value) {
  const text = String(value ?? '').trim();
  return /^[a-f0-9]{12,128}$/i.test(text) ? `gözlem ${text.slice(0, 10)}` : 'kimlik bilgisi yok';
}
