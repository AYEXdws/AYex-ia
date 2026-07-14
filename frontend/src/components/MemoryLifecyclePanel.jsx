import { useId, useState } from 'react';

const MAX_VISIBLE = 5;

export default function MemoryLifecyclePanel({
  memoryReview,
  memoryRecords,
  operatorPending,
  commandState,
  onCommand
}) {
  const pendingItems = safeItems(memoryReview?.items);
  const approvedItems = safeItems(memoryReview?.approved_items);
  const records = safeItems(memoryRecords?.records || memoryRecords?.items || memoryRecords);
  const pendingCount = memoryReview?.total_pending ?? operatorPending ?? pendingItems.length;
  const approvedCount = memoryReview?.total_approved_pending_apply ?? approvedItems.length;
  const busyKey = commandState?.busyKey || '';

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-2">
        <MemoryCount label="İnceleme" value={pendingCount} />
        <MemoryCount label="Uygulama" value={approvedCount} />
        <MemoryCount label="Kayıt" value={memoryRecords?.total_records ?? memoryRecords?.total ?? records.length} />
      </div>

      <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm leading-6 text-[var(--muted)]">
        Yalnızca güvenli özetler gösterilir. Ham mesaj, kanıt, kaynak içeriği ve özel veri bu yüzeye taşınmaz.
      </div>

      {commandState?.notice ? (
        <div className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent-soft)] px-3 py-2 text-sm text-[var(--accent-strong)]" role="status">
          {commandState.notice}
        </div>
      ) : null}
      {commandState?.error ? (
        <div className="rounded-lg border border-[var(--danger)]/40 bg-[var(--red-soft)] px-3 py-2 text-sm text-[var(--red-strong)]" role="alert">
          {commandState.error}
        </div>
      ) : null}
      {commandState?.recovery ? (
        <div className="rounded-lg border border-amber-400/35 bg-amber-400/[0.07] px-3 py-2 text-sm leading-5 text-amber-200" role="status">
          {commandState.recovery}
        </div>
      ) : null}
      {commandState?.partial ? (
        <div className="rounded-lg border border-amber-400/35 bg-amber-400/[0.07] px-3 py-2 text-sm leading-5 text-amber-200" role="status">
          Güncel hafıza görünümünün bir bölümü yenilenemedi. Ekrandaki bazı değerler eski olabilir.
        </div>
      ) : null}

      <MemoryGroup
        title="İnceleme bekleyen"
        description="Kalıcı hafızaya geçmeden önce karar verilecek adaylar."
        items={pendingItems}
        emptyText={memoryReview ? 'İnceleme bekleyen hafıza adayı yok.' : 'Hafıza adayları henüz yüklenmedi.'}
        commands={[
          { id: 'approve', label: 'ONAYLA' },
          { id: 'reject', label: 'REDDET', muted: true }
        ]}
        busyKey={busyKey}
        onCommand={onCommand}
      />

      <MemoryGroup
        title="Onaylı, uygulama bekliyor"
        description="Onay verilmiş ancak henüz kalıcı hafızaya yazılmamış kayıtlar."
        items={approvedItems}
        emptyText={approvedCount > 0 ? 'Onaylı kayıt sayısı var; güvenli özet henüz yüklenmedi.' : 'Uygulama bekleyen onaylı kayıt yok.'}
        commands={[{ id: 'apply', label: 'KALICI HAFIZAYA YAZ' }]}
        busyKey={busyKey}
        onCommand={onCommand}
      />

      <MemoryGroup
        title="Uygulanan / geri alınan"
        description="Uygulanmış ve geri alınmış kayıtların güvenli denetim görünümü."
        items={records}
        emptyText={memoryRecords ? 'Kalıcı hafıza kaydı görünmüyor.' : 'Kalıcı hafıza kayıtları henüz yüklenmedi.'}
        commands={[{ id: 'undo', label: 'KAYDI GERİ AL', when: canUndoMemory }]}
        busyKey={busyKey}
        onCommand={onCommand}
        recordMode
      />
    </div>
  );
}

function MemoryGroup({ title, description, items, emptyText, commands, busyKey, onCommand, recordMode = false }) {
  return (
    <section className="space-y-2" aria-label={title}>
      <div>
        <div className="text-[11px] uppercase tracking-[0.15em] text-[var(--accent-strong)]">{title}</div>
        <div className="mt-1 text-sm leading-5 text-[var(--muted)]">{description}</div>
      </div>
      {items.length ? items.map((item, index) => (
        <MemoryItem
          key={item.id || `${title}-${index}`}
          item={item}
          commands={commands}
          busyKey={busyKey}
          onCommand={onCommand}
          recordMode={recordMode}
        />
      )) : <EmptyMemory text={emptyText} />}
    </section>
  );
}

function MemoryItem({ item, commands, busyKey, onCommand, recordMode }) {
  const reasonId = useId();
  const [reasonOpen, setReasonOpen] = useState(false);
  const [undoReason, setUndoReason] = useState('');
  const [reasonError, setReasonError] = useState('');
  const itemId = String(item?.id || '');
  const visibleCommands = commands.filter((command) => !command.when || command.when(item));

  function startCommand(command) {
    if (command.id === 'undo') {
      setReasonOpen(true);
      setReasonError('');
      return;
    }
    onCommand?.(command.id, item);
  }

  async function submitUndo(event) {
    event.preventDefault();
    const reason = undoReason.trim();
    if (!reason) {
      setReasonError('Geri alma nedenini kısa ve açık yaz.');
      return;
    }
    setReasonError('');
    const completed = await onCommand?.('undo', item, { reason });
    if (completed) {
      setReasonOpen(false);
      setUndoReason('');
    }
  }

  return (
    <article
      className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3"
      aria-busy={visibleCommands.some((command) => busyKey === `${command.id}:${itemId}`)}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{memoryType(item)}</div>
          <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">
            {memoryStatus(item, recordMode)}
          </div>
        </div>
        {item.confidence !== undefined && item.confidence !== null ? (
          <div className="shrink-0 rounded-full border border-[var(--line)] px-2 py-1 text-[11px] text-[var(--accent-strong)]">
            {item.confidence}
          </div>
        ) : null}
      </div>
      <div className="mt-3 break-words text-sm leading-6 text-[var(--text)]">
        {humanizeSummary(item.redacted_summary)}
      </div>
      <div className="mt-2 break-words text-sm leading-6 text-[var(--muted)]">
        {humanizeReason(item.reason)}
      </div>
      {visibleCommands.length ? (
        <div className="mt-3 flex flex-wrap gap-2 border-t border-[var(--line)] pt-3">
          {visibleCommands.map((command) => {
            const key = `${command.id}:${itemId}`;
            const busy = busyKey === key;
            const disabled = Boolean(busyKey) || !itemId;
            return (
              <button
                key={command.id}
                type="button"
                disabled={disabled}
                onClick={() => startCommand(command)}
                className={`rounded-lg border px-3 py-2 text-[10px] font-semibold tracking-[0.12em] transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                  command.muted
                    ? 'border-[var(--line)] text-[var(--muted)] hover:border-[var(--line-strong)] hover:text-[var(--text)]'
                    : 'border-[var(--accent)]/45 bg-[var(--accent-soft)] text-[var(--accent-strong)] hover:border-[var(--accent)]'
                }`}
              >
                {busy ? 'İŞLENİYOR' : command.label}
              </button>
            );
          })}
        </div>
      ) : null}
      {reasonOpen ? (
        <form className="mt-3 space-y-2 border-t border-[var(--line)] pt-3" onSubmit={submitUndo}>
          <label htmlFor={reasonId} className="block text-xs font-medium text-[var(--text)]">
            Geri alma nedeni
          </label>
          <textarea
            id={reasonId}
            value={undoReason}
            onChange={(event) => {
              setUndoReason(event.target.value);
              if (reasonError) setReasonError('');
            }}
            maxLength={240}
            rows={2}
            autoFocus
            disabled={Boolean(busyKey)}
            aria-invalid={Boolean(reasonError)}
            aria-describedby={reasonError ? `${reasonId}-error` : `${reasonId}-help`}
            className="w-full resize-none rounded-lg border border-[var(--line)] bg-black/20 px-3 py-2 text-sm leading-5 text-[var(--text)] outline-none transition-colors focus:border-[var(--accent)] disabled:opacity-50"
          />
          <div id={`${reasonId}-help`} className="text-xs leading-5 text-[var(--muted)]">
            Neden geri alındığını denetim kaydı için belirt. Özel veya hassas veri yazma.
          </div>
          {reasonError ? <div id={`${reasonId}-error`} className="text-xs text-[var(--red-strong)]" role="alert">{reasonError}</div> : null}
          <div className="flex flex-wrap gap-2">
            <button
              type="submit"
              disabled={Boolean(busyKey)}
              className="rounded-lg border border-[var(--danger)]/45 px-3 py-2 text-[10px] font-semibold tracking-[0.12em] text-[var(--red-strong)] disabled:opacity-40"
            >
              GERİ ALMAYI DOĞRULA
            </button>
            <button
              type="button"
              disabled={Boolean(busyKey)}
              onClick={() => {
                setReasonOpen(false);
                setUndoReason('');
                setReasonError('');
              }}
              className="rounded-lg border border-[var(--line)] px-3 py-2 text-[10px] font-semibold tracking-[0.12em] text-[var(--muted)] disabled:opacity-40"
            >
              VAZGEÇ
            </button>
          </div>
        </form>
      ) : null}
    </article>
  );
}

function MemoryCount({ label, value }) {
  return (
    <div className="min-w-0 rounded-lg border border-[var(--line)] bg-white/[0.02] px-2 py-3">
      <div className="truncate text-[9px] uppercase tracking-[0.1em] text-[var(--muted)]">{label}</div>
      <div className="mt-1 text-lg font-semibold text-[var(--text)]">{Number(value || 0)}</div>
    </div>
  );
}

function EmptyMemory({ text }) {
  return <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3 text-sm text-[var(--muted)]">{text}</div>;
}

export function normalizeMemoryLifecycleStatus(item) {
  return String(item?.lifecycle_status ?? item?.status ?? '')
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_');
}

export function canUndoMemory(item) {
  return ['applied', 'active', 'applied_to_memory'].includes(normalizeMemoryLifecycleStatus(item));
}

export function memoryCommandError(command, error) {
  const status = Number(error?.status || 0);
  const operation = {
    approve: 'onaylama',
    reject: 'reddetme',
    apply: 'kalıcı hafızaya yazma',
    undo: 'geri alma',
  }[command] || 'hafıza';

  if (status === 404) {
    return command === 'undo'
      ? 'Geri alınacak hafıza kaydı artık bulunamadı. Listeyi yenileyip durumu tekrar kontrol et.'
      : 'Bu hafıza adayı artık bulunamadı. Listeyi yenileyip durumu tekrar kontrol et.';
  }
  if (status === 409) {
    const messages = {
      approve: 'Hafıza adayı onaylanamadı; durumu başka bir işlemle değişmiş olabilir.',
      reject: 'Hafıza adayı reddedilemedi; durumu başka bir işlemle değişmiş olabilir.',
      apply: 'Kayıt kalıcı hafızaya yazılamadı; onay durumu, tekrar kayıt veya güvenlik kuralı işlemi engelledi.',
      undo: 'Kayıt geri alınamadı; daha önce geri alınmış veya durumu değişmiş olabilir.',
    };
    return messages[command] || 'Hafıza durumu çakıştı. Listeyi yenileyip tekrar kontrol et.';
  }
  if (status === 0) {
    return `Bağlantı kurulamadı; sunucudan onay alınmadığı için ${operation} işlemi tamamlandı kabul edilmedi.`;
  }
  return `${operation[0].toUpperCase()}${operation.slice(1)} işlemi tamamlanamadı. Mevcut kayıt korunuyor.`;
}

export function evaluateMemoryCommandResponse(command, response) {
  if (!['apply', 'undo'].includes(command)) {
    return { complete: true, recovery: '' };
  }

  const reconciliationStatus = String(response?.reconciliation_status || '')
    .trim()
    .toLowerCase();
  const complete = response?.ok === true
    && response?.reconciliation_required !== true
    && response?.queue_synchronized !== false
    && reconciliationStatus === 'synchronized';

  if (complete) return { complete: true, recovery: '' };

  const recoveryByStatus = {
    queue_sync_required: 'Hafıza değişikliği inceleme kuyruğuyla eşitlenemedi.',
    state_sync_required: 'Hafıza kaydının eşitleme durumu doğrulanamadı.',
  };
  return {
    complete: false,
    recovery: recoveryByStatus[reconciliationStatus]
      || 'Sunucu hafıza değişikliğinin tüm kayıtlarla eşitlendiğini doğrulamadı.',
  };
}

export function memoryRecoveryNotice(outcome, refreshState) {
  const refreshMessage = refreshState?.complete
    ? 'Güncel görünüm yenilendi; kaydın son durumunu kontrol et ve gerekirse işlemi yeniden dene.'
    : 'Görünüm yalnızca kısmen yenilendi; kaydı yeniden yükleyip son durumunu kontrol et.';
  return `${outcome?.recovery || 'Hafıza değişikliğinin son durumu doğrulanamadı.'} ${refreshMessage}`;
}

export function summarizeMemoryRefresh(results) {
  const sources = ['review', 'records', 'snapshot'];
  const values = Array.isArray(results) ? results : [];
  const failedSources = sources.filter((_, index) => values[index]?.status !== 'fulfilled');
  return {
    complete: failedSources.length === 0,
    partial: failedSources.length > 0,
    lifecycleComplete: failedSources.every((source) => source === 'snapshot'),
    failedSources,
  };
}

function safeItems(value) {
  return Array.isArray(value) ? value.slice(0, MAX_VISIBLE) : [];
}

function memoryType(item) {
  const value = String(item?.memory_type || item?.suggested_memory_type || 'Hafıza kaydı').toLowerCase();
  if (value.includes('profile')) return 'Profil hafızası';
  if (value.includes('project')) return 'Proje hafızası';
  if (value.includes('decision')) return 'Karar hafızası';
  if (value.includes('preference')) return 'Tercih hafızası';
  if (value.includes('behavior')) return 'Davranış örüntüsü';
  return safeText(value.replaceAll('_', ' '), 'Hafıza kaydı');
}

function memoryStatus(item, recordMode) {
  const status = normalizeMemoryLifecycleStatus(item) || (recordMode ? 'unknown' : 'pending_review');
  const labels = {
    pending_review: 'İnceleme bekliyor',
    approved_for_persistence: 'Onaylandı, uygulama bekliyor',
    approved_pending_apply: 'Onaylandı, uygulama bekliyor',
    pending_apply: 'Uygulama bekliyor',
    applied_to_memory: 'Hafızada aktif',
    applied: 'Hafızada aktif',
    active: 'Hafızada aktif',
    rolled_back: 'Geri alındı',
    reverted: 'Geri alındı',
    undone: 'Geri alındı',
    rejected: 'Reddedildi',
    needs_edit: 'Düzenleme gerekiyor',
    duplicate_suspected: 'Benzer kayıt inceleniyor',
    expired: 'Süresi doldu',
    unknown: recordMode ? 'Durum okunamadı' : 'İnceleme bekliyor',
  };
  return labels[status] || status
    .replace(/pending_review/gi, 'inceleme bekliyor')
    .replace(/approved_for_persistence/gi, 'onaylandı, uygulama bekliyor')
    .replace(/approved_pending_apply/gi, 'onaylandı, uygulama bekliyor')
    .replace(/pending_apply/gi, 'uygulama bekliyor')
    .replace(/applied_to_memory/gi, 'hafızada aktif')
    .replace(/rolled_back|reverted|undone/gi, 'geri alındı')
    .replace(/applied/gi, 'uygulandı')
    .replaceAll('_', ' ');
}

function safeText(value, fallback) {
  const text = String(value || '').trim();
  return text || fallback;
}

function humanizeSummary(value) {
  return safeText(value, 'Güvenli özet yok.')
    .replace(/^Hypothesis:/i, 'Varsayım:')
    .replace(
      /long infrastructure phases without visible outcomes[^.]*/i,
      "görünür sonuç üretmeyen uzun altyapı aşamaları Ahmet'in motivasyonunu azaltabilir"
    );
}

function humanizeReason(value) {
  const text = safeText(value, 'Gerekçe belirtilmedi.');
  if (/\[redacted\]|review_required/i.test(text)) {
    return 'Kaynak ayrıntıları gizlendi; kullanıcı incelemesi gerekli.';
  }
  return text
    .replace(/review_required/gi, 'kullanıcı incelemesi gerekli')
    .replace(/redacted/gi, 'gizlendi');
}
