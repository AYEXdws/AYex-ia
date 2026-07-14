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
        commands={[{ id: 'apply', label: 'HAFIZAYA UYGULA' }]}
        busyKey={busyKey}
        onCommand={onCommand}
      />

      <MemoryGroup
        title="Uygulanan / geri alınan"
        description="Uygulanmış ve geri alınmış kayıtların güvenli denetim görünümü."
        items={records}
        emptyText={memoryRecords ? 'Kalıcı hafıza kaydı görünmüyor.' : 'Kalıcı hafıza kayıtları henüz yüklenmedi.'}
        commands={[{ id: 'undo', label: 'GERİ AL', when: canUndo }]}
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
  const itemId = String(item?.id || '');
  const visibleCommands = commands.filter((command) => !command.when || command.when(item));
  return (
    <article className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="break-words text-sm font-medium text-[var(--text)]">{memoryType(item)}</div>
          <div className="mt-1 text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">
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
                onClick={() => onCommand?.(command.id, item)}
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
  const status = safeText(item?.status, recordMode ? 'uygulandı' : 'inceleme bekliyor');
  return status
    .replace(/pending_review/gi, 'inceleme bekliyor')
    .replace(/approved_pending_apply/gi, 'onaylandı, uygulama bekliyor')
    .replace(/pending_apply/gi, 'uygulama bekliyor')
    .replace(/rolled_back|reverted|undone/gi, 'geri alındı')
    .replace(/applied/gi, 'uygulandı')
    .replaceAll('_', ' ');
}

function canUndo(item) {
  const status = String(item?.status || '').trim().toLowerCase().replace(/[\s-]+/g, '_');
  return ['applied', 'active'].includes(status);
}

function safeText(value, fallback) {
  const text = String(value || '').trim();
  return text || fallback;
}

function humanizeSummary(value) {
  return safeText(value, 'Güvenli özet yok.')
    .replace(/^Hypothesis:/i, 'Varsayım:')
    .replace(
      /long infrastructure phases without visible outcomes may reduce Ahmet[^.]*/i,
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
