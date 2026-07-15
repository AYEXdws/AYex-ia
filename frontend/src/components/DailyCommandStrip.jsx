import { useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Clock3,
  Lightbulb,
  ListTodo,
  Pencil,
  Pin,
  Target,
  Trash2,
  X,
} from 'lucide-react';
import { OPERATOR_FOCUS_LIMITS, operatorFocusErrorMessage } from '../lib/operatorFocus';
import { buildDailyOperatorModel } from '../lib/operatorSnapshot';

export default function DailyCommandStrip({
  snapshot,
  insight,
  operatorToday,
  activeProject,
  snapshotState,
  partial,
  onNavigate,
  onPinFocus,
  onClearFocus,
}) {
  const daily = buildDailyOperatorModel({
    snapshot,
    insight,
    operatorToday,
    activeProject,
    snapshotState,
  });
  const notice = dailyStateNotice(snapshotState, partial || hasDegradedSnapshotTruth(snapshot));
  const [editorOpen, setEditorOpen] = useState(false);
  const [draft, setDraft] = useState(emptyFocusDraft);
  const [keepPersonalLink, setKeepPersonalLink] = useState(false);
  const [busyAction, setBusyAction] = useState('');
  const [commandNotice, setCommandNotice] = useState('');
  const [commandError, setCommandError] = useState('');
  const controlsReady = snapshotState === 'ready' && Boolean(snapshot);
  const icons = {
    focus: Target,
    why: Lightbulb,
    risk: AlertTriangle,
    pending: ListTodo,
    next: ArrowRight,
  };

  function openEditor() {
    if (!controlsReady || busyAction) return;
    const nextDraft = focusDraftFromSnapshot(snapshot);
    setDraft(nextDraft);
    setKeepPersonalLink(Boolean(nextDraft.personalItemId && nextDraft.personalItemType));
    setCommandNotice('');
    setCommandError('');
    setEditorOpen(true);
  }

  function closeEditor() {
    if (busyAction) return;
    setEditorOpen(false);
    setCommandError('');
  }

  async function submitFocus(event) {
    event.preventDefault();
    if (!onPinFocus || busyAction) return;
    setBusyAction('pin');
    setCommandNotice('');
    setCommandError('');
    try {
      await onPinFocus({
        ...draft,
        personalItemId: keepPersonalLink ? draft.personalItemId : '',
        personalItemType: keepPersonalLink ? draft.personalItemType : '',
      });
      setEditorOpen(false);
      setCommandNotice('Sabit odak güncel günlük özetle doğrulandı.');
    } catch (error) {
      setCommandError(operatorFocusErrorMessage(error, 'pin'));
    } finally {
      setBusyAction('');
    }
  }

  async function clearFocus() {
    if (!onClearFocus || busyAction || !daily.pinned) return;
    const confirmed = window.confirm(
      'Bugün için sabitlediğin odağı kaldırmak istediğine emin misin? Güncel önerilen odak yeniden gösterilecek.'
    );
    if (!confirmed) return;
    setBusyAction('clear');
    setCommandNotice('');
    setCommandError('');
    try {
      await onClearFocus();
      setEditorOpen(false);
      setCommandNotice('Sabit odak kaldırıldı ve güncel öneri doğrulandı.');
    } catch (error) {
      setCommandError(operatorFocusErrorMessage(error, 'clear'));
    } finally {
      setBusyAction('');
    }
  }

  return (
    <section className="daily-command-area" aria-label="Günlük operatör özeti">
      {notice ? <div className="command-state-notice" role="status">{notice}</div> : null}

      <div className="daily-focus-controls">
        <span className={daily.pinned ? 'is-pinned' : ''}>
          <Pin size={14} strokeWidth={1.9} aria-hidden="true" />
          {daily.pinned ? 'Kullanıcı odağı sabit' : 'Önerilen odak'}
        </span>
        <div>
          <button
            type="button"
            className="focus-command-button"
            onClick={openEditor}
            disabled={!controlsReady || Boolean(busyAction)}
            title={controlsReady ? (daily.pinned ? 'Sabit odağı değiştir' : 'Bugünkü odağı sabitle') : 'Günlük özet bekleniyor'}
          >
            {daily.pinned ? <Pencil size={14} aria-hidden="true" /> : <Pin size={14} aria-hidden="true" />}
            <span>{daily.pinned ? 'Değiştir' : 'Sabitle'}</span>
          </button>
          {daily.pinned ? (
            <button
              type="button"
              className="focus-command-button is-clear"
              onClick={clearFocus}
              disabled={Boolean(busyAction)}
              title="Sabit odağı kaldır"
            >
              <Trash2 size={14} aria-hidden="true" />
              <span>{busyAction === 'clear' ? 'Kaldırılıyor' : 'Kaldır'}</span>
            </button>
          ) : null}
        </div>
      </div>

      {editorOpen ? (
        <form className="daily-focus-editor" onSubmit={submitFocus}>
          <div className="daily-focus-editor-heading">
            <strong>{daily.pinned ? 'Sabit odağı değiştir' : 'Bugünkü odağı sabitle'}</strong>
            <button type="button" onClick={closeEditor} disabled={Boolean(busyAction)} title="Editörü kapat" aria-label="Editörü kapat">
              <X size={16} aria-hidden="true" />
            </button>
          </div>
          <div className="daily-focus-fields">
            <label>
              <span>Bugünkü odak</span>
              <input
                value={draft.focus}
                maxLength={OPERATOR_FOCUS_LIMITS.focus}
                onChange={(event) => setDraft((current) => ({ ...current, focus: event.target.value }))}
                required
              />
              <small>{draft.focus.length}/{OPERATOR_FOCUS_LIMITS.focus}</small>
            </label>
            <label>
              <span>Neden önemli</span>
              <textarea
                value={draft.whyItMatters}
                maxLength={OPERATOR_FOCUS_LIMITS.whyItMatters}
                rows={2}
                onChange={(event) => setDraft((current) => ({ ...current, whyItMatters: event.target.value }))}
                required
              />
              <small>{draft.whyItMatters.length}/{OPERATOR_FOCUS_LIMITS.whyItMatters}</small>
            </label>
          </div>
          <div className="daily-focus-editor-footer">
            {draft.personalItemId && draft.personalItemType ? (
              <label className="focus-link-toggle">
                <input
                  type="checkbox"
                  checked={keepPersonalLink}
                  onChange={(event) => setKeepPersonalLink(event.target.checked)}
                />
                <span>Plan kaydı bağlantısını koru</span>
              </label>
            ) : <span />}
            <button type="submit" className="focus-save-button" disabled={Boolean(busyAction)}>
              <Check size={15} aria-hidden="true" />
              <span>{busyAction === 'pin' ? 'Doğrulanıyor' : daily.pinned ? 'Odağı değiştir' : 'Odağı sabitle'}</span>
            </button>
          </div>
        </form>
      ) : null}

      {commandNotice ? <div className="focus-command-feedback" role="status">{commandNotice}</div> : null}
      {commandError ? <div className="focus-command-feedback is-error" role="alert">{commandError}</div> : null}

      <div className="command-strip">
        {daily.signals.map(({ id, label, value, tone, view }) => {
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

      {daily.secondaryPending.length ? (
        <div className="secondary-pending-links" aria-label="Diğer bekleyen işler">
          <Clock3 size={13} aria-hidden="true" />
          <span>Diğer bekleyenler</span>
          {daily.secondaryPending.map((item) => (
            <button key={item.id} type="button" onClick={() => onNavigate?.(item.view)}>
              {item.label}
            </button>
          ))}
        </div>
      ) : null}
    </section>
  );
}

export function buildDailySignals(input) {
  return buildDailyOperatorModel(input).signals;
}

function emptyFocusDraft() {
  return {
    focus: '',
    whyItMatters: '',
    personalItemId: '',
    personalItemType: '',
  };
}

function focusDraftFromSnapshot(snapshot) {
  const focus = snapshot?.focus || {};
  const personalItemType = ['goal', 'task', 'routine'].includes(focus.personal_item_type)
    ? focus.personal_item_type
    : '';
  const personalItemId = personalItemType ? String(focus.personal_item_id || '').trim() : '';
  return {
    focus: String(focus.today_focus || '').trim(),
    whyItMatters: String(focus.why_it_matters || '').trim(),
    personalItemId,
    personalItemType: personalItemId ? personalItemType : '',
  };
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
