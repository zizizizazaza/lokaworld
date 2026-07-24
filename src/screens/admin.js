// Admin console — read-only analytics dashboard.
//
// Visual language is a faithful reproduction of the Datta Able admin
// template (dark slate sidebar, azure #04a9f5 accent, white cards with
// soft shadow, neutral sans) — a deliberately self-contained "console
// skin", so main.js hides the flow-nav on this screen.
//
// The sidebar switches between four real sections (Dashboard / Users /
// Runs / Reports), each rendered from GET /api/admin/stats. Everything
// is read-only aggregate data — nothing here mutates state.
//
// Layout note: every card fills its grid row (flex), and chart bodies
// flex-grow so the chart fills the card — that's what keeps paired
// cards the same height and avoids the empty gaps a fixed-height chart
// leaves under a taller neighbour.

import * as echarts from 'echarts/core';
import { LineChart, PieChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, TitleComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

import { authFetchJson } from '../lib/api.js';

echarts.use([LineChart, PieChart, GridComponent, TooltipComponent, TitleComponent, CanvasRenderer]);

const PRIMARY = '#04a9f5';

export function createAdminDashboard({ onExit } = {}) {
  const el = document.createElement('div');
  el.className = 'screen';
  el.id = 'screen-admin';

  // ── icon set (inline SVG — the template's icon fonts aren't available) ──
  const ICON = {
    grid: '<rect x="3" y="3" width="7" height="9"></rect><rect x="14" y="3" width="7" height="5"></rect><rect x="14" y="12" width="7" height="9"></rect><rect x="3" y="16" width="7" height="5"></rect>',
    users: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path>',
    runs: '<polygon points="5 3 19 12 5 21 5 3"></polygon>',
    reports: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="8" y1="13" x2="16" y2="13"></line><line x1="8" y1="17" x2="16" y2="17"></line>',
    exit: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path><polyline points="16 17 21 12 16 7"></polyline><line x1="21" y1="12" x2="9" y2="12"></line>',
    share: '<circle cx="18" cy="5" r="3"></circle><circle cx="6" cy="12" r="3"></circle><circle cx="18" cy="19" r="3"></circle><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"></line><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"></line>',
  };
  const navBtn = (section, icon, label) =>
    `<button type="button" class="adm-nav" data-section="${section}">
       <svg viewBox="0 0 24 24" fill="none" stroke-width="1.8">${icon}</svg><span>${label}</span>
     </button>`;

  // ── KPI card + chart/table card builders (keep markup DRY) ──
  const kpiCard = (title, base, grad) =>
    `<div class="adm-c3"><div class="adm-card">
       <div class="adm-card-h no-border"><h5>${title}</h5></div>
       <div class="adm-card-b">
         <div class="adm-kpi-top">
           <div class="adm-kpi-num tnum" id="${base}">—</div>
           <p class="adm-kpi-pct" id="${base}-pct"></p>
         </div>
         <div class="adm-track"><div class="adm-fill ${grad}" id="${base}-bar" style="width:0"></div></div>
       </div>
     </div></div>`;

  const chartCard = (span, title, sub, chartId, extraClass = '') =>
    `<div class="adm-c${span}"><div class="adm-card">
       <div class="adm-card-h"><h5>${title}</h5>${sub ? `<span class="adm-sub">${sub}</span>` : ''}</div>
       <div class="adm-card-b chart"><div id="${chartId}" class="adm-chart ${extraClass}"></div></div>
     </div></div>`;

  const tableCard = (span, title, sub, bodyId) =>
    `<div class="adm-c${span}"><div class="adm-card">
       <div class="adm-card-h"><h5>${title}</h5>${sub ? `<span class="adm-sub">${sub}</span>` : ''}</div>
       <div class="adm-card-b" style="padding:8px 25px">
         <div style="overflow-x:auto"><table class="adm-tbl"><tbody id="${bodyId}"></tbody></table></div>
       </div>
     </div></div>`;

  el.innerHTML = `
    <!-- ══════════ Token gate ══════════ -->
    <div class="adm-gate" id="adm-gate">
      <div class="adm-gate-card">
        <div class="adm-gate-mark">
          <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
        </div>
        <h1>Admin access</h1>
        <p>This area is restricted. Enter the admin token to continue.</p>
        <form id="adm-gate-form" autocomplete="off">
          <input type="password" id="adm-gate-input" placeholder="Admin token" autocomplete="off" spellcheck="false" />
          <button type="submit">Enter console</button>
        </form>
        <div class="adm-gate-err" id="adm-gate-err"></div>
        <button type="button" class="adm-gate-back" id="adm-gate-back">&larr; Back to app</button>
      </div>
    </div>

    <div class="adm" style="display:none">
      <!-- ══════════ Sidebar ══════════ -->
      <nav class="adm-sidebar">
        <div class="adm-mheader">
          <button type="button" class="adm-brand" id="adm-brand" title="Back to app">
            <span class="adm-brand-mark">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="3 17 9 11 13 15 21 6"></polyline><polyline points="15 6 21 6 21 12"></polyline>
              </svg>
            </span>
            <span class="adm-brand-txt">Loka <small>Admin</small></span>
          </button>
        </div>

        <div class="adm-cap">Overview</div>
        ${navBtn('dashboard', ICON.grid, 'Dashboard')}
        <div class="adm-cap">Analytics</div>
        ${navBtn('users', ICON.users, 'Users')}
        ${navBtn('runs', ICON.runs, 'Runs')}
        ${navBtn('reports', ICON.reports, 'Reports')}
        <div class="adm-cap">Account</div>
        <button type="button" class="adm-nav" id="adm-exit">
          <svg viewBox="0 0 24 24" fill="none" stroke-width="1.8">${ICON.exit}</svg><span>Back to app</span>
        </button>
      </nav>

      <!-- ══════════ Main ══════════ -->
      <div class="adm-main">
        <header class="adm-header">
          <span class="adm-hlink" title="Menu" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="3" y1="6" x2="21" y2="6"></line><line x1="3" y1="12" x2="21" y2="12"></line><line x1="3" y1="18" x2="21" y2="18"></line></svg>
          </span>
          <span class="adm-updated" id="adm-updated"></span>
          <div class="adm-hright">
            <button type="button" class="adm-hlink" id="adm-refresh" title="Refresh">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"></polyline><polyline points="1 20 1 14 7 14"></polyline><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"></path></svg>
            </button>
            <span class="adm-avatar" id="adm-avatar">A</span>
          </div>
        </header>

        <div class="adm-content">
          <div class="adm-pagehead">
            <div>
              <h2 id="adm-h2">Dashboard</h2>
              <div class="adm-crumb">
                <a href="#admin">Admin</a>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="9 18 15 12 9 6"></polyline></svg>
                <span id="adm-crumb-last">Overview</span>
              </div>
            </div>
          </div>

          <div id="adm-error" class="adm-error" style="display:none"></div>

          <!-- ══ Section · Dashboard ══ -->
          <section id="sec-dashboard" class="adm-grid">
            ${kpiCard('Total Users', 'k-users', 'grad-green')}
            ${kpiCard('Total Runs', 'k-runs', 'grad-blue')}
            ${kpiCard('Reports Generated', 'k-reports2', 'grad-blue')}
            ${kpiCard('Completion Rate', 'k-rate', 'grad-purple')}
            ${chartCard(8, 'Daily Runs', 'Last 30 days', 'ch-dash-runs')}
            <div class="adm-c4"><div class="adm-card adm-primary">
              <div class="adm-card-h no-border"><h5>Reports · monthly</h5></div>
              <div class="adm-card-b blue">
                <div class="adm-earn tnum" id="k-reports-hero">—</div>
                <span class="adm-cap-w">Total reports</span>
                <div id="ch-dash-reports" class="adm-chart sm"></div>
              </div>
            </div></div>
            <div class="adm-c4"><div class="adm-card">
              <div class="adm-card-h"><h5>Runs by Status</h5></div>
              <div class="adm-card-b status" id="dash-status"></div>
            </div></div>
            ${tableCard(8, 'Recent Runs', 'Newest first', 'dash-recent')}
          </section>

          <!-- ══ Section · Users ══ -->
          <section id="sec-users" class="adm-grid" style="display:none">
            ${kpiCard('Total Users', 'ku-total', 'grad-green')}
            ${kpiCard('New · 7 days', 'ku-7d', 'grad-blue')}
            ${kpiCard('New · 30 days', 'ku-30d', 'grad-blue')}
            ${kpiCard('Active · 7 days', 'ku-active', 'grad-purple')}
            ${chartCard(12, 'New Users', 'Last 30 days', 'ch-users-day')}
            ${tableCard(12, 'All Users', '<span id="users-count"></span>', 'users-recent')}
          </section>

          <!-- ══ Section · Runs ══ -->
          <section id="sec-runs" class="adm-grid" style="display:none">
            ${kpiCard('Total Runs', 'kr-total', 'grad-blue')}
            ${kpiCard('Completed', 'kr-done', 'grad-green')}
            ${kpiCard('Running', 'kr-run', 'grad-blue')}
            ${kpiCard('Failed / Cancelled', 'kr-fail', 'grad-red')}
            ${chartCard(8, 'Daily Runs', 'Last 30 days', 'ch-runs-day')}
            ${chartCard(4, 'Status Split', 'All time', 'ch-runs-donut')}
            ${tableCard(12, 'All Runs', '<span id="runs-count"></span>', 'runs-recent')}
          </section>

          <!-- ══ Section · Reports ══ -->
          <section id="sec-reports" class="adm-grid" style="display:none">
            ${kpiCard('Reports Generated', 'kp-total', 'grad-blue')}
            ${kpiCard('Shared Reports', 'kp-shared', 'grad-green')}
            ${kpiCard('Completion Rate', 'kp-rate', 'grad-purple')}
            ${kpiCard('Invites Available', 'kp-invites', 'grad-blue')}
            ${chartCard(12, 'Reports Generated', 'Last 6 months', 'ch-reports-month')}
            ${tableCard(12, 'All Reports', '<span id="reports-count"></span>', 'reports-recent')}
          </section>
        </div>
      </div>
    </div>

    <style>
      /* tokens — verbatim from Datta Able tailwind.css */
      #screen-admin {
        --primary:#04a9f5; --primary-400:#26b8fb; --primary-600:#0383be;
        --sb-bg:#3f4d67; --sb-tx:#a9b7d0; --sb-cap:#7e8ba8;
        --bg:#f4f7fa; --card:#fff; --bd:#f1f1f1;
        --head:#1d2630; --muted:#5b6b79; --muted2:#8996a3;
        --ok:#2ed8b6; --danger:#f44236; --sbw:264px; --hh:74px;
      }
      #screen-admin { padding:0; }
      #screen-admin * { box-sizing:border-box; }

      /* token gate */
      #screen-admin .adm-gate { display:none; min-height:100vh; align-items:center; justify-content:center; background:var(--bg); font-family:'Roboto','Segoe UI',system-ui,-apple-system,sans-serif; padding:24px; }
      #screen-admin .adm-gate-card { width:100%; max-width:380px; background:#fff; border-radius:12px; box-shadow:0 10px 40px rgba(63,77,103,0.12); padding:38px 34px; text-align:center; }
      #screen-admin .adm-gate-mark { width:56px; height:56px; margin:0 auto 20px; border-radius:14px; display:grid; place-items:center; background:linear-gradient(135deg,#3f4d67,#2b3547); box-shadow:0 8px 20px rgba(63,77,103,0.3); }
      #screen-admin .adm-gate-card h1 { font-size:20px; font-weight:600; color:var(--head); margin:0 0 6px; }
      #screen-admin .adm-gate-card p { font-size:13px; color:var(--muted); margin:0 0 22px; line-height:1.5; }
      #screen-admin #adm-gate-form { display:flex; flex-direction:column; gap:10px; }
      #screen-admin #adm-gate-input { padding:12px 14px; border:1px solid #dbe2e8; border-radius:8px; font-size:14px; font-family:inherit; color:var(--head); outline:none; transition:border-color .15s, box-shadow .15s; }
      #screen-admin #adm-gate-input:focus { border-color:var(--primary); box-shadow:0 0 0 3px rgba(4,169,245,0.12); }
      #screen-admin #adm-gate-form button { padding:12px 14px; background:var(--primary); color:#fff; border:none; border-radius:8px; font-size:14px; font-weight:500; cursor:pointer; font-family:inherit; transition:background .15s; }
      #screen-admin #adm-gate-form button:hover { background:var(--primary-600); }
      #screen-admin #adm-gate-form button:disabled { opacity:0.6; cursor:progress; }
      #screen-admin .adm-gate-err { min-height:18px; margin-top:12px; font-size:12.5px; color:var(--danger); }
      #screen-admin .adm-gate-back { margin-top:16px; background:none; border:none; color:var(--muted2); font-size:12.5px; cursor:pointer; font-family:inherit; }
      #screen-admin .adm-gate-back:hover { color:var(--head); }
      #screen-admin .adm {
        display:flex; min-height:100vh; background:var(--bg);
        font-family:'Roboto','Segoe UI',system-ui,-apple-system,sans-serif;
        color:var(--muted); font-size:14px; line-height:1.5; -webkit-font-smoothing:antialiased;
      }
      #screen-admin h2, #screen-admin h3, #screen-admin h5, #screen-admin h6 { color:var(--head); margin:0; font-weight:500; }
      #screen-admin h3 { font-weight:300; }
      #screen-admin p { margin:0; }
      #screen-admin a { text-decoration:none; color:inherit; }
      #screen-admin .tnum { font-variant-numeric:tabular-nums; }

      /* sidebar */
      #screen-admin .adm-sidebar {
        position:sticky; top:0; align-self:flex-start;
        width:var(--sbw); flex:0 0 var(--sbw); height:100vh; overflow-y:auto;
        background:var(--sb-bg); color:var(--sb-tx);
        box-shadow:1px 0 20px 0 rgba(63,77,103,0.55); z-index:2;
      }
      #screen-admin .adm-sidebar::-webkit-scrollbar { width:6px; }
      #screen-admin .adm-sidebar::-webkit-scrollbar-thumb { background:rgba(255,255,255,0.12); border-radius:3px; }
      #screen-admin .adm-mheader { display:flex; align-items:center; height:var(--hh); padding:0 24px; }
      #screen-admin .adm-brand { display:flex; align-items:center; gap:12px; background:none; border:none; cursor:pointer; padding:0; }
      #screen-admin .adm-brand-mark { width:40px; height:40px; border-radius:10px; display:grid; place-items:center; background:linear-gradient(135deg,#2ed8b6,#1dc4e9); box-shadow:0 6px 14px rgba(29,196,233,0.35); }
      #screen-admin .adm-brand-txt { font-size:20px; font-weight:600; color:#fff; }
      #screen-admin .adm-brand-txt small { font-weight:400; color:var(--sb-tx); font-size:20px; }
      #screen-admin .adm-cap { padding:20px 24px 8px; font-size:11px; font-weight:600; letter-spacing:0.06em; text-transform:uppercase; color:var(--sb-cap); }
      #screen-admin .adm-nav {
        display:flex; align-items:center; gap:14px; width:100%;
        padding:11px 24px; color:var(--sb-tx); font-size:14px; text-align:left;
        border-left:3px solid transparent; border-top:0; border-right:0; border-bottom:0; background:none;
        font-family:inherit; cursor:pointer; transition:color .15s, background .15s;
      }
      #screen-admin .adm-nav svg { width:18px; height:18px; flex:0 0 18px; stroke:currentColor; }
      #screen-admin .adm-nav:hover { color:#fff; }
      #screen-admin .adm-nav.active { color:#fff; background:rgba(255,255,255,0.06); border-left-color:var(--primary); }
      #screen-admin .adm-nav.active svg { color:var(--primary); }

      /* main + header */
      #screen-admin .adm-main { flex:1; min-width:0; display:flex; flex-direction:column; }
      #screen-admin .adm-header { position:sticky; top:0; z-index:1; height:var(--hh); display:flex; align-items:center; padding:0 25px; background:var(--bg); }
      #screen-admin .adm-hlink { width:42px; height:42px; border-radius:50%; display:grid; place-items:center; color:var(--muted); cursor:pointer; background:none; border:none; transition:background .15s, color .15s; }
      #screen-admin .adm-hlink:hover { background:#e9eef3; color:var(--head); }
      #screen-admin .adm-hlink svg { width:20px; height:20px; }
      #screen-admin .adm-updated { margin-left:6px; font-size:12px; color:var(--muted2); }
      #screen-admin .adm-hright { margin-left:auto; display:flex; align-items:center; gap:6px; }
      #screen-admin .adm-avatar { width:38px; height:38px; border-radius:50%; display:grid; place-items:center; background:linear-gradient(135deg,var(--primary),var(--primary-600)); color:#fff; font-weight:600; font-size:14px; }

      /* content */
      #screen-admin .adm-content { padding:25px; max-width:1600px; }
      #screen-admin .adm-pagehead { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px; margin-bottom:24px; }
      #screen-admin .adm-pagehead h2 { font-size:22px; }
      #screen-admin .adm-crumb { display:flex; align-items:center; gap:8px; font-size:13px; color:var(--muted2); }
      #screen-admin .adm-crumb a { color:var(--primary); }
      #screen-admin .adm-crumb svg { width:14px; height:14px; opacity:0.6; }
      #screen-admin .adm-error { margin-bottom:20px; padding:14px 18px; border-radius:8px; background:#fdecea; border:1px solid #f7c6c1; color:#b71c1c; font-size:13px; }

      /* grid — every card fills its row so paired cards stay equal height */
      #screen-admin .adm-grid { display:grid; grid-template-columns:repeat(12,1fr); gap:24px; align-items:stretch; }
      #screen-admin .adm-grid > div { display:flex; min-width:0; }
      #screen-admin .adm-grid > div > .adm-card { flex:1 1 auto; width:100%; }
      #screen-admin .adm-c3 { grid-column:span 3; }
      #screen-admin .adm-c4 { grid-column:span 4; }
      #screen-admin .adm-c8 { grid-column:span 8; }
      #screen-admin .adm-c12 { grid-column:span 12; }
      @media (max-width:1200px){ #screen-admin .adm-c3{grid-column:span 6;} }
      @media (max-width:1100px){ #screen-admin .adm-c4{grid-column:span 6;} #screen-admin .adm-c8{grid-column:span 12;} }
      @media (max-width:720px){ #screen-admin .adm-c3, #screen-admin .adm-c4, #screen-admin .adm-c8{grid-column:span 12;} }

      /* card */
      #screen-admin .adm-card { background:var(--card); border-radius:8px; box-shadow:0 1px 20px 0 rgba(63,77,103,0.06); display:flex; flex-direction:column; }
      #screen-admin .adm-card-h { padding:20px 25px; border-bottom:1px solid var(--bd); display:flex; align-items:center; justify-content:space-between; gap:12px; flex:0 0 auto; }
      #screen-admin .adm-card-h h5 { font-size:16px; }
      #screen-admin .adm-card-h.no-border { border-bottom:0; padding-bottom:0; }
      #screen-admin .adm-sub { font-size:12px; color:var(--muted2); font-weight:400; }
      #screen-admin .adm-card-b { padding:25px; flex:1 1 auto; }
      #screen-admin .adm-card-b.chart, #screen-admin .adm-card-b.blue { display:flex; flex-direction:column; }
      #screen-admin .adm-card-b.status { display:flex; flex-direction:column; justify-content:space-evenly; gap:14px; }
      #screen-admin .adm-chart { flex:1 1 auto; width:100%; min-height:260px; }
      #screen-admin .adm-chart.sm { min-height:150px; }

      /* KPI */
      #screen-admin .adm-kpi-top { display:flex; align-items:center; justify-content:space-between; gap:12px; }
      #screen-admin .adm-kpi-num { display:flex; align-items:center; font-size:30px; font-weight:300; color:var(--head); }
      #screen-admin .adm-kpi-num svg { width:26px; height:26px; margin-right:6px; }
      #screen-admin .adm-kpi-pct { font-size:13px; color:var(--muted2); }
      #screen-admin .up { color:var(--ok); }
      #screen-admin .down { color:var(--danger); }
      #screen-admin .adm-track { margin-top:24px; height:7px; width:100%; background:var(--bg); border-radius:8px; overflow:hidden; }
      #screen-admin .adm-fill { height:100%; border-radius:8px; box-shadow:0 8px 16px -4px rgba(0,0,0,0.28); transition:width .6s cubic-bezier(0.16,1,0.3,1); }
      #screen-admin .grad-green { background:linear-gradient(to right,#0acf97,#2ed8b6); }
      #screen-admin .grad-purple { background:linear-gradient(to right,#7f8fd6,#a389d4); }
      #screen-admin .grad-blue { background:linear-gradient(to right,var(--primary),var(--primary-400)); }
      #screen-admin .grad-red { background:linear-gradient(to right,#f44236,#ff7a6e); }

      /* blue panel */
      #screen-admin .adm-primary { background:var(--primary); }
      #screen-admin .adm-primary h5, #screen-admin .adm-primary .adm-earn, #screen-admin .adm-primary .adm-cap-w { color:#fff; }
      #screen-admin .adm-earn { font-size:30px; font-weight:300; display:flex; align-items:center; gap:8px; margin-bottom:6px; flex:0 0 auto; }
      #screen-admin .adm-cap-w { display:block; text-transform:uppercase; font-size:12px; letter-spacing:0.05em; opacity:0.92; flex:0 0 auto; margin-bottom:8px; }

      /* status bars */
      #screen-admin .adm-srow { }
      #screen-admin .adm-slab { display:flex; align-items:center; justify-content:space-between; margin-bottom:8px; }
      #screen-admin .adm-sname { display:flex; align-items:center; gap:8px; color:var(--head); font-weight:500; }
      #screen-admin .adm-sval { color:var(--head); font-weight:500; }
      #screen-admin .adm-dot { width:9px; height:9px; border-radius:50%; display:inline-block; }

      /* table */
      #screen-admin .adm-tbl { width:100%; border-collapse:collapse; }
      #screen-admin .adm-tbl td { padding:15px 12px; border-top:1px solid var(--bd); vertical-align:middle; }
      #screen-admin .adm-tbl tr:first-child td { border-top:0; }
      #screen-admin .adm-tbl tr:hover td { background:#fafbfc; }
      #screen-admin .adm-av { width:40px; height:40px; border-radius:50%; display:grid; place-items:center; color:#fff; font-weight:600; font-size:15px; }
      #screen-admin .adm-tbl h6 { font-size:14px; margin-bottom:3px; }
      #screen-admin .adm-msg { color:var(--muted2); font-size:13px; max-width:420px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      #screen-admin .adm-msg.mono { font-family:ui-monospace,'JetBrains Mono',monospace; font-size:12px; }
      #screen-admin .adm-tbl tr[data-run-id] { cursor:pointer; }
      #screen-admin .adm-method { display:inline-block; font-size:10px; font-weight:600; padding:1px 7px; border-radius:10px; margin-left:6px; vertical-align:middle; letter-spacing:0.02em; }
      #screen-admin .adm-method--google { background:rgba(234,67,53,0.12); color:#c5372c; }
      #screen-admin .adm-method--twitter { background:rgba(29,155,240,0.14); color:#1483c2; }
      #screen-admin .adm-method--email { background:rgba(137,150,163,0.16); color:#5b6b79; }
      #screen-admin .adm-time { color:var(--muted2); font-size:13px; white-space:nowrap; }
      #screen-admin .adm-count { color:var(--head); font-weight:500; font-size:14px; white-space:nowrap; }
      #screen-admin .adm-badge { display:inline-flex; align-items:center; gap:6px; font-size:12px; font-weight:500; padding:5px 11px; border-radius:4px; color:#fff; }
      #screen-admin .b-green { background:var(--ok); }
      #screen-admin .b-blue { background:var(--primary); }
      #screen-admin .b-red { background:var(--danger); }
      #screen-admin .adm-empty { padding:34px 12px; text-align:center; color:var(--muted2); font-size:13px; }

      #screen-admin svg { display:block; }
    </style>
  `;

  // ── refs / state ──
  const $ = (sel) => el.querySelector(sel);
  const errEl = $('#adm-error');
  const gateEl = $('#adm-gate');
  const admEl = el.querySelector('.adm');
  const charts = {};        // id -> echarts instance (lazy)
  let _data = null;
  let currentSection = 'dashboard';
  let pollTimer = null;

  // Admin token gate. The secret lives in the backend .env (ADMIN_TOKEN);
  // here we just hold whatever the user typed at the gate and send it as
  // X-Admin-Token on every admin request. Kept in sessionStorage so it
  // survives in-tab navigation but clears when the tab closes.
  const ADMIN_TOKEN_KEY = 'loka:admin-token';
  let _adminToken = '';
  try { _adminToken = sessionStorage.getItem(ADMIN_TOKEN_KEY) || ''; } catch { _adminToken = ''; }
  const _adminHeaders = () => ({ 'X-Admin-Token': _adminToken });

  const SECTION_META = {
    dashboard: { title: 'Dashboard', crumb: 'Overview' },
    users: { title: 'Users', crumb: 'Users' },
    runs: { title: 'Runs', crumb: 'Runs' },
    reports: { title: 'Reports', crumb: 'Reports' },
  };
  const SECTION_CHARTS = {
    dashboard: ['ch-dash-runs', 'ch-dash-reports'],
    users: ['ch-users-day'],
    runs: ['ch-runs-day', 'ch-runs-donut'],
    reports: ['ch-reports-month'],
  };

  // ── helpers ──
  const _num = (n) => Number(n || 0).toLocaleString('en-US');
  const _esc = (s) => String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

  function _relative(iso) {
    if (!iso) return '—';
    try {
      let s = String(iso);
      if (!(/Z$/i.test(s) || /[+\-]\d{2}:?\d{2}$/.test(s))) s += 'Z';
      const dt = Math.max(0, (Date.now() - new Date(s).getTime()) / 1000);
      if (dt < 60) return `${Math.round(dt)}s ago`;
      if (dt < 3600) return `${Math.round(dt / 60)}m ago`;
      if (dt < 86400) return `${Math.round(dt / 3600)}h ago`;
      return new Date(s).toLocaleDateString();
    } catch { return '—'; }
  }
  function _initials(str) {
    const t = String(str || '').trim();
    if (!t) return '—';
    const clean = t.includes('@') ? t.split('@')[0] : t;
    const parts = clean.split(/[\s._-]+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return clean.slice(0, 2).toUpperCase();
  }
  const _avPalette = ['#04a9f5', '#2ed8b6', '#a389d4', '#0383be', '#7f8fd6', '#f4c22b'];
  function _avColor(seed) {
    let h = 0;
    for (const ch of String(seed || '')) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
    return _avPalette[h % _avPalette.length];
  }
  const _arrowUp = `<svg class="up" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="19" x2="12" y2="5"></line><polyline points="5 12 12 5 19 12"></polyline></svg>`;
  const _arrowDown = `<svg class="down" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><polyline points="19 12 12 19 5 12"></polyline></svg>`;
  const _arrowUpWhite = `<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" style="width:22px;height:22px"><line x1="12" y1="19" x2="12" y2="5"></line><polyline points="5 12 12 5 19 12"></polyline></svg>`;

  function _kpi(base, numHtml, subHtml, subClass, barPct) {
    const n = $('#' + base); if (n) n.innerHTML = numHtml;
    const p = $('#' + base + '-pct'); if (p) { p.innerHTML = subHtml || ''; p.className = 'adm-kpi-pct ' + (subClass || ''); }
    const b = $('#' + base + '-bar'); if (b) b.style.width = Math.max(0, Math.min(100, Math.round(barPct || 0))) + '%';
  }

  function _statusBadge(s) {
    if (s === 'completed') return '<span class="adm-badge b-green">Completed</span>';
    if (s === 'running') return '<span class="adm-badge b-blue">Running</span>';
    if (s === 'cancelled') return '<span class="adm-badge b-red">Cancelled</span>';
    return '<span class="adm-badge b-red">Failed</span>';
  }
  const _statusDot = (s) => (s === 'completed' ? '#2ed8b6' : s === 'running' ? '#04a9f5' : '#f44236');
  function _methodChip(m) {
    if (m === 'google') return '<span class="adm-method adm-method--google">Google</span>';
    if (m === 'twitter') return '<span class="adm-method adm-method--twitter">X</span>';
    if (m === 'email') return '<span class="adm-method adm-method--email">Email</span>';
    return '';
  }
  const _methodLabel = (m) => (m === 'google' ? 'Google' : m === 'twitter' ? 'X / Twitter' : m === 'email' ? 'Email' : '—');

  function _runRow(r) {
    const seed = r.email || r.user_label || r.id || r.title;
    return `<tr data-run-id="${_esc(r.id)}">
      <td style="width:56px"><span class="adm-av" style="background:${_avColor(seed)}">${_esc(_initials(r.title))}</span></td>
      <td><h6>${_esc(r.title)}</h6><p class="adm-msg">${_esc(r.user_label || 'anonymous')}${_methodChip(r.login_method)}</p></td>
      <td><span class="adm-time"><span class="adm-dot" style="background:${_statusDot(r.status)};margin-right:8px"></span>${_esc(_relative(r.created_at))}</span></td>
      <td style="text-align:right">${_statusBadge(r.status)}</td>
    </tr>`;
  }
  function _reportRow(r) {
    const seed = r.email || r.id || r.title;
    // Every completed report is shareable from the console (a link is minted
    // on demand when the row is opened), so the affordance is uniform.
    return `<tr data-run-id="${_esc(r.id)}">
      <td style="width:56px"><span class="adm-av" style="background:${_avColor(seed)}">${_esc(_initials(r.title))}</span></td>
      <td><h6>${_esc(r.title)}</h6><p class="adm-msg mono">${_esc(r.id)}</p></td>
      <td><span class="adm-time">${_esc(_relative(r.finished_at || r.created_at))}</span></td>
      <td style="text-align:right"><span class="adm-badge b-blue">Share link</span></td>
    </tr>`;
  }
  function _userRow(u) {
    const label = u.user_label || u.email || u.id || 'anonymous';
    return `<tr>
      <td style="width:56px"><span class="adm-av" style="background:${_avColor(u.email || label)}">${_esc(_initials(label))}</span></td>
      <td><h6>${_esc(label)}${_methodChip(u.login_method)}</h6><p class="adm-msg">joined ${_esc(_relative(u.created_at))}</p></td>
      <td><span class="adm-count tnum">${_num(u.run_count)}</span> <span class="adm-time">runs</span></td>
      <td style="text-align:right"><span class="adm-time">active ${_esc(_relative(u.last_login_at))}</span></td>
    </tr>`;
  }
  function _fillTable(id, rows, emptyMsg) {
    const tb = $('#' + id);
    if (!tb) return;
    tb.innerHTML = rows.length ? rows.join('') : `<tr><td colspan="4" class="adm-empty">${emptyMsg}</td></tr>`;
  }

  // ── copy-to-clipboard (with execCommand fallback for insecure origins) ──
  function _copy(text, btn) {
    const flash = () => {
      if (!btn) return;
      const prev = btn.textContent;
      btn.textContent = 'Copied';
      setTimeout(() => { btn.textContent = prev; }, 1400);
    };
    const fallback = () => {
      try {
        const ta = document.createElement('textarea');
        ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select();
        document.execCommand('copy'); document.body.removeChild(ta); flash();
      } catch { /* give up quietly */ }
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(flash).catch(fallback);
      } else fallback();
    } catch { fallback(); }
  }

  // Mint-or-return a share token for a completed report (admin can share any
  // report). Caches the token back onto the row object so re-opening is instant.
  async function _ensureShare(r) {
    if (r.share_token) return r.share_token;
    const body = await authFetchJson(`/api/admin/share/${encodeURIComponent(r.id)}`, { method: 'POST', headers: _adminHeaders() });
    const tok = body && body.data && body.data.token;
    if (tok) { r.share_token = tok; r.shared = true; }
    return tok;
  }

  // ── run/report detail modal — opened by clicking a table row ──
  //   running   → who is running it + when it started
  //   failed    → the failure reason (human summary + raw payload)
  //   completed → report id + copyable share link (if shared)
  function _showRunModal(r) {
    const existing = document.getElementById('adm-run-modal');
    if (existing) existing.remove();

    const status = r.status || 'unknown';
    const isRunning = status === 'running';
    const isFailed = status === 'failed' || status === 'cancelled';
    const isCompleted = status === 'completed';
    const owner = r.user_label || 'anonymous';
    const shareUrl = r.share_token
      ? `${window.location.origin}/?share=${encodeURIComponent(r.share_token)}#studio?project=${encodeURIComponent(r.id)}`
      : '';

    // The error field is often a stringified Python dict — pull a human line.
    let human = '';
    if (r.error) {
      let parsed = null;
      try { parsed = JSON.parse(r.error); }
      catch { try { parsed = JSON.parse(String(r.error).replace(/'/g, '"')); } catch { parsed = null; } }
      human = parsed ? (parsed.error || parsed.message || parsed.reason || '') : '';
    }

    let section = '';
    if (isRunning) {
      section = `<div style="padding:14px 16px; background:rgba(4,169,245,0.07); border:1px solid rgba(4,169,245,0.25); border-radius:8px; color:#0383be; font-size:13px; display:flex; align-items:center; gap:10px; margin-bottom:16px;">
        <span style="width:8px;height:8px;border-radius:50%;background:#04a9f5;box-shadow:0 0 0 4px rgba(4,169,245,0.18);flex:0 0 auto"></span>
        <span>In progress — <b style="font-weight:600">${_esc(owner)}</b> is running this now (started ${_esc(_relative(r.created_at))}).</span>
      </div>
      <button id="adm-cancel-run" ${r.run_id ? '' : 'disabled'} style="width:100%; padding:11px 14px; background:#fff; color:#f44236; border:1px solid #f44236; border-radius:8px; font-size:13px; font-weight:600; cursor:pointer; font-family:inherit; transition:background .15s,color .15s;">
        ${r.run_id ? 'Cancel this run' : 'No run id — cannot cancel'}
      </button>
      <div id="adm-cancel-note" style="margin-top:8px; font-size:11.5px; color:#8996a3;">Stops at the next safe checkpoint (usually under a minute); the user's run is freed immediately.</div>`;
    } else if (isFailed) {
      section = `${human ? `<div style="margin-bottom:12px; padding:12px 14px; background:rgba(244,66,54,0.06); border:1px solid rgba(244,66,54,0.2); border-radius:8px; color:#b71c1c; font-size:13px; line-height:1.55; font-family:ui-monospace,monospace;">${_esc(human)}</div>` : ''}
        <div style="font-size:11px; color:#8996a3; letter-spacing:0.08em; text-transform:uppercase; margin-bottom:6px;">Raw error payload</div>
        <pre style="margin:0; padding:14px; background:#1d2630; color:#e2e8f0; border-radius:8px; font-size:11.5px; line-height:1.55; font-family:ui-monospace,monospace; white-space:pre-wrap; word-break:break-word; max-height:320px; overflow-y:auto;">${_esc(r.error || '(no error payload)')}</pre>`;
    } else if (isCompleted) {
      section = `<div style="font-size:11px; color:#8996a3; letter-spacing:0.08em; text-transform:uppercase; margin-bottom:6px;">Share link</div>
        <div style="display:flex; gap:8px;">
          <input id="adm-share-url" readonly value="${_esc(shareUrl)}" placeholder="Generating link…" style="flex:1; min-width:0; padding:9px 11px; border:1px solid #e6ebf0; border-radius:8px; font-size:12px; font-family:ui-monospace,monospace; color:#1d2630; background:#f8fafc;">
          <button id="adm-copy-share" class="adm-modal-btn">Copy</button>
          <a id="adm-open-share" href="${_esc(shareUrl || '#')}" target="_blank" rel="noopener" class="adm-modal-btn" style="text-decoration:none;">Open ↗</a>
        </div>
        <div style="margin-top:8px; font-size:11.5px; color:#8996a3;">Anyone with this link can view the report read-only.</div>`;
    }

    const overlay = document.createElement('div');
    overlay.id = 'adm-run-modal';
    overlay.innerHTML = `
      <style>
        #adm-run-modal { position:fixed; inset:0; z-index:10000; background:rgba(29,38,48,0.5); backdrop-filter:blur(4px); display:flex; align-items:center; justify-content:center; padding:24px; font-family:'Roboto','Segoe UI',system-ui,sans-serif; }
        #adm-run-modal .box { background:#fff; max-width:640px; width:100%; max-height:82vh; display:flex; flex-direction:column; border-radius:12px; box-shadow:0 24px 60px rgba(29,38,48,0.3); overflow:hidden; }
        #adm-run-modal .hd { padding:18px 22px; border-bottom:1px solid #f1f1f1; display:flex; align-items:flex-start; gap:12px; }
        #adm-run-modal h4 { margin:0 0 4px; font-size:16px; font-weight:500; color:#1d2630; line-height:1.4; }
        #adm-run-modal .sub { font-size:12px; color:#8996a3; font-family:ui-monospace,monospace; }
        #adm-run-modal .bd { padding:18px 22px; overflow-y:auto; }
        #adm-run-modal .meta { display:grid; grid-template-columns:1fr 1fr; gap:12px 18px; margin-bottom:18px; }
        #adm-run-modal .meta .k { font-size:11px; color:#8996a3; text-transform:uppercase; letter-spacing:0.06em; margin-bottom:3px; }
        #adm-run-modal .meta .v { font-size:13px; color:#1d2630; word-break:break-word; }
        #adm-run-modal .meta .v.mono { font-family:ui-monospace,monospace; font-size:12px; }
        #adm-run-modal .idrow { display:flex; align-items:center; gap:8px; }
        #adm-run-modal .adm-modal-btn { padding:9px 14px; border:1px solid #04a9f5; background:#04a9f5; color:#fff; border-radius:8px; font-size:12px; font-weight:500; cursor:pointer; font-family:inherit; white-space:nowrap; display:inline-flex; align-items:center; }
        #adm-run-modal .adm-modal-btn.ghost { background:#fff; color:#04a9f5; }
        #adm-run-modal .x { margin-left:auto; background:none; border:none; font-size:22px; color:#8996a3; cursor:pointer; line-height:1; padding:2px 6px; }
        #adm-run-modal .adm-badge { display:inline-flex; align-items:center; font-size:12px; font-weight:500; padding:5px 11px; border-radius:4px; color:#fff; height:fit-content; }
        #adm-run-modal .b-green { background:#2ed8b6; } #adm-run-modal .b-blue { background:#04a9f5; } #adm-run-modal .b-red { background:#f44236; }
      </style>
      <div class="box">
        <div class="hd">
          <div style="flex:1; min-width:0;">
            <h4>${_esc(r.title)}</h4>
            <span class="sub">${_esc(r.id)}</span>
          </div>
          ${_statusBadge(status)}
          <button class="x" id="adm-modal-x" aria-label="Close">&times;</button>
        </div>
        <div class="bd">
          <div class="meta">
            <div><div class="k">Owner</div><div class="v">${_esc(owner)}${_methodChip(r.login_method)}</div></div>
            <div><div class="k">Login method</div><div class="v">${_esc(_methodLabel(r.login_method))}</div></div>
            <div><div class="k">Status</div><div class="v">${_esc(status)}</div></div>
            <div><div class="k">Started</div><div class="v">${_esc(_relative(r.created_at))}</div></div>
            <div><div class="k">${isRunning ? 'State' : 'Finished'}</div><div class="v">${_esc(r.finished_at ? _relative(r.finished_at) : (isRunning ? 'running…' : '—'))}</div></div>
            <div style="grid-column:1 / -1;"><div class="k">Report ID</div><div class="idrow"><div class="v mono">${_esc(r.id)}</div><button class="adm-modal-btn ghost" id="adm-copy-id">Copy</button></div></div>
          </div>
          ${section}
        </div>
      </div>`;
    document.body.appendChild(overlay);

    const close = () => { overlay.remove(); document.removeEventListener('keydown', onKey); };
    const onKey = (e) => { if (e.key === 'Escape') close(); };
    overlay.querySelector('#adm-modal-x').addEventListener('click', close);
    overlay.addEventListener('click', (e) => { if (e.target === overlay) close(); });
    document.addEventListener('keydown', onKey);
    const idBtn = overlay.querySelector('#adm-copy-id');
    if (idBtn) idBtn.addEventListener('click', () => _copy(r.id, idBtn));

    // Share link: copy reads the live input value (which may be filled in
    // asynchronously by the on-demand mint below).
    const shInput = overlay.querySelector('#adm-share-url');
    const shBtn = overlay.querySelector('#adm-copy-share');
    const shOpen = overlay.querySelector('#adm-open-share');
    if (shBtn) shBtn.addEventListener('click', () => _copy(shInput ? shInput.value : shareUrl, shBtn));
    if (isCompleted && !r.share_token && shInput) {
      _ensureShare(r).then((tok) => {
        if (!tok) { shInput.placeholder = 'Could not create link'; return; }
        const url = `${window.location.origin}/?share=${encodeURIComponent(tok)}#studio?project=${encodeURIComponent(r.id)}`;
        shInput.value = url;
        if (shOpen) shOpen.href = url;
        const row = ((_data && _data.recent_runs) || []).find((x) => x.id === r.id);
        if (row) { row.share_token = tok; row.shared = true; }
      }).catch(() => { shInput.placeholder = 'Could not create link'; });
    }

    // Cancel a running run (admin override). Two-step confirm on the button
    // itself so a stray click can't kill someone's run.
    const cancelBtn = overlay.querySelector('#adm-cancel-run');
    if (cancelBtn && r.run_id) {
      let armed = false; let armTimer = null;
      const disarm = () => {
        armed = false;
        cancelBtn.textContent = 'Cancel this run';
        cancelBtn.style.background = '#fff'; cancelBtn.style.color = '#f44236';
      };
      cancelBtn.addEventListener('click', async () => {
        const note = overlay.querySelector('#adm-cancel-note');
        if (!armed) {
          armed = true;
          cancelBtn.textContent = 'Click again to confirm cancel';
          cancelBtn.style.background = '#f44236'; cancelBtn.style.color = '#fff';
          armTimer = setTimeout(disarm, 4000);
          return;
        }
        if (armTimer) clearTimeout(armTimer);
        cancelBtn.disabled = true;
        cancelBtn.textContent = 'Cancelling…';
        cancelBtn.style.background = '#f44236'; cancelBtn.style.color = '#fff';
        try {
          await authFetchJson(`/api/admin/runs/${encodeURIComponent(r.run_id)}/cancel`, { method: 'POST', headers: _adminHeaders() });
          if (note) { note.textContent = 'Cancelled — refreshing…'; note.style.color = '#2ed8b6'; }
          setTimeout(() => { close(); refresh(); }, 600);
        } catch (err) {
          cancelBtn.disabled = false;
          disarm();
          cancelBtn.textContent = 'Cancel failed — retry';
          if (note) { note.textContent = `Cancel failed: ${err.message || err}`; note.style.color = '#f44236'; }
        }
      });
    }
  }

  // ── charts ──
  function _chart(id) {
    if (charts[id]) return charts[id];
    const box = $('#' + id);
    if (!box) return null;
    charts[id] = echarts.init(box, null, { renderer: 'canvas' });
    return charts[id];
  }

  function _areaChart(id, series) {
    const c = _chart(id); if (!c) return;
    const labels = series.map((p) => p.date || p.label);
    const data = series.map((p) => p.count);
    const step = Math.max(1, Math.floor(labels.length / 6));
    c.setOption({
      grid: { left: 40, right: 16, top: 16, bottom: 26 },
      tooltip: {
        trigger: 'axis', backgroundColor: '#1d2630', borderColor: '#1d2630',
        textStyle: { color: '#fff', fontSize: 12 },
        formatter: (ps) => `${ps[0].axisValue}<br/><b>${ps[0].data}</b>`,
      },
      xAxis: {
        type: 'category', data: labels, boundaryGap: false,
        axisLine: { lineStyle: { color: '#e6ebf0' } }, axisTick: { show: false },
        axisLabel: { color: '#8996a3', fontSize: 11, interval: step - 1 },
      },
      yAxis: {
        type: 'value', minInterval: 1,
        splitLine: { lineStyle: { color: '#eef2f5' } },
        axisLabel: { color: '#8996a3', fontSize: 11 },
      },
      series: [{
        type: 'line', data, smooth: true, showSymbol: false, symbol: 'circle', symbolSize: 6,
        lineStyle: { color: PRIMARY, width: 3 }, itemStyle: { color: PRIMARY, borderColor: '#fff', borderWidth: 2 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(4,169,245,0.28)' }, { offset: 1, color: 'rgba(4,169,245,0)' },
          ]),
        },
      }],
    });
  }

  function _blueLineChart(id, series) {
    const c = _chart(id); if (!c) return;
    const labels = series.map((p) => p.label || p.date);
    const data = series.map((p) => p.count);
    c.setOption({
      grid: { left: 8, right: 8, top: 14, bottom: 24 },
      tooltip: {
        trigger: 'axis', backgroundColor: '#0383be', borderColor: '#0383be',
        textStyle: { color: '#fff', fontSize: 12 },
        formatter: (ps) => `${ps[0].axisValue}<br/><b>${ps[0].data}</b> reports`,
      },
      xAxis: {
        type: 'category', data: labels, boundaryGap: false,
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: 'rgba(255,255,255,0.85)', fontSize: 11 },
      },
      yAxis: { type: 'value', show: false },
      series: [{ type: 'line', data, smooth: false, symbol: 'circle', symbolSize: 8, lineStyle: { color: '#fff', width: 4 }, itemStyle: { color: '#fff' } }],
    });
  }

  function _donutChart(id, parts, total) {
    const c = _chart(id); if (!c) return;
    c.setOption({
      tooltip: { trigger: 'item', backgroundColor: '#1d2630', borderColor: '#1d2630', textStyle: { color: '#fff', fontSize: 12 }, formatter: '{b}: <b>{c}</b> ({d}%)' },
      title: {
        text: _num(total), subtext: 'runs', left: 'center', top: '42%',
        textStyle: { color: '#1d2630', fontSize: 26, fontWeight: 300 },
        subtextStyle: { color: '#8996a3', fontSize: 12 },
      },
      series: [{
        type: 'pie', radius: ['60%', '82%'], center: ['50%', '50%'],
        avoidLabelOverlap: false, label: { show: false }, labelLine: { show: false },
        data: parts.map((p) => ({ name: p.name, value: p.value, itemStyle: { color: p.color } })),
      }],
    });
  }

  // ── paint numbers/tables (all sections) from latest data ──
  function _paintAll() {
    const d = _data || {};
    const users = d.users || {}, runs = d.runs || {}, reports = d.reports || {}, invites = d.invites || {};
    const uG = Number(users.growth_7d_pct || 0), rG = Number(runs.growth_7d_pct || 0), rate = Number(runs.completion_rate || 0);

    // Dashboard KPIs
    _kpi('k-users', `${uG >= 0 ? _arrowUp : _arrowDown}${_num(users.total)}`, `${uG >= 0 ? '+' : ''}${uG}%`, uG < 0 ? 'down' : 'up', users.total ? (users.active_7d / users.total) * 100 : 0);
    _kpi('k-runs', `${rG >= 0 ? _arrowUp : _arrowDown}${_num(runs.total)}`, `${rG >= 0 ? '+' : ''}${rG}%`, rG < 0 ? 'down' : 'up', rate);
    _kpi('k-reports2', _num(reports.total), `${_num(runs.shared)} shared`, '', runs.total ? (runs.shared / runs.total) * 100 : 0);
    _kpi('k-rate', `${rate >= 80 ? _arrowUp : _arrowDown}${rate}%`, `${_num(runs.completed)} done`, '', rate);
    const hero = $('#k-reports-hero'); if (hero) hero.innerHTML = `${_num(reports.total)}${_arrowUpWhite}`;

    // Users KPIs
    _kpi('ku-total', _num(users.total), `${uG >= 0 ? '+' : ''}${uG}% · 7d`, uG < 0 ? 'down' : 'up', 100);
    _kpi('ku-7d', _num(users.new_7d), 'new sign-ups', '', users.new_30d ? (users.new_7d / users.new_30d) * 100 : 0);
    _kpi('ku-30d', _num(users.new_30d), 'new sign-ups', '', 100);
    _kpi('ku-active', _num(users.active_7d), 'logged in', '', users.total ? (users.active_7d / users.total) * 100 : 0);

    // Runs KPIs
    _kpi('kr-total', _num(runs.total), `${rG >= 0 ? '+' : ''}${rG}% · 7d`, rG < 0 ? 'down' : 'up', 100);
    _kpi('kr-done', _num(runs.completed), 'completed', 'up', runs.total ? (runs.completed / runs.total) * 100 : 0);
    _kpi('kr-run', _num(runs.running), 'in progress', '', runs.total ? (runs.running / runs.total) * 100 : 0);
    _kpi('kr-fail', _num(runs.failed), 'failed / cancelled', runs.failed ? 'down' : '', runs.total ? (runs.failed / runs.total) * 100 : 0);

    // Reports KPIs
    _kpi('kp-total', _num(reports.total), 'generated', '', 100);
    _kpi('kp-shared', _num(runs.shared), 'shared', '', reports.total ? (runs.shared / reports.total) * 100 : 0);
    _kpi('kp-rate', `${rate}%`, 'of finished runs', rate >= 80 ? 'up' : '', rate);
    _kpi('kp-invites', _num(invites.available), `${_num(invites.redeemed)} redeemed`, '', invites.total ? (invites.available / invites.total) * 100 : 0);

    // status bars (dashboard)
    const total = runs.total || 0;
    const statusParts = [
      { name: 'Completed', val: runs.completed || 0, color: '#2ed8b6', grad: 'grad-green' },
      { name: 'Running', val: runs.running || 0, color: '#04a9f5', grad: 'grad-blue' },
      { name: 'Failed', val: runs.failed || 0, color: '#f44236', grad: 'grad-red' },
    ];
    const statusBox = $('#dash-status');
    if (statusBox) {
      statusBox.innerHTML = statusParts.map((r) => {
        const pct = total ? Math.round((r.val / total) * 100) : 0;
        return `<div class="adm-srow">
          <div class="adm-slab">
            <span class="adm-sname"><span class="adm-dot" style="background:${r.color}"></span>${r.name}</span>
            <span class="adm-sval tnum">${_num(r.val)}</span>
          </div>
          <div class="adm-track"><div class="adm-fill ${r.grad}" style="width:${pct}%"></div></div>
        </div>`;
      }).join('');
    }

    // "showing N of M" (or "M total" when the whole set is present)
    const _setCount = (id, shown, total) => {
      const e = $('#' + id);
      if (e) e.textContent = shown < total ? `showing ${shown} of ${total}` : `${total} total`;
    };

    // tables
    const recent = d.recent_runs || [];
    const reportsShown = recent.filter((r) => r.status === 'completed');
    _fillTable('dash-recent', recent.slice(0, 6).map(_runRow), 'No runs yet.');
    _fillTable('runs-recent', recent.map(_runRow), 'No runs yet.');
    _fillTable('reports-recent', reportsShown.map(_reportRow), 'No completed reports yet.');
    _setCount('runs-count', recent.length, runs.total || 0);
    _setCount('reports-count', reportsShown.length, reports.total || 0);

    const usersList = d.recent_users || [];
    _fillTable('users-recent', usersList.map(_userRow), 'No users yet.');
    _setCount('users-count', usersList.length, users.total || 0);

    // updated stamp
    const up = $('#adm-updated');
    if (up) up.textContent = d.generated_at ? `Updated ${_relative(d.generated_at)}` : '';
  }

  // ── render the charts for a given section from latest data ──
  function _renderSectionCharts(section) {
    if (!_data) return;
    const ts = _data.timeseries || {};
    const runs = _data.runs || {};
    if (section === 'dashboard') {
      _areaChart('ch-dash-runs', ts.runs_per_day || []);
      _blueLineChart('ch-dash-reports', ts.reports_per_month || []);
    } else if (section === 'users') {
      _areaChart('ch-users-day', ts.users_per_day || []);
    } else if (section === 'runs') {
      _areaChart('ch-runs-day', ts.runs_per_day || []);
      _donutChart('ch-runs-donut', [
        { name: 'Completed', value: runs.completed || 0, color: '#2ed8b6' },
        { name: 'Running', value: runs.running || 0, color: '#04a9f5' },
        { name: 'Failed', value: runs.failed || 0, color: '#f44236' },
      ], runs.total || 0);
    } else if (section === 'reports') {
      _areaChart('ch-reports-month', ts.reports_per_month || []);
    }
    // charts init to their container size; nudge after layout settles.
    requestAnimationFrame(() => (SECTION_CHARTS[section] || []).forEach((id) => charts[id] && charts[id].resize()));
  }

  // ── section switching ──
  function _setSection(section) {
    if (!SECTION_META[section]) section = 'dashboard';
    currentSection = section;
    el.querySelectorAll('.adm-nav[data-section]').forEach((b) =>
      b.classList.toggle('active', b.dataset.section === section));
    ['dashboard', 'users', 'runs', 'reports'].forEach((s) => {
      const sec = $('#sec-' + s);
      if (sec) sec.style.display = s === section ? '' : 'none';
    });
    const meta = SECTION_META[section];
    const h2 = $('#adm-h2'); if (h2) h2.textContent = meta.title;
    const cr = $('#adm-crumb-last'); if (cr) cr.textContent = meta.crumb;
    _renderSectionCharts(section);
  }

  async function refresh() {
    try {
      const body = await authFetchJson('/api/admin/stats', { headers: _adminHeaders() });
      _data = body.data || {};
      errEl.style.display = 'none';
      _paintAll();
      _renderSectionCharts(currentSection);
    } catch (err) {
      console.warn('admin stats failed:', err);
      // Token rejected mid-session (rotated / cleared) — drop back to the gate.
      if (String((err && err.message) || '').startsWith('403')) {
        try { sessionStorage.removeItem(ADMIN_TOKEN_KEY); } catch {}
        _adminToken = '';
        _lock('Session expired — re-enter the admin token.');
        return;
      }
      errEl.style.display = '';
      errEl.textContent = `Failed to load admin stats: ${err.message || err}`;
    }
  }

  const _resizeVisible = () => (SECTION_CHARTS[currentSection] || []).forEach((id) => charts[id] && charts[id].resize());

  // ── token gate ──
  // Verify a candidate token by hitting the cheapest admin endpoint with it.
  async function _verifyToken(token) {
    if (!token) return false;
    try { await authFetchJson('/api/admin/access', { headers: { 'X-Admin-Token': token } }); return true; }
    catch { return false; }
  }
  function _lock(message) {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
    if (admEl) admEl.style.display = 'none';
    if (gateEl) gateEl.style.display = 'flex';
    const errG = $('#adm-gate-err'); if (errG) errG.textContent = message || '';
    const inp = $('#adm-gate-input');
    if (inp) { inp.value = ''; setTimeout(() => { try { inp.focus(); } catch {} }, 50); }
  }
  function _unlock() {
    if (gateEl) gateEl.style.display = 'none';
    if (admEl) admEl.style.display = 'flex';
    _setSection(currentSection);
    refresh();
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(() => { if (el.classList.contains('active')) refresh(); }, 30000);
    requestAnimationFrame(() => requestAnimationFrame(_resizeVisible));
  }

  // ── nav / actions ──
  const _exit = () => { if (onExit) onExit(); };
  const _gateBack = $('#adm-gate-back'); if (_gateBack) _gateBack.addEventListener('click', _exit);
  const _gateForm = $('#adm-gate-form');
  if (_gateForm) {
    _gateForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const inp = $('#adm-gate-input');
      const errG = $('#adm-gate-err');
      const btn = _gateForm.querySelector('button[type="submit"]');
      const token = (inp && inp.value || '').trim();
      if (!token) return;
      const prev = btn ? btn.textContent : '';
      if (btn) { btn.disabled = true; btn.textContent = 'Checking…'; }
      const ok = await _verifyToken(token);
      if (btn) { btn.disabled = false; btn.textContent = prev; }
      if (ok) {
        _adminToken = token;
        try { sessionStorage.setItem(ADMIN_TOKEN_KEY, token); } catch {}
        _unlock();
      } else if (errG) {
        errG.textContent = 'Invalid token. Check ADMIN_TOKEN on the server.';
        if (inp) inp.select();
      }
    });
  }
  $('#adm-brand').addEventListener('click', _exit);
  $('#adm-exit').addEventListener('click', _exit);
  $('#adm-refresh').addEventListener('click', () => refresh());
  el.querySelectorAll('.adm-nav[data-section]').forEach((b) =>
    b.addEventListener('click', () => _setSection(b.dataset.section)));

  // Row → detail modal (delegated so it survives table re-renders on poll).
  const _contentEl = $('.adm-content');
  if (_contentEl) {
    _contentEl.addEventListener('click', (e) => {
      const tr = e.target.closest('tr[data-run-id]');
      if (!tr || !_contentEl.contains(tr)) return;
      const id = tr.getAttribute('data-run-id');
      const r = ((_data && _data.recent_runs) || []).find((x) => x.id === id);
      if (r) _showRunModal(r);
    });
  }

  // ── lifecycle ──
  el._onActivate = () => {
    window.addEventListener('resize', _resizeVisible);
    // Lock synchronously so the console never flashes before the gate.
    _lock();
    // Auto-unlock if a previously-entered token (this tab session) still checks out.
    if (_adminToken) {
      _verifyToken(_adminToken).then((ok) => {
        if (ok && el.classList.contains('active')) _unlock();
        else if (!ok) { try { sessionStorage.removeItem(ADMIN_TOKEN_KEY); } catch {} _adminToken = ''; }
      });
    }
  };
  el._onDeactivate = () => {
    window.removeEventListener('resize', _resizeVisible);
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  };

  return el;
}
