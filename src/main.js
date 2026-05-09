// Loka — Main Application Router

import './style.css';
import { createLanding } from './screens/landing.js';
import { createInput } from './screens/input.js';
import { createPlan } from './screens/plan.js';
import { createAgents } from './screens/agents.js';
import { createReport } from './screens/report.js';
import { createLogin } from './screens/login.js';
import { createDashboard } from './screens/dashboard.js';
import { isLoggedIn, isLoginConfigured } from './lib/auth.js';

const app = document.querySelector('#app');
let currentScreen = 0;
const screens = [];

// Flow nav — matches the LokaWorld Flow design (sentence-case step pills,
// Inter Tight 13.6px, JetBrains Mono numerals). Brand collapses to "← back"
// on every screen except Home.
const navbar = document.createElement('nav');
navbar.className = 'flow-nav';
navbar.innerHTML = `
  <div class="flow-nav__brand">
    <button type="button" class="flow-nav__brand-link" data-screen="0">
      <span class="flow-nav__brand-back">← back</span>
      <span class="flow-nav__brand-name">LokaWorld</span>
    </button>
  </div>
  <div class="flow-nav__steps" id="nav-steps">
    <button type="button" class="flow-nav__workbench" data-screen="6" aria-label="Workbench — your analyses">
      <svg class="flow-nav__workbench-ico" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path fill="currentColor" d="M3.75 6A2.25 2.25 0 016 3.75h2.25A2.25 2.25 0 0110.5 6v2.25a2.25 2.25 0 01-2.25 2.25H6a2.25 2.25 0 01-2.25-2.25V6zM3.75 15.75A2.25 2.25 0 016 13.5h2.25a2.25 2.25 0 012.25 2.25V18a2.25 2.25 0 01-2.25 2.25H6A2.25 2.25 0 013.75 18v-2.25zM13.5 6a2.25 2.25 0 012.25-2.25H18A2.25 2.25 0 0120.25 6v2.25A2.25 2.25 0 0118 10.5h-2.25a2.25 2.25 0 01-2.25-2.25V6zM13.5 15.75a2.25 2.25 0 012.25-2.25H18a2.25 2.25 0 012.25 2.25V18A2.25 2.25 0 0118 20.25h-2.25A2.25 2.25 0 0113.5 18v-2.25z"/>
      </svg>
      <span>Workbench</span>
    </button>
    <div class="flow-nav__step-line flow-nav__step-line--wb" aria-hidden="true"></div>
    <button class="flow-nav__step is-active" data-screen="1"><span class="flow-nav__step-num">01</span><span>Scenario</span></button>
    <div class="flow-nav__step-line"></div>
    <button class="flow-nav__step" data-screen="2"><span class="flow-nav__step-num">02</span><span>Plan</span></button>
    <div class="flow-nav__step-line"></div>
    <button class="flow-nav__step" data-screen="3"><span class="flow-nav__step-num">03</span><span>Simulation</span></button>
    <div class="flow-nav__step-line"></div>
    <button class="flow-nav__step" data-screen="4"><span class="flow-nav__step-num">04</span><span>Report</span></button>
  </div>
  <div class="flow-nav__right" style="display:flex; align-items:center; gap:10px;">
    <button class="flow-nav__cta" data-screen="1">Start simulation →</button>

    <!-- User avatar / menu button (only shown when logged in) -->
    <div id="nav-user" style="display:none; position:relative;">
      <button id="nav-user-btn" type="button"
              style="display:flex; align-items:center; gap:8px;
                     background:#fff; border:1px solid rgba(0,0,0,0.08);
                     padding:6px 12px 6px 6px; border-radius:999px;
                     cursor:pointer; font-family:inherit; font-size:13px;
                     color:#0f172a; transition:border-color 0.15s, background 0.15s;">
        <span id="nav-user-avatar"
              style="display:grid; place-items:center;
                     width:26px; height:26px; border-radius:50%;
                     background:linear-gradient(135deg, #fb7c4d, #ea6a3c);
                     color:#fff; font-size:12px; font-weight:600;
                     font-family:inherit;">U</span>
        <span id="nav-user-email"
              style="max-width:160px; overflow:hidden; text-overflow:ellipsis;
                     white-space:nowrap; font-weight:500;">user</span>
        <span style="font-size:10px; color:#94a3b8;">▾</span>
      </button>
      <div id="nav-user-menu"
           style="display:none; position:absolute; top:calc(100% + 8px); right:0;
                  background:#fff; border:1px solid rgba(0,0,0,0.08);
                  border-radius:10px; box-shadow:0 10px 30px rgba(15,23,42,0.10);
                  min-width:200px; padding:6px; z-index:100;
                  font-family:inherit;">
        <button type="button" data-action="dashboard"
                style="display:flex; align-items:center; gap:10px;
                       width:100%; padding:10px 12px; background:none;
                       border:none; border-radius:6px; cursor:pointer;
                       font-family:inherit; font-size:13px; color:#0f172a;
                       text-align:left;">
          <span style="font-size:14px;">📋</span>
          <span>My Workbench</span>
        </button>
        <button type="button" data-action="new-analysis"
                style="display:flex; align-items:center; gap:10px;
                       width:100%; padding:10px 12px; background:none;
                       border:none; border-radius:6px; cursor:pointer;
                       font-family:inherit; font-size:13px; color:#0f172a;
                       text-align:left;">
          <span style="font-size:14px;">＋</span>
          <span>New analysis</span>
        </button>
        <div style="height:1px; background:rgba(0,0,0,0.06); margin:4px 8px;"></div>
        <button type="button" data-action="logout"
                style="display:flex; align-items:center; gap:10px;
                       width:100%; padding:10px 12px; background:none;
                       border:none; border-radius:6px; cursor:pointer;
                       font-family:inherit; font-size:13px; color:#dc2626;
                       text-align:left;">
          <span style="font-size:14px;">↩</span>
          <span>Sign out</span>
        </button>
      </div>
    </div>

    <!-- "Sign in" button (shown when NOT logged in) -->
    <button id="nav-signin" type="button"
            style="display:none; background:#fff; border:1px solid rgba(0,0,0,0.12);
                   padding:8px 14px; border-radius:999px; cursor:pointer;
                   font-family:inherit; font-size:13px; color:#0f172a;
                   transition:border-color 0.15s;">
      Sign in
    </button>
  </div>
`;

// Inject hover styles once
if (!document.getElementById('nav-user-menu-styles')) {
  const s = document.createElement('style');
  s.id = 'nav-user-menu-styles';
  s.textContent = `
    #nav-user-btn:hover { border-color: #fb7c4d !important; background: #fafafa !important; }
    #nav-user-menu button:hover { background: rgba(251,124,77,0.08); }
    #nav-user-menu button[data-action="logout"]:hover { background: rgba(248,113,113,0.10); }
    #nav-signin:hover { border-color: #fb7c4d; color: #fb7c4d; }
  `;
  document.head.appendChild(s);
}

// Brand / logo → always go to the landing page. This matches the
// standard convention (clicking a site's logo brings you home).
// Dashboard is reachable via the user menu in the right side of nav.
navbar.querySelector('.flow-nav__brand-link').addEventListener('click', () => {
  goToScreen(0);
});
navbar.querySelectorAll('.flow-nav__step').forEach(btn => {
  btn.addEventListener('click', () => goToScreen(parseInt(btn.dataset.screen)));
});
const _flowNavWb = navbar.querySelector('.flow-nav__workbench');
if (_flowNavWb) {
  _flowNavWb.addEventListener('click', () => goToScreen(6));
}
navbar.querySelector('.flow-nav__cta').addEventListener('click', () => goToScreen(1));

// User-menu wiring: avatar/email button toggles dropdown; menu items dispatch
// existing app actions (goToScreen / logout). The whole user pill is hidden
// while logged out; "Sign in" pill shows instead.
const _navUser     = navbar.querySelector('#nav-user');
const _navUserBtn  = navbar.querySelector('#nav-user-btn');
const _navUserMenu = navbar.querySelector('#nav-user-menu');
const _navUserEmail  = navbar.querySelector('#nav-user-email');
const _navUserAvatar = navbar.querySelector('#nav-user-avatar');
const _navSignin   = navbar.querySelector('#nav-signin');

function _refreshNavUser() {
  if (isLoggedIn()) {
    // Lazy import to avoid circular at module load
    import('./lib/auth.js').then(({ getUser }) => {
      const u = getUser();
      const email = (u && u.email) || 'user';
      _navUserEmail.textContent = email;
      _navUserAvatar.textContent = (email[0] || 'u').toUpperCase();
    });
    _navUser.style.display = '';
    _navSignin.style.display = 'none';
  } else {
    _navUser.style.display = 'none';
    _navSignin.style.display = '';
  }
}
_refreshNavUser();
window.addEventListener('loka:auth-changed', _refreshNavUser);

_navUserBtn.addEventListener('click', (e) => {
  e.stopPropagation();
  _navUserMenu.style.display =
    _navUserMenu.style.display === 'none' ? '' : 'none';
});
// Close dropdown on outside click
document.addEventListener('click', (e) => {
  if (!_navUser.contains(e.target)) _navUserMenu.style.display = 'none';
});
// Menu item dispatch
_navUserMenu.querySelectorAll('button[data-action]').forEach(btn => {
  btn.addEventListener('click', async () => {
    _navUserMenu.style.display = 'none';
    const action = btn.dataset.action;
    if (action === 'dashboard') {
      goToScreen(6);
    } else if (action === 'new-analysis') {
      goToScreen(1);
    } else if (action === 'logout') {
      const { logout } = await import('./lib/auth.js');
      logout();
    }
  });
});

_navSignin.addEventListener('click', () => goToScreen(5));

// Map screen index → URL hash. Used both ways: setting hash on nav
// (so URL reflects current view) and parsing hash on page load /
// browser back/forward (popstate).
//
// Index map:
//   0 landing         (legacy marketing — only seen if user clicks brand)
//   1 scenario / input
//   2 plan
//   3 agents / simulation
//   4 report
//   5 login           (no navbar, gates entry when not authenticated)
//   6 dashboard       (home screen for logged-in users)
const SCREEN_HASHES = ['', '#scenario', '#plan', '#agents', '#report', '#login', '#dashboard'];

function _hashForIndex(index) {
  // Preserve query-string suffix (?project=xxx) when navigating between
  // screens so a refresh on Simulation/Report keeps loading the same
  // project bundle.
  const base = SCREEN_HASHES[index] || '';
  if (!base) return '';
  const cur = window.location.hash || '';
  const qIdx = cur.indexOf('?');
  if (qIdx >= 0) return base + cur.slice(qIdx);
  return base;
}

function _indexForHash(hash) {
  if (!hash) return null;
  for (let i = 0; i < SCREEN_HASHES.length; i++) {
    if (SCREEN_HASHES[i] && hash.startsWith(SCREEN_HASHES[i])) return i;
  }
  // Legacy aliases
  if (hash.startsWith('#analytics')) return 4;
  return null;
}

function goToScreen(index, opts = {}) {
  if (index === currentScreen) return;
  if (screens[currentScreen]) screens[currentScreen].classList.remove('active');

  // Brand back-link: hide on Home, show on every other screen.
  // (Step-pill highlight is updated further below, in one place.)
  navbar.querySelector('.flow-nav__brand').classList.toggle('flow-nav__brand--inner', index !== 0);
  // Toggle CTA visibility — only show on Home as a quick "Start simulation"
  navbar.querySelector('.flow-nav__cta').style.display = (index === 0) ? '' : 'none';
  // Dark mode for Simulation stage — flips nav colors via body class
  document.body.classList.toggle('is-dark', index === 3);

  currentScreen = index;

  // Sync URL hash so the bar shows where you are AND back/forward work.
  // `pushState` adds a history entry (browser back returns to previous
  // screen), `replaceState` doesn't (used when responding to popstate).
  if (!opts.skipHistory) {
    const newHash = _hashForIndex(index);
    const fullUrl = window.location.pathname + window.location.search + newHash;
    try {
      if (opts.replaceHistory) {
        history.replaceState({ screen: index }, '', fullUrl);
      } else {
        history.pushState({ screen: index }, '', fullUrl);
      }
    } catch {
      // Some embed environments (sandboxed iframes) reject history calls;
      // fall back to direct hash assignment which still updates the bar.
      window.location.hash = newHash;
    }
  }

  if (screens[currentScreen]) {
    window.scrollTo(0, 0);
    document.documentElement.scrollTop = 0;
    const screen = screens[currentScreen];
    screen.style.animation = 'none';
    screen.offsetHeight;
    screen.style.animation = '';
    screen.classList.add('active');

    // Auto-hydrate Report / Simulation when URL has ?project=X but the
    // screen hasn't loaded that project yet. Without this, clicking the
    // navbar tab leaves the screen stuck on the static Taylor mock even
    // though the URL clearly refers to a real project.
    if (index === 3 || index === 4) {
      const m = (window.location.hash || '').match(/project=([^&]+)/);
      const pid = m && m[1] ? decodeURIComponent(m[1]) : null;
      if (pid && screen._lastLoadedProjectId !== pid) {
        screen._lastLoadedProjectId = pid;
        if (screen._loadProject) {
          // Defer one tick so the screen is in the DOM tree before we
          // do queries against it.
          setTimeout(() => screen._loadProject(pid), 0);
        }
      }
    }

    if (screen._runAnimation && !screen._animated) {
      screen._animated = true;
      setTimeout(() => screen._runAnimation(), 300);
    }
  }

  // Navbar visibility:
  //   - landing(0): hidden (it has its own marketing nav)
  //   - login(5): hidden (own minimal header)
  //   - all other screens (workflow + dashboard): shown
  if (index === 0 || index === 5) {
    navbar.style.transform = 'translateY(-100%)';
  } else {
    navbar.style.transform = 'translateY(0)';
  }

  // Step pills: highlight 01–04 only inside the workflow. On the dashboard,
  // the Workbench tab is active instead (see .flow-nav__workbench).
  const wbBtn = navbar.querySelector('.flow-nav__workbench');
  if (wbBtn) {
    wbBtn.classList.toggle('is-active', index === 6);
    if (index === 6) wbBtn.setAttribute('aria-current', 'page');
    else wbBtn.removeAttribute('aria-current');
  }
  navbar.querySelectorAll('.flow-nav__step').forEach((btn) => {
    const i = parseInt(btn.dataset.screen, 10);
    btn.classList.remove('is-active', 'is-done');
    if (index >= 1 && index <= 4) {
      if (i < index)      btn.classList.add('is-done');
      else if (i === index) btn.classList.add('is-active');
    }
  });

  // Notify the screen so it can start / stop polling, refresh data, etc.
  if (screens[index] && screens[index]._onActivate) {
    try { screens[index]._onActivate(); } catch (e) { console.warn(e); }
  }
}

// Browser back / forward → switch screen without pushing a new history entry.
window.addEventListener('popstate', (e) => {
  const target = (e.state && typeof e.state.screen === 'number')
    ? e.state.screen
    : _indexForHash(window.location.hash);
  if (typeof target === 'number' && target !== currentScreen) {
    goToScreen(target, { skipHistory: true });
  }
});

function init() {
  // Landing CTA: route based on auth state.
  //   - Logged in    → Dashboard (6)
  //   - Not logged in + Privy configured → Login (5)
  //   - Privy not configured (dev)        → Scenario (1) directly
  const landing   = createLanding(() => {
    if (isLoggedIn()) return goToScreen(6);
    if (isLoginConfigured()) return goToScreen(5);
    return goToScreen(1);
  });
  const input     = createInput((scenario, params) => {
    // Persist scenario + tunables so Plan screen can recover state when
    // user navigates away and clicks back. Without this, the closure
    // variables in plan.js reset to '' and the next planWorkflow call
    // fires with empty question → backend 400 → stuck loading state.
    // Lazy-imported to keep main.js free of state-management imports
    // at module top.
    import('./lib/participation_state.js').then(({ setCurrentScenario }) => {
      setCurrentScenario({
        text: scenario,
        agentCount: params && params.agentCount,
        maxRounds: params && params.maxRounds,
        timeHorizon: params && params.timeHorizon,
        confidenceLevel: params && params.confidenceLevel,
      });
    });

    // Two routes from Scenario:
    //   1. No file uploaded → new DAG path (Plan screen → user picks mode → Run)
    //   2. File uploaded   → legacy multipart pipeline (skip Plan, run directly)
    // The legacy pipeline runs all 6 stages in one shot using the uploaded
    // doc as ontology input. Plan-screen DAG editing isn't supported there
    // — Manager Agent is bypassed.
    if (params && params.uploadedFile) {
      _runLegacyMultipart(scenario, params).catch(err => {
        console.error('legacy multipart pipeline failed:', err);
        window.dispatchEvent(new CustomEvent('loka:show-run-failed', {
          detail: { error: err.message },
        }));
      });
      return;
    }
    if (plan._setScenario) plan._setScenario(scenario, params);
    goToScreen(2);
  });

  // Legacy multipart pipeline (used when user uploads a file).
  // Imports lazily so no penalty when the new DAG path is chosen.
  async function _runLegacyMultipart(scenario, params) {
    const { startPipelineMultipart, pollPipeline } = await import('./lib/project_client.js');
    const runId = await startPipelineMultipart({
      requirement: scenario,
      file: params.uploadedFile,
      projectName: scenario.slice(0, 80) || 'Untitled Analysis',
      maxRounds: params.maxRounds || 10,
    });
    // Hop to the agents (simulation) screen so the user sees progress.
    // Without a DAG we can't show the live timeline panel, but agents.js
    // already has _loadProject which will hydrate once project_id appears.
    goToScreen(3);
    const final = await pollPipeline(runId, () => {
      /* progress events broadcast via main.js event system later */
    });
    if (final && final.project_id) {
      window.dispatchEvent(new CustomEvent('loka:navigate-to-report', {
        detail: { projectId: final.project_id },
      }));
    }
  }
  const plan      = createPlan({
    onSubmit: () => goToScreen(3),
    onBack:   () => goToScreen(1),
  });
  const agents    = createAgents(() => goToScreen(4));
  const report    = createReport();
  const login     = createLogin();
  const dashboard = createDashboard({
    onNewAnalysis:    () => goToScreen(1),
    onOpenSimulation: (pid) => {
      // Re-attach to a running plan: jump to Simulation with project hash
      const url = `${window.location.pathname}${window.location.search}#agents?project=${encodeURIComponent(pid)}`;
      try { history.replaceState({ screen: 3 }, '', url); } catch {}
      loadProjectIntoAllScreens(pid);
      goToScreen(3, { skipHistory: true });
    },
    onOpenReport: (pid) => {
      const url = `${window.location.pathname}${window.location.search}#report?project=${encodeURIComponent(pid)}`;
      try { history.replaceState({ screen: 4 }, '', url); } catch {}
      loadProjectIntoAllScreens(pid);
      goToScreen(4, { skipHistory: true });
    },
  });

  // Indices: 0 landing, 1 input, 2 plan, 3 agents, 4 report, 5 login, 6 dashboard
  screens.push(landing, input, plan, agents, report, login, dashboard);

  setTimeout(() => {
    const restartBtn = report.querySelector('#btn-restart');
    if (restartBtn) restartBtn.addEventListener('click', () => {
      screens.forEach(s => s._animated = false);
      goToScreen(0);
    });
  }, 100);

  // Real-mode input screen dispatches this event after the pipeline
  // completes. Hydrate every data-driven screen and jump to agents so
  // the user walks through the full visualization of THEIR data.
  function loadProjectIntoAllScreens(projectId) {
    if (!projectId) return;
    screens.forEach(s => s._animated = false);
    if (agents._loadProject)    agents._loadProject(projectId);
    if (report._loadProject)    report._loadProject(projectId);
  }

  window.addEventListener('loka:navigate-to-report', (e) => {
    const projectId = e.detail && e.detail.projectId;
    loadProjectIntoAllScreens(projectId);
    // Walk to the report screen (4) where the LLM-generated content
    // landed via _loadProject above.
    goToScreen(4);
  });

  // On workflow failure, route the user to the report screen and show
  // the real error reason (not the Taylor mock).
  window.addEventListener('loka:show-run-failed', (e) => {
    const { error, nodeId } = e.detail || {};
    if (report._setRunFailed) {
      const msg = nodeId ? `Failed at "${nodeId}": ${error}` : error;
      report._setRunFailed(msg);
    }
    goToScreen(4);
  });

  // Plan screen's "Back to Scenario" recovery CTA dispatches this when
  // it can't proceed (no scenario in localStorage, or planWorkflow
  // failed). Sends the user to the Scenario screen so they can re-input.
  window.addEventListener('loka:goto-scenario', () => {
    goToScreen(1);
  });

  // Login screen "← back to home" link.
  window.addEventListener('loka:goto-home', () => {
    goToScreen(0);
  });

  // Auth state changes: login / logout / token-expired.
  window.addEventListener('loka:auth-changed', (e) => {
    const detail = (e && e.detail) || {};
    if (detail.loggedIn) {
      goToScreen(6); // dashboard
    } else {
      goToScreen(5); // login
    }
  });
  window.addEventListener('loka:auth-expired', () => {
    goToScreen(5);
  });

  // If the page loads with #agents?project=xxx / #report?project=xxx /
  // #plan / #scenario already in the URL, route there. The query-string
  // suffix `?project=xxx` is preserved through subsequent goToScreen
  // calls (see _hashForIndex) so a refresh on Simulation/Report keeps
  // loading the same project bundle.
  if (window.location.hash) {
    const hash = window.location.hash;
    const targetScreen = _indexForHash(hash);
    const m = hash.match(/project=([^&]+)/);
    const pid = m && m[1] ? decodeURIComponent(m[1]) : null;

    if (pid) {
      setTimeout(() => {
        loadProjectIntoAllScreens(pid);
        // Replace history (don't push) so back-button doesn't return to
        // the empty initial state — user expects "back" to leave the app.
        goToScreen(targetScreen ?? 4, { replaceHistory: true });
      }, 150);
    } else if (targetScreen != null && targetScreen > 0) {
      // Hash but no project — just route to the named screen.
      setTimeout(() => goToScreen(targetScreen, { replaceHistory: true }), 100);
    }
  }

  // Refresh-during-run recovery: if localStorage has a still-alive runId,
  // reattach to it instead of letting the user fall into the mock canvas.
  // We do this AFTER URL-hash routing so a project_id in the URL takes
  // precedence (the run already finished). Async so we don't block init.
  (async () => {
    try {
      const { getActiveRun, clearActiveRun } = await import('./lib/participation_state.js');
      const active = getActiveRun();
      if (!active || !active.runId) return;
      // Probe the backend — if the run finished while the page was gone,
      // navigate to its report; if it died, just clear the cache.
      const { authFetch } = await import('./lib/api.js');
      const r = await authFetch(`/api/workflow/run/${active.runId}/status`);
      if (!r.ok) {
        clearActiveRun();
        return;
      }
      const body = await r.json();
      const status = body && body.data;
      if (!status) return;

      if (status.status === 'completed' && status.project_id) {
        clearActiveRun();
        loadProjectIntoAllScreens(status.project_id);
        goToScreen(4, { replaceHistory: true });
        return;
      }
      if (status.status === 'failed' || status.status === 'error') {
        clearActiveRun();
        return;  // user can re-run from Scenario screen
      }

      // Still running. Re-emit loka:run-started so Simulation screen
      // sets progressiveRunActive and skips the mock animation. Then
      // restart timeline poll. The DAG isn't strictly required here
      // (frontend just renders incoming events), so we pass null.
      console.log('[main] reattaching to live run', active.runId);
      window.dispatchEvent(new CustomEvent('loka:run-started', {
        detail: { runId: active.runId, dag: null },
      }));
      // Also restart the same pollRun + timeline loop that plan.js uses.
      const { pollRun, fetchRunTimeline } = await import('./lib/workflow_client.js');
      const { paceEvent, flushEvents } = await import('./lib/event_pacer.js');
      // Replay the timeline from cursor 0 so the canvas + log catch up
      // on everything that happened while the page was gone.
      (async () => {
        let cursor = 0;
        let done = false;
        const stopOn = () => { done = true; };
        window.addEventListener('loka:run-completed', stopOn, { once: true });
        window.addEventListener('loka:run-failed', stopOn, { once: true });
        while (!done) {
          const batch = await fetchRunTimeline(active.runId, cursor).catch(() => null);
          if (!batch) { await new Promise(r => setTimeout(r, 1500)); continue; }
          for (const ev of batch.events || []) {
            paceEvent(ev);
          }
          flushEvents();
          if (batch.cursor != null) cursor = batch.cursor;
          await new Promise(r => setTimeout(r, 1500));
        }
      })();
      pollRun(active.runId, (status) => {
        // Same status broadcast as plan.js — keeps the Simulation
        // screen's progress bar updating after a refresh-recovery.
        window.dispatchEvent(new CustomEvent('loka:run-status', {
          detail: { runId: active.runId, status },
        }));
      }, { intervalMs: 2500 })
        .then(final => {
          clearActiveRun();
          window.dispatchEvent(new CustomEvent('loka:run-completed', {
            detail: { runId: active.runId, status: final },
          }));
          if (final && final.project_id) {
            window.dispatchEvent(new CustomEvent('loka:navigate-to-report', {
              detail: { projectId: final.project_id },
            }));
          }
        })
        .catch(err => {
          clearActiveRun();
          console.warn('[main] reattached pollRun failed:', err);
          window.dispatchEvent(new CustomEvent('loka:run-failed', {
            detail: { runId: active.runId, error: err.message },
          }));
        });

      // If user landed on a non-Simulation screen, jump them to it so
      // they see the live progress.
      if (currentScreen !== 3 && currentScreen !== 4) {
        goToScreen(3, { replaceHistory: true });
      }
    } catch (e) {
      console.warn('[main] reattach probe failed:', e);
    }
  })();

  navbar.style.transform = 'translateY(-100%)';
  navbar.style.transition = 'transform 0.3s ease';
  app.appendChild(navbar);
  screens.forEach(screen => app.appendChild(screen));

  // Initial routing — always start at the landing page when there's no
  // explicit URL hash. Dashboard is reachable via the user-menu button
  // in the navbar (when logged in) or by direct hash `#dashboard`.
  // Login is never auto-shown; only on CTA click or token expiry.
  //
  // The hash-routing block above (if window.location.hash) will
  // override this for deep links like #dashboard / #report?project=...
  // — we just park on landing as the default.
  landing.classList.add('active');
  currentScreen = 0;
}

init();
