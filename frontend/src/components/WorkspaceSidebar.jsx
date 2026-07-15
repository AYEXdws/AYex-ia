import { useEffect, useRef } from 'react';
import {
  Activity,
  Brain,
  CalendarDays,
  FolderKanban,
  Home,
  LogOut,
  Menu,
  MessageCircle,
  Plus,
  ShieldCheck,
  X,
} from 'lucide-react';
import AyexBrand from './AyexBrand';

export const WORKSPACE_VIEWS = [
  { id: 'home', label: 'Ana merkez', shortLabel: 'Merkez', icon: Home },
  { id: 'plan', label: 'Plan', shortLabel: 'Plan', icon: CalendarDays },
  { id: 'projects', label: 'Projeler', shortLabel: 'Projeler', icon: FolderKanban },
  { id: 'memory', label: 'Hafıza', shortLabel: 'Hafıza', icon: Brain },
  { id: 'actions', label: 'Aksiyonlar', shortLabel: 'Aksiyon', icon: ShieldCheck },
  { id: 'system', label: 'Sistem', shortLabel: 'Sistem', icon: Activity },
];

export default function WorkspaceSidebar({
  activeView,
  onViewChange,
  sessions,
  selectedSessionId,
  onSelectSession,
  onNewSession,
  workContextProject,
  canonicalActiveProject,
  sessionsState,
  projectsState,
  ready,
  onLogout,
}) {
  const recentSessions = Array.isArray(sessions) ? sessions.slice(0, 7) : [];

  return (
    <aside className="os-sidebar" aria-label="AYEX-IA ana navigasyon">
      <div className="sidebar-brand-block">
        <AyexBrand inverse />
        <p>Kişisel işletim sistemi</p>
      </div>

      <nav className="sidebar-nav" aria-label="Çalışma alanları">
        {WORKSPACE_VIEWS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={`sidebar-nav-item ${activeView === id ? 'is-active' : ''}`}
            onClick={() => onViewChange(id)}
            aria-current={activeView === id ? 'page' : undefined}
          >
            <Icon size={18} strokeWidth={1.8} aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </nav>

      <section className="sidebar-project" aria-label="Seçili çalışma bağlamı">
        <span>Çalışma bağlamı</span>
        <button type="button" onClick={() => onViewChange('projects')}>
          <strong>{projectContextName(workContextProject, projectsState)}</strong>
          <small>{projectContextState(workContextProject, projectsState)}</small>
          <small className="sidebar-canonical-project">
            Aktif proje: {canonicalActiveProject?.name || 'bilinmiyor'}
          </small>
        </button>
      </section>

      <section className="sidebar-sessions" aria-label="Son konuşmalar">
        <div className="sidebar-section-heading">
          <span>Son konuşmalar</span>
          <button type="button" onClick={onNewSession} title="Yeni konuşma" aria-label="Yeni konuşma">
            <Plus size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="sidebar-session-list">
          {sessionsState === 'loading' || sessionsState === 'idle' ? (
            <div className="sidebar-empty">Konuşmalar yükleniyor.</div>
          ) : sessionsState === 'error' && !recentSessions.length ? (
            <div className="sidebar-empty is-error">Son konuşmalar şu an okunamadı.</div>
          ) : recentSessions.length ? recentSessions.map((session) => (
            <button
              key={session.id}
              type="button"
              className={`sidebar-session ${session.id === selectedSessionId ? 'is-active' : ''}`}
              onClick={() => {
                onSelectSession(session.id);
                onViewChange('home');
              }}
            >
              <MessageCircle size={15} strokeWidth={1.7} aria-hidden="true" />
              <span>
                <strong>{sessionTitle(session)}</strong>
                <small>{formatSessionDate(session.updated_at || session.created_at)}</small>
              </span>
            </button>
          )) : (
            <div className="sidebar-empty">Henüz konuşma kaydı yok.</div>
          )}
          {sessionsState === 'error' && recentSessions.length ? (
            <div className="sidebar-empty is-error">Liste yenilenemedi; son bilinen kayıtlar gösteriliyor.</div>
          ) : null}
        </div>
      </section>

      <div className="sidebar-footer">
        <div className="service-line">
          <i className={ready ? 'is-ready' : ''} />
          <span>{ready ? 'Servis bağlantısı hazır' : 'Bağlantı bekleniyor'}</span>
        </div>
        <button type="button" onClick={onLogout} title="Oturumu kapat" aria-label="Oturumu kapat">
          <LogOut size={17} aria-hidden="true" />
        </button>
      </div>
    </aside>
  );
}

export function MobileNavigation({ activeView, onViewChange, onMenuOpen, menuOpen }) {
  return (
    <nav className="mobile-nav" aria-label="Mobil çalışma alanları">
      {WORKSPACE_VIEWS.map(({ id, shortLabel, icon: Icon }) => (
        <button
          key={id}
          type="button"
          className={activeView === id ? 'is-active' : ''}
          onClick={() => onViewChange(id)}
          aria-label={shortLabel}
          aria-current={activeView === id ? 'page' : undefined}
        >
          <Icon size={19} strokeWidth={1.8} aria-hidden="true" />
          <span>{shortLabel}</span>
        </button>
      ))}
      <button
        type="button"
        className={menuOpen ? 'is-active' : ''}
        onClick={onMenuOpen}
        aria-label="Konuşma menüsünü aç"
        aria-controls="mobile-session-drawer"
        aria-expanded={menuOpen}
      >
        <Menu size={19} strokeWidth={1.8} aria-hidden="true" />
        <span>Menü</span>
      </button>
    </nav>
  );
}

export function MobileSessionDrawer({
  open,
  onClose,
  sessions,
  sessionsState,
  projectsState,
  selectedSessionId,
  onSelectSession,
  onNewSession,
  workContextProject,
  canonicalActiveProject,
  ready,
  onLogout,
}) {
  const closeRef = useRef(null);
  const recentSessions = Array.isArray(sessions) ? sessions.slice(0, 12) : [];

  useEffect(() => {
    if (!open) return undefined;
    const previousFocus = document.activeElement;
    const onKeyDown = (event) => {
      if (event.key === 'Escape') onClose?.();
    };
    document.addEventListener('keydown', onKeyDown);
    closeRef.current?.focus();
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      previousFocus?.focus?.();
    };
  }, [onClose, open]);

  if (!open) return null;

  return (
    <div className="mobile-drawer-layer">
      <button
        type="button"
        className="mobile-drawer-backdrop"
        onClick={onClose}
        aria-label="Konuşma menüsünü kapat"
      />
      <aside
        id="mobile-session-drawer"
        className="mobile-session-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="mobile-drawer-title"
      >
        <header className="mobile-drawer-header">
          <div>
            <span>AYEX-IA</span>
            <h2 id="mobile-drawer-title">Konuşmalar</h2>
          </div>
          <button ref={closeRef} type="button" onClick={onClose} aria-label="Menüyü kapat" title="Kapat">
            <X size={19} aria-hidden="true" />
          </button>
        </header>

        <section className="mobile-context-block" aria-label="Seçili çalışma bağlamı">
          <span>Çalışma bağlamı</span>
          <strong>{projectContextName(workContextProject, projectsState)}</strong>
          <small>Aktif proje: {canonicalActiveProject?.name || 'bilinmiyor'}</small>
        </section>

        <button
          type="button"
          className="mobile-new-session"
          onClick={() => {
            onNewSession?.();
            onClose?.();
          }}
        >
          <Plus size={17} aria-hidden="true" />
          Yeni konuşma
        </button>

        <section className="mobile-session-section" aria-label="Son konuşmalar">
          <span>Son konuşmalar</span>
          <div className="mobile-session-list">
            {sessionsState === 'loading' || sessionsState === 'idle' ? (
              <div className="mobile-session-state">Konuşmalar yükleniyor.</div>
            ) : sessionsState === 'error' && !recentSessions.length ? (
              <div className="mobile-session-state is-error">Son konuşmalar şu an okunamadı.</div>
            ) : recentSessions.length ? recentSessions.map((session) => (
              <button
                key={session.id}
                type="button"
                className={session.id === selectedSessionId ? 'is-active' : ''}
                onClick={() => {
                  onSelectSession?.(session.id);
                  onClose?.();
                }}
              >
                <MessageCircle size={16} strokeWidth={1.7} aria-hidden="true" />
                <span>
                  <strong>{sessionTitle(session)}</strong>
                  <small>{formatSessionDate(session.updated_at || session.created_at)}</small>
                </span>
              </button>
            )) : (
              <div className="mobile-session-state">Henüz konuşma kaydı yok.</div>
            )}
            {sessionsState === 'error' && recentSessions.length ? (
              <div className="mobile-session-state is-error">Son bilinen kayıtlar gösteriliyor.</div>
            ) : null}
          </div>
        </section>

        <footer className="mobile-drawer-footer">
          <div className="service-line">
            <i className={ready ? 'is-ready' : ''} />
            <span>{ready ? 'Servis bağlantısı hazır' : 'Bağlantı bekleniyor'}</span>
          </div>
          <button type="button" className="mobile-nav-logout" onClick={onLogout}>
            <LogOut size={17} aria-hidden="true" />
            Oturumu kapat
          </button>
        </footer>
      </aside>
    </div>
  );
}

function sessionTitle(session) {
  return String(session?.title || session?.last_user_message || session?.summary || 'Yeni konuşma')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 58) || 'Yeni konuşma';
}

function formatSessionDate(value) {
  if (!value) return 'şimdi';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'yakın zamanda';
  return new Intl.DateTimeFormat('tr-TR', { day: '2-digit', month: 'short' }).format(date);
}

function projectContextName(project, state) {
  if (state === 'loading' || state === 'idle') return 'Projeler yükleniyor';
  if (state === 'error' && !project) return 'Çalışma bağlamı bilinmiyor';
  return project?.name || 'Çalışma bağlamı seçilmedi';
}

function projectContextState(project, state) {
  if (state === 'loading' || state === 'idle') return 'Seçim henüz doğrulanmadı';
  if (state === 'error') return project
    ? 'Liste yenilenemedi; son seçim gösteriliyor'
    : 'Proje listesi şu an okunamadı';
  return projectStateLabel(project);
}

function projectStateLabel(project) {
  if (!project) return 'Bir çalışma bağlamı seç';
  if (project.freshness === 'stale' || project.freshness === 'unknown') {
    return 'Proje durumu gözden geçirilmeli';
  }
  const focus = String(project.current_focus || project.status || 'aktif')
    .replace(/Memory Relevance/gi, 'Hafıza Uygunluğu')
    .replace(/live verification/gi, 'canlı doğrulama')
    .replace(/ranking\/filtering sanitizer/gi, 'sıralama ve filtre temizliği')
    .replace(/project-state freshness/gi, 'proje zemini güncelliği')
    .trim();
  return focus.slice(0, 54);
}
