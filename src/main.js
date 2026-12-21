// Loka — Main Application Router

import './style.css';
import { createLanding } from './screens/landing.js';
import { createInput } from './screens/input.js';
import { createPlan } from './screens/plan.js';
import { createAgents } from './screens/agents.js';
import { createReport } from './screens/report.js';
import { createLogin } from './screens/login.js';
import { createDashboard } from './screens/dashboard.js';
import { createCaseDetail } from './screens/case_detail.js';
import { createBenchmark } from './screens/benchmark.js';
import { createPopulation } from './screens/population.js';
import { createEngineBenchmark } from './screens/engine-benchmark.js';
import { createRifBenchmark } from './screens/rif-benchmark.js';
import { createLuxuryBenchmark } from './screens/luxury-benchmark.js';
import { createTradeBenchmark } from './screens/trade-benchmark.js';
import { createSepBenchmark } from './screens/sep-benchmark.js';
import { createGoldBenchmark } from './screens/gold-benchmark.js';
import { createWto2019Benchmark } from './screens/wto2019-benchmark.js';
import { createMetalsBenchmark } from './screens/metals-benchmark.js';
import { createStudio } from './screens/studio.js';
import { createStudioV2 } from './screens/v2/studio_v2.js';
import { createAdminDashboard } from './screens/admin.js';
import { createArena } from './screens/arena.js';
import { isLoggedIn, isLoginConfigured, syncProfileToBackend, completeOAuthRedirect, notifyLoggedIn } from './lib/auth.js';
import { openLoginModal } from './components/login_modal.js';
import { setDemoCase } from './lib/participation_state.js';
import { getDemoForIndex, densifyKG, enrichReport } from './data/use_case_demos.js';
import { getShareToken } from './lib/share_mode.js';

const app = document.querySelector('#app');
let currentScreen = 0;
const screens = [];
// True while the user is viewing a COMPLETED report opened from Profile (not
// reached via the live Scenario→Simulation→Report flow). In that case the nav
// hides the Scenario step (see the nav-render block in goToScreen). Set by
// onOpenReport; cleared by any navigation that isn't "land on Report".
let _reportFromProfile = false;

// Mobile detection by viewport width. The Simulation screen (left 3D graph +
// fixed 460px right panel) doesn't fit small screens, so on mobile we skip it:
// the run happens in the background while the user waits on Scenario, then jumps
// straight to the Report. Desktop keeps the full Simulation view. Checked live
// (not cached) so rotating / resizing is respected.
function isMobile() {
  try { return window.matchMedia('(max-width: 768px)').matches; }
  catch { return (window.innerWidth || 1024) <= 768; }
}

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
      <span class="flow-nav__brand-badge flow-nav__brand-badge--demo"
            id="nav-demo-badge"
            style="display:none;"
            title="You're viewing demo content — based on sample data, not a real-time analysis.">
        DEMO
      </span>
    </button>
  </div>
  <div class="flow-nav__steps" id="nav-steps">
    <button class="flow-nav__step is-active" data-screen="1"><span class="flow-nav__step-num">01</span><span>Scenario</span></button>
    <div class="flow-nav__step-line"></div>
    <button class="flow-nav__step" data-screen="3"><span class="flow-nav__step-num">02</span><span>Simulation</span></button>
    <div class="flow-nav__step-line"></div>
    <button class="flow-nav__step" data-screen="4"><span class="flow-nav__step-num">03</span><span>Report</span></button>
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
                     background:linear-gradient(135deg, #2547f4, #1e3fd0);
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
    #nav-user-btn:hover { border-color: #2547f4 !important; background: #fafafa !important; }
    #nav-user-menu button:hover { background: rgba(37,71,244,0.08); }
    #nav-user-menu button[data-action="logout"]:hover { background: rgba(248,113,113,0.10); }
    #nav-signin:hover { border-color: #2547f4; color: #2547f4; }
  `;
  document.head.appendChild(s);
}

// Brand / logo → always go to the landing page. This matches the
// standard convention (clicking a site's logo brings you home).
// Dashboard is reachable via the user menu in the right side of nav.
navbar.querySelector('.flow-nav__brand-link').addEventListener('click', () => {
  // On the Profile/dashboard page the brand collapses to a bare "← back" that
  // returns to the previous screen (e.g. the Studio it was opened from).
  if (currentScreen === 6 && window.history.length > 1) { window.history.back(); return; }
  goToScreen(0);
});
navbar.querySelectorAll('.flow-nav__step').forEach(btn => {
  // Step tabs (Scenario / Simulation / Report) switch screens WITHIN the
  // current project — keep the url's ?project= / ?run= so tabbing between
  // Simulation and Report keeps showing the same run's data. (Non-project
  // destinations like Scenario are scrubbed by _buildScreenUrl anyway.)
  btn.addEventListener('click', () => goToScreen(parseInt(btn.dataset.screen), { keepParams: true }));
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
    import('./lib/auth.js').then(({ getUser, getUserDisplay }) => {
      const d = getUserDisplay(getUser());
      _navUserEmail.textContent = d.label;
      _navUserAvatar.textContent = d.avatarChar;
      _navUserBtn.title = d.title;
    });
    _navUser.style.display = '';
    _navSignin.style.display = 'none';
  } else {
    _navUser.style.display = 'none';
    _navSignin.style.display = '';
  }
}
// The admin console is intentionally unlinked from any UI button — it's
// reached only by typing #admin in the URL, then passing the token gate
// (see screens/admin.js).
_refreshNavUser();
// Backfill the email on the backend for users who logged in before
// the sync endpoint existed. Idempotent — running every boot just
// overwrites the same column with the same value. No-op when logged
// out or when localStorage has no email.
if (isLoggedIn()) {
  syncProfileToBackend();
}
window.addEventListener('loka:auth-changed', _refreshNavUser);

// DEMO badge visibility logic. The badge appears in three product
// states where the content isn't a "real, freshly-generated, owned-by-
// the-viewer" analysis:
//   1. URL contains ?demo=1 (explicit demo entry — e.g. landing page
//      "try a sample" link points here)
//   2. Hash contains #report?project=proj_demo... (deliberate demo
//      project ids, useful for marketing pages)
//   3. The page is in share mode (someone else's report being viewed
//      read-only — qualifies as "demo-like" content for the visitor)
function _refreshDemoBadge() {
  const badge = navbar.querySelector('#nav-demo-badge');
  if (!badge) return;
  const url = new URL(window.location.href);
  const shouldShow =
    url.searchParams.get('demo') === '1'
    || url.searchParams.has('share')
    || (window.location.hash || '').includes('project=proj_demo');
  badge.style.display = shouldShow ? '' : 'none';
}
_refreshDemoBadge();
// Re-evaluate on any hash / route change so the badge follows the user
// as they navigate between screens.
window.addEventListener('hashchange', _refreshDemoBadge);
window.addEventListener('popstate', _refreshDemoBadge);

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

_navSignin.addEventListener('click', () => openLoginModal());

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
// Index 2 (Plan) is retired from the flow — its slot stays so screen indices
// don't shift, but it has no hash: a stale `#plan` deep-link falls through to
// Scenario via the router below rather than opening the orphaned screen.
// The app owns scroll position; the browser must not also try to own it.
// With the default 'auto', every history entry carries a remembered offset that
// the browser re-applies ASYNCHRONOUSLY, after goToScreen's synchronous
// scrollTo(0, 0) has already run. Whichever lands second wins, so navigating
// into a short screen from a tall one would sometimes leave the viewport parked
// below the content — intermittently, and only on entries that had a stored
// offset, which is why a plain refresh always "fixed" it.
if ('scrollRestoration' in history) {
  try { history.scrollRestoration = 'manual'; } catch { /* older Safari */ }
}

// Order is IDENTITY here: a screen's index is its position in `screens`, and
// PROJECT_SCREENS / NO_NAVBAR_SCREENS below address screens by that index. New
// screens therefore APPEND — inserting one in the middle silently renumbers
// every screen after it. Nav ordering is a separate concern (button order in
// the landing markup), so a page can appear mid-nav while living last here.
const SCREEN_HASHES = ['', '#scenario', '', '#agents', '#report', '#login', '#dashboard', '#case', '#benchmark', '#studio', '#admin', '#engine-benchmark', '#rif-benchmark', '#luxury-benchmark', '#trade-benchmark', '#sep-benchmark', '#gold-benchmark', '#wto2019-benchmark', '#metals-benchmark', '#population', '#arena', '#studio-legacy'];

// Only these screens are allowed to carry a ?project= in their hash. Any
// other destination gets a bare hash — this is what stops a stale
// #agents?project=X or #report?project=X from riding along to Home/Scenario.
const PROJECT_SCREENS = new Set([3, 4, 9, 21]); // 3=Simulation, 4=Report, 9=Loka World 2.0 Studio, 21=Classic Studio

// Screens that ship their own top nav and must NOT get the app's .flow-nav on
// top of it. The benchmark pages render a fixed .aa-nav at z-index 100 over the
// flow-nav's z-index 60 — both bars are translucent, so a missing entry here
// doesn't hide the flow-nav, it bleeds its "← back" and account chip through
// the page's own logo and Start-Simulation button. Add every new marketing /
// benchmark screen here.
const NO_NAVBAR_SCREENS = new Set([
  0,  // landing            — own marketing nav
  5,  // login              — own minimal header
  8,  // benchmark hub      — own .lw-nav
  9,  // Loka World 2.0 studio — own minimal .topbar
  10, // admin
  11, // engine-benchmark   — own .aa-nav
  12, // rif-benchmark      — own .aa-nav
  13, // luxury-benchmark   — own .aa-nav
  14, // trade-benchmark    — own .aa-nav
  15, // sep-benchmark      — own .aa-nav
  16, // gold-benchmark     — own .aa-nav
  17, // wto2019-benchmark  — own .aa-nav
  18, // metals-benchmark   — own .aa-nav
  19, // population         — own .lw-nav
  20, // arena (商学院)       — own .ar-top
]);

// Build the full URL for a destination screen from an explicit param model,
// NEVER by inheriting the current location.search / hash query. Callers state
// what the destination should carry:
//   opts.project — a project id to attach as #<screen>?project=<id>
//   opts.run     — a run id to attach as ?run=<id> in location.search
//   opts.keepParams — legacy: reuse the CURRENT url's project/run (only used
//                     where the existing URL is already known-correct)
// If neither project nor run (and not keepParams) is given, the URL is clean:
// no ?run=, no ?project=. This is the desired default for Home/Scenario/etc.
function _buildScreenUrl(index, opts = {}) {
  const base = SCREEN_HASHES[index] || '';

  // Resolve which project / run the destination URL should carry.
  let project = opts.project || null;
  let run = opts.run || null;
  if (opts.keepParams) {
    if (!project) {
      const m = (window.location.hash || '').match(/project=([^&]+)/);
      project = m && m[1] ? decodeURIComponent(m[1]) : null;
    }
    if (!run) {
      try { run = new URL(window.location.href).searchParams.get('run'); } catch {}
    }
  }
  // Backward-compat: clearProject means "no project/run at all".
  if (opts.clearProject) { project = null; run = null; }
  // Guard: only Simulation/Report may carry a project in the hash.
  if (!PROJECT_SCREENS.has(index)) { project = null; run = null; }

  // Preserve ?share=<token> across URL rewrites so a shared read-only link
  // keeps working after goToScreen replaceState (and survives a refresh).
  // Read from the cached share token (frozen at boot) — the live URL may have
  // already been cleaned by an earlier rewrite. Only carry it on project
  // screens (Report/Simulation) and never when clearProject asks for a clean
  // URL — so "go home" from a shared report doesn't drag the token along.
  let shareQ = '';
  if (!opts.clearProject && PROJECT_SCREENS.has(index)) {
    try {
      const tok = getShareToken();
      if (tok) shareQ = `${run ? '&' : '?'}share=${encodeURIComponent(tok)}`;
    } catch {}
  }
  const search = (run ? `?run=${encodeURIComponent(run)}` : '') + shareQ;
  let hash = base;
  if (base && project) hash = `${base}?project=${encodeURIComponent(project)}`;

  // Screen 7 hosts every case study under one hash and distinguishes them with
  // ?index=N. This function only knew about project / run / share, so it
  // rebuilt "#case?index=18" as a bare "#case" and the replaceState that
  // follows wrote that back to the address bar. Clicking a card hid the damage
  // — that call site patched the index back in by hand right afterwards — but a
  // refresh went through the init route, which has no such patch: the URL lost
  // its index, and the NEXT refresh fell back to index 0 and silently rendered
  // a different case.
  if (index === 7) {
    let ci = (typeof opts.caseIndex === 'number') ? opts.caseIndex : null;
    if (ci == null && opts.keepParams) {
      const m = (window.location.hash || '').match(/index=([^&]+)/);
      if (m) ci = parseInt(decodeURIComponent(m[1]), 10);
    }
    if (Number.isFinite(ci)) hash = `${base}?index=${encodeURIComponent(ci)}`;
  }
  return window.location.pathname + search + hash;
}

// The project id, from wherever the link put it.
//
// Historically it rode in the fragment ('#studio?project=<id>'), which is
// legal but unusual: a '?' inside a '#' defeats most mail clients' link
// rewriters. QQ Mail's safe-jump rejects such a URL outright with
// "Invalid url" and never forwards the reader at all. Links now put it in
// the query instead ('?project=<id>#studio'), so both shapes have to be
// readable — every email already delivered uses the old one.
function _urlProjectId() {
  try {
    const m = (window.location.hash || '').match(/project=([^&]+)/);
    if (m && m[1]) return decodeURIComponent(m[1]);
    const q = new URL(window.location.href).searchParams.get('project');
    return q ? q.trim() : null;
  } catch { return null; }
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
  // The early return used to trust `currentScreen` alone. That variable is
  // assigned in two places — here and once directly at the end of init() — so
  // it can say "we are already on screen N" while the DOM shows something else,
  // and then this returns without ever swapping a class. The result is a screen
  // that never appears, or a previous one that never leaves; both are
  // intermittent because they depend on whether an async route (the 100ms hash
  // timeout, an OAuth resolution, a reattach) got there first.
  //
  // Skip only when the variable AND the DOM agree. Otherwise fall through and
  // repair, which is idempotent — the loop below leaves exactly one .active.
  const target = screens[index];
  if (index === currentScreen && !opts.project && target && target.classList.contains('active')
      && document.querySelectorAll('.screen.active').length === 1) {
    return;
  }
  if (screens[currentScreen] && screens[currentScreen] !== target) {
    if (screens[currentScreen]._onDeactivate) {
      try { screens[currentScreen]._onDeactivate(); } catch (e) { console.warn(e); }
    }
  }
  // Deactivate by sweeping every screen rather than only the one `currentScreen`
  // points at: if state and DOM had already diverged, the stale one is exactly
  // the screen that variable does NOT name, and it would be left visible —
  // stacking two screens and giving the page a scrollable region of dead space
  // below the real content.
  screens.forEach((s) => { if (s && s !== target) s.classList.remove('active'); });

  // Brand back-link: hide on Home, show on every other screen.
  // (Step-pill highlight is updated further below, in one place.)
  navbar.querySelector('.flow-nav__brand').classList.toggle('flow-nav__brand--inner', index !== 0);
  // Toggle CTA visibility — only show on Home as a quick "Start simulation"
  navbar.querySelector('.flow-nav__cta').style.display = (index === 0) ? '' : 'none';
  // Dark mode for Simulation stage — flips nav colors via body class
  document.body.classList.toggle('is-dark', index === 3);
  // Parchment mode for the case-detail archive — warms the nav to match
  document.body.classList.toggle('is-case', index === 7);
  // Case detail shows the report name in the nav (set in _loadCase); restore
  // the LokaWorld brand on every other screen.
  if (index !== 7) {
    const bn = navbar.querySelector('.flow-nav__brand-name');
    if (bn) bn.textContent = 'LokaWorld';
  }
  // Profile/dashboard: collapse the brand to a bare "← back" (hide name + BETA)
  document.body.classList.toggle('is-dashboard', index === 6);

  currentScreen = index;

  // Sync URL hash so the bar shows where you are AND back/forward work.
  // `pushState` adds a history entry (browser back returns to previous
  // screen), `replaceState` doesn't (used when responding to popstate).
  if (!opts.skipHistory) {
    // Declarative URL model: the URL's ?run= / ?project= are rebuilt from
    // scratch based on what the DESTINATION screen should carry — we never
    // inherit whatever happened to be on location.search/hash before. This
    // is the single choke-point that prevents stale-param residue no matter
    // which call site triggered the navigation.
    //   - opts.project: attach ?project=<id> in the hash (Report/Simulation)
    //   - opts.run:     attach ?run=<id> in location.search (live Simulation)
    const fullUrl = _buildScreenUrl(index, opts);
    try {
      if (opts.replaceHistory) {
        history.replaceState({ screen: index }, '', fullUrl);
      } else {
        history.pushState({ screen: index }, '', fullUrl);
      }
    } catch {
      // Some embed environments (sandboxed iframes) reject history calls;
      // fall back to direct hash assignment which still updates the bar.
      // fullUrl already encodes the correct hash (+ any ?params); take the
      // part from '#' on so we don't try to set a cross-origin location.
      const hIdx = fullUrl.indexOf('#');
      window.location.hash = hIdx >= 0 ? fullUrl.slice(hIdx) : '';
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

  // Navbar visibility: hidden on every screen that carries its own top bar
  // (see NO_NAVBAR_SCREENS), shown on the workflow + dashboard screens.
  if (NO_NAVBAR_SCREENS.has(index)) {
    navbar.style.transform = 'translateY(-100%)';
  } else {
    navbar.style.transform = 'translateY(0)';
  }

  // The 01–04 step rail belongs to the simulation workflow only. Hide it on
  // the Profile/dashboard screen so Profile isn't dressed up as a flow step.
  const stepsEl = navbar.querySelector('#nav-steps');
  if (stepsEl) stepsEl.style.display = (index >= 1 && index <= 4) ? '' : 'none';

  // Step pills: highlight 01–04 only inside the workflow. On the dashboard,
  // the Workbench tab is active instead (see .flow-nav__workbench).
  const wbBtn = navbar.querySelector('.flow-nav__workbench');
  if (wbBtn) {
    wbBtn.classList.toggle('is-active', index === 6);
    if (index === 6) wbBtn.setAttribute('aria-current', 'page');
    else wbBtn.removeAttribute('aria-current');
  }
  // Profile-opened report: hide the Scenario step so the reader isn't shown a
  // flow they didn't take. The flag stays set across THIS session — including
  // when the user taps into Simulation from that report — so Scenario doesn't
  // pop back. It only clears when they land on Scenario itself (screen 1) or
  // leave the workflow entirely (Home / Profile / etc.).
  if (index === 1 || index < 1 || index > 4) _reportFromProfile = false;
  // Hide Scenario whenever the flag is set and we're inside the workflow
  // (Report or the Simulation the user tapped into from that report).
  const hideScenarioStep = _reportFromProfile && index >= 1 && index <= 4;
  navbar.querySelectorAll('.flow-nav__step').forEach((btn) => {
    const i = parseInt(btn.dataset.screen, 10);
    btn.classList.remove('is-active', 'is-done');
    if (i === 1) {
      // Scenario (data-screen="1") + its trailing connector line.
      btn.style.display = hideScenarioStep ? 'none' : '';
      const line = btn.nextElementSibling;
      if (line && line.classList.contains('flow-nav__step-line')) {
        line.style.display = hideScenarioStep ? 'none' : '';
      }
    }
    // Renumber: when Scenario is hidden the visible steps become 01/02
    // (Simulation, Report); otherwise restore the natural 01/02/03.
    const numEl = btn.querySelector('.flow-nav__step-num');
    if (numEl) {
      const nat = { 1: '01', 3: '02', 4: '03' };      // natural (all shown)
      const shifted = { 3: '01', 4: '02' };           // Scenario hidden
      numEl.textContent = (hideScenarioStep ? shifted[i] : nat[i]) || numEl.textContent;
    }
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
  // A bare URL is the landing screen, not "no destination". The initial history
  // entry is created by the browser with state === null, and _indexForHash('')
  // returns null, so going back to it produced target === null and the guard
  // below (typeof target === 'number') silently did nothing: the hash cleared
  // but the screen never changed. Verified against production before the fix.
  const hash = window.location.hash || '';
  const fromHash = _indexForHash(hash);
  const target = (e.state && typeof e.state.screen === 'number')
    ? e.state.screen
    : (fromHash != null ? fromHash : 0);
  // Case detail hosts DIFFERENT cases under one screen (#case?index=N):
  // re-parse the index so back/forward between two case URLs swaps content
  // (screen-only routing left the previous case's page on screen).
  if (target === 7) {
    const cd = screens[7]; // caseDetail is init()-scoped; the screens array isn't
    const m = (window.location.hash || '').match(/index=([^&]+)/);
    const idx = m ? parseInt(decodeURIComponent(m[1]), 10) || 0 : 0;
    if (cd && cd._loadCase && cd._caseIndex !== idx) {
      try { cd._loadCase(idx); } catch (err) { console.warn('case detail failed', err); }
      window.scrollTo(0, 0);
    }
  }
  if (target === 9 && currentScreen === 9) {
    const pid = _urlProjectId();
    const sv2 = screens[9];
    if (pid && sv2 && sv2._openProject) {
      sv2._openProject(pid);
    } else if (!pid && sv2 && sv2._goHome) {
      sv2._goHome();
    }
  }
  // No `target !== currentScreen` pre-check: that is the same trust-the-variable
  // mistake goToScreen just stopped making, and it would re-open the hole here.
  // goToScreen returns immediately when state and DOM already agree.
  if (typeof target === 'number') {
    goToScreen(target, { skipHistory: true });
  }
});

function init() {
  // Landing CTA: route based on auth state.
  //   - Logged in    → Dashboard (6)
  //   - Not logged in + Privy configured → Login (5)
  //   - Privy not configured (dev)        → Scenario (1) directly
  const landing   = createLanding(
    // onStart — "Start Simulation" CTAs jump straight into the Studio flow
    // (screen 9), the self-contained two-pane simulation experience.
    () => goToScreen(9),
    // onDemo — demo entry points (live demo, use cases) also open the Studio.
    () => goToScreen(9),
  );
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
        scenarioMode: params && params.scenarioMode,
        economicModels: params && params.economicModels,
        analysisFocus: params && params.analysisFocus,
        docText: params && params.docText,
      });
    });

    // Unified Scenario → Plan path. Previously a file upload routed
    // through a legacy multipart pipeline that skipped the Plan screen
    // and ran a separate 6-stage run-everything-at-once flow. That
    // pipeline didn't share our new Tavily/web_search grounding, so
    // uploaders got a strictly worse report than non-uploaders. Now
    // both flows go through the same DAG path — the uploaded file's
    // extracted text rides in `params.docText` and gets injected into
    // stakeholder_expander's extra_context server-side.
    // Mobile: the Simulation screen doesn't fit small viewports, so skip it —
    // stay on Scenario with a waiting overlay while the run executes in the
    // background; loka:navigate-to-report jumps straight to the Report when
    // done. Desktop: go to the full Simulation view as usual.
    // (The invite gate + light confirm already fired in input.js.)
    if (isMobile()) {
      if (input._showRunWaiting) input._showRunWaiting();
    } else {
      // clearProject: BRAND-NEW run — drop any ?project= left over from a
      // previous run so the fresh Simulation screen doesn't auto-hydrate the
      // old project's knowledge graph.
      goToScreen(3, { clearProject: true });
    }
    startNewRun(scenario, params);
  });

  // Plan + run a brand-new scenario, then hand progress to the Simulation
  // screen (screen 3). Extracted from the old Plan screen's "Start run" flow.
  // Mode is always 'sandbox' (the participation modes never did anything);
  // the invite code rides through workflow_client's authFetch + gated
  // endpoints re-validate it, so no separate gate is needed here.
  async function startNewRun(scenario, params = {}) {
    const [
      { planWorkflow, runWorkflow, replanAndRun, pollRun, fetchRunTimeline },
      { setCurrentDag, getCurrentDag, clearCurrentDag, setActiveRun, clearActiveRun },
      { paceEvent, flushEvents },
    ] = await Promise.all([
      import('./lib/workflow_client.js'),
      import('./lib/participation_state.js'),
      import('./lib/event_pacer.js'),
    ]);

    // Before a run_id exists, agents.js ignores run-status (it gates on an
    // active run), so use a dedicated planning event for the "compiling" phase.
    const emitPlanning = (message) =>
      window.dispatchEvent(new CustomEvent('loka:run-planning', {
        detail: { message },
      }));

    try {
      emitPlanning('Compiling simulation plan…');
      // Reuse a cached DAG when the scenario + tunables are unchanged.
      let dag = getCurrentDag();
      const cacheValid = dag
        && dag.question === scenario
        && dag.agent_count === params.agentCount
        && dag.max_rounds === params.maxRounds
        && dag.time_horizon === params.timeHorizon
        && dag.confidence_level === params.confidenceLevel
        && dag.scenario_mode === params.scenarioMode
        && JSON.stringify(dag.economic_models || []) === JSON.stringify(params.economicModels || [])
        && JSON.stringify(dag.analysis_focus || []) === JSON.stringify(params.analysisFocus || [])
        && (dag.doc_text || '') === (params.docText || '');
      if (!cacheValid) {
        dag = await planWorkflow({
          question: scenario,
          mode: 'sandbox',
          agentCount: params.agentCount,
          maxRounds: params.maxRounds,
          timeHorizon: params.timeHorizon,
          confidenceLevel: params.confidenceLevel,
          scenarioMode: params.scenarioMode,
          economicModels: params.economicModels,
          analysisFocus: params.analysisFocus,
          docText: params.docText,
          topicAnalysis: params.topicAnalysis || null,
      });
        setCurrentDag(dag);
      }

      emitPlanning(`Plan ready · ${dag.nodes.length} stages · starting run…`);

      let runStartData;
      try {
        runStartData = await runWorkflow(dag.workflow_id, { dag });
      } catch (err) {
        if (err.code === 'concurrent_run_blocked') {
          const { showConfirmModal } = await import('./components/confirm_modal.js');
          const goToActive = await showConfirmModal({
            title: 'Simulation already in progress',
            body: 'You have one simulation running already. To start a new one, open that run and cancel it first — only one simulation per account at a time.',
            confirmText: 'Open running simulation',
            cancelText: 'Stay here',
            tone: 'info',
          });
          if (goToActive && err.activeRunId) {
            window.dispatchEvent(new CustomEvent('loka:reattach-run', {
              detail: { runId: err.activeRunId },
            }));
          }
          return;
        }
        if (!err.recoverable) throw err;
        // Backend redeployed; cached DAG invalid — replan + retry.
        clearCurrentDag();
        const fresh = await replanAndRun(dag, {});
        dag = fresh.dag;
        setCurrentDag(dag);
        runStartData = { run_id: fresh.run_id };
      }

      const runId = runStartData.run_id;
      setActiveRun(runId, dag);
      window.dispatchEvent(new CustomEvent('loka:run-started', {
        detail: { runId, dag },
      }));

      // Timeline poll → paced event stream for the Simulation screen.
      let timelineAbort = false;
      const stopTimeline = () => { timelineAbort = true; };
      window.addEventListener('loka:run-completed', stopTimeline, { once: true });
      window.addEventListener('loka:run-failed', stopTimeline, { once: true });
      window.addEventListener('loka:run-cancelled', stopTimeline, { once: true });
      (async () => {
        let cursor = 0, backoff = 1500;
        while (!timelineAbort) {
          try {
            const data = await fetchRunTimeline(runId, cursor);
            if (data && Array.isArray(data.events)) {
              for (const ev of data.events) paceEvent(ev);
              cursor = Math.max(cursor, data.cursor || cursor);
              backoff = data.events.length ? 1200 : 2200;
            } else backoff = 2200;
          } catch { backoff = 4000; }
          if (!timelineAbort) await new Promise(r => setTimeout(r, backoff));
        }
        flushEvents();
      })();

      // Status poll → completion / failure routing.
      pollRun(runId, (status) => {
        window.dispatchEvent(new CustomEvent('loka:run-status', {
          detail: { runId, status },
        }));
      }, { intervalMs: 2500 })
        .then((final) => {
          clearActiveRun();
          window.dispatchEvent(new CustomEvent('loka:run-completed', {
            detail: { runId, status: final },
          }));
          if (final && final.project_id) {
            window.dispatchEvent(new CustomEvent('loka:navigate-to-report', {
              detail: { projectId: final.project_id },
            }));
          }
        })
        .catch((err) => {
          clearActiveRun();
          if (err.cancelled) {
            window.dispatchEvent(new CustomEvent('loka:run-cancelled', { detail: { runId } }));
            return;
          }
          window.dispatchEvent(new CustomEvent('loka:run-failed', {
            detail: { runId, error: err.message, nodeId: err.nodeId },
          }));
          window.dispatchEvent(new CustomEvent('loka:show-run-failed', {
            detail: { error: err.message, nodeId: err.nodeId, runId },
          }));
        });
    } catch (err) {
      console.error('startNewRun failed:', err);
      // run-failed clears the Simulation screen's planning state (in case the
      // user is still on it); show-run-failed routes to the report error view.
      window.dispatchEvent(new CustomEvent('loka:run-failed', {
        detail: { runId: null, error: err.message || 'Could not start the simulation.' },
      }));
      window.dispatchEvent(new CustomEvent('loka:show-run-failed', {
        detail: { error: err.message || 'Could not start the simulation.' },
      }));
    }
  }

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
    // clearProject: brand-new run — drop any stale ?run=/?project=.
    goToScreen(3, { clearProject: true });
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
  // agents' "skip sim" / "view analytics" buttons jump to Report for the
  // SAME project the user is currently viewing — keep the current url params.
  const agents    = createAgents(() => goToScreen(4, { keepParams: true }));
  const report    = createReport();
  const login     = createLogin();
  const dashboard = createDashboard({
    onNewAnalysis:    () => goToScreen(9),
    onOpenSimulation: (pid) => {
      // Re-attach to a running plan: jump to Simulation with project hash.
      // Route through goToScreen's declarative URL builder (project: pid) so
      // any stale ?run= from a previous run is dropped — do NOT inherit
      // location.search here.
      loadProjectIntoAllScreens(pid);
      goToScreen(3, { replaceHistory: true, project: pid });
    },
    onOpenReport: (pid) => {
      // Finished analyses now open in the Studio session view, which
      // restores the whole run (conversation record + graph + population +
      // discussion + report) from the archived timeline — replacing the old
      // jump to the standalone Report screen.
      goToScreen(9, { replaceHistory: true, project: pid });
    },
    onReattachRun: () => {
      // In-progress card → plain #studio (NO ?project=). Studio's _onActivate
      // takes the "no pid" branch and calls reattachLiveRun(), which finds the
      // still-executing run from /api/dashboard and rebuilds the live session
      // in place. (The single-run concurrency cap means the active run is
      // unambiguous, so reattachLiveRun's auto-discovery lands on the right
      // one.) Routing here — not to the legacy #agents screen — is the fix.
      goToScreen(9, { replaceHistory: true });
    },
  });

  // Indices: 0 landing, 1 input, 2 plan, 3 agents, 4 report, 5 login,
  //          6 dashboard, 7 case-detail, 8 benchmark
  const caseDetail = createCaseDetail();
  const benchmark = createBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 9: Loka World 2.0 (#studio — reached from Landing's "Start Simulation"
  // and from #studio?project=<id> / ?share=<tok> links).
  // Index 21: classic two-pane Studio workbench (#studio-legacy, preserved for comparison).
  const studioV2 = createStudioV2({
    onHome:      () => goToScreen(0),
    onDashboard: () => goToScreen(6),
    onAdmin:     () => goToScreen(10),
    onLegacy:    () => goToScreen(21),
    onResearch:  () => { window.location.assign('/research'); },
  });
  const studio = createStudio(() => goToScreen(0), () => goToScreen(6));
  // Index 10: admin — read-only analytics console (Datta-style skin). Its
  // own sidebar/header chrome, so the flow-nav is hidden on this screen.
  // "Back to app" / brand click returns to the user's dashboard (6).
  const admin = createAdminDashboard({ onExit: () => goToScreen(6) });
  // Index 11: engine benchmark — LokaWorld vs MiroFish on one identical task.
  // Separate from index 8 (the predictive backtest), which is unchanged.
  const engineBenchmark = createEngineBenchmark({
    onHome:  () => goToScreen(0),
    // Start Simulation → Studio (screen 9), same as the landing/hub CTAs — not
    // the older #scenario flow (screen 1).
    onStart: () => goToScreen(9),
  });
  // Index 12: benchmark 02 — federal workforce reductions. Its own screen
  // rather than a mode of index 11: three predictors plus an observed-data
  // reference column, which the two-engine renderer does not model.
  const rifBenchmark = createRifBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 13: benchmark 03 — global personal luxury goods. Same two-predictors
  // -plus-reference shape as index 12 and shares its stylesheet; separate
  // because the comparator published one year rather than a path, so there is
  // no trajectory section.
  const luxuryBenchmark = createLuxuryBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 14: benchmark 04 — world merchandise trade volume. Same shape as 13;
  // separate because the comparator and the reference are one institution.
  const tradeBenchmark = createTradeBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 15: benchmark 05 — the Fed's own projections. Same shape as 14.
  const sepBenchmark = createSepBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 16: benchmark 06 — the World Bank's 2024 gold price forecast. Same
  // shape as 15; the first case scored in dollars rather than percentage points.
  const goldBenchmark = createGoldBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 17: benchmark 06 — the WTO's 2019 trade forecast. Same series as
  // index 14 at a different date, so the engine now has three scored years on
  // one statistic. The only page whose Actual sits across zero from both
  // entrants, and the only one where a null beats them both.
  const wto2019Benchmark = createWto2019Benchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 18: benchmark 02 — the World Bank's 2024 copper and nickel forecasts.
  // Took the luxury case's hub slot; the luxury page stays reachable at index 13.
  const metalsBenchmark = createMetalsBenchmark({
    onHome:  () => goToScreen(0),
    onStart: () => goToScreen(9),
  });
  // Index 19: population — coverage page for the population pack. Appended,
  // not inserted between the marketing screens, because the indices above are
  // positional (see SCREEN_HASHES). It sits between Research and Benchmark in
  // the NAV, which is independent of this order.
  const population = createPopulation({
    onHome: () => goToScreen(0),
    onStart: () => goToScreen(9),
    onBenchmark: () => goToScreen(8),
  });

  // Index 20: arena — 商学院 front-end prototype (mock world, no backend).
  // Reachable only by the #arena hash for now; not linked from any nav.
  const arena = createArena({ onHome: () => goToScreen(0) });

  screens.push(landing, input, plan, agents, report, login, dashboard, caseDetail, benchmark, studioV2, admin, engineBenchmark, rifBenchmark, luxuryBenchmark, tradeBenchmark, sepBenchmark, goldBenchmark, wto2019Benchmark, metalsBenchmark, population, arena, studio);

  // ── Case detail page ──────────────────────────────────────────────────
  // A use-case card opens its case-study detail page (intro + how the
  // simulation works + the full report). The live walkthrough and the
  // Scenario page are CTAs from there.
  window.addEventListener('loka:open-case-detail', (e) => {
    const idx = (e && e.detail && typeof e.detail.index === 'number') ? e.detail.index : 0;
    try { caseDetail._loadCase(idx); } catch (err) { console.warn('case detail failed', err); }
    // caseIndex goes through _buildScreenUrl now. This used to call goToScreen
    // bare and then repair the URL with its own replaceState, which both hid
    // the missing-index bug from this path and cost the entry its history
    // state — the manual call overwrote { screen: 7 } with a fresh one.
    goToScreen(7, { caseIndex: idx });
    window.scrollTo(0, 0);
  });
  window.addEventListener('loka:case-detail-back', () => goToScreen(0));
  window.addEventListener('loka:case-detail-own', () => goToScreen(1));

  // ── Benchmark page ────────────────────────────────────────────────────
  // The landing nav "Benchmark" link opens the standalone benchmark screen.
  window.addEventListener('loka:open-benchmark', () => {
    goToScreen(8);
    window.scrollTo(0, 0);
  });
  // Population coverage page — scroll-driven, so it must start at the top or
  // the globe opens mid-choreography on a section the reader never scrolled to.
  window.addEventListener('loka:open-population', () => {
    goToScreen(19);
    window.scrollTo(0, 0);
  });
  // Engine comparison (LokaWorld vs MiroFish) — its own screen at #engine-benchmark.
  window.addEventListener('loka:open-engine-benchmark', () => {
    goToScreen(11);
    window.scrollTo(0, 0);
  });
  // Benchmark 02 — federal workforce reductions, at #rif-benchmark.
  window.addEventListener('loka:open-rif-benchmark', () => {
    goToScreen(12);
    window.scrollTo(0, 0);
  });
  // Benchmark 03 — global personal luxury goods, at #luxury-benchmark.
  window.addEventListener('loka:open-luxury-benchmark', () => {
    goToScreen(13);
    window.scrollTo(0, 0);
  });
  // Benchmark 04 — world merchandise trade volume, at #trade-benchmark.
  window.addEventListener('loka:open-trade-benchmark', () => {
    goToScreen(14);
    window.scrollTo(0, 0);
  });
  // Benchmark 05 — the Fed's own projections, at #sep-benchmark.
  window.addEventListener('loka:open-sep-benchmark', () => {
    goToScreen(15);
    window.scrollTo(0, 0);
  });
  // Benchmark 05 — the World Bank's 2024 gold price forecast, at #gold-benchmark.
  window.addEventListener('loka:open-gold-benchmark', () => {
    goToScreen(16);
    window.scrollTo(0, 0);
  });
  // Benchmark 06 — the WTO's 2019 trade forecast, at #wto2019-benchmark.
  window.addEventListener('loka:open-wto2019-benchmark', () => {
    goToScreen(17);
    window.scrollTo(0, 0);
  });
  // Benchmark 02 — the World Bank's copper and nickel forecasts, at #metals-benchmark.
  window.addEventListener('loka:open-metals-benchmark', () => {
    goToScreen(18);
    window.scrollTo(0, 0);
  });
  // Benchmark-page nav links that point at landing sections: go home, then scroll.
  window.addEventListener('loka:go-section', (e) => {
    const section = e.detail && e.detail.section;
    goToScreen(0);
    setTimeout(() => {
      const t = landing.querySelector(`[data-sec="${section}"]`);
      if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  });
  window.addEventListener('loka:open-signin', () => openLoginModal());

  // ── Use-case demo conductor ───────────────────────────────────────────
  // A landing use-case card dispatches loka:start-usecase-demo {index}. We
  // load that case's themed dataset and auto-walk the visitor through the
  // flow — Scenario (pre-filled) → Knowledge graph (themed) → Report
  // (themed) — with no interaction. Plan(2) is skipped to avoid the live
  // /api/workflow/plan call; the must-have stages (KG + Report) are themed.
  window.addEventListener('loka:start-usecase-demo', (e) => {
    const idx = (e && e.detail && typeof e.detail.index === 'number') ? e.detail.index : 0;
    const demo = getDemoForIndex(idx);
    if (!demo) { goToScreen(1); return; }
    setDemoCase(demo);
    screens.forEach(s => { s._animated = false; });

    // Beat 1 — Scenario, pre-filled with this case's question.
    goToScreen(1);
    try { input._setDemoScenario && input._setDemoScenario(demo.scenario); } catch {}

    // Beat 2 — Knowledge graph, themed to this case's entities.
    setTimeout(() => {
      goToScreen(3);
      try { agents._loadDemoKG && agents._loadDemoKG(densifyKG(demo.kg)); } catch (err) { console.warn('demo KG failed', err); }
    }, 2500);

    // Beat 3 — Report, themed to this case. Dwell long enough on the
    // Simulation step for the (dense) graph's force layout to build out and
    // settle before we move on — a short timer used to cut it off mid-grow.
    setTimeout(() => {
      try { report._loadDemoReport && report._loadDemoReport({ ...enrichReport(demo), hero: demo.hero }); } catch (err) { console.warn('demo report failed', err); }
      goToScreen(4);
    }, 15000);
  });

  // Listen for a "new analysis" event from the report screen's inline
  // restart button. We reset _animated on every screen so the next
  // visit replays the full hero / planning animations from scratch,
  // then route to the Scenario page (not landing — the old behavior
  // went to landing but that's a splash, not a workflow entry).
  window.addEventListener('loka:new-analysis', () => {
    screens.forEach(s => { s._animated = false; });
    goToScreen(1);
  });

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
    // If the user is in the Studio workbench (screen 9), a run's completion is
    // shown IN PLACE (Studio's own Report tab, stamped #studio?project=…). Any
    // navigate-to-report reaching us here is a stray from a legacy/background
    // poller (Studio never dispatches this event) — swallow it so a finished
    // Studio run is never yanked out to the standalone Report screen.
    if (currentScreen === 9) return;
    const projectId = e.detail && e.detail.projectId;
    loadProjectIntoAllScreens(projectId);
    // Go to Report stamped with the COMPLETED run's project id. The
    // declarative builder attaches ONLY ?project=<new id> and drops the
    // now-finished ?run= — so the address bar always matches the content
    // _loadProject just rendered (no stale previous-run id lingering).
    goToScreen(4, { replaceHistory: true, project: projectId || undefined });
  });

  // ── Live-run id in the URL ──────────────────────────────────────────
  // When a run starts, stamp `?run=<runId>` onto the URL so the address
  // bar shows the active run and a refresh / shared link can re-attach to
  // it (see the #agents?run= boot path below). Mirrors how a completed
  // run carries `?project=<id>`. Cleared when the run terminates so a
  // stale run id doesn't linger after the user moves on.
  function _setUrlRunId(runId) {
    try {
      const u = new URL(window.location.href);
      if (runId) u.searchParams.set('run', runId);
      else u.searchParams.delete('run');
      history.replaceState(history.state, '', u.pathname + u.search + u.hash);
    } catch {}
  }
  window.addEventListener('loka:run-started', (e) => {
    const runId = e.detail && e.detail.runId;
    // `silent` runs are background re-attachments on a CLEAN url (user opened
    // the home page while a run happens to be alive elsewhere). Don't stamp
    // ?run= onto the address bar in that case — the user didn't ask to be on
    // a run URL. Foreground starts / refreshes of a run URL leave silent
    // unset, so they stamp as before.
    if (runId && !(e.detail && e.detail.silent)) _setUrlRunId(runId);
  });
  ['loka:run-completed', 'loka:run-failed', 'loka:run-cancelled'].forEach(evt => {
    window.addEventListener(evt, () => _setUrlRunId(null));
  });

  // On workflow failure, route the user to the report screen and show
  // the real error reason (not the Taylor mock).
  window.addEventListener('loka:show-run-failed', (e) => {
    const { error, nodeId, runId } = e.detail || {};
    // Planning-phase failures (no run ever started — e.g. /plan returned 403
    // because INVITE_CODES is set server-side, or the LLM key is missing)
    // stay on the Simulation screen: agents.js already flips it to the
    // "Workflow stopped" state with the reason. Jumping to the report error
    // view for an instant failure reads as "clicked run → landed on report".
    if (!runId) return;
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

  // Report-screen empty state "Go to Workbench" button. Routes the user
  // back to the dashboard so they pick a real project to view. Updates
  // URL hash so a refresh lands them on dashboard too.
  window.addEventListener('loka:goto-dashboard', () => {
    try { history.pushState({ screen: 6 }, '', '#dashboard'); } catch {}
    goToScreen(6, { skipHistory: true });
  });

  // Auth state changes: login / logout / token-expired.
  window.addEventListener('loka:auth-changed', (e) => {
    const detail = (e && e.detail) || {};
    if (detail.loggedIn) {
      // Logging in from the Studio's own gate (composer / profile pill popped
      // the modal) should keep the user in Studio to finish what they started —
      // NOT yank them to the dashboard. Studio re-syncs its own nav + Recents
      // via its loka:auth-changed listener. Only route to the dashboard when
      // login happened from elsewhere (landing / navbar sign-in).
      // Two signals for "was in Studio": currentScreen===9 (same-page email
      // login) OR a stashed #studio origin (OAuth redirect reloads the page,
      // so currentScreen is reset — the origin survives in sessionStorage).
      let origin = '';
      try { origin = sessionStorage.getItem('loka:login-origin') || ''; sessionStorage.removeItem('loka:login-origin'); } catch (_) {}
      const cameFromStudio = currentScreen === 9 || currentScreen === 21 || origin.startsWith('#studio');
      if (!cameFromStudio) goToScreen(6); // dashboard
    } else {
      goToScreen(0); // logged out → marketing home
    }
  });
  window.addEventListener('loka:auth-expired', () => {
    goToScreen(0);
    openLoginModal();
  });

  // If the page loads with #agents?project=xxx / #report?project=xxx /
  // #plan / #scenario already in the URL, route there. The boot handler
  // below passes the parsed project id explicitly into goToScreen (see
  // _buildScreenUrl) so a refresh on Simulation/Report keeps loading the
  // same project bundle, while non-project screens stay clean.
  // Share-link boot — `?share=<token>` on the URL means a read-only
  // visitor with no Privy session. Bypass login + dashboard entirely
  // and route straight to Report once we have the project id from
  // the hash. Done synchronously so we never flash the landing splash
  // before the report loads.
  const shareActive = (window.location.search || '').includes('share=');
  if (shareActive) {
    // FREEZE the share token NOW, while the URL still carries ?share=<token>.
    // getShareToken() caches on first call; goToScreen() below rewrites the URL
    // via replaceState (dropping ?share=), so if we let fetchProjectData be the
    // first caller it would read the already-cleaned URL → null token → 401.
    getShareToken();
    document.body.classList.add('loka-share-mode');
    // Inject the share banner — replaces the previous CSS ::before
    // pseudo-element so we can host an actual clickable logo. Clicking
    // the logo strips ?share=… and reloads to the marketing home page,
    // turning every shared report into a discovery surface for visitors.
    if (!document.querySelector('.loka-share-banner')) {
      const banner = document.createElement('div');
      banner.className = 'loka-share-banner';
      banner.innerHTML = `
        <a class="loka-share-banner__home" href="/" title="Visit LokaWorld">
          <span class="loka-share-banner__logo" aria-hidden="true">L</span>
          <span class="loka-share-banner__brand">Loka<em>World</em></span>
        </a>
        <span class="loka-share-banner__tag">Shared read-only report</span>
      `;
      // Use a hard nav rather than client-side routing so the share
      // token + share-mode body class are flushed completely — visitor
      // gets the full marketing experience, not a stripped-chrome shell.
      banner.querySelector('.loka-share-banner__home')
        .addEventListener('click', (e) => {
          e.preventDefault();
          window.location.assign(window.location.pathname);
        });
      document.body.appendChild(banner);
    }
    const pid = _urlProjectId();
    if (pid) {
      // Route shared links into the STUDIO workbench (screen 9), not the
      // legacy #report page — regardless of the hash (older links carry
      // #report?project=…, which we still send to Studio). Studio's
      // _onActivate detects share mode and renders the report read-only
      // via the share-token-authorized project bundle.
      setTimeout(() => {
        goToScreen(9, { replaceHistory: true, project: pid });
      }, 0);
    } else {
      console.warn('share mode: missing project_id in hash');
    }
  }

  if (window.location.hash) {
    const hash = window.location.hash;
    const targetScreen = _indexForHash(hash);
    const pid = _urlProjectId();

    if (pid && !shareActive) {
      setTimeout(() => {
        loadProjectIntoAllScreens(pid);
        // Replace history (don't push) so back-button doesn't return to
        // the empty initial state — user expects "back" to leave the app.
        // Carry the project from the hash so the rebuilt URL matches it.
        goToScreen(targetScreen ?? 4, { replaceHistory: true, project: pid });
      }, 150);
    } else if (targetScreen === 7 && !shareActive) {
      const idxMatch = hash.match(/index=([^&]+)/);
      const idx = idxMatch ? parseInt(decodeURIComponent(idxMatch[1]), 10) || 0 : 0;
      setTimeout(() => {
        try { caseDetail._loadCase(idx); } catch (err) { console.warn('case detail failed', err); }
        // Carry the index the hash was opened with, or replaceHistory writes a
        // bare #case over it — the refresh path that lost it in the first place.
        goToScreen(7, { replaceHistory: true, caseIndex: idx });
        window.scrollTo(0, 0);
      }, 100);
    } else if (targetScreen != null && targetScreen > 0 && !shareActive) {
      // Hash but no project — route to the named screen. keepParams so a
      // live `#agents?run=X` boot keeps its ?run= (the reattach IIFE below
      // reconnects to it); a bare hash stays bare.
      setTimeout(() => goToScreen(targetScreen, { replaceHistory: true, keepParams: true }), 100);
    }
  }

  // Per-runId guard so reattachToRun() called twice for the same id
  // (e.g. init probe + dashboard click) doesn't spawn duplicate polls.
  const _attached = new Set();

  async function reattachToRun(runId, { navigateToSim = false, silent = false } = {}) {
    if (!runId) return;
    if (_attached.has(runId)) {
      // Already polling this run — just bring the user to the live view,
      // stamping the run id onto the URL so a refresh reconnects.
      if (navigateToSim) goToScreen(3, { replaceHistory: true, run: runId });
      window.dispatchEvent(new CustomEvent('loka:run-started', {
        detail: { runId, dag: null, resuming: true, silent },
      }));
      return;
    }
    const { setActiveRun, clearActiveRun } =
      await import('./lib/participation_state.js');
    const { authFetch } = await import('./lib/api.js');
    const r = await authFetch(`/api/workflow/run/${runId}/status`);
    if (!r.ok) { clearActiveRun(); return; }
    const body = await r.json();
    const status = body && body.data;
    // No parseable status → treat as dead, not live. Returning without
    // clearing used to leave a stale localStorage active-run that would be
    // re-probed on every load; clear it so we don't keep chasing a ghost.
    if (!status || !status.status) { clearActiveRun(); return; }

    const st = status.status;
    if (st === 'completed') {
      clearActiveRun();
      // Only jump to the report when this is an EXPLICIT reattach — never from
      // a silent background reattach. The silent probe runs on every page load
      // regardless of where the user is (Studio workbench, dashboard, home);
      // it keeps lifecycle events flowing but must NOT hijack navigation to the
      // standalone Report screen. Studio renders a finished run in its own
      // Report tab; the explicit paths (refreshed a ?run= URL / "open the
      // running run") still land on the standalone Report.
      if (!silent && status.project_id) {
        loadProjectIntoAllScreens(status.project_id);
        goToScreen(4, { replaceHistory: true, project: status.project_id });
      }
      return;
    }
    // Whitelist the states that are genuinely still in flight. ANYTHING
    // else (failed / error / cancelled / an unknown or empty value) is
    // treated as terminal — we clear the active-run record and bail WITHOUT
    // dispatching loka:run-started. This is the fix for a cancelled/finished
    // run leaving progressiveRunActive=true (the "LIVE RUN / Hold tight"
    // ghost over 222 stale nodes when the URL was a clean #agents).
    const LIVE_STATES = new Set([
      'running', 'queued', 'planning',
      'awaiting_decision', 'awaiting_community',
    ]);
    if (!LIVE_STATES.has(st)) {
      clearActiveRun();
      return;
    }

    _attached.add(runId);
    setActiveRun(runId, null);
    // Live run: go to Simulation with ?run= so a refresh reconnects.
    if (navigateToSim) goToScreen(3, { replaceHistory: true, run: runId });
    console.log('[main] reattaching to live run', runId);
    window.dispatchEvent(new CustomEvent('loka:run-started', {
      detail: { runId, dag: null, resuming: true, silent },
    }));

    const { pollRun, fetchRunTimeline } =
      await import('./lib/workflow_client.js');
    const { paceEvent, flushEvents } =
      await import('./lib/event_pacer.js');

    (async () => {
      let cursor = 0;
      let done = false;
      const stopOn = () => { done = true; };
      window.addEventListener('loka:run-completed', stopOn, { once: true });
      window.addEventListener('loka:run-failed', stopOn, { once: true });
      window.addEventListener('loka:run-cancelled', stopOn, { once: true });
      while (!done) {
        const batch = await fetchRunTimeline(runId, cursor).catch(() => null);
        if (!batch) { await new Promise(r => setTimeout(r, 1500)); continue; }
        for (const ev of batch.events || []) paceEvent(ev);
        flushEvents();
        if (batch.cursor != null) cursor = batch.cursor;
        await new Promise(r => setTimeout(r, 1500));
      }
    })();

    pollRun(runId, (s) => {
      window.dispatchEvent(new CustomEvent('loka:run-status', {
        detail: { runId, status: s },
      }));
    }, { intervalMs: 2500 })
      .then(final => {
        _attached.delete(runId);
        clearActiveRun();
        window.dispatchEvent(new CustomEvent('loka:run-completed', {
          detail: { runId, status: final },
        }));
        // Don't hijack navigation from a silent background reattach (see the
        // early-completed branch above) — the user's current screen (e.g. the
        // Studio workbench) shows completion in place via its own poller.
        if (!silent && final && final.project_id) {
          window.dispatchEvent(new CustomEvent('loka:navigate-to-report', {
            detail: { projectId: final.project_id },
          }));
        }
      })
      .catch(err => {
        _attached.delete(runId);
        clearActiveRun();
        console.warn('[main] reattached pollRun failed:', err);
        if (err.cancelled) {
          window.dispatchEvent(new CustomEvent('loka:run-cancelled', {
            detail: { runId },
          }));
          return;
        }
        window.dispatchEvent(new CustomEvent('loka:run-failed', {
          detail: { runId, error: err.message },
        }));
      });
  }

  // Refresh-during-run recovery: re-attach to a still-alive run.
  //
  // We ONLY auto-navigate to the Simulation screen when the URL itself
  // carries `?run=<id>` — i.e. the user refreshed a Simulation/live URL and
  // clearly expects to land back on the live view. When the URL is clean
  // (e.g. the user deliberately opened `localhost:5173` to reach the home
  // page), we still reconnect to any localStorage active-run SILENTLY in the
  // background (so completion/report events still fire) but do NOT drag the
  // user off the page they asked for.
  (async () => {
    try {
      let urlRunId = null;
      try { urlRunId = new URL(window.location.href).searchParams.get('run'); } catch {}

      if (urlRunId) {
        // URL says "I'm on a run" — reconnect and jump to the live view,
        // keeping the ?run= that's already there.
        await reattachToRun(urlRunId);
        if (currentScreen !== 3 && currentScreen !== 4) {
          goToScreen(3, { replaceHistory: true, run: urlRunId });
        }
        return;
      }

      // No ?run= on the URL — reconnect to a background run without
      // hijacking navigation. reattachToRun defaults navigateToSim:false,
      // so the user stays wherever they landed (home / dashboard / etc.).
      const { getActiveRun } = await import('./lib/participation_state.js');
      const active = getActiveRun();
      const bgRunId = active && active.runId;
      if (bgRunId) {
        // silent: reconnect for completion events, but don't navigate AND
        // don't stamp ?run= onto the clean url the user asked for.
        await reattachToRun(bgRunId, { silent: true });
      }
    } catch (e) {
      console.warn('[main] reattach probe failed:', e);
    }
  })();

  // Dashboard "View progress" click on a running card fires this so we
  // re-enter the live polling path instead of trying to load the project
  // as a finished one (which 404s and falls through to "No simulation
  // running" empty-state).
  window.addEventListener('loka:reattach-run', (e) => {
    const runId = e && e.detail && e.detail.runId;
    if (!runId) return;
    reattachToRun(runId, { navigateToSim: true })
      .catch(err => console.warn('[main] manual reattach failed:', err));
  });

  navbar.style.transform = 'translateY(-100%)';
  navbar.style.transition = 'transform 0.3s ease';
  app.appendChild(navbar);
  new Set(screens).forEach(screen => { if (screen) app.appendChild(screen); });

  // Initial routing — start at the original marketing Landing page (index 0)
  // on bare `/`. Clicking "Start Simulation" routes to #studio (index 9,
  // Loka World 2.0). Share links and deep links override above.
  if (!shareActive) {
    landing.classList.add('active');
    currentScreen = 0;
  }
}

// Legacy completion-email links.
//
// Emails sent before the share token went into them link to
// '#studio?project=<id>', which requires a sign-in that cannot complete
// inside a mail client's in-app browser: the PKCE verifier lives in
// sessionStorage and does not survive the hand-off to the system browser.
// Those messages are already delivered and cannot be edited.
//
// So when such a link opens with no session and no share token, ask the
// backend whether that project is flagged `legacy_public`. If it is, reload
// through the ORDINARY share entry (?share=<token>) rather than adopting the
// token in place — legacy links then get exactly the path shared links
// already take in production, instead of a second, less-travelled one.
//
// No loop is possible: the reload lands with ?share= in the URL, and this
// probe only runs when that is absent.
function _legacyLinkProject() {
  try {
    const hash = window.location.hash || '';
    if (!hash.startsWith('#studio')) return null;
    if ((window.location.search || '').includes('share=')) return null;
    if (isLoggedIn()) return null;
    return _urlProjectId();
  } catch { return null; }
}

const _legacyPid = _legacyLinkProject();
if (!_legacyPid) {
  init();
} else {
  // init() is deferred only until this resolves, and a timeout guarantees it
  // runs regardless — a slow or dead backend must not leave a blank page.
  let _booted = false;
  const _boot = () => { if (!_booted) { _booted = true; init(); } };
  setTimeout(_boot, 2500);
  // Same base resolution api.js uses: VITE_API_URL points at the backend
  // when it is not same-origin, and a bare relative path would 404 there.
  const _apiBase = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');
  fetch(`${_apiBase}/api/project/${encodeURIComponent(_legacyPid)}/legacy-token`)
    .then((r) => (r.ok ? r.json() : null))
    .then((j) => {
      const tok = j && j.success && j.data && j.data.token;
      if (tok && !_booted) {
        window.location.replace(
          `${window.location.pathname}?share=${encodeURIComponent(tok)}${window.location.hash}`);
        return;
      }
      _boot();
    })
    .catch(_boot);
}

// If we returned from a Google / X OAuth redirect, finish the handshake.
// No-op on a normal boot (returns null when the URL has no oauth code).
completeOAuthRedirect()
  .then((user) => {
    if (!user) return;
    // The OAuth round-trip drops the URL hash (providers only keep path+query),
    // so we land on bare `/` even when login was started from #studio. Read the
    // origin we stashed before redirecting and route there explicitly. When it
    // was Studio, go to Studio (screen 9); otherwise notifyLoggedIn's auth-
    // changed handler sends the user to the dashboard as before.
    let origin = '';
    try { origin = sessionStorage.getItem('loka:login-origin') || ''; } catch (_) {}
    notifyLoggedIn(user);   // fires loka:auth-changed (which consumes login-origin)
    if (origin.startsWith('#studio')) {
      // Restore the WHOLE stashed hash, not a bare '#studio'.
      //
      // The emailed deep link is '#studio?project=<id>'. Writing back only the
      // base dropped the project id, so Studio opened with nothing loaded —
      // which is what "logged in on my phone but there is no report" was. It
      // never reproduced on desktop because a desktop session was already
      // signed in: no OAuth round-trip, so the hash was never lost at all. An
      // incognito window on the same machine reproduces it.
      //
      // studioProjectId() re-reads the hash live, so replaceState is enough
      // while skipHistory keeps goToScreen from rewriting the URL. `project`
      // is passed anyway: _buildScreenUrl rebuilds the URL from opts and does
      // NOT inherit the hash, so the day skipHistory goes away this would
      // silently start dropping the id again.
      const pid = (origin.match(/project=([^&]+)/) || [])[1];
      try { history.replaceState({ screen: 9 }, '', origin); } catch (_) {}
      goToScreen(9, {
        skipHistory: true,
        project: pid ? decodeURIComponent(pid) : undefined,
      });
    }
  })
  .catch((err) => {
    console.warn('OAuth sign-in did not complete:', err);
    openLoginModal();
  });
