// Loka — Main Application Router
//
// Route: landing → input (scenario, step 1/2) → plan (workflow + participation,
// step 2/2) → agents → report (analytics now embedded inside report).
//
// The plan screen owns:
//  - calling /api/workflow/plan (Manager Agent)
//  - rendering the DAG + participation-mode picker
//  - starting /api/workflow/run
//  - showing the decision card overlay on awaiting_decision
//  - showing the Moltbook community banner on awaiting_community
//
// On completion plan dispatches `loka:navigate-to-report` with the
// project_id so the data-driven screens (agents, report-with-analytics)
// can hydrate from /api/project/<id>/data.

import './style.css';
import { createLanding } from './screens/landing.js';
import { createInput } from './screens/input.js';
import { createPlan } from './screens/plan.js';
import { createAgents } from './screens/agents.js';
import { createReport } from './screens/report.js';

const app = document.querySelector('#app');
let currentScreen = 0;
const screens = [];

const navbar = document.createElement('nav');
navbar.className = 'navbar';
navbar.innerHTML = `
  <div class="navbar__logo">
    <div class="navbar__logo-icon">LK</div>
    <span>Loka</span>
  </div>
  <div class="navbar__steps" id="nav-steps">
    <button class="navbar__step active" data-screen="0"><span class="navbar__step-dot"></span> Home</button>
    <div class="navbar__step-line"></div>
    <button class="navbar__step" data-screen="1"><span class="navbar__step-dot"></span> Scenario</button>
    <div class="navbar__step-line"></div>
    <button class="navbar__step" data-screen="2"><span class="navbar__step-dot"></span> Plan</button>
    <div class="navbar__step-line"></div>
    <button class="navbar__step" data-screen="3"><span class="navbar__step-dot"></span> Simulation</button>
    <div class="navbar__step-line"></div>
    <button class="navbar__step" data-screen="4"><span class="navbar__step-dot"></span> Report</button>
  </div>
  <div class="navbar__actions">
    <button class="btn btn--ghost btn--sm" style="font-family: var(--font-mono); font-size: 11px;">v1.0</button>
  </div>
`;

navbar.querySelectorAll('.navbar__step').forEach(btn => {
  btn.addEventListener('click', () => goToScreen(parseInt(btn.dataset.screen)));
});

function goToScreen(index) {
  if (index === currentScreen) return;
  if (screens[currentScreen]) screens[currentScreen].classList.remove('active');

  navbar.querySelectorAll('.navbar__step').forEach((btn, i) => {
    btn.classList.remove('active');
    if (i < index) btn.classList.add('completed');
    if (i === index) btn.classList.add('active');
  });

  currentScreen = index;

  if (screens[currentScreen]) {
    window.scrollTo(0, 0);
    document.documentElement.scrollTop = 0;
    const screen = screens[currentScreen];
    screen.style.animation = 'none';
    screen.offsetHeight;
    screen.style.animation = '';
    screen.classList.add('active');

    if (screen._runAnimation && !screen._animated) {
      screen._animated = true;
      setTimeout(() => screen._runAnimation(), 300);
    }
  }

  if (index === 0) {
    navbar.style.transform = 'translateY(-100%)';
  } else {
    navbar.style.transform = 'translateY(0)';
  }
}

function init() {
  // Create screens in order. Plan is created before input because
  // input's onSubmit needs a reference to plan's _setScenario.
  const landing = createLanding(() => goToScreen(1));
  const plan    = createPlan({ onBack: () => goToScreen(1) });
  const input   = createInput((scenario, params) => {
    if (plan._setScenario) plan._setScenario(scenario, params);
    goToScreen(2);
  });
  const agents  = createAgents(() => goToScreen(4));
  const report  = createReport();   // includes embedded analytics section

  // Keep array order matching navbar indices (0..4).
  screens.push(landing, input, plan, agents, report);

  setTimeout(() => {
    const restartBtn = report.querySelector('#btn-restart');
    if (restartBtn) restartBtn.addEventListener('click', () => {
      screens.forEach(s => s._animated = false);
      goToScreen(0);
    });
  }, 100);

  // When a workflow run completes, plan.js dispatches this event so the
  // data-driven screens (agents, report) hydrate from the new project_id.
  function loadProjectIntoAllScreens(projectId) {
    if (!projectId) return;
    screens.forEach(s => s._animated = false);
    if (agents._loadProject) agents._loadProject(projectId);
    if (report._loadProject) report._loadProject(projectId);  // analytics is loaded internally by report
  }

  window.addEventListener('loka:navigate-to-report', (e) => {
    const projectId = e.detail && e.detail.projectId;
    loadProjectIntoAllScreens(projectId);
    // Screens: 0 landing, 1 input, 2 plan, 3 agents, 4 report.
    // After workflow completes, walk the user to the report (4),
    // not back to agents (3) — they were just there watching the run.
    goToScreen(4);
  });

  // When a run fails (any node errors), walk the user to the report
  // screen and show the real failure reason — never the Taylor mock.
  window.addEventListener('loka:show-run-failed', (e) => {
    const { error, nodeId } = e.detail || {};
    if (report._setRunFailed) {
      const msg = nodeId ? `Failed at step "${nodeId}": ${error}` : error;
      report._setRunFailed(msg);
    }
    goToScreen(4);
  });

  // Reset report to empty state when a new run starts (so prior content
  // doesn't briefly flash before the live data swaps in).
  window.addEventListener('loka:run-started', () => {
    if (report._resetToEmpty) report._resetToEmpty();
  });

  // Empty-state CTAs use these as fallback when the navbar isn't found
  window.addEventListener('loka:goto-input', () => goToScreen(1));
  window.addEventListener('loka:goto-plan',  () => goToScreen(2));

  // When user clicks Start Run on plan, jump immediately to agents screen
  // so the user can watch live progress while the workflow runs.
  // The polling continues in plan.js's background; status updates flow
  // to agents via loka:run-progress events.
  window.addEventListener('loka:run-started', (e) => {
    if (agents._setActiveRun) {
      agents._setActiveRun(e.detail.runId, e.detail.dag);
    }
    goToScreen(3);  // simulation / agents screen
  });

  // Deep-link hash: #agents?project=xxx / #analytics?project=xxx / #report?project=xxx
  // analytics is no longer a standalone screen — both #analytics and #report land
  // on the report screen (analytics is an embedded section there).
  if (window.location.hash) {
    const hashScreens = { '#agents': 3, '#analytics': 4, '#report': 4 };
    const screenKey = Object.keys(hashScreens).find(k => window.location.hash.startsWith(k));
    const m = window.location.hash.match(/project=([^&]+)/);
    if (m && m[1]) {
      const pid = decodeURIComponent(m[1]);
      setTimeout(() => {
        loadProjectIntoAllScreens(pid);
        goToScreen(hashScreens[screenKey] ?? 4);
      }, 150);
    }
  }

  navbar.style.transform = 'translateY(-100%)';
  navbar.style.transition = 'transform 0.3s ease';
  app.appendChild(navbar);
  screens.forEach(screen => app.appendChild(screen));
  landing.classList.add('active');
}

init();
