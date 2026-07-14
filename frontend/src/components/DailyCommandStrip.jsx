import { AlertTriangle, ArrowRight, Clock3, Target } from 'lucide-react';

export default function DailyCommandStrip({
  snapshot,
  insight,
  operatorToday,
  activeProject,
  snapshotState,
  partial,
  onNavigate,
}) {
  const signals = buildDailySignals({
    snapshot,
    insight,
    operatorToday,
    activeProject,
    snapshotState,
  });
  const notice = dailyStateNotice(snapshotState, partial || hasDegradedSnapshotTruth(snapshot));
  const icons = {
    focus: Target,
    risk: AlertTriangle,
    next: ArrowRight,
    pending: Clock3,
  };

  return (
    <section className="daily-command-area" aria-label="Günlük operatör özeti">
      {notice ? <div className="command-state-notice" role="status">{notice}</div> : null}
      <div className="command-strip">
        {signals.map(({ id, label, value, tone, view }) => {
          const Icon = icons[id];
          return (
            <button
              key={id}
              type="button"
              className={`command-signal ${tone ? `is-${tone}` : ''}`}
              onClick={() => onNavigate?.(view)}
              title={value}
              aria-label={`${label}: ${value}`}
            >
              <Icon size={17} strokeWidth={1.8} aria-hidden="true" />
              <span>
                <small>{label}</small>
                <strong>{value}</strong>
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

export function buildDailySignals({ snapshot, insight, operatorToday, activeProject, snapshotState }) {
  const sourceState = snapshotState || (snapshot ? 'ready' : 'idle');
  const sourceLoading = sourceState === 'idle' || sourceState === 'loading';
  const sourceUnavailable = !snapshot && sourceState !== 'ready';
  const focus = firstText(operatorToday?.focus_items)
    || snapshot?.focus?.today_focus
    || insight?.primary_focus
    || activeProject?.current_focus
    || activeProject?.name
    || (sourceLoading ? 'Bugünkü odak yükleniyor.' : sourceUnavailable
      ? 'Bugünkü odak bilinmiyor.'
      : 'Bugünkü odak henüz belirlenmedi.');
  const risk = snapshot?.focus?.top_risk
    || insight?.top_risk
    || firstText(operatorToday?.blockers)
    || (sourceLoading ? 'Risk durumu yükleniyor.' : sourceUnavailable
      ? 'Risk durumu bilinmiyor.'
      : 'Kritik risk bildirilmedi.');
  const next = snapshot?.focus?.next_step
    || insight?.next_best_step
    || firstText(operatorToday?.recommended_sequence)
    || firstText(activeProject?.next_actions)
    || (sourceLoading ? 'Sıradaki hamle yükleniyor.' : sourceUnavailable
      ? 'Sıradaki hamle bilinmiyor.'
      : 'Sıradaki hamle henüz belirlenmedi.');
  const pending = snapshot?.pending;
  const pendingAvailable = hasPendingCounts(pending);
  const memory = pendingAvailable ? numberValue(pending.memory) : 0;
  const approvals = pendingAvailable ? numberValue(pending.approvals) : 0;
  const patches = pendingAvailable ? numberValue(pending.patch_proposals) : 0;
  const lowRiskActions = pendingAvailable ? numberValue(pending.low_risk_action_proposals) : 0;
  const pendingCount = memory + approvals + patches + lowRiskActions;
  const pendingVerified = pendingAvailable
    && (!hasDegradedSnapshotTruth(snapshot) || pendingCount > 0);
  const pendingView = approvals || patches || lowRiskActions ? 'actions' : memory ? 'memory' : 'system';

  return [
    {
      id: 'focus',
      label: 'Bugünkü odak',
      value: cleanOperatorText(focus),
      view: inferWorkspaceView(focus, 'projects'),
    },
    {
      id: 'risk',
      label: 'En büyük risk',
      value: cleanOperatorText(risk),
      tone: 'risk',
      view: inferWorkspaceView(risk, 'system'),
    },
    {
      id: 'next',
      label: 'Tek sonraki hamle',
      value: cleanOperatorText(next),
      view: inferWorkspaceView(next, 'projects'),
    },
    {
      id: 'pending',
      label: 'Bekleyen karar',
      value: !pendingVerified
        ? sourceLoading ? 'Bekleyen kararlar yükleniyor.' : 'Bekleyen karar sayısı bilinmiyor.'
        : pendingCount
        ? `${memory} hafıza, ${approvals} onay, ${patches} yama, ${lowRiskActions} aksiyon teklifi`
        : 'Bekleyen kritik karar yok.',
      tone: pendingVerified ? '' : 'unknown',
      view: pendingView,
    },
  ];
}

function hasDegradedSnapshotTruth(snapshot) {
  if (!snapshot || typeof snapshot !== 'object') return false;
  if (snapshot.ok === false) return true;
  return Array.isArray(snapshot.freshness?.degraded_sources)
    && snapshot.freshness.degraded_sources.length > 0;
}

function dailyStateNotice(snapshotState, partial) {
  if (snapshotState === 'idle' || snapshotState === 'loading') {
    return 'Günlük özet yükleniyor; doğrulanmayan alanlar sonuç gibi gösterilmiyor.';
  }
  if (snapshotState === 'error' || partial) {
    return 'Günlük özet kısmi; doğrulanamayan alanlar bilinmiyor olarak gösteriliyor.';
  }
  return '';
}

function firstText(value) {
  return Array.isArray(value) && value.length ? String(value[0] || '').trim() : '';
}

function numberValue(value) {
  const number = Number(value ?? 0);
  return Number.isFinite(number) ? number : 0;
}

function hasPendingCounts(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  return ['memory', 'approvals', 'patch_proposals', 'low_risk_action_proposals'].every((key) => {
    if (!Object.prototype.hasOwnProperty.call(value, key)) return false;
    return Number.isFinite(Number(value[key]));
  });
}

function inferWorkspaceView(value, fallback) {
  const text = String(value || '').toLocaleLowerCase('tr-TR');
  if (/aksiyon|action|patch|onay|approval|proposal/.test(text)) return 'actions';
  if (/hafıza|memory/.test(text)) return 'memory';
  if (/repo|worktree|commit|sistem|system|git|dal\b/.test(text)) return 'system';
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
