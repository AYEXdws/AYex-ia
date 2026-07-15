import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CircleUserRound } from 'lucide-react';
import AyexBrand from '../components/AyexBrand';
import { summarizeActionRefresh } from '../components/ActionLifecyclePanel';
import ChatPanel from '../components/ChatPanel';
import DailyCommandStrip from '../components/DailyCommandStrip';
import {
  evaluateMemoryCommandResponse,
  memoryCommandError,
  memoryRecoveryNotice,
  summarizeMemoryRefresh,
} from '../components/MemoryLifecyclePanel';
import WorkspaceSidebar, {
  MobileNavigation,
  MobileSessionDrawer,
  WORKSPACE_VIEWS,
} from '../components/WorkspaceSidebar';
import { createApiClient } from '../lib/apiClient';
import { clearOperatorFocus, pinOperatorFocus } from '../lib/operatorFocus';
import { createOperatorSnapshotViewModel } from '../lib/operatorSnapshot';
import { normalizeProjectState } from '../lib/projectState';

const API_BASE = import.meta.env.VITE_API_BASE || '';
const SESSION_STORAGE_KEY = 'ayex_selected_session_id';
const PROJECT_STORAGE_KEY = 'ayex_selected_project_id';
const EMPTY_CRITICAL_RESOURCES = Object.freeze({
  snapshot: 'idle',
  sessions: 'idle',
  projects: 'idle',
  profile: 'idle',
});
const publicApi = createApiClient({ baseUrl: API_BASE });
const ProjectWorkspace = lazy(() => loadWorkspace('ProjectWorkspace'));
const PlanWorkspace = lazy(() => import('../components/PlanWorkspace.jsx'));
const MemoryWorkspace = lazy(() => loadWorkspace('MemoryWorkspace'));
const ActionWorkspace = lazy(() => loadWorkspace('ActionWorkspace'));
const SystemWorkspace = lazy(() => loadWorkspace('SystemWorkspace'));

export default function SystemPage() {
  const [token, setToken] = useState(localStorage.getItem('ayex_token') || '');
  const [activeView, setActiveView] = useState('home');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [status, setStatus] = useState({ model: '-', latency: '-', mode: '-', source: '-', ready: false });
  const [auth, setAuth] = useState({ username: '', password: '', error: '', loading: false });
  const [sessions, setSessions] = useState([]);
  const [projects, setProjects] = useState([]);
  const [profile, setProfile] = useState(null);
  const [operatorStatus, setOperatorStatus] = useState(null);
  const [memoryReview, setMemoryReview] = useState(null);
  const [memoryRecords, setMemoryRecords] = useState(null);
  const [memoryCommandState, setMemoryCommandState] = useState({
    busyKey: '', error: '', notice: '', recovery: '', partial: false,
  });
  const memoryBusyRef = useRef('');
  const [actionReview, setActionReview] = useState(null);
  const [actionProposals, setActionProposals] = useState(null);
  const [projectCockpit, setProjectCockpit] = useState(null);
  const [insightOverview, setInsightOverview] = useState(null);
  const [operatorToday, setOperatorToday] = useState(null);
  const [systemSnapshot, setSystemSnapshot] = useState(null);
  const systemSnapshotRef = useRef(null);
  const [surfaceState, setSurfaceState] = useState({
    loading: false,
    partial: false,
    truthSource: 'unavailable',
  });
  const [criticalResources, setCriticalResources] = useState(EMPTY_CRITICAL_RESOURCES);
  const [selectedSessionId, setSelectedSessionId] = useState(localStorage.getItem(SESSION_STORAGE_KEY) || '');
  const sessionSelectionInitializedRef = useRef(Boolean(localStorage.getItem(SESSION_STORAGE_KEY)));
  const [selectedProjectId, setSelectedProjectId] = useState(localStorage.getItem(PROJECT_STORAGE_KEY) || '');
  const [canonicalProjectState, setCanonicalProjectState] = useState({
    projectId: '',
    data: null,
    loading: false,
    error: '',
  });
  const projectStateRequestRef = useRef(0);
  const closeMobileMenu = useCallback(() => setMobileMenuOpen(false), []);
  const handleCanonicalProjectStateChange = useCallback((projectId, data) => {
    const normalizedProjectId = String(projectId || '').trim();
    if (!normalizedProjectId || !data || data.projectId !== normalizedProjectId) return;
    setCanonicalProjectState({
      projectId: normalizedProjectId,
      data,
      loading: false,
      error: '',
    });
  }, []);
  const handleMobileViewChange = useCallback((view) => {
    setActiveView(view);
    setMobileMenuOpen(false);
  }, []);

  const api = useMemo(
    () => createApiClient({
      baseUrl: API_BASE,
      getToken: () => token,
      onUnauthorized: () => {
        localStorage.removeItem('ayex_token');
        systemSnapshotRef.current = null;
        setSystemSnapshot(null);
        setSurfaceState({ loading: false, partial: false, truthSource: 'unavailable' });
        setCriticalResources(EMPTY_CRITICAL_RESOURCES);
        setToken('');
      },
    }),
    [token]
  );

  const acceptCanonicalSnapshot = useCallback((snapshot) => {
    if (!snapshot || typeof snapshot !== 'object') return false;
    systemSnapshotRef.current = snapshot;
    setSystemSnapshot(snapshot);
    setCriticalResources((current) => ({ ...current, snapshot: 'ready' }));
    setSurfaceState((current) => ({ ...current, truthSource: 'snapshot' }));
    return true;
  }, []);

  const handlePinDailyFocus = useCallback(async (draft) => {
    const snapshot = await pinOperatorFocus(api, draft);
    if (!acceptCanonicalSnapshot(snapshot)) throw new Error('canonical focus snapshot unavailable');
    return snapshot;
  }, [acceptCanonicalSnapshot, api]);

  const handleClearDailyFocus = useCallback(async () => {
    const snapshot = await clearOperatorFocus(api);
    if (!acceptCanonicalSnapshot(snapshot)) throw new Error('canonical focus snapshot unavailable');
    return snapshot;
  }, [acceptCanonicalSnapshot, api]);

  async function login(event) {
    event.preventDefault();
    setAuth((current) => ({ ...current, error: '', loading: true }));
    try {
      const data = await publicApi.post('/auth/login', {
        username: auth.username.trim(),
        password: auth.password,
      });
      if (!data?.access_token) throw new Error('missing access token');
      localStorage.setItem('ayex_token', data.access_token);
      setToken(data.access_token);
      setStatus((current) => ({ ...current, ready: true }));
    } catch {
      setAuth((current) => ({ ...current, error: 'Giriş doğrulanamadı. Bilgilerini kontrol edip yeniden dene.' }));
    } finally {
      setAuth((current) => ({ ...current, loading: false }));
    }
  }

  function logout() {
    localStorage.removeItem('ayex_token');
    localStorage.removeItem(SESSION_STORAGE_KEY);
    localStorage.removeItem(PROJECT_STORAGE_KEY);
    setToken('');
    setStatus({ model: '-', latency: '-', mode: '-', source: '-', ready: false });
    setSessions([]);
    setProjects([]);
    setProfile(null);
    setOperatorStatus(null);
    setMemoryReview(null);
    setMemoryRecords(null);
    setMemoryCommandState({ busyKey: '', error: '', notice: '', recovery: '', partial: false });
    setActionReview(null);
    setActionProposals(null);
    setProjectCockpit(null);
    setInsightOverview(null);
    setOperatorToday(null);
    setSystemSnapshot(null);
    systemSnapshotRef.current = null;
    setSurfaceState({ loading: false, partial: false, truthSource: 'unavailable' });
    setCriticalResources(EMPTY_CRITICAL_RESOURCES);
    sessionSelectionInitializedRef.current = false;
    setSelectedSessionId('');
    setSelectedProjectId('');
    projectStateRequestRef.current += 1;
    setCanonicalProjectState({ projectId: '', data: null, loading: false, error: '' });
    setActiveView('home');
    setMobileMenuOpen(false);
  }

  const loadCompatibilitySnapshot = useCallback(async () => {
    const results = await Promise.allSettled([
      api.get('/operator/status'),
      api.get('/insights/overview'),
      api.get('/operator/today'),
    ]);
    const values = results.map(settledValue);
    if (values[0]) setOperatorStatus(values[0]);
    if (values[1]) setInsightOverview(values[1]);
    if (values[2]) setOperatorToday(values[2]);
    return results.some((result) => result.status === 'fulfilled');
  }, [api]);

  const loadCriticalSurface = useCallback(async ({ quiet = false } = {}) => {
    if (!token) return;
    if (!quiet) {
      setSurfaceState((current) => ({ ...current, loading: true }));
      setCriticalResources({
        snapshot: 'loading',
        sessions: 'loading',
        projects: 'loading',
        profile: 'loading',
      });
    }
    const results = await Promise.allSettled([
      api.get('/operator/snapshot'),
      api.get('/sessions?limit=24'),
      api.get('/projects?limit=20'),
      api.get('/profile'),
    ]);
    const [snapshotResult, sessionResult, projectResult, profileResult] = results;
    const snapshot = settledValue(snapshotResult);
    const sessionData = settledValue(sessionResult);
    const projectData = settledValue(projectResult);
    const profileData = settledValue(profileResult);
    const nextSessions = Array.isArray(sessionData?.sessions) ? sessionData.sessions : null;
    const nextProjects = Array.isArray(projectData?.projects) ? projectData.projects : null;

    setCriticalResources({
      snapshot: resourceStatus(snapshotResult),
      sessions: resourceStatus(sessionResult),
      projects: resourceStatus(projectResult),
      profile: resourceStatus(profileResult),
    });

    if (nextSessions) {
      setSessions(nextSessions);
      if (!sessionSelectionInitializedRef.current) {
        sessionSelectionInitializedRef.current = true;
        if (nextSessions[0]?.id) setSelectedSessionId(nextSessions[0].id);
      }
    }
    if (nextProjects) {
      setProjects(nextProjects);
      restoreSelection(
        nextProjects,
        PROJECT_STORAGE_KEY,
        setSelectedProjectId,
        snapshot?.focus?.active_project_id
      );
    }
    if (profileData) setProfile(profileData?.profile || profileData);

    let compatibilityLoaded = false;
    let truthSource = 'unavailable';
    if (snapshot) {
      systemSnapshotRef.current = snapshot;
      setSystemSnapshot(snapshot);
      truthSource = 'snapshot';
    } else if (systemSnapshotRef.current) {
      truthSource = 'snapshot';
    } else {
      compatibilityLoaded = await loadCompatibilitySnapshot();
      truthSource = compatibilityLoaded ? 'compatibility' : 'unavailable';
    }

    const criticalPartial = results.some((result) => result.status === 'rejected')
      || truthSource !== 'snapshot';
    setSurfaceState({ loading: false, partial: criticalPartial, truthSource });
    setStatus((current) => ({
      ...current,
      ready: snapshotResult.status === 'fulfilled' && sessionResult.status === 'fulfilled',
    }));
    return { snapshotAvailable: truthSource === 'snapshot', truthSource };
  }, [api, loadCompatibilitySnapshot, token]);

  const loadCockpitDetails = useCallback(async ({ includeCompatibility = false } = {}) => {
    if (!token) return;
    const results = await Promise.allSettled([
      api.get('/memory/review'),
      api.get('/memory/records'),
      api.get('/actions/review'),
      api.get('/actions/proposals'),
      api.get('/projects/cockpit'),
    ]);
    const values = results.map(settledValue);
    if (values[0]) setMemoryReview(values[0]);
    if (values[1]) setMemoryRecords(values[1]);
    if (values[2]) setActionReview(values[2]);
    if (values[3]) setActionProposals(values[3]);
    if (values[4]) setProjectCockpit(values[4]);
    const compatibilityLoaded = includeCompatibility ? await loadCompatibilitySnapshot() : true;
    if (results.some((result) => result.status === 'rejected') || !compatibilityLoaded) {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
    return results.every((result) => result.status === 'fulfilled') && compatibilityLoaded;
  }, [api, loadCompatibilitySnapshot, token]);

  const refreshActionLifecycle = useCallback(async () => {
    const results = await Promise.allSettled([
      api.get('/actions/proposals'),
      api.get('/actions/review'),
      api.get('/operator/snapshot'),
    ]);
    const values = results.map(settledValue);
    if (values[0]) setActionProposals(values[0]);
    if (values[1]) setActionReview(values[1]);
    if (values[2]) {
      systemSnapshotRef.current = values[2];
      setSystemSnapshot(values[2]);
      setSurfaceState((current) => ({ ...current, truthSource: 'snapshot' }));
    } else if (!systemSnapshotRef.current) {
      await loadCompatibilitySnapshot();
    }
    const refreshState = summarizeActionRefresh(results);
    if (refreshState.partial) {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
    return refreshState;
  }, [api, loadCompatibilitySnapshot]);

  const refreshMemoryLifecycle = useCallback(async () => {
    const results = await Promise.allSettled([
      api.get('/memory/review'),
      api.get('/memory/records'),
      api.get('/operator/snapshot'),
    ]);
    const values = results.map(settledValue);
    if (values[0]) setMemoryReview(values[0]);
    if (values[1]) setMemoryRecords(values[1]);
    if (values[2]) {
      systemSnapshotRef.current = values[2];
      setSystemSnapshot(values[2]);
      setSurfaceState((current) => ({ ...current, truthSource: 'snapshot' }));
    } else if (!systemSnapshotRef.current) {
      await loadCompatibilitySnapshot();
    }
    const refreshState = summarizeMemoryRefresh(results);
    if (refreshState.partial) {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
    return refreshState;
  }, [api, loadCompatibilitySnapshot]);

  const handleMemoryCommand = useCallback(async (command, item, options = {}) => {
    const itemId = String(item?.id || '').trim();
    if (!itemId || memoryBusyRef.current) return false;
    const definitions = {
      approve: {
        path: `/memory/review/${encodeURIComponent(itemId)}/approve`,
        body: {},
        confirm: 'Bu güvenli özeti kalıcı hafızaya hazırlamak için onaylıyor musun?',
        notice: 'Hafıza adayı onaylandı ve uygulama bekliyor.',
      },
      reject: {
        path: `/memory/review/${encodeURIComponent(itemId)}/reject`,
        body: {},
        confirm: 'Bu hafıza adayını reddetmek istediğine emin misin?',
        notice: 'Hafıza adayı reddedildi.',
      },
      apply: {
        path: `/memory/review/${encodeURIComponent(itemId)}/apply`,
        body: { confirm: true },
        confirm: 'Onaylı bu özeti kalıcı hafızaya uygulamak istediğine emin misin?',
        notice: 'Onaylı kayıt kalıcı hafızaya uygulandı.',
      },
    };

    let definition = definitions[command];
    if (command === 'undo') {
      const reason = String(options.reason || '').trim();
      if (!reason) {
        setMemoryCommandState({
          busyKey: '',
          error: 'Geri alma işlemi için kısa bir neden gerekli.',
          notice: '',
          recovery: '',
          partial: false,
        });
        return false;
      }
      definition = {
        path: `/memory/${encodeURIComponent(itemId)}/undo`,
        body: { confirm: true, reason },
        confirm: 'Bu hafıza kaydını geri almak istediğine emin misin?',
        notice: 'Hafıza kaydı geri alındı.',
      };
    }
    if (!definition || !window.confirm(definition.confirm)) return false;

    const busyKey = `${command}:${itemId}`;
    memoryBusyRef.current = busyKey;
    setMemoryCommandState({ busyKey, error: '', notice: '', recovery: '', partial: false });
    try {
      const response = await api.post(definition.path, definition.body);
      const refreshed = await refreshMemoryLifecycle();
      const outcome = evaluateMemoryCommandResponse(command, response);
      if (!outcome.complete) {
        setMemoryCommandState({
          busyKey: '',
          error: '',
          notice: '',
          recovery: memoryRecoveryNotice(outcome, refreshed),
          partial: false,
        });
        return false;
      }
      setMemoryCommandState({
        busyKey: '',
        error: '',
        notice: definition.notice,
        recovery: '',
        partial: refreshed.partial,
      });
      return true;
    } catch (error) {
      let refreshed = null;
      if (command === 'apply' || command === 'undo') {
        try {
          refreshed = await refreshMemoryLifecycle();
        } catch {
          refreshed = { partial: true };
        }
      }
      setMemoryCommandState({
        busyKey: '',
        error: memoryCommandError(command, error),
        notice: '',
        recovery: '',
        partial: Boolean(refreshed?.partial),
      });
      return false;
    } finally {
      memoryBusyRef.current = '';
    }
  }, [api, refreshMemoryLifecycle]);

  const refreshSessionList = useCallback(async () => {
    if (!token) return;
    try {
      const data = await api.get('/sessions?limit=24');
      const nextSessions = Array.isArray(data?.sessions) ? data.sessions : [];
      setSessions(nextSessions);
    } catch {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
  }, [api, token]);

  const deleteSession = useCallback(async (sessionId) => {
    const safeSessionId = String(sessionId || '').trim();
    if (!safeSessionId) return false;
    const result = await api.request(`/sessions/${encodeURIComponent(safeSessionId)}`, {
      method: 'DELETE',
    });
    if (result?.deleted !== true) {
      throw new Error('session deletion was not confirmed');
    }
    setSessions((current) => current.filter((session) => session.id !== safeSessionId));
    setSelectedSessionId((current) => (current === safeSessionId ? '' : current));
    return true;
  }, [api]);

  const refreshSurface = useCallback(async ({ quiet = false } = {}) => {
    const result = await loadCriticalSurface({ quiet });
    await loadCockpitDetails({ includeCompatibility: result?.truthSource !== 'snapshot' });
    return result;
  }, [loadCockpitDetails, loadCriticalSurface]);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    let detailTimer;
    loadCriticalSurface().then((result) => {
      if (!cancelled) {
        detailTimer = window.setTimeout(
          () => loadCockpitDetails({ includeCompatibility: result?.truthSource !== 'snapshot' }),
          250
        );
      }
    });
    return () => {
      cancelled = true;
      window.clearTimeout(detailTimer);
    };
  }, [loadCockpitDetails, loadCriticalSurface, token]);

  useEffect(() => {
    if (!token) return undefined;
    const timer = window.setInterval(() => loadCriticalSurface({ quiet: true }), 90000);
    return () => window.clearInterval(timer);
  }, [loadCriticalSurface, token]);

  useEffect(() => {
    if (selectedSessionId) localStorage.setItem(SESSION_STORAGE_KEY, selectedSessionId);
    else localStorage.removeItem(SESSION_STORAGE_KEY);
  }, [selectedSessionId]);

  useEffect(() => {
    if (selectedProjectId) localStorage.setItem(PROJECT_STORAGE_KEY, selectedProjectId);
    else localStorage.removeItem(PROJECT_STORAGE_KEY);
  }, [selectedProjectId]);

  useEffect(() => {
    const projectId = String(selectedProjectId || '').trim();
    const requestId = projectStateRequestRef.current + 1;
    projectStateRequestRef.current = requestId;

    if (!token || !projectId) {
      setCanonicalProjectState({ projectId: '', data: null, loading: false, error: '' });
      return undefined;
    }

    let cancelled = false;
    setCanonicalProjectState({ projectId, data: null, loading: true, error: '' });
    api.get(`/projects/${encodeURIComponent(projectId)}/state`)
      .then((payload) => {
        if (cancelled || requestId !== projectStateRequestRef.current) return;
        const data = normalizeProjectState(payload, projectId);
        if (!data || data.readOnly !== true) {
          throw new Error('invalid canonical project state');
        }
        setCanonicalProjectState({ projectId, data, loading: false, error: '' });
      })
      .catch(() => {
        if (cancelled || requestId !== projectStateRequestRef.current) return;
        setCanonicalProjectState({
          projectId,
          data: null,
          loading: false,
          error: 'Ana proje zemini okunamadı. Güvenli proje özeti korunuyor.',
        });
      });

    return () => {
      cancelled = true;
    };
  }, [api, selectedProjectId, token]);

  async function handleCreateProject() {
    const name = window.prompt('Proje adı');
    if (!name?.trim()) return;
    try {
      const created = await api.post('/projects', {
        name: name.trim(),
        goal: '',
        status: 'active',
        priority: 3,
        current_focus: '',
        next_actions: [],
        blocked_by: [],
        metadata: {},
      });
      if (created?.id) setSelectedProjectId(created.id);
      await refreshSurface({ quiet: true });
    } catch {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
  }

  async function handleCreateProjectStateProposal(projectId, payload) {
    if (!projectId || !payload) throw new Error('invalid project state proposal');
    return api.post(`/projects/${encodeURIComponent(projectId)}/state-proposals`, payload);
  }

  function startNewSession() {
    sessionSelectionInitializedRef.current = true;
    setSelectedSessionId('');
    localStorage.removeItem(SESSION_STORAGE_KEY);
    setActiveView('home');
    setMobileMenuOpen(false);
  }

  const cockpitProjects = Array.isArray(projectCockpit?.projects) ? projectCockpit.projects : [];
  const selectedProjectRecord = projects.find((item) => item.id === selectedProjectId) || null;
  const selectedCockpitProject = cockpitProjects.find((item) => item.id === selectedProjectId) || null;
  const selectedWorkContext = selectedProjectRecord || selectedCockpitProject
    ? { ...(selectedProjectRecord || {}), ...(selectedCockpitProject || {}) }
    : null;
  const snapshotActiveProjectId = criticalResources.snapshot === 'ready'
    ? String(systemSnapshot?.focus?.active_project_id || '').trim()
    : '';
  const cockpitActiveProjectId = String(
    projectCockpit?.active_project?.id || projectCockpit?.active_project_id || ''
  ).trim();
  const canonicalActiveProjectId = snapshotActiveProjectId || cockpitActiveProjectId;
  const canonicalProjectRecord = projects.find((item) => item.id === canonicalActiveProjectId) || null;
  const canonicalCockpitProject = cockpitProjects.find((item) => item.id === canonicalActiveProjectId)
    || (projectCockpit?.active_project?.id === canonicalActiveProjectId ? projectCockpit.active_project : null);
  const canonicalActiveProject = canonicalActiveProjectId
    ? {
        ...(canonicalProjectRecord || {}),
        ...(canonicalCockpitProject || {}),
        id: canonicalActiveProjectId,
        name: canonicalCockpitProject?.name
          || canonicalProjectRecord?.name
          || systemSnapshot?.focus?.active_project_name
          || '',
      }
    : null;
  const snapshotViewModel = useMemo(
    () => createOperatorSnapshotViewModel(systemSnapshot),
    [systemSnapshot]
  );
  const effectiveOperatorStatus = snapshotViewModel?.operatorStatus || operatorStatus;
  const effectiveInsightOverview = snapshotViewModel?.insightOverview || insightOverview;
  const effectiveOperatorToday = snapshotViewModel?.operatorToday || operatorToday;
  const viewLabel = WORKSPACE_VIEWS.find((item) => item.id === activeView)?.label || 'Ana merkez';
  const profileName = profile?.name || profile?.preferred_name || profile?.username || 'Ahmet';

  if (!token) {
    return <LoginScreen auth={auth} setAuth={setAuth} onSubmit={login} />;
  }

  return (
    <motion.main className="os-root" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
      <WorkspaceSidebar
        activeView={activeView}
        onViewChange={setActiveView}
        sessions={sessions}
        selectedSessionId={selectedSessionId}
        onSelectSession={setSelectedSessionId}
        onNewSession={startNewSession}
        workContextProject={selectedWorkContext}
        canonicalActiveProject={canonicalActiveProject}
        sessionsState={criticalResources.sessions}
        projectsState={criticalResources.projects}
        ready={status.ready}
        onLogout={logout}
      />

      <section className="os-stage">
        <header className="stage-header">
          <div className="mobile-brand"><AyexBrand compact /></div>
          <div className="stage-location">
            <span>AYEX-IA OS</span>
            <strong>{viewLabel}</strong>
          </div>
          <div className="stage-profile" title={profileName}>
            <span>{profileName}</span>
            <CircleUserRound size={21} strokeWidth={1.7} aria-hidden="true" />
          </div>
        </header>

        <div className="stage-content">
          <div
            className="home-workspace"
            style={activeView === 'home' ? undefined : { display: 'none' }}
            aria-hidden={activeView !== 'home'}
          >
            <DailyCommandStrip
              snapshot={systemSnapshot}
              insight={effectiveInsightOverview}
              operatorToday={effectiveOperatorToday}
              activeProject={canonicalActiveProject}
              snapshotState={criticalResources.snapshot}
              partial={surfaceState.partial}
              onNavigate={setActiveView}
              onPinFocus={handlePinDailyFocus}
              onClearFocus={handleClearDailyFocus}
            />
            <ChatPanel
              api={api}
              selectedSessionId={selectedSessionId}
              activeProjectId={canonicalActiveProjectId}
              activeProjectName={canonicalActiveProject?.name || ''}
              serviceReady={status.ready}
              onSessionChange={setSelectedSessionId}
              onDeleteSession={deleteSession}
              onStatus={setStatus}
              onRefreshSurface={refreshSessionList}
            />
          </div>
          <AnimatePresence mode="wait">
            {activeView !== 'home' ? (
              <motion.div
                key={activeView}
                className="view-motion"
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -4 }}
                transition={{ duration: 0.18 }}
              >
              {activeView === 'plan' ? (
                <Suspense fallback={<WorkspaceLoading label="Plan hazırlanıyor" />}>
                  <PlanWorkspace api={api} />
                </Suspense>
              ) : null}
              {activeView === 'projects' ? (
                criticalResources.projects === 'loading' || criticalResources.projects === 'idle' ? (
                  <WorkspaceLoading label="Projeler hazırlanıyor" />
                ) : criticalResources.projects === 'error' && !projects.length ? (
                  <WorkspaceUnavailable
                    title="Proje listesi okunamadı"
                    text="Çalışma bağlamı şu an doğrulanamıyor. Diğer alanları kullanmaya devam edebilirsin."
                  />
                ) : (
                  <Suspense fallback={<WorkspaceLoading label="Projeler hazırlanıyor" />}>
                    <ProjectWorkspace
                      api={api}
                      projects={projects}
                      projectCockpit={projectCockpit}
                      selectedProjectId={selectedProjectId}
                      canonicalProjectState={canonicalProjectState}
                      onSelectProject={setSelectedProjectId}
                      onCreateProject={handleCreateProject}
                      onCreateStateProposal={handleCreateProjectStateProposal}
                      onCanonicalStateChange={handleCanonicalProjectStateChange}
                    />
                  </Suspense>
                )
              ) : null}
              {activeView === 'memory' ? (
                <Suspense fallback={<WorkspaceLoading label="Hafıza hazırlanıyor" />}>
                <MemoryWorkspace
                  memoryReview={memoryReview}
                  memoryRecords={memoryRecords}
                  operatorStatus={effectiveOperatorStatus}
                  commandState={memoryCommandState}
                  onCommand={handleMemoryCommand}
                />
                </Suspense>
              ) : null}
              {activeView === 'actions' ? (
                <Suspense fallback={<WorkspaceLoading label="Aksiyonlar hazırlanıyor" />}>
                <ActionWorkspace
                  api={api}
                  actionReview={actionReview}
                  actionProposals={actionProposals}
                  selectedSessionId={selectedSessionId}
                  onRefresh={refreshActionLifecycle}
                />
                </Suspense>
              ) : null}
              {activeView === 'system' ? (
                <Suspense fallback={<WorkspaceLoading label="Sistem hazırlanıyor" />}>
                <SystemWorkspace
                  api={api}
                  status={status}
                  snapshot={systemSnapshot}
                  operatorStatus={effectiveOperatorStatus}
                  insight={effectiveInsightOverview}
                  freshness={snapshotViewModel?.freshness || null}
                  surfaceState={{ ...surfaceState, resources: criticalResources }}
                  onRefresh={refreshSurface}
                />
                </Suspense>
              ) : null}
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>
      </section>

      <MobileSessionDrawer
        open={mobileMenuOpen}
        onClose={closeMobileMenu}
        sessions={sessions}
        sessionsState={criticalResources.sessions}
        projectsState={criticalResources.projects}
        selectedSessionId={selectedSessionId}
        onSelectSession={(sessionId) => {
          setSelectedSessionId(sessionId);
          setActiveView('home');
        }}
        onNewSession={startNewSession}
        workContextProject={selectedWorkContext}
        canonicalActiveProject={canonicalActiveProject}
        ready={status.ready}
        onLogout={logout}
      />
      <MobileNavigation
        activeView={activeView}
        onViewChange={handleMobileViewChange}
        onMenuOpen={() => setMobileMenuOpen((current) => !current)}
        menuOpen={mobileMenuOpen}
      />
    </motion.main>
  );
}

function WorkspaceLoading({ label }) {
  return (
    <div className="workspace-loading" role="status" aria-live="polite">
      <span aria-hidden="true" />
      {label}
    </div>
  );
}

function WorkspaceUnavailable({ title, text }) {
  return (
    <div className="workspace-loading is-unavailable" role="status">
      <strong>{title}</strong>
      <p>{text}</p>
    </div>
  );
}

function loadWorkspace(name) {
  return import('../components/WorkspaceViews.jsx').then((module) => ({ default: module[name] }));
}

function LoginScreen({ auth, setAuth, onSubmit }) {
  return (
    <main className="login-screen">
      <motion.section className="login-panel" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
        <AyexBrand />
        <div className="login-copy">
          <span>Kişisel işletim sistemi</span>
          <h1>Kontrol alanına gir.</h1>
          <p>Projelerin, kararların ve günlük odağın tek çalışma yüzeyinde.</p>
        </div>
        <form onSubmit={onSubmit}>
          <label className="form-field">
            <span>Kullanıcı adı</span>
            <input
              autoComplete="username"
              value={auth.username}
              onChange={(event) => setAuth((current) => ({ ...current, username: event.target.value }))}
            />
          </label>
          <label className="form-field">
            <span>Parola</span>
            <input
              type="password"
              autoComplete="current-password"
              value={auth.password}
              onChange={(event) => setAuth((current) => ({ ...current, password: event.target.value }))}
            />
          </label>
          {auth.error ? <div className="inline-notice is-error" role="alert">{auth.error}</div> : null}
          <button type="submit" className="primary-button" disabled={auth.loading}>
            {auth.loading ? 'Doğrulanıyor' : 'AYEX-IA OS’i aç'}
          </button>
        </form>
      </motion.section>
      <div className="login-signature">AYEX-IA / KİŞİSEL SİSTEM</div>
    </main>
  );
}

function settledValue(result) {
  return result?.status === 'fulfilled' ? result.value : null;
}

function resourceStatus(result) {
  return result?.status === 'fulfilled' ? 'ready' : 'error';
}

function restoreSelection(items, storageKey, setSelection, preferredId = '') {
  setSelection((current) => {
    const stored = localStorage.getItem(storageKey) || '';
    if (current && items.some((item) => item.id === current)) return current;
    if (stored && items.some((item) => item.id === stored)) return stored;
    if (preferredId && items.some((item) => item.id === preferredId)) return preferredId;
    return items[0]?.id || '';
  });
}
