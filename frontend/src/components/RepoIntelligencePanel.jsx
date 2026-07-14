import { useEffect, useRef, useState } from 'react';

const READER_LIMIT = 5;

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
        setObservation(data || null);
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
      setObservation(data || null);
      setProposal(null);
      setState({
        loading: false,
        busy: '',
        error: '',
        notice: 'Repo güvenli sınırlar içinde yeniden gözlemlendi.'
      });
    } catch {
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
    if (!api || !observation?.observation_id || state.busy) return;
    setState({ loading: false, busy: 'proposal', error: '', notice: '' });
    try {
      const data = await api.post('/self/change-proposals', {
        observation_id: observation.observation_id,
        focus: focus.trim()
      });
      setProposal(data || null);
      setState({
        loading: false,
        busy: '',
        error: '',
        notice: 'Değişiklik yönü yalnızca öneri olarak hazırlandı; hiçbir dosya değiştirilmedi.'
      });
    } catch {
      setState({
        loading: false,
        busy: '',
        error: 'Proposal-only değerlendirme üretilemedi. Repo üzerinde değişiklik yapılmadı.',
        notice: ''
      });
    }
  }

  const readers = Array.isArray(observation?.reader_items)
    ? observation.reader_items.slice(0, READER_LIMIT)
    : [];
  const riskFlags = Array.isArray(observation?.risk_flags) ? observation.risk_flags.slice(0, 4) : [];
  const areas = Object.entries(observation?.area_counts || {}).slice(0, 6);

  return (
    <div className="space-y-3">
      <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Geliştirici görünümü</div>
            <div className="mt-2 text-sm leading-6 text-[var(--text)]">
              {state.loading
                ? 'Son güvenli repo gözlemi yükleniyor.'
                : observation?.summary || 'Henüz kayıtlı repo gözlemi yok.'}
            </div>
          </div>
          <BoundaryBadge observation={observation} />
        </div>
        <button
          type="button"
          onClick={observeRepository}
          disabled={!api || Boolean(state.busy)}
          className="soft-button mt-3 h-10 w-full rounded-lg text-[10px] tracking-[0.13em] disabled:cursor-not-allowed disabled:opacity-40"
        >
          {state.busy === 'observe' ? 'GÖZLEMLENİYOR' : 'REPOYU GÖZLEMLE'}
        </button>
      </div>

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
          <MetricGrid observation={observation} />
          <ArchitectureSummary observation={observation} />
          {areas.length ? <AreaSummary areas={areas} /> : null}
          {riskFlags.length ? <RiskSummary items={riskFlags} /> : null}
          <ReaderSummary items={readers} />
          <ProposalCommand
            focus={focus}
            onFocusChange={setFocus}
            onSubmit={createProposal}
            busy={state.busy === 'proposal'}
            disabled={Boolean(state.busy)}
          />
          {proposal ? <ProposalSummary proposal={proposal} /> : null}
        </>
      ) : (
        <div className="rounded-lg border border-dashed border-[var(--line)] px-3 py-3 text-sm leading-6 text-[var(--muted)]">
          İlk gözlem çalıştırılana kadar sistem tahmin üretmez. Repo içeriği bu panelde düz metin olarak gösterilmez.
        </div>
      )}
    </div>
  );
}

function BoundaryBadge({ observation }) {
  const safe = observation?.read_only === true;
  return (
    <div className="shrink-0 rounded-md border border-[var(--line)] px-2 py-1 text-[9px] uppercase tracking-[0.12em] text-[var(--muted)]">
      {safe ? 'Salt okunur' : 'Sınır bekleniyor'}
    </div>
  );
}

function MetricGrid({ observation }) {
  const metrics = [
    ['Dosya', observation.total_files_indexed ?? 0],
    ['Merkez', observation.central_files_count ?? 0],
    ['Okuyucu', observation.reader_summary_count ?? 0],
    ['Risk', observation.risk_count ?? 0]
  ];
  return (
    <div className="grid grid-cols-2 gap-2">
      {metrics.map(([label, value]) => (
        <div key={label} className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2.5">
          <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">{label}</div>
          <div className="mt-1 text-sm font-semibold text-[var(--text)]">{value}</div>
        </div>
      ))}
    </div>
  );
}

function ArchitectureSummary({ observation }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm leading-6">
      <KeyValue label="Mimari" value={humanize(observation.architecture_label)} />
      <KeyValue label="Güçlü katman" value={observation.strongest_layer} />
      <KeyValue label="Zayıf katman" value={observation.weakest_layer} />
      <KeyValue label="Sıradaki mimari hamle" value={observation.next_architecture_move} />
      <KeyValue label="Risk seviyesi" value={humanize(observation.risk_level)} />
      <div className="mt-2 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
        {humanize(observation.model_mode)} · {shortFingerprint(observation.repo_fingerprint)}
      </div>
    </div>
  );
}

function KeyValue({ label, value }) {
  return (
    <div className="mb-2 last:mb-0">
      <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">{label}</div>
      <div className="mt-0.5 break-words text-[var(--text)]">{value || 'Belirlenmedi.'}</div>
    </div>
  );
}

function AreaSummary({ areas }) {
  return (
    <div className="flex flex-wrap gap-2" aria-label="Repo alan dağılımı">
      {areas.map(([name, count]) => (
        <div key={name} className="rounded-md border border-[var(--line)] bg-white/[0.02] px-2 py-1 text-xs text-[var(--muted)]">
          {humanize(name)}: {count}
        </div>
      ))}
    </div>
  );
}

function RiskSummary({ items }) {
  return (
    <div className="space-y-2">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Risk sinyalleri</div>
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
        Merkezi dosya özetleri · {items.length}
      </summary>
      <div className="space-y-2 border-t border-[var(--line)] p-3">
        {items.length ? items.map((item) => (
          <article key={item.path} className="rounded-lg border border-[var(--line)] px-3 py-3">
            <div className="break-all text-xs font-semibold text-[var(--text)]">{item.path}</div>
            <div className="mt-2 text-sm leading-5 text-[var(--muted)]">{item.purpose || 'Güvenli amaç özeti yok.'}</div>
            <div className="mt-2 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
              {humanize(item.change_sensitivity)} · güven {humanize(item.confidence)}
            </div>
          </article>
        )) : (
          <div className="text-sm text-[var(--muted)]">Okuyucu özeti bulunamadı.</div>
        )}
      </div>
    </details>
  );
}

function ProposalCommand({ focus, onFocusChange, onSubmit, busy, disabled }) {
  return (
    <form onSubmit={onSubmit} className="rounded-lg border border-[var(--line)] bg-white/[0.02] p-3">
      <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">Proposal-only yön</div>
      <p className="mt-2 text-sm leading-5 text-[var(--muted)]">
        Odak isteğe bağlıdır. Çıktı yalnızca gerekçe ve doğrulama planıdır; patch veya uygulama içermez.
      </p>
      <input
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
        {busy ? 'ÖNERİ HAZIRLANIYOR' : 'DEĞİŞİKLİK YÖNÜ ÖNER'}
      </button>
    </form>
  );
}

function ProposalSummary({ proposal }) {
  const affectedFiles = Array.isArray(proposal.affected_files) ? proposal.affected_files.slice(0, 5) : [];
  const verification = Array.isArray(proposal.verification_plan) ? proposal.verification_plan.slice(0, 5) : [];
  const proposalOnly = proposal.proposal_only === true && proposal.apply_enabled === false;
  return (
    <div className="rounded-lg border border-[var(--accent)]/35 bg-[var(--accent-soft)] px-3 py-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 text-sm font-semibold text-[var(--text)]">{proposal.title || 'Değişiklik yönü'}</div>
        <div className="shrink-0 text-[9px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">
          {proposalOnly ? 'Uygulama kapalı' : 'Sınır doğrulanamadı'}
        </div>
      </div>
      <div className="mt-2 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
        {humanize(proposal.intent)} · {humanize(proposal.risk || proposal.risk_level)}
      </div>
      <div className="mt-3 text-sm leading-6 text-[var(--text)]">
        {proposal.summary || proposal.proposed_change_summary || 'Güvenli öneri özeti yok.'}
      </div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">
        {proposal.why || proposal.why_now || 'Öneri gerekçesi belirtilmedi.'}
      </div>
      {affectedFiles.length ? <CompactList title="Etkilenen alanlar" items={affectedFiles} /> : null}
      {verification.length ? <CompactList title="Doğrulama planı" items={verification} /> : null}
    </div>
  );
}

function CompactList({ title, items }) {
  return (
    <div className="mt-3">
      <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">{title}</div>
      <div className="mt-2 space-y-1 text-xs leading-5 text-[var(--muted)]">
        {items.map((item, index) => <div key={`${title}-${index}`}>{item}</div>)}
      </div>
    </div>
  );
}

function humanize(value) {
  const text = String(value || '').trim();
  if (!text) return 'belirsiz';
  return text.replaceAll('_', ' ');
}

function shortFingerprint(value) {
  const text = String(value || '').trim();
  return text ? `gözlem ${text.slice(0, 10)}` : 'fingerprint yok';
}
