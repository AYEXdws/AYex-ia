import {
  Activity,
  Brain,
  FolderKanban,
  Home,
  LogOut,
  MessageCircle,
  Plus,
  ShieldCheck,
} from 'lucide-react';
import AyexBrand from './AyexBrand';

export const WORKSPACE_VIEWS = [
  { id: 'home', label: 'Ana merkez', shortLabel: 'Merkez', icon: Home },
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
  activeProject,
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

      <section className="sidebar-project" aria-label="Aktif proje">
        <span>Aktif proje</span>
        <button type="button" onClick={() => onViewChange('projects')}>
          <strong>{activeProject?.name || 'Proje seçilmedi'}</strong>
          <small>{projectStateLabel(activeProject)}</small>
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
          {recentSessions.length ? recentSessions.map((session) => (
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

export function MobileNavigation({ activeView, onViewChange, onLogout }) {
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
        className="mobile-nav-logout"
        onClick={onLogout}
        aria-label="Oturumu kapat"
        title="Oturumu kapat"
      >
        <LogOut size={19} strokeWidth={1.8} aria-hidden="true" />
        <span>Çıkış</span>
      </button>
    </nav>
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

function projectStateLabel(project) {
  if (!project) return 'Bir proje seç';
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
