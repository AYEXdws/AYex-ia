import { motion } from 'framer-motion';
import { useEffect, useState } from 'react';

export default function SessionRail({
  sessions,
  projects,
  selectedSessionId,
  selectedProjectId,
  onSelectSession,
  onSelectProject,
  onNewSession,
  onNewProject,
  onUpdateProject,
}) {
  const activeProject = Array.isArray(projects)
    ? projects.find((project) => project.id === selectedProjectId) || projects[0]
    : null;

  return (
    <motion.aside
      className="glass-card flex h-full min-h-0 w-full flex-col overflow-hidden"
      initial={{ x: -18, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ delay: 0.08 }}
    >
      <div className="rail-heading shrink-0 border-b border-[var(--line)] px-4 py-4">
        <div className="section-kicker">Kişisel Defter</div>
        <div className="panel-title mt-1 text-2xl text-[var(--text)]">İş Alanı</div>
        <p className="mt-1 text-xs leading-5 text-[var(--muted)]">Projeler, konuşmalar ve iz bırakan kararlar.</p>
      </div>

      <div className="shrink-0 border-b border-[var(--line)] px-4 py-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">Odaklar</div>
          <button onClick={onNewProject} className="soft-button h-9 rounded-lg px-3 text-[10px] tracking-[0.14em]">
            YENİ ODAK
          </button>
        </div>
        <div className="scroll-thin max-h-[28vh] space-y-2 overflow-y-auto pr-1">
          {projects?.length ? (
            projects.map((project) => {
              const active = project.id === selectedProjectId;
              return (
                <button
                  key={project.id}
                  onClick={() => onSelectProject(project.id)}
                  className={[
                    'w-full rounded-lg border px-3 py-3 text-left transition-colors',
                    active
                      ? 'border-[rgba(169,212,207,0.3)] bg-[rgba(79,167,162,0.08)] shadow-[inset_4px_0_0_rgba(183,43,52,0.42)]'
                      : 'border-[var(--line)] bg-white/[0.02] hover:border-[var(--line-strong)]'
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="text-sm font-semibold text-[var(--text)]">{project.name}</div>
                    <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">{project.status}</div>
                  </div>
                  <div className="mt-2 max-h-12 overflow-hidden text-sm leading-6 text-[var(--muted)]">
                    {cleanRailText(project.current_focus || project.goal || 'Odak henüz tanımlanmadı.')}
                  </div>
                </button>
              );
            })
          ) : (
            <div className="rounded-lg border border-dashed border-[var(--line)] px-3 py-4 text-sm leading-6 text-[var(--muted)]">
              Henüz aktif odak yok.
            </div>
          )}
        </div>
        <ActiveProjectBrief project={activeProject} onUpdateProject={onUpdateProject} />
      </div>

      <div className="shrink-0 border-b border-[var(--line)] px-4 py-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">Kayıtlar</div>
          <button onClick={onNewSession} className="soft-button h-9 rounded-lg px-3 text-[10px] tracking-[0.14em]">
            YENİ KAYIT
          </button>
        </div>
      </div>

      <div className="scroll-thin flex-1 space-y-2 overflow-y-auto px-3 py-3">
        {sessions?.length ? (
          sessions.map((session) => {
            const active = session.id === selectedSessionId;
            return (
              <button
                key={session.id}
                onClick={() => onSelectSession(session.id)}
                className={[
                  'w-full rounded-lg border px-3 py-3 text-left transition-colors',
                  active
                    ? 'border-[rgba(169,212,207,0.3)] bg-[rgba(79,167,162,0.08)] shadow-[inset_4px_0_0_rgba(183,43,52,0.42)]'
                    : 'border-[var(--line)] bg-white/[0.02] hover:border-[var(--line-strong)]'
                ].join(' ')}
              >
                <div className="mb-1 max-h-11 overflow-hidden text-sm font-semibold text-[var(--text)]">{session.title}</div>
                <div className="max-h-[72px] overflow-hidden text-[13px] leading-6 text-[var(--muted)]">
                  {cleanRailText(session.last_preview || 'Boş oturum')}
                </div>
                <div className="mt-2 text-[11px] uppercase tracking-[0.12em] text-[var(--muted)]">
                  {formatUpdated(session.updated_at)} • {session.turn_count || 0} tur
                </div>
              </button>
            );
          })
        ) : (
          <div className="rounded-lg border border-dashed border-[var(--line)] px-3 py-4 text-sm leading-6 text-[var(--muted)]">
            Henüz kayıtlı oturum yok.
          </div>
        )}
      </div>
    </motion.aside>
  );
}

function ActiveProjectBrief({ project, onUpdateProject }) {
  const [draft, setDraft] = useState({ current_focus: '', next_action: '', risk: '' });
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!project) {
      setDraft({ current_focus: '', next_action: '', risk: '' });
      setEditing(false);
      setError('');
      return;
    }
    setDraft({
      current_focus: project.current_focus || project.goal || '',
      next_action: Array.isArray(project.next_actions) && project.next_actions.length ? project.next_actions[0] : '',
      risk: Array.isArray(project.blocked_by) && project.blocked_by.length ? project.blocked_by[0] : '',
    });
    setError('');
  }, [project?.id, project?.current_focus, project?.goal, project?.updated_at]);

  if (!project) {
    return (
      <div className="project-brief mt-3">
        <div className="text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">Aktif proje zemini</div>
        <div className="mt-2 text-sm font-semibold text-[var(--text)]">Proje seçilmedi</div>
        <div className="mt-2 text-[13px] leading-6 text-[var(--muted)]">
          AYEX-IA'nın karar kalitesi için önce tek aktif proje zemini gerekir.
        </div>
      </div>
    );
  }
  const nextAction = Array.isArray(project.next_actions) && project.next_actions.length
    ? project.next_actions[0]
    : 'Sıradaki aksiyon henüz yazılmadı.';
  const risk = Array.isArray(project.blocked_by) && project.blocked_by.length
    ? project.blocked_by[0]
    : 'Görünür blokaj yok.';

  async function saveProjectGround() {
    if (!project?.id || !onUpdateProject) return;
    setSaving(true);
    setError('');
    try {
      await onUpdateProject(project.id, {
        current_focus: draft.current_focus.trim(),
        next_actions: draft.next_action.trim() ? [draft.next_action.trim()] : [],
        blocked_by: draft.risk.trim() ? [draft.risk.trim()] : [],
      });
      setEditing(false);
    } catch {
      setError('Proje zemini şu an kaydedilemedi. Biraz sonra yeniden dene.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="project-brief mt-3">
      <div className="flex items-center justify-between gap-3">
        <div className="text-[10px] uppercase tracking-[0.14em] text-[var(--muted)]">Aktif proje zemini</div>
        <button
          type="button"
          onClick={() => setEditing((value) => !value)}
          className="rounded-md border border-[var(--line)] px-2 py-1 text-[9px] uppercase tracking-[0.12em] text-[var(--muted)] transition-colors hover:border-[var(--line-strong)] hover:text-[var(--text)]"
        >
          {editing ? 'Kapat' : 'Düzenle'}
        </button>
      </div>
      <div className="mt-2 text-sm font-semibold text-[var(--text)]">{project.name || 'Adsız proje'}</div>
      {editing ? (
        <div className="mt-3 space-y-2">
          <ProjectBriefInput
            label="Odak"
            value={draft.current_focus}
            onChange={(value) => setDraft((current) => ({ ...current, current_focus: value }))}
            placeholder="Bu projede şu an ne netleşmeli?"
          />
          <ProjectBriefInput
            label="Sıradaki"
            value={draft.next_action}
            onChange={(value) => setDraft((current) => ({ ...current, next_action: value }))}
            placeholder="Tek sonraki aksiyon"
          />
          <ProjectBriefInput
            label="Risk"
            value={draft.risk}
            onChange={(value) => setDraft((current) => ({ ...current, risk: value }))}
            placeholder="Blokaj veya risk"
          />
          {error ? <div className="text-[11px] leading-5 text-[var(--danger)]">{error}</div> : null}
          <button
            type="button"
            disabled={saving}
            onClick={saveProjectGround}
            className="soft-button h-9 w-full rounded-lg text-[10px] uppercase tracking-[0.14em]"
          >
            {saving ? 'Kaydediliyor' : 'Zemini Kaydet'}
          </button>
        </div>
      ) : (
        <>
          <div className="mt-2 text-[13px] leading-6 text-[var(--muted)]">
            {cleanRailText(project.current_focus || project.goal || 'Odak henüz tanımlanmadı.')}
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2">
            <ProjectBriefLine label="Sıradaki" value={nextAction} />
            <ProjectBriefLine label="Risk" value={risk} />
          </div>
        </>
      )}
    </div>
  );
}

function ProjectBriefInput({ label, value, onChange, placeholder }) {
  return (
    <label className="block">
      <div className="mb-1 text-[9px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">{label}</div>
      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        rows={2}
        placeholder={placeholder}
        className="soft-input min-h-[54px] resize-none px-3 py-2 text-[12px] leading-5"
      />
    </label>
  );
}

function ProjectBriefLine({ label, value }) {
  return (
    <div className="rounded-lg border border-[var(--line)] bg-white/[0.02] px-3 py-2">
      <div className="text-[9px] uppercase tracking-[0.12em] text-[var(--accent-strong)]">{label}</div>
      <div className="mt-1 text-[12px] leading-5 text-[var(--text)]">{cleanRailText(value)}</div>
    </div>
  );
}

function cleanRailText(value) {
  return String(value || '')
    .replace(/Memory Relevance/gi, 'Hafıza alaka katmanı')
    .replace(/live verification/gi, 'canlı doğrulama')
    .replace(/ranking\/filtering sanitizer/gi, 'sıralama ve filtre temizliği')
    .replace(/validation/gi, 'doğrulaması')
    .replace(/freshness/gi, 'güncelliği')
    .replace(/\bdocument\b/gi, 'belgele')
    .replace(/project-state/gi, 'proje zemini')
    .replace(/rule-based/gi, 'kural tabanlı')
    .replace(/contamination phrases/gi, 'kirleten ifadeler')
    .replace(/checkpoint/gi, 'kontrol noktası')
    .replace(/\bis\b/gi, 'şu an')
    .replace(/and may miss new/gi, 've yeni')
    .replace(/patch proposals/gi, 'kod teklifleri')
    .replace(/patch proposal/gi, 'kod teklifi')
    .replace(/memory candidates/gi, 'hafıza adayları')
    .replace(/memory candidate/gi, 'hafıza adayı')
    .replace(/action safety/gi, 'aksiyon güvenliği')
    .replace(/read-only/gi, 'sadece izleme')
    .replace(/read only/gi, 'sadece izleme')
    .replace(/apply\/restore/gi, 'yan etkili çalışma')
    .replace(/\bexecution\b/gi, 'çalışma')
    .replace(/\bproposal\b/gi, 'teklif')
    .replace(/\bcandidate\b/gi, 'aday')
    .replace(/\bnext\b/gi, 'sıradaki adım')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function formatUpdated(value) {
  if (!value) return 'simdi';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'simdi';
  return new Intl.DateTimeFormat('tr-TR', {
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(date);
}
