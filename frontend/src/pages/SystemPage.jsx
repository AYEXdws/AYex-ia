import { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import BackgroundFX from '../components/BackgroundFX';
import ChatPanel from '../components/ChatPanel';
import SessionRail from '../components/SessionRail';
import StatusPanel from '../components/StatusPanel';

const API_BASE = import.meta.env.VITE_API_BASE || '';
const SESSION_STORAGE_KEY = 'ayex_selected_session_id';
const PROJECT_STORAGE_KEY = 'ayex_selected_project_id';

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
  const [actionReview, setActionReview] = useState(null);
  const [projectCockpit, setProjectCockpit] = useState(null);
  const [insightOverview, setInsightOverview] = useState(null);
  const [operatorToday, setOperatorToday] = useState(null);
  const [intelBrief, setIntelBrief] = useState(null);
  const [insight, setInsight] = useState(null);
  const [selectedSessionId, setSelectedSessionId] = useState(localStorage.getItem(SESSION_STORAGE_KEY) || '');
  const [selectedProjectId, setSelectedProjectId] = useState(localStorage.getItem(PROJECT_STORAGE_KEY) || '');

  async function login(e) {
    e.preventDefault();
    setAuth((s) => ({ ...s, error: '', loading: true }));
    try {
      const res = await fetch(`${API_BASE}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: auth.username, password: auth.password })
      });
      const data = await res.json();
      if (!res.ok || !data.access_token) {
        throw new Error(data?.detail || 'Login failed');
      }
      localStorage.setItem('ayex_token', data.access_token);
      setToken(data.access_token);
      setStatus((s) => ({ ...s, ready: true }));
    } catch (err) {
      setAuth((s) => ({ ...s, error: err.message }));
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
    setActionReview(null);
    setProjectCockpit(null);
    setInsightOverview(null);
    setOperatorToday(null);
    setIntelBrief(null);
    setInsight(null);
    setSelectedSessionId('');
    setSelectedProjectId('');
    localStorage.removeItem(SESSION_STORAGE_KEY);
    localStorage.removeItem(PROJECT_STORAGE_KEY);
  }

  const fetchAuthed = useCallback(
    async (path, options = {}) => {
      const res = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers: {
          Authorization: `Bearer ${token}`,
          ...(options.headers || {})
        }
      });
      const contentType = res.headers.get('content-type') || '';
      const data = contentType.includes('application/json') ? await res.json() : {};
      if (!res.ok) {
        if (res.status === 401 || res.status === 403) {
          localStorage.removeItem('ayex_token');
          setToken('');
        }
        const error = new Error(data?.detail || 'Request failed');
        error.status = res.status;
        throw error;
      }
      return data;
    },
    [token]
  );

  const loadSurface = useCallback(async () => {
    if (!token) return;
    try {
      const [
        sessionData,
        projectData,
        profileData,
        selfData,
        operatorData,
        memoryReviewData,
        actionReviewData,
        projectCockpitData,
        insightOverviewData,
        operatorTodayData
      ] = await Promise.all([
        fetchAuthed('/sessions?limit=24'),
        fetchAuthed('/projects?limit=16'),
        fetchAuthed('/profile'),
        fetchAuthed('/self/overview'),
        fetchAuthed('/operator/status').catch(() => null),
        fetchAuthed('/memory/review').catch(() => null),
        fetchAuthed('/actions/review').catch(() => null),
        fetchAuthed('/projects/cockpit').catch(() => null),
        fetchAuthed('/insights/overview').catch(() => null),
        fetchAuthed('/operator/today').catch(() => null),
      ]);

      const nextSessions = Array.isArray(sessionData?.sessions) ? sessionData.sessions : [];
      const nextProjects = Array.isArray(projectData?.projects) ? projectData.projects : [];
      setSessions(nextSessions);
      setProjects(nextProjects);
      setProfile(profileData?.profile || null);
      setSelfOverview(selfData || null);
      setOperatorStatus(operatorData || null);
      setMemoryReview(memoryReviewData || null);
      setActionReview(actionReviewData || null);
      setProjectCockpit(projectCockpitData || null);
      setInsightOverview(insightOverviewData || null);
      setOperatorToday(operatorTodayData || null);
      setSelectedSessionId((current) => {
        const stored = localStorage.getItem(SESSION_STORAGE_KEY) || '';
        if (current && nextSessions.some((item) => item.id === current)) return current;
        if (stored && nextSessions.some((item) => item.id === stored)) return stored;
        return nextSessions[0]?.id || '';
      });
      setSelectedProjectId((current) => {
        const stored = localStorage.getItem(PROJECT_STORAGE_KEY) || '';
        if (current && nextProjects.some((item) => item.id === current)) return current;
        if (stored && nextProjects.some((item) => item.id === stored)) return stored;
        return nextProjects[0]?.id || '';
      });
    } catch (err) {
      if (err?.status === 401 || err?.status === 403) {
        return;
      }
      setStatus((prev) => ({ ...prev, ready: true, source: 'surface_error' }));
    }
  }, [fetchAuthed, token]);

  const loadHeavySurface = useCallback(async () => {
    if (!token) return;
    const [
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
    ] = await Promise.all([
      fetchAuthed('/self/domains').catch(() => null),
      fetchAuthed('/voice/status').catch(() => null),
      fetchAuthed('/public/insights/preview').catch(() => null),
      fetchAuthed('/self/repo-map').catch(() => null),
      fetchAuthed('/self/system-understanding').catch(() => null),
      fetchAuthed('/self/improvement-plan').catch(() => null),
      fetchAuthed('/self/reader-summaries').catch(() => null),
      fetchAuthed('/self/architect-review').catch(() => null),
      fetchAuthed('/self/self-edit-proposals').catch(() => null),
      fetchAuthed('/self/verified-apply-loop').catch(() => null),
      fetchAuthed('/self/learning-candidates').catch(() => null),
      fetchAuthed('/self/next-five-phases').catch(() => null),
      fetchAuthed('/self/proposal-preview').catch(() => null),
      fetchAuthed('/actions/grants').catch(() => ({ grants: [] })),
      fetchAuthed('/intel').catch(() => null),
    ]);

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
  }, [fetchAuthed, token]);

  const refreshSessionList = useCallback(async () => {
    if (!token) return;
    try {
      const sessionData = await fetchAuthed('/sessions?limit=24');
      const nextSessions = Array.isArray(sessionData?.sessions) ? sessionData.sessions : [];
      setSessions(nextSessions);
      setSelectedSessionId((current) => {
        if (current && nextSessions.some((item) => item.id === current)) return current;
        return nextSessions[0]?.id || current || '';
      });
    } catch (err) {
      setStatus((prev) => ({ ...prev, source: `session_refresh_error:${err.message}` }));
    }
  }, [fetchAuthed, token]);

  useEffect(() => {
    loadSurface();
    const timer = window.setTimeout(loadHeavySurface, 500);
    return () => window.clearTimeout(timer);
  }, [loadHeavySurface, loadSurface]);

  useEffect(() => {
    if (!token) return undefined;
    const timer = window.setInterval(loadSurface, 90000);
    return () => window.clearInterval(timer);
  }, [loadSurface, token]);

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
      const created = await fetchAuthed('/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: name.trim(),
          goal: '',
          status: 'active',
          priority: 3,
          current_focus: '',
          next_actions: [],
          blocked_by: [],
          metadata: {}
        })
      });
      setSelectedProjectId(created.id || '');
      await loadSurface();
    } catch (err) {
      setStatus((prev) => ({ ...prev, source: `project_error:${err.message}` }));
    }
  }

  async function handleUpdateProjectGround(projectId, updates) {
    if (!projectId) return;
    const cleaned = {
      current_focus: String(updates?.current_focus || '').trim(),
      next_actions: Array.isArray(updates?.next_actions) ? updates.next_actions.filter(Boolean) : [],
      blocked_by: Array.isArray(updates?.blocked_by) ? updates.blocked_by.filter(Boolean) : [],
    };
    const updated = await fetchAuthed(`/projects/${encodeURIComponent(projectId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cleaned),
    });
    setProjects((current) =>
      current.map((project) => (project.id === projectId ? { ...project, ...updated } : project))
    );
    await loadSurface();
  }

  const activeProject = projects.find((item) => item.id === selectedProjectId) || projects[0] || null;
  const topRisk = insightOverview?.top_risk || operatorStatus?.health_reason || 'Risk sinyali henüz yüklenmedi.';
  const nextStep = insightOverview?.next_best_step || operatorStatus?.recommended_next_step || 'Sıradaki adım henüz hesaplanmadı.';
  const pendingLine = insightOverview?.pending_attention || operatorStatus?.pending_summary || 'Bekleyenler henüz yüklenmedi.';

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
                token={token}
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
                actionReview={actionReview}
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
