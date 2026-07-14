import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import BackgroundFX from '../components/BackgroundFX';
import ChatPanel from '../components/ChatPanel';
import SessionRail from '../components/SessionRail';
import StatusPanel from '../components/StatusPanel';
import { createApiClient } from '../lib/apiClient';

const API_BASE = import.meta.env.VITE_API_BASE || '';
const SESSION_STORAGE_KEY = 'ayex_selected_session_id';
const PROJECT_STORAGE_KEY = 'ayex_selected_project_id';
const publicApi = createApiClient({ baseUrl: API_BASE });

export default function SystemPage() {
  const [token, setToken] = useState(localStorage.getItem('ayex_token') || '');
  const [status, setStatus] = useState({
    model: '-',
    latency: '-',
    mode: '-',
    source: '-',
    ready: false
  });
  const [auth, setAuth] = useState({ username: '', password: '', error: '', loading: false });
  const [sessions, setSessions] = useState([]);
  const [projects, setProjects] = useState([]);
  const [grants, setGrants] = useState([]);
  const [profile, setProfile] = useState(null);
  const [selfOverview, setSelfOverview] = useState(null);
  const [personalDomains, setPersonalDomains] = useState(null);
  const [voiceStatus, setVoiceStatus] = useState(null);
  const [publicInsightPreview, setPublicInsightPreview] = useState(null);
  const [selfRepoMap, setSelfRepoMap] = useState(null);
  const [selfSystemUnderstanding, setSelfSystemUnderstanding] = useState(null);
  const [selfImprovementPlan, setSelfImprovementPlan] = useState(null);
  const [selfReaderSummaries, setSelfReaderSummaries] = useState(null);
  const [selfArchitectReview, setSelfArchitectReview] = useState(null);
  const [selfEditProposals, setSelfEditProposals] = useState(null);
  const [selfVerifiedApplyLoop, setSelfVerifiedApplyLoop] = useState(null);
  const [selfLearningCandidates, setSelfLearningCandidates] = useState(null);
  const [selfNextFivePhases, setSelfNextFivePhases] = useState(null);
  const [selfProposalPreview, setSelfProposalPreview] = useState(null);
  const [operatorStatus, setOperatorStatus] = useState(null);
  const [memoryReview, setMemoryReview] = useState(null);
  const [memoryRecords, setMemoryRecords] = useState(null);
  const [memoryCommandState, setMemoryCommandState] = useState({ busyKey: '', error: '', notice: '' });
  const memoryBusyRef = useRef('');
  const [actionReview, setActionReview] = useState(null);
  const [actionProposals, setActionProposals] = useState(null);
  const [projectCockpit, setProjectCockpit] = useState(null);
  const [insightOverview, setInsightOverview] = useState(null);
  const [operatorToday, setOperatorToday] = useState(null);
  const [systemSnapshot, setSystemSnapshot] = useState(null);
  const [intelBrief, setIntelBrief] = useState(null);
  const [insight, setInsight] = useState(null);
  const [surfaceState, setSurfaceState] = useState({ loading: false, partial: false });
  const [selectedSessionId, setSelectedSessionId] = useState(localStorage.getItem(SESSION_STORAGE_KEY) || '');
  const [selectedProjectId, setSelectedProjectId] = useState(localStorage.getItem(PROJECT_STORAGE_KEY) || '');

  async function login(e) {
    e.preventDefault();
    setAuth((s) => ({ ...s, error: '', loading: true }));
    try {
      const data = await publicApi.post('/auth/login', { username: auth.username, password: auth.password });
      if (!data.access_token) throw new Error('Login failed');
      localStorage.setItem('ayex_token', data.access_token);
      setToken(data.access_token);
      setStatus((s) => ({ ...s, ready: true }));
    } catch {
      setAuth((s) => ({ ...s, error: 'Giriş doğrulanamadı. Bilgilerini kontrol edip yeniden dene.' }));
    } finally {
      setAuth((s) => ({ ...s, loading: false }));
    }
  }

  function logout() {
    localStorage.removeItem('ayex_token');
    setToken('');
    setStatus({ model: '-', latency: '-', mode: '-', source: '-', ready: false });
    setSessions([]);
    setProjects([]);
    setGrants([]);
    setProfile(null);
    setSelfOverview(null);
    setPersonalDomains(null);
    setVoiceStatus(null);
    setPublicInsightPreview(null);
    setSelfRepoMap(null);
    setSelfSystemUnderstanding(null);
    setSelfImprovementPlan(null);
    setSelfReaderSummaries(null);
    setSelfArchitectReview(null);
    setSelfEditProposals(null);
    setSelfVerifiedApplyLoop(null);
    setSelfLearningCandidates(null);
    setSelfNextFivePhases(null);
    setSelfProposalPreview(null);
    setOperatorStatus(null);
    setMemoryReview(null);
    setMemoryRecords(null);
    setMemoryCommandState({ busyKey: '', error: '', notice: '' });
    setActionReview(null);
    setActionProposals(null);
    setProjectCockpit(null);
    setInsightOverview(null);
    setOperatorToday(null);
    setSystemSnapshot(null);
    setIntelBrief(null);
    setInsight(null);
    setSurfaceState({ loading: false, partial: false });
    setSelectedSessionId('');
    setSelectedProjectId('');
    localStorage.removeItem(SESSION_STORAGE_KEY);
    localStorage.removeItem(PROJECT_STORAGE_KEY);
  }

  const api = useMemo(
    () =>
      createApiClient({
        baseUrl: API_BASE,
        getToken: () => token,
        onUnauthorized: () => {
          localStorage.removeItem('ayex_token');
          setToken('');
        }
      }),
    [token]
  );

  const loadCompatibilitySnapshot = useCallback(async () => {
    const paths = [
      '/operator/status',
      '/insights/overview',
      '/projects/cockpit',
      '/operator/today',
      '/memory/review',
      '/actions/review'
    ];
    const results = await Promise.allSettled(paths.map((path) => api.get(path)));
    const values = results.map(settledValue);
    if (values[0]) setOperatorStatus(values[0]);
    if (values[1]) setInsightOverview(values[1]);
    if (values[2]) setProjectCockpit(values[2]);
    if (values[3]) setOperatorToday(values[3]);
    if (values[4]) setMemoryReview(values[4]);
    if (values[5]) setActionReview(values[5]);
    return results.every((result) => result.status === 'fulfilled');
  }, [api]);

  const loadCriticalSurface = useCallback(async () => {
    if (!token) return;
    setSurfaceState({ loading: true, partial: false });
    const results = await Promise.allSettled([
      api.get('/operator/snapshot'),
      api.get('/sessions?limit=24'),
      api.get('/projects?limit=16'),
      api.get('/profile')
    ]);
    const [snapshotResult, sessionResult, projectResult, profileResult] = results;
    const sessionData = settledValue(sessionResult);
    const projectData = settledValue(projectResult);
    const profileData = settledValue(profileResult);
    const nextSessions = Array.isArray(sessionData?.sessions) ? sessionData.sessions : null;
    const nextProjects = Array.isArray(projectData?.projects) ? projectData.projects : null;

    if (nextSessions) {
      setSessions(nextSessions);
      restoreSelection(nextSessions, SESSION_STORAGE_KEY, setSelectedSessionId);
    }
    if (nextProjects) {
      setProjects(nextProjects);
      restoreSelection(nextProjects, PROJECT_STORAGE_KEY, setSelectedProjectId);
    }
    if (profileData) {
      setProfile(profileData?.profile || null);
    }

    const snapshot = settledValue(snapshotResult);
    let compatibilityLoaded = false;
    if (snapshot) {
      setSystemSnapshot(snapshot);
      applySnapshotAdapters(snapshot, nextProjects || [], {
        setOperatorStatus,
        setInsightOverview,
        setProjectCockpit,
        setOperatorToday
      });
    } else {
      compatibilityLoaded = await loadCompatibilitySnapshot();
    }

    const fulfilled = results.filter((result) => result.status === 'fulfilled').length;
    setSurfaceState({
      loading: false,
      partial:
        results.slice(1).some((result) => result.status === 'rejected') ||
        (snapshotResult.status === 'rejected' && !compatibilityLoaded)
    });
    setStatus((previous) => ({ ...previous, ready: fulfilled > 0 || compatibilityLoaded }));
  }, [api, loadCompatibilitySnapshot, token]);

  const loadCockpitDetails = useCallback(async () => {
    if (!token) return;
    const results = await Promise.allSettled([
      api.get('/operator/status'),
      api.get('/memory/review'),
      api.get('/memory/records'),
      api.get('/actions/review'),
      api.get('/actions/proposals'),
      api.get('/projects/cockpit'),
      api.get('/insights/overview'),
      api.get('/operator/today')
    ]);
    const values = results.map(settledValue);
    if (values[0]) setOperatorStatus(values[0]);
    if (values[1]) setMemoryReview(values[1]);
    if (values[2]) setMemoryRecords(values[2]);
    if (values[3]) setActionReview(values[3]);
    if (values[4]) setActionProposals(values[4]);
    if (values[5]) setProjectCockpit(values[5]);
    if (values[6]) setInsightOverview(values[6]);
    if (values[7]) setOperatorToday(values[7]);
  }, [api, token]);

  const refreshActionLifecycle = useCallback(async () => {
    const results = await Promise.allSettled([
      api.get('/actions/proposals'),
      api.get('/actions/review'),
      api.get('/operator/snapshot'),
      api.get('/operator/status')
    ]);
    const [proposalResult, reviewResult, snapshotResult, operatorResult] = results;
    const proposalData = settledValue(proposalResult);
    const reviewData = settledValue(reviewResult);
    const snapshotData = settledValue(snapshotResult);
    const operatorData = settledValue(operatorResult);

    if (proposalData) setActionProposals(proposalData);
    if (reviewData) setActionReview(reviewData);
    if (operatorData) setOperatorStatus(operatorData);
    if (snapshotData) {
      setSystemSnapshot(snapshotData);
      applySnapshotAdapters(snapshotData, projects, {
        setOperatorStatus,
        setInsightOverview,
        setProjectCockpit,
        setOperatorToday
      });
    }
    return results.every((result) => result.status === 'fulfilled');
  }, [api, projects]);

  const refreshMemoryLifecycle = useCallback(async () => {
    const results = await Promise.allSettled([
      api.get('/memory/review'),
      api.get('/memory/records'),
      api.get('/operator/snapshot'),
      api.get('/operator/status')
    ]);
    const [reviewResult, recordsResult, snapshotResult, operatorResult] = results;
    const reviewData = settledValue(reviewResult);
    const recordsData = settledValue(recordsResult);
    const snapshotData = settledValue(snapshotResult);
    const operatorData = settledValue(operatorResult);

    if (reviewData) setMemoryReview(reviewData);
    if (recordsData) setMemoryRecords(recordsData);
    if (operatorData) setOperatorStatus(operatorData);
    if (snapshotData) {
      setSystemSnapshot(snapshotData);
      applySnapshotAdapters(snapshotData, projects, {
        setOperatorStatus,
        setInsightOverview,
        setProjectCockpit,
        setOperatorToday
      });
    }
    return results.every((result) => result.status === 'fulfilled');
  }, [api, projects]);

  const handleMemoryCommand = useCallback(async (command, item) => {
    const itemId = String(item?.id || '').trim();
    if (!itemId || memoryBusyRef.current) return;

    let path = '';
    let body = {};
    let confirmation = '';
    let successNotice = '';
    if (command === 'approve') {
      path = `/memory/review/${encodeURIComponent(itemId)}/approve`;
      confirmation = 'Bu güvenli özeti kalıcı hafızaya hazırlamak için onaylıyor musun? Henüz hafızaya yazılmayacak.';
      successNotice = 'Hafıza adayı onaylandı ve uygulama bekliyor.';
    } else if (command === 'reject') {
      path = `/memory/review/${encodeURIComponent(itemId)}/reject`;
      confirmation = 'Bu hafıza adayını reddetmek istediğine emin misin?';
      successNotice = 'Hafıza adayı reddedildi.';
    } else if (command === 'apply') {
      path = `/memory/review/${encodeURIComponent(itemId)}/apply`;
      body = { confirm: true };
      confirmation = 'Onaylı bu özeti kalıcı hafızaya uygulamak istediğine emin misin? İşlem denetim kaydı oluşturur.';
      successNotice = 'Onaylı kayıt kalıcı hafızaya uygulandı.';
    } else if (command === 'undo') {
      const reason = window.prompt('Geri alma nedenini kısa ve açık yaz.');
      if (!reason?.trim()) return;
      path = `/memory/${encodeURIComponent(itemId)}/undo`;
      body = { confirm: true, reason: reason.trim() };
      confirmation = 'Bu hafıza kaydını geri almak istediğine emin misin? Geri alma işlemi denetim kaydına yazılır.';
      successNotice = 'Hafıza kaydı geri alındı.';
    } else {
      return;
    }

    if (!window.confirm(confirmation)) return;
    const busyKey = `${command}:${itemId}`;
    memoryBusyRef.current = busyKey;
    setMemoryCommandState({ busyKey, error: '', notice: '' });
    try {
      await api.post(path, body);
      const fullyRefreshed = await refreshMemoryLifecycle();
      setMemoryCommandState({
        busyKey: '',
        error: fullyRefreshed ? '' : 'İşlem tamamlandı; bazı sayaçlar henüz yenilenemedi.',
        notice: successNotice
      });
    } catch {
      setMemoryCommandState({
        busyKey: '',
        error: 'Hafıza komutu tamamlanamadı. Mevcut kayıtlar değiştirilmeden ekranda tutuldu.',
        notice: ''
      });
    } finally {
      memoryBusyRef.current = '';
    }
  }, [api, refreshMemoryLifecycle]);

  const loadHeavySurface = useCallback(async () => {
    if (!token) return;
    const [
      selfData,
      domainData,
      voiceData,
      publicPreviewData,
      repoMapData,
      systemUnderstandingData,
      improvementPlanData,
      readerSummariesData,
      architectReviewData,
      selfEditProposalsData,
      verifiedApplyLoopData,
      learningCandidatesData,
      nextFivePhasesData,
      proposalPreviewData,
      grantData,
      intelData,
    ] = (await Promise.allSettled([
      api.get('/self/overview'),
      api.get('/self/domains'),
      api.get('/voice/status'),
      api.get('/public/insights/preview'),
      api.get('/self/repo-map'),
      api.get('/self/system-understanding'),
      api.get('/self/improvement-plan'),
      api.get('/self/reader-summaries'),
      api.get('/self/architect-review'),
      api.get('/self/self-edit-proposals'),
      api.get('/self/verified-apply-loop'),
      api.get('/self/learning-candidates'),
      api.get('/self/next-five-phases'),
      api.get('/self/proposal-preview'),
      api.get('/actions/grants'),
      api.get('/intel')
    ])).map(settledValue);

    setSelfOverview(selfData || null);
    setPersonalDomains(domainData || null);
    setVoiceStatus(voiceData || null);
    setPublicInsightPreview(publicPreviewData || null);
    setSelfRepoMap(repoMapData || null);
    setSelfSystemUnderstanding(systemUnderstandingData || null);
    setSelfImprovementPlan(improvementPlanData || null);
    setSelfReaderSummaries(readerSummariesData || null);
    setSelfArchitectReview(architectReviewData || null);
    setSelfEditProposals(selfEditProposalsData || null);
    setSelfVerifiedApplyLoop(verifiedApplyLoopData || null);
    setSelfLearningCandidates(learningCandidatesData || null);
    setSelfNextFivePhases(nextFivePhasesData || null);
    setSelfProposalPreview(proposalPreviewData || null);
    setGrants(Array.isArray(grantData?.grants) ? grantData.grants : []);
    setIntelBrief(intelData || null);
  }, [api, token]);

  const refreshSessionList = useCallback(async () => {
    if (!token) return;
    try {
      const sessionData = await api.get('/sessions?limit=24');
      const nextSessions = Array.isArray(sessionData?.sessions) ? sessionData.sessions : [];
      setSessions(nextSessions);
      setSelectedSessionId((current) => {
        if (current && nextSessions.some((item) => item.id === current)) return current;
        return nextSessions[0]?.id || current || '';
      });
    } catch {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
  }, [api, token]);

  useEffect(() => {
    if (!token) return undefined;
    let cancelled = false;
    let detailTimer;
    let archiveTimer;
    loadCriticalSurface().finally(() => {
      if (cancelled) return;
      detailTimer = window.setTimeout(loadCockpitDetails, 300);
      archiveTimer = window.setTimeout(loadHeavySurface, 1800);
    });
    return () => {
      cancelled = true;
      window.clearTimeout(detailTimer);
      window.clearTimeout(archiveTimer);
    };
  }, [loadCockpitDetails, loadCriticalSurface, loadHeavySurface, token]);

  useEffect(() => {
    if (!token) return undefined;
    const timer = window.setInterval(loadCriticalSurface, 90000);
    return () => window.clearInterval(timer);
  }, [loadCriticalSurface, token]);

  useEffect(() => {
    if (selectedSessionId) {
      localStorage.setItem(SESSION_STORAGE_KEY, selectedSessionId);
    }
  }, [selectedSessionId]);

  useEffect(() => {
    if (selectedProjectId) {
      localStorage.setItem(PROJECT_STORAGE_KEY, selectedProjectId);
    }
  }, [selectedProjectId]);

  async function handleCreateProject() {
    const name = window.prompt('Proje adi');
    if (!name || !name.trim()) return;
    try {
      const created = await api.post('/projects', {
        name: name.trim(),
        goal: '',
        status: 'active',
        priority: 3,
        current_focus: '',
        next_actions: [],
        blocked_by: [],
        metadata: {}
      });
      setSelectedProjectId(created.id || '');
      await loadCriticalSurface();
    } catch {
      setSurfaceState((current) => ({ ...current, partial: true }));
    }
  }

  async function handleUpdateProjectGround(projectId, updates) {
    if (!projectId) return;
    const cleaned = {
      current_focus: String(updates?.current_focus || '').trim(),
      next_actions: Array.isArray(updates?.next_actions) ? updates.next_actions.filter(Boolean) : [],
      blocked_by: Array.isArray(updates?.blocked_by) ? updates.blocked_by.filter(Boolean) : [],
    };
    const updated = await api.patch(`/projects/${encodeURIComponent(projectId)}`, cleaned);
    setProjects((current) =>
      current.map((project) => (project.id === projectId ? { ...project, ...updated } : project))
    );
    await loadCriticalSurface();
  }

  const activeProject = projects.find((item) => item.id === selectedProjectId) || projects[0] || null;
  const topRisk = systemSnapshot?.focus?.top_risk || insightOverview?.top_risk || operatorStatus?.health_reason || 'Risk sinyali henüz yüklenmedi.';
  const nextStep = systemSnapshot?.focus?.next_step || insightOverview?.next_best_step || operatorStatus?.recommended_next_step || 'Sıradaki adım henüz hesaplanmadı.';
  const pendingLine = systemSnapshot
    ? snapshotPendingLine(systemSnapshot.pending)
    : insightOverview?.pending_attention || operatorStatus?.pending_summary || 'Bekleyenler henüz yüklenmedi.';

  return (
    <motion.main
      className="relative h-full min-h-0 w-full overflow-hidden"
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.45 }}
    >
      <BackgroundFX variant="desk" />

      <div className="operator-shell mx-auto max-w-[1540px]">
        {!token ? (
          <section className="glass-card mx-auto mt-8 w-full max-w-md p-6 md:p-7">
            <div className="section-kicker">AYEX-IA PC OS</div>
            <h2 className="panel-title mb-3 mt-2 text-2xl text-[var(--text)]">Sistem girişi</h2>
            <p className="mb-5 text-sm leading-6 text-[var(--muted)]">
              Kişisel işletim alanı. Girişten sonra komuta yüzeyi doğrudan açılır.
            </p>
            <form onSubmit={login} className="space-y-3">
              <input
                value={auth.username}
                onChange={(e) => setAuth((s) => ({ ...s, username: e.target.value }))}
                placeholder="Username"
                className="soft-input h-12 px-4 text-sm"
              />
              <input
                type="password"
                value={auth.password}
                onChange={(e) => setAuth((s) => ({ ...s, password: e.target.value }))}
                placeholder="Password"
                className="soft-input h-12 px-4 text-sm"
              />
              {auth.error ? <p className="text-xs text-[var(--danger)]">{auth.error}</p> : null}
              <button
                type="submit"
                disabled={auth.loading}
                className="soft-button h-12 w-full rounded-lg text-xs tracking-[0.16em]"
              >
                {auth.loading ? 'KONTROL EDİLİYOR' : 'SİSTEMİ AÇ'}
              </button>
            </form>
          </section>
        ) : (
          <>
            <header className="operator-topbar">
              <div className="operator-title">
                <motion.div
                  className="brand-seal"
                  aria-hidden="true"
                  animate={{ opacity: [0.86, 1, 0.86], scale: [0.992, 1, 0.992] }}
                  transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut' }}
                />
                <div className="brand-copy">
                  <div className="section-kicker">Kişisel Operasyon Sistemi</div>
                  <h1>AYEX-IA</h1>
                  <div className="brand-subtitle">PC OS · kontrol sende</div>
                  {surfaceState.loading ? (
                    <div className="mt-1 text-[10px] text-[var(--muted)]" role="status">Sinyaller yükleniyor</div>
                  ) : surfaceState.partial ? (
                    <div className="mt-1 text-[10px] text-[var(--accent-strong)]" role="status">Bazı sinyaller arka planda yenileniyor</div>
                  ) : null}
                </div>
              </div>
              <div className="operator-signal-grid">
                <TopSignal label="Odak" value={activeProject?.name || 'Seçilmedi'} />
                <TopSignal label="Risk" value={topRisk} />
                <TopSignal label="Hamle" value={nextStep} />
                <TopSignal label="Bekleyen" value={pendingLine} />
              </div>
            </header>

            <section className="operator-workspace">
              <SessionRail
                sessions={sessions}
                projects={projects}
                selectedSessionId={selectedSessionId}
                selectedProjectId={selectedProjectId}
                onSelectSession={setSelectedSessionId}
                onSelectProject={setSelectedProjectId}
                onNewSession={() => setSelectedSessionId('')}
                onNewProject={handleCreateProject}
                onUpdateProject={handleUpdateProjectGround}
              />
              <ChatPanel
                api={api}
                selectedSessionId={selectedSessionId}
                selectedProjectId={activeProject?.id || selectedProjectId}
                selectedProjectName={activeProject?.name || ''}
                activeProject={activeProject}
                operatorToday={operatorToday}
                insightOverview={insightOverview}
                projectCockpit={projectCockpit}
                onSessionChange={setSelectedSessionId}
                onStatus={setStatus}
                onRefreshSurface={refreshSessionList}
                onInsight={setInsight}
              />
              <StatusPanel
                status={status}
                intelBrief={intelBrief}
                insight={insight}
                profile={profile}
                selfOverview={selfOverview}
                personalDomains={personalDomains}
                voiceStatus={voiceStatus}
                publicInsightPreview={publicInsightPreview}
                selfRepoMap={selfRepoMap}
                selfSystemUnderstanding={selfSystemUnderstanding}
                selfImprovementPlan={selfImprovementPlan}
                selfReaderSummaries={selfReaderSummaries}
                selfArchitectReview={selfArchitectReview}
                selfEditProposals={selfEditProposals}
                selfVerifiedApplyLoop={selfVerifiedApplyLoop}
                selfLearningCandidates={selfLearningCandidates}
                selfNextFivePhases={selfNextFivePhases}
                selfProposalPreview={selfProposalPreview}
                operatorStatus={operatorStatus}
                memoryReview={memoryReview}
                memoryRecords={memoryRecords}
                memoryCommandState={memoryCommandState}
                onMemoryCommand={handleMemoryCommand}
                actionReview={actionReview}
                actionProposals={actionProposals}
                actionApi={api}
                actionSessionId={selectedSessionId}
                onRefreshActionLifecycle={refreshActionLifecycle}
                repoApi={api}
                projectCockpit={projectCockpit}
                insightOverview={insightOverview}
                operatorToday={operatorToday}
                projects={projects}
                grants={grants}
                selectedProjectId={selectedProjectId}
                onLogout={logout}
              />
            </section>
          </>
        )}
      </div>
    </motion.main>
  );
}

function settledValue(result) {
  return result?.status === 'fulfilled' ? result.value : null;
}

function restoreSelection(items, storageKey, setSelection) {
  setSelection((current) => {
    const stored = localStorage.getItem(storageKey) || '';
    if (current && items.some((item) => item.id === current)) return current;
    if (stored && items.some((item) => item.id === stored)) return stored;
    return items[0]?.id || '';
  });
}

function applySnapshotAdapters(snapshot, projects, setters) {
  const health = snapshot?.health || {};
  const focus = snapshot?.focus || {};
  const pending = snapshot?.pending || {};
  const repo = snapshot?.repo || {};
  const activeProject =
    projects.find((project) => project.id === focus.active_project_id) || projects[0] || null;
  const operator = {
    ok: snapshot?.ok,
    read_only: snapshot?.read_only,
    branch: repo.branch || '',
    changed_entries: repo.changed_entries ?? 0,
    health_label: health.label || 'Bilinmiyor',
    health_reason: health.reason || '',
    risk_level: health.risk_level || 'unknown',
    system_health_verdict: health.verdict || 'unknown',
    recommended_next_step: focus.next_step || '',
    pending_summary: snapshotPendingLine(pending),
    memory_review_pending_count: pending.memory ?? 0,
    action_approval_count: pending.approvals ?? 0,
    patch_proposal_count: pending.patch_proposals ?? 0,
    action_audit_count: pending.audit_events ?? 0,
    patch_apply_event_count: pending.patch_apply_events ?? 0,
    patch_recovery_event_count: pending.patch_recovery_events ?? 0
  };
  const insight = {
    ok: snapshot?.ok,
    read_only: snapshot?.read_only,
    system_state: health.label || health.verdict || '',
    primary_focus: focus.today_focus || focus.active_project_name || '',
    top_risk: focus.top_risk || health.reason || '',
    next_best_step: focus.next_step || '',
    pending_attention: snapshotPendingLine(pending),
    today_focus: focus.today_focus || ''
  };
  const projectCockpit = {
    ok: snapshot?.ok,
    read_only: snapshot?.read_only,
    total_projects: projects.length,
    active_project: activeProject,
    projects,
    project_summary: focus.project_summary || '',
    recommended_next_step: focus.next_step || '',
    risk_level: health.risk_level || 'unknown'
  };
  const today = {
    ok: snapshot?.ok,
    read_only: snapshot?.read_only,
    title: 'Bugünün operator özeti',
    summary: focus.project_summary || health.reason || '',
    focus_items: focus.today_focus ? [focus.today_focus] : [],
    blockers: focus.top_risk ? [focus.top_risk] : [],
    recommended_sequence: focus.next_step ? [focus.next_step] : []
  };

  setters.setOperatorStatus((current) => ({ ...current, ...operator }));
  setters.setInsightOverview((current) => ({ ...current, ...insight }));
  setters.setProjectCockpit((current) => ({ ...current, ...projectCockpit }));
  setters.setOperatorToday((current) => ({ ...current, ...today }));
}

function snapshotPendingLine(pending = {}) {
  const memory = Number(pending.memory || 0);
  const approvals = Number(pending.approvals || 0);
  const proposals = Number(pending.patch_proposals || 0);
  if (!memory && !approvals && !proposals) return 'Bekleyen kritik kayıt yok.';
  return `${memory} hafıza, ${approvals} onay, ${proposals} kod teklifi bekliyor.`;
}

function TopSignal({ label, value }) {
  const displayValue = cleanOperatorSignal(value);
  return (
    <div className="top-signal" title={displayValue}>
      <span>{label}</span>
      <strong>{displayValue || '-'}</strong>
    </div>
  );
}

function cleanOperatorSignal(value) {
  return String(value || '')
    .replace(/patch proposals/gi, 'kod teklifleri')
    .replace(/patch proposal/gi, 'kod teklifi')
    .replace(/memory candidates/gi, 'hafıza adayları')
    .replace(/memory candidate/gi, 'hafıza adayı')
    .replace(/approval records/gi, 'onay kayıtları')
    .replace(/approvals/gi, 'onaylar')
    .replace(/approval/gi, 'onay')
    .replace(/action safety/gi, 'aksiyon güvenliği')
    .replace(/read-only/gi, 'sadece izleme')
    .replace(/read only/gi, 'sadece izleme')
    .replace(/apply\/restore/gi, 'yan etkili çalışma')
    .replace(/approve\/reject/gi, 'review kararı')
    .replace(/approve\/apply/gi, 'kalıcı yazım')
    .replace(/\bexecution\b/gi, 'çalışma')
    .replace(/\bapply\b/gi, 'çalıştırma')
    .replace(/\brestore\b/gi, 'geri dönüş')
    .replace(/\bapprove\b/gi, 'onay')
    .replace(/\breject\b/gi, 'ret')
    .replace(/\bproposal\b/gi, 'teklif')
    .replace(/\bcandidate\b/gi, 'aday')
    .replace(/\bozetlerini\b/gi, 'özetlerini')
    .replace(/\bakisini\b/gi, 'akışını')
    .replace(/\bbirak\b/gi, 'bırak')
    .replace(/\s{2,}/g, ' ')
    .trim();
}
