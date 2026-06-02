import { motion } from 'framer-motion';

export default function SessionRail({
  sessions,
  projects,
  selectedSessionId,
  selectedProjectId,
  onSelectSession,
  onSelectProject,
  onNewSession,
  onNewProject,
}) {
  return (
    <motion.aside
      className="glass-card hidden h-full w-full overflow-hidden md:flex md:flex-col"
      initial={{ x: -18, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ delay: 0.08 }}
    >
      <div className="border-b border-[var(--line)] px-4 py-5">
        <div className="section-kicker">Operator Rail</div>
        <div className="panel-title mt-2 text-2xl text-[var(--text)]">Projeler ve Oturumlar</div>
        <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
          Sol rail artik sadece sohbet gecmisi degil. Aktif projeyi ve bagli oturum zincirini birlikte tasir.
        </p>
      </div>

      <div className="border-b border-[var(--line)] px-4 py-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">Projeler</div>
          <button onClick={onNewProject} className="soft-button h-9 rounded-xl px-3 text-[10px] tracking-[0.14em]">
            YENI PROJE
          </button>
        </div>
        <div className="space-y-2">
          {projects?.length ? (
            projects.map((project) => {
              const active = project.id === selectedProjectId;
              return (
                <button
                  key={project.id}
                  onClick={() => onSelectProject(project.id)}
                  className={[
                    'w-full rounded-[20px] border px-3 py-3 text-left transition-colors',
                    active
                      ? 'border-[rgba(180,138,97,0.34)] bg-[rgba(180,138,97,0.12)]'
                      : 'border-[var(--line)] bg-white/[0.02] hover:border-[var(--line-strong)]'
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="text-sm font-semibold text-[var(--text)]">{project.name}</div>
                    <div className="text-[10px] uppercase tracking-[0.12em] text-[var(--muted)]">{project.status}</div>
                  </div>
                  <div className="mt-2 text-sm leading-6 text-[var(--muted)]">
                    {project.current_focus || project.goal || 'Odak henuz tanimlanmadi.'}
                  </div>
                </button>
              );
            })
          ) : (
            <div className="rounded-[20px] border border-dashed border-[var(--line)] px-3 py-4 text-sm leading-6 text-[var(--muted)]">
              Henuz aktif proje yok.
            </div>
          )}
        </div>
      </div>

      <div className="border-b border-[var(--line)] px-4 py-4">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">Oturumlar</div>
          <button onClick={onNewSession} className="soft-button h-9 rounded-xl px-3 text-[10px] tracking-[0.14em]">
            YENI OTURUM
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
                  'w-full rounded-[22px] border px-3 py-3 text-left transition-colors',
                  active
                    ? 'border-[rgba(180,138,97,0.34)] bg-[rgba(180,138,97,0.12)]'
                    : 'border-[var(--line)] bg-white/[0.02] hover:border-[var(--line-strong)]'
                ].join(' ')}
              >
                <div className="mb-1 max-h-11 overflow-hidden text-sm font-semibold text-[var(--text)]">{session.title}</div>
                <div className="max-h-[72px] overflow-hidden text-[13px] leading-6 text-[var(--muted)]">
                  {session.last_preview || 'Bos oturum'}
                </div>
                <div className="mt-2 text-[11px] uppercase tracking-[0.12em] text-[var(--muted)]">
                  {formatUpdated(session.updated_at)} • {session.turn_count || 0} tur
                </div>
              </button>
            );
          })
        ) : (
          <div className="rounded-[22px] border border-dashed border-[var(--line)] px-3 py-4 text-sm leading-6 text-[var(--muted)]">
            Henuz kayitli oturum yok.
          </div>
        )}
      </div>
    </motion.aside>
  );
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
