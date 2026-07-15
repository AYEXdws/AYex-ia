import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { buildDailyOperatorModel } from '../src/lib/operatorSnapshot.js';

const dailySource = readFileSync(
  new URL('../src/components/DailyCommandStrip.jsx', import.meta.url),
  'utf8'
);
const systemPageSource = readFileSync(
  new URL('../src/pages/SystemPage.jsx', import.meta.url),
  'utf8'
);
const sidebarSource = readFileSync(
  new URL('../src/components/WorkspaceSidebar.jsx', import.meta.url),
  'utf8'
);
const workspaceViewsSource = readFileSync(
  new URL('../src/components/WorkspaceViews.jsx', import.meta.url),
  'utf8'
);
const planWorkspaceSource = readFileSync(
  new URL('../src/components/PlanWorkspace.jsx', import.meta.url),
  'utf8'
);
const stylesSource = readFileSync(
  new URL('../src/styles/index.css', import.meta.url),
  'utf8'
);
const chatPanelSource = readFileSync(
  new URL('../src/components/ChatPanel.jsx', import.meta.url),
  'utf8'
);
const messageBubbleSource = readFileSync(
  new URL('../src/components/MessageBubble.jsx', import.meta.url),
  'utf8'
);
const appSource = readFileSync(
  new URL('../src/App.jsx', import.meta.url),
  'utf8'
);

const buildDailySignals = (input) => buildDailyOperatorModel(input).signals;

test('daily signal contract stays focused on personal work and routes it to Plan', () => {
  const signals = buildDailySignals({
    snapshot: {
      focus: {
        today_focus: 'AYEX-IA',
        why_it_matters: 'Bugünün kişisel önceliği',
        top_risk: 'repo hygiene',
        personal_next_step: 'Plan görevini tamamla',
      },
      pending: {
        due_tasks: 2,
        due_routines: 1,
        personal_proposals: 3,
        memory: 2,
        approvals: 1,
        patch_proposals: 0,
        low_risk_action_proposals: 3,
      },
    },
  });

  assert.equal(signals.length, 5);
  assert.deepEqual(signals.map((signal) => signal.label), [
    'Bugünkü odak',
    'Neden önemli',
    'En büyük risk',
    'Bekleyen kişisel işler',
    'Tek sonraki hamle',
  ]);
  assert.equal(signals[2].value, 'repo düzeni');
  assert.equal(signals[3].view, 'plan');
  assert.equal(signals[3].value, '2 görev, 1 rutin, 3 teklif');
  assert.equal(signals[4].view, 'plan');
});

test('canonical pinned snapshot focus wins over every compatibility source', () => {
  const daily = buildDailyOperatorModel({
    snapshot: {
      focus: {
        source: 'user_pinned',
        today_focus: 'Kullanıcının sabitlediği odak',
        why_it_matters: 'Bugün bunu özellikle seçti.',
      },
      pending: { due_tasks: 0, due_routines: 0, personal_proposals: 0 },
    },
    operatorToday: { focus_items: ['Eski operatorToday odağı'] },
    insight: { primary_focus: 'Eski insight odağı' },
    activeProject: { current_focus: 'Eski proje odağı' },
  });

  assert.equal(daily.pinned, true);
  assert.equal(daily.signals[0].value, 'Kullanıcının sabitlediği odak');
  assert.equal(daily.signals[1].value, 'Bugün bunu özellikle seçti.');
});

test('daily signals keep internal phase language out of the product surface', () => {
  const signals = buildDailySignals({
    snapshot: {
      focus: {
        today_focus: 'Memory Relevance v0.2 live verification, ranking/filtering sanitizer validation',
        why_it_matters: 'Doğrulama gerekli',
        next_step: 'document Memory Relevance v0.2 checkpoint',
      },
    },
  });

  assert.equal(signals[0].value, 'Hafıza Uygunluğu v0.2 canlı doğrulama, sıralama ve filtre temizliği doğrulama');
  assert.equal(signals[4].value, 'belgele Hafıza Uygunluğu v0.2 kontrol noktası');
});

test('daily signals distinguish unavailable truth from a verified zero state', () => {
  const signals = buildDailySignals({ snapshot: null, snapshotState: 'error' });

  assert.equal(signals[0].value, 'Bugünkü odak bilinmiyor.');
  assert.equal(signals[1].value, 'Neden önemli olduğu bilinmiyor.');
  assert.equal(signals[2].value, 'Risk durumu bilinmiyor.');
  assert.equal(signals[3].value, 'Bekleyen kişisel iş sayısı bilinmiyor.');
  assert.equal(signals[4].value, 'Sıradaki hamle bilinmiyor.');
});

test('daily signals do not present degraded zero counts as verified truth', () => {
  const zeroPending = {
    due_tasks: 0,
    due_routines: 0,
    personal_proposals: 0,
  };
  const snapshots = [
    { ok: false, pending: zeroPending, freshness: { degraded_sources: [] } },
    { ok: true, pending: zeroPending, freshness: { degraded_sources: ['memory'] } },
  ];

  for (const snapshot of snapshots) {
    const pendingSignal = buildDailySignals({ snapshot, snapshotState: 'ready' })[3];
    assert.equal(pendingSignal.value, 'Bekleyen kişisel iş sayısı bilinmiyor.');
    assert.equal(pendingSignal.tone, 'unknown');
    assert.doesNotMatch(pendingSignal.value, /bekleyen kişisel iş yok/i);
  }
});

test('daily signals retain a verified zero state for a healthy snapshot', () => {
  const pendingSignal = buildDailySignals({
    snapshot: {
      ok: true,
      pending: {
        due_tasks: 0,
        due_routines: 0,
        personal_proposals: 0,
      },
      freshness: { degraded_sources: [] },
    },
    snapshotState: 'ready',
  })[3];

  assert.equal(pendingSignal.value, 'Bekleyen kişisel iş yok.');
  assert.equal(pendingSignal.tone, '');
});

test('daily component keeps focus commands explicit and technical counters out', () => {
  assert.match(dailySource, /onSubmit=\{submitFocus\}/);
  assert.match(dailySource, /window\.confirm/);
  assert.match(dailySource, /maxLength=\{OPERATOR_FOCUS_LIMITS\.focus\}/);
  assert.match(dailySource, /maxLength=\{OPERATOR_FOCUS_LIMITS\.whyItMatters\}/);
  assert.match(dailySource, /onPinFocus/);
  assert.match(dailySource, /onClearFocus/);
  assert.doesNotMatch(dailySource, /onBlur=.*(?:Pin|Focus)|useEffect\([^)]*(?:Pin|Focus)/s);
  assert.doesNotMatch(dailySource, /changed_entries|repo\.branch|status\.model|latency|Git çalışma dalı/);
});

test('mobile focus editor overlays the workspace instead of shrinking chat', () => {
  assert.match(stylesSource, /@media \(max-width: 760px\)[\s\S]*?\.daily-focus-editor\s*\{[\s\S]*?position:\s*fixed;/);
  assert.match(stylesSource, /\.daily-focus-editor\s*\{[\s\S]*?max-height:\s*calc\(100dvh/);
});

test('focus handlers preserve the current snapshot until canonical reload resolves', () => {
  const pinHandler = systemPageSource.slice(
    systemPageSource.indexOf('const handlePinDailyFocus'),
    systemPageSource.indexOf('const handleClearDailyFocus')
  );
  const clearHandler = systemPageSource.slice(
    systemPageSource.indexOf('const handleClearDailyFocus'),
    systemPageSource.indexOf('async function login')
  );

  for (const handler of [pinHandler, clearHandler]) {
    const requestIndex = handler.indexOf('await ');
    const acceptIndex = handler.indexOf('acceptCanonicalSnapshot');
    assert.ok(requestIndex >= 0 && acceptIndex > requestIndex);
    assert.doesNotMatch(handler.slice(0, requestIndex), /setSystemSnapshot|systemSnapshotRef\.current/);
  }
});

test('non-home workspaces are lazy loaded behind suspense fallbacks', () => {
  assert.match(systemPageSource, /const ProjectWorkspace = lazy/);
  assert.match(systemPageSource, /import\('\.\.\/components\/WorkspaceViews\.jsx'\)/);
  assert.match(systemPageSource, /<Suspense fallback={<WorkspaceLoading/);
});

test('lazy workspace chunk keeps every rendered status icon imported', () => {
  assert.match(workspaceViewsSource, /\bAlertTriangle,/);
  assert.match(workspaceViewsSource, /\bArrowRight,/);
  assert.match(workspaceViewsSource, /\bTarget,/);
});

test('product shell has a fail-soft boundary and controlled mobile conversation menu', () => {
  assert.match(appSource, /<ProductErrorBoundary>/);
  assert.match(sidebarSource, /aria-controls="mobile-session-drawer"/);
  assert.match(sidebarSource, /aria-modal="true"/);
  assert.match(sidebarSource, /Yeni konuşma/);
  assert.match(sidebarSource, /className="mobile-nav-logout"/);
});

test('sidebar never presents stale project focus as current truth', () => {
  assert.match(sidebarSource, /project\.freshness === 'stale'/);
  assert.match(sidebarSource, /Proje durumu gözden geçirilmeli/);
});

test('historical assistant answers are separated from current truth without repeated warnings', () => {
  assert.match(chatPanelSource, /hasHistoricalAssistant/);
  assert.equal((chatPanelSource.match(/className="historical-context-notice"/g) || []).length, 1);
  assert.match(chatPanelSource, /Eski yanıtlar verildiği anın kaydıdır/);
  assert.match(messageBubbleSource, /Arşiv ·/);
  assert.doesNotMatch(messageBubbleSource, /Geçmiş yanıt/);
});

test('chat stays mounted while workspace views change', () => {
  const chatIndex = systemPageSource.indexOf('<ChatPanel');
  const keyedViewIndex = systemPageSource.indexOf('key={activeView}');

  assert.notEqual(chatIndex, -1);
  assert.notEqual(keyedViewIndex, -1);
  assert.ok(chatIndex < keyedViewIndex);
  assert.match(systemPageSource, /style=\{activeView === 'home' \? undefined : \{ display: 'none' \}\}/);
  assert.equal((systemPageSource.match(/<ChatPanel/g) || []).length, 1);
  assert.doesNotMatch(systemPageSource.slice(chatIndex, keyedViewIndex), /key=\{activeView\}/);
  assert.doesNotMatch(chatPanelSource.slice(0, chatPanelSource.indexOf('return (')), /activeView/);
});

test('chat history states remain distinct and recovery is explicit', () => {
  assert.match(chatPanelSource, /classifySessionHistory\(\{ data \}\)/);
  assert.match(chatPanelSource, /SESSION_HISTORY_STATES\.NOT_FOUND/);
  assert.match(chatPanelSource, /SESSION_HISTORY_STATES\.UNAUTHORIZED/);
  assert.match(chatPanelSource, /SESSION_HISTORY_STATES\.RETRYABLE_ERROR/);
  assert.match(chatPanelSource, /setSessionLoadAttempt\(\(current\) => current \+ 1\)/);
  assert.match(chatPanelSource, /onClick=\{retrySessionLoad\}/);
  assert.match(chatPanelSource, /onClick=\{startNewConversation\}/);
  assert.match(chatPanelSource, />\s*Yeni konuşma\s*</);
  assert.match(chatPanelSource, /Seçimin korunuyor/);
});

test('session list refreshes never replace a restored or selected conversation', () => {
  const criticalLoad = systemPageSource.slice(
    systemPageSource.indexOf('if (nextSessions) {'),
    systemPageSource.indexOf('if (nextProjects) {')
  );
  const refreshList = systemPageSource.slice(
    systemPageSource.indexOf('const refreshSessionList'),
    systemPageSource.indexOf('const deleteSession')
  );

  assert.match(criticalLoad, /!sessionSelectionInitializedRef\.current/);
  assert.match(criticalLoad, /nextSessions\[0\]\?\.id/);
  assert.doesNotMatch(criticalLoad, /restoreSelection/);
  assert.doesNotMatch(refreshList, /setSelectedSessionId|nextSessions\[0\]/);
  assert.match(systemPageSource, /useState\(localStorage\.getItem\(SESSION_STORAGE_KEY\) \|\| ''\)/);
  assert.match(systemPageSource, /sessionSelectionInitializedRef\.current = true/);
});

test('session deletion clears selection only after confirmed success and remains retryable', () => {
  const deleteHandler = systemPageSource.slice(
    systemPageSource.indexOf('const deleteSession'),
    systemPageSource.indexOf('const refreshSurface')
  );
  const requestIndex = deleteHandler.indexOf('await api.request');
  const clearIndex = deleteHandler.indexOf('setSelectedSessionId');

  assert.ok(requestIndex >= 0 && clearIndex > requestIndex);
  assert.match(deleteHandler, /result\?\.deleted !== true/);
  assert.match(deleteHandler, /method: 'DELETE'/);
  assert.match(chatPanelSource, /Konuşma silinemedi\. Seçimin korunuyor/);
  assert.match(chatPanelSource, /deleteSelectedConversation\(\{ confirm: false \}\)/);
  assert.match(chatPanelSource, /Silmeyi yeniden dene/);
});

test('chat drafts stay scoped and uncertain retries preserve logical send identity', () => {
  assert.match(chatPanelSource, /draftKeyForSession\(selectedSessionId\)/);
  assert.match(chatPanelSource, /return value \? `session:\$\{value\}` : 'session:new'/);
  assert.match(chatPanelSource, /const idempotencyKey = retryKey \|\| createChatIdempotencyKey\(\)/);
  assert.match(chatPanelSource, /idempotencyKey: stoppedByUser \? '' : idempotencyKey/);
  assert.match(chatPanelSource, /idempotencyKey: retryRequest\.idempotencyKey/);
});

test('chat telemetry does not rewrite global readiness or invent response depth', () => {
  const statusHelper = chatPanelSource.slice(
    chatPanelSource.indexOf('function statusFromMessage'),
    chatPanelSource.indexOf('function draftKeyForSession')
  );

  assert.doesNotMatch(statusHelper, /ready/);
  assert.doesNotMatch(chatPanelSource, /Derin yanıt|Yanıt düşünülüyor|Sorun üzerinde çalışılıyor/);
  assert.match(chatPanelSource, /Yanıt hazırlanıyor/);
});

test('project state review exposes reasoned undo without weakening apply and reject', () => {
  assert.match(workspaceViewsSource, /item\.undoAvailable === true/);
  assert.match(workspaceViewsSource, /Geri alma nedeni/);
  assert.match(workspaceViewsSource, /undoProjectStateProposal/);
  assert.match(workspaceViewsSource, /onApply=\{\(item\) => reviewProposal\(item, 'apply'\)\}/);
  assert.match(workspaceViewsSource, /onReject=\{\(item\) => reviewProposal\(item, 'reject'\)\}/);
});

test('project state decisions publish the new canonical state to the parent surface', () => {
  assert.match(systemPageSource, /onCanonicalStateChange=\{handleCanonicalProjectStateChange\}/);
  assert.match(workspaceViewsSource, /onCanonicalStateChange\?\.\(project\.id, result\.canonicalState\)/);
});

test('plan workspace is lazy and absent from the login critical request path', () => {
  const criticalLoad = systemPageSource.slice(
    systemPageSource.indexOf('const loadCriticalSurface'),
    systemPageSource.indexOf('const loadCockpitDetails')
  );

  assert.match(systemPageSource, /const PlanWorkspace = lazy\(\(\) => import\('\.\.\/components\/PlanWorkspace\.jsx'\)\)/);
  assert.match(systemPageSource, /activeView === 'plan'/);
  assert.doesNotMatch(criticalLoad, /personal\/state/);
  assert.match(planWorkspaceSource, /loadPersonalPlanData/);
});

test('plan navigation and responsive structure expose one calm operator workspace', () => {
  assert.match(sidebarSource, /id: 'plan', label: 'Plan'/);
  assert.match(planWorkspaceSource, /Hedefler/);
  assert.match(planWorkspaceSource, /Görevler/);
  assert.match(planWorkspaceSource, /Rutinler/);
  assert.match(planWorkspaceSource, />\s*Uygula\s*</);
  assert.match(planWorkspaceSource, />\s*Reddet\s*</);
  assert.match(planWorkspaceSource, />\s*Geri al\s*</);
  assert.match(planWorkspaceSource, /if \(data\.partial\)/);
  assert.match(planWorkspaceSource, /data\.stateError && !data\.state/);
  assert.match(planWorkspaceSource, /decisionsDisabled=\{data\.partial\}/);
  assert.match(stylesSource, /\.plan-layout\s*\{[\s\S]*grid-template-columns:/);
  assert.match(stylesSource, /@media \(max-width: 760px\)[\s\S]*\.plan-form-grid\s*\{[\s\S]*grid-template-columns: 1fr/);
  assert.match(stylesSource, /grid-template-columns: repeat\(7, minmax\(0, 1fr\)\)/);
});
