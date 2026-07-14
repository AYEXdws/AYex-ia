import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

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
const appSource = readFileSync(
  new URL('../src/App.jsx', import.meta.url),
  'utf8'
);

const helperStart = dailySource.indexOf('export function buildDailySignals');
assert.notEqual(helperStart, -1, 'Daily signal contract must remain exportable');
const helperSource = dailySource
  .slice(helperStart)
  .replace(/^export /gm, '');
const loadHelpers = new Function(`
  ${helperSource}
  return { buildDailySignals };
`);
const { buildDailySignals } = loadHelpers();

test('daily signal contract remains bounded and routes pending work safely', () => {
  const signals = buildDailySignals({
    snapshot: {
      focus: { today_focus: 'AYEX-IA', top_risk: 'repo hygiene', next_step: 'Project state güncelle' },
      pending: { memory: 2, approvals: 1, patch_proposals: 0 },
    },
  });

  assert.equal(signals.length, 4);
  assert.equal(signals[1].value, 'repo düzeni');
  assert.equal(signals[2].view, 'projects');
  assert.equal(signals[3].view, 'actions');
  assert.equal(signals[3].value, '2 hafıza, 1 onay, 0 yama teklifi');
});

test('daily signals keep internal phase language out of the product surface', () => {
  const signals = buildDailySignals({
    snapshot: {
      focus: {
        today_focus: 'Memory Relevance v0.2 live verification, ranking/filtering sanitizer validation',
        next_step: 'document Memory Relevance v0.2 checkpoint',
      },
    },
  });

  assert.equal(signals[0].value, 'Hafıza Uygunluğu v0.2 canlı doğrulama, sıralama ve filtre temizliği doğrulama');
  assert.equal(signals[2].value, 'belgele Hafıza Uygunluğu v0.2 kontrol noktası');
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

test('product shell has a fail-soft boundary and mobile logout', () => {
  assert.match(appSource, /<ProductErrorBoundary>/);
  assert.match(sidebarSource, /aria-label="Oturumu kapat"/);
  assert.match(sidebarSource, /className="mobile-nav-logout"/);
});

test('sidebar never presents stale project focus as current truth', () => {
  assert.match(sidebarSource, /project\.freshness === 'stale'/);
  assert.match(sidebarSource, /Proje durumu gözden geçirilmeli/);
});
