import { useCallback, useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import BackgroundFX from '../components/BackgroundFX';
import ChatPanel from '../components/ChatPanel';
import SessionRail from '../components/SessionRail';
import StatusPanel from '../components/StatusPanel';

const API_BASE = import.meta.env.VITE_API_BASE || '';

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
  const [selectedSessionId, setSelectedSessionId] = useState('');
  const [selectedProjectId, setSelectedProjectId] = useState('');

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
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.detail || 'Request failed');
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
        fetchAuthed('/actions/grants'),
        fetchAuthed('/intel'),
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
      setOperatorStatus(operatorData || null);
      setMemoryReview(memoryReviewData || null);
      setActionReview(actionReviewData || null);
      setProjectCockpit(projectCockpitData || null);
      setInsightOverview(insightOverviewData || null);
      setOperatorToday(operatorTodayData || null);
      setGrants(Array.isArray(grantData?.grants) ? grantData.grants : []);
      setIntelBrief(intelData || null);
      setSelectedSessionId((current) => {
        if (current && nextSessions.some((item) => item.id === current)) return current;
        return nextSessions[0]?.id || '';
      });
      setSelectedProjectId((current) => {
        if (current && nextProjects.some((item) => item.id === current)) return current;
        return nextProjects[0]?.id || '';
      });
    } catch (err) {
      setStatus((prev) => ({ ...prev, ready: true, source: 'surface_error' }));
    }
  }, [fetchAuthed, token]);

  useEffect(() => {
    loadSurface();
  }, [loadSurface]);

  useEffect(() => {
    if (!token) return undefined;
    const timer = window.setInterval(loadSurface, 90000);
    return () => window.clearInterval(timer);
  }, [loadSurface, token]);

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

  const handleMemoryReviewDecision = useCallback(
    async (itemId, decision) => {
      if (!itemId || !decision) return;
      try {
        await fetchAuthed(`/memory/review/${encodeURIComponent(itemId)}/${decision}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reviewer_note: '' })
        });
        await loadSurface();
      } catch (err) {
        setStatus((prev) => ({ ...prev, source: `memory_review_error:${err.message}` }));
      }
    },
    [fetchAuthed, loadSurface]
  );

  const handleActionApprovalReject = useCallback(
    async (approvalId) => {
      if (!approvalId) return;
      try {
        await fetchAuthed(`/actions/review/approvals/${encodeURIComponent(approvalId)}/reject`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ reason: 'operator_rejected_from_cockpit' })
        });
        await loadSurface();
      } catch (err) {
        setStatus((prev) => ({ ...prev, source: `action_review_error:${err.message}` }));
      }
    },
    [fetchAuthed, loadSurface]
  );

  const activeProject = projects.find((item) => item.id === selectedProjectId) || projects[0] || null;
  const latestDecision = Array.isArray(selfOverview?.recent_decisions) ? selfOverview.recent_decisions[0] : null;

  return (
    <motion.main
      className="relative h-full w-full"
      initial={{ opacity: 0, scale: 0.98 }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.45 }}
    >
      <BackgroundFX variant="desk" />

      <div className="relative z-10 mx-auto flex h-full w-full max-w-[1500px] flex-col gap-4 p-4 md:p-6">
        <header className="glass-card flex flex-col gap-4 px-5 py-5 md:flex-row md:items-end md:justify-between md:px-7">
          <div className="max-w-2xl">
            <div className="section-kicker">AYEX / Operator</div>
            <h1 className="panel-title mt-2 text-3xl text-[var(--text)] md:text-[2.4rem]">Personal Cognitive OS</h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-[var(--muted)]">
              Bu yuzey artik feed urunu degil. AYEX burada hafiza, karar, proje ve izinli action katmanlarini tek
              operator akisi olarak toplar.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 md:justify-end">
            <div className="nav-pill nav-pill-active">PRIVATE</div>
          </div>
        </header>

        {!token ? (
          <section className="glass-card mx-auto mt-8 w-full max-w-md p-6 md:p-7">
            <div className="section-kicker">Giris</div>
            <h2 className="panel-title mb-3 mt-2 text-2xl text-[var(--text)]">AYEX erisimi</h2>
            <p className="mb-5 text-sm leading-6 text-[var(--muted)]">
              Bu alan tek kullanicili private workspace. Giris sonrasi operator workspace dogrudan acilir.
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
                className="soft-button h-12 w-full rounded-2xl text-xs tracking-[0.16em]"
              >
                {auth.loading ? 'KONTROL EDILIYOR' : 'WORKSPACE AC'}
              </button>
            </form>
          </section>
        ) : (
          <>
            <section className="grid gap-4 md:grid-cols-3">
              <FocusCell
                label="Aktif Proje"
                value={activeProject?.name || 'Yok'}
                detail={activeProject?.current_focus || activeProject?.goal || 'Henüz aktif odak tanımlanmadı.'}
              />
              <FocusCell
                label="Son Karar"
                value={latestDecision?.decision_type || 'Yok'}
                detail={latestDecision?.verdict || 'Karar geçmişi henüz birikmedi.'}
              />
              <FocusCell
                label="Sistem"
                value={`${selfOverview?.counts?.projects || 0} proje`}
                detail={selfOverview?.summary || 'Self overview henüz yüklenmedi.'}
              />
            </section>

            <section className="grid min-h-0 flex-1 grid-cols-1 gap-4 md:grid-cols-[320px_minmax(0,1fr)_360px]">
              <SessionRail
                sessions={sessions}
                projects={projects}
                selectedSessionId={selectedSessionId}
                selectedProjectId={selectedProjectId}
                onSelectSession={setSelectedSessionId}
                onSelectProject={setSelectedProjectId}
                onNewSession={() => setSelectedSessionId('')}
                onNewProject={handleCreateProject}
              />
              <ChatPanel
                token={token}
                selectedSessionId={selectedSessionId}
                selectedProjectId={activeProject?.id || selectedProjectId}
                selectedProjectName={activeProject?.name || ''}
                onSessionChange={setSelectedSessionId}
                onStatus={setStatus}
                onRefreshSurface={loadSurface}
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
                onMemoryReviewDecision={handleMemoryReviewDecision}
                onActionApprovalReject={handleActionApprovalReject}
                onLogout={logout}
              />
            </section>
          </>
        )}
      </div>
    </motion.main>
  );
}

function FocusCell({ label, value, detail }) {
  return (
    <div className="glass-card px-4 py-4">
      <div className="text-[11px] uppercase tracking-[0.14em] text-[var(--muted)]">{label}</div>
      <div className="mt-2 text-lg font-semibold text-[var(--text)]">{value}</div>
      <div className="mt-2 text-sm leading-6 text-[var(--muted)]">{detail}</div>
    </div>
  );
}
