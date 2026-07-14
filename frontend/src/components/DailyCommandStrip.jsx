import { AlertTriangle, ArrowRight, Clock3, Target } from 'lucide-react';

export default function DailyCommandStrip({ snapshot, insight, operatorToday, activeProject, onNavigate }) {
  const signals = buildDailySignals({ snapshot, insight, operatorToday, activeProject });
  const icons = {
    focus: Target,
    risk: AlertTriangle,
    next: ArrowRight,
    pending: Clock3,
  };

  return (
    <section className="command-strip" aria-label="Günlük operator özeti">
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
    </section>
  );
}

export function buildDailySignals({ snapshot, insight, operatorToday, activeProject }) {
  const focus = firstText(operatorToday?.focus_items)
    || snapshot?.focus?.today_focus
    || insight?.primary_focus
    || activeProject?.current_focus
    || activeProject?.name
    || 'Bugünkü odak henüz belirlenmedi.';
  const risk = snapshot?.focus?.top_risk
    || insight?.top_risk
    || firstText(operatorToday?.blockers)
    || 'Kritik risk sinyali yok.';
  const next = snapshot?.focus?.next_step
    || insight?.next_best_step
    || firstText(operatorToday?.recommended_sequence)
    || firstText(activeProject?.next_actions)
    || 'Sıradaki hamle henüz belirlenmedi.';
  const pending = snapshot?.pending || {};
  const memory = numberValue(pending.memory);
  const approvals = numberValue(pending.approvals);
  const patches = numberValue(pending.patch_proposals);
  const pendingCount = memory + approvals + patches;
  const pendingView = approvals || patches ? 'actions' : memory ? 'memory' : 'system';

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
      value: pendingCount
        ? `${memory} hafıza, ${approvals} onay, ${patches} yama teklifi`
        : 'Bekleyen kritik karar yok.',
      view: pendingView,
    },
  ];
}

function firstText(value) {
  return Array.isArray(value) && value.length ? String(value[0] || '').trim() : '';
}

function numberValue(value) {
  const number = Number(value ?? 0);
  return Number.isFinite(number) ? number : 0;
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
