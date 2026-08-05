// Case detail — a fish.dog-style case-study page for one use case.
// Clicking a use-case card lands here (instead of the auto walkthrough):
//   1. Hero — the question + an "at a glance" stat row + CTAs
//   2. The question / why it's a simulation problem
//   3. How Loka simulated it — the pipeline, agents, knowledge graph, models
//   4. The report — the full structured findings
// Data-driven from USE_CASE_DEMOS, so every case gets a detail page.

import { getDemoForIndex, densifyKG, enrichReport } from '../data/use_case_demos.js';
import '../styles/case-detail-demo.css';
import { mountCaseMagic } from './case-magic.js';
import { applyEvidence, renderEvidenceSummaryHtml } from '../lib/evidence.js';
import { USE_CASES } from './landing.js';

// World-model size shown in the hero ("World model · N entities") and driving
// the live 3D graph. densifyKG pads the ~10 real seed roles up to this target
// with type-consistent satellite nodes. 720 reads denser than the old 480
// without the frame-rate hit a 1000-node force layout takes on weak hardware.
const KG_TARGET = 720;

// "Who the run instantiated" — the stakeholder mix behind the agent count.
// A bare "500 agents" says nothing about whether visitors, residents or only
// civil servants were modelled, which is the first thing anyone asks of a
// simulation. Reads report.composition, emitted by the demo-module generator
// from the run's own graph (group node labels + "<group>·<role>" agent names),
// so the numbers are the run's, not a hand-authored guess.
// Renders nothing when a case carries no composition — older demo modules
// predate the field and must not show an empty panel.
const CD_COMP_COLORS = {
  public: '#2a5bd7', government: '#a9853f', market: '#3a7a72', external: '#8c6e38',
};
function _compositionHtml(demo) {
  const c = demo && demo.report && demo.report.composition;
  const cats = (c && Array.isArray(c.categories)) ? c.categories.filter(r => r.count > 0) : [];
  if (!cats.length || !c.total) return '';
  const rows = cats.map((r) => {
    const pct = Math.round((r.count / c.total) * 100);
    const tint = CD_COMP_COLORS[r.key] || '#2a5bd7';
    const gs = r.groups || [];
    // The generator hands every group in a tier the same quota (8 city
    // departments × 18 agents, 3 visitor groups × 71). Printing that identical
    // number against each row carries no information and reads as placeholder
    // data, so state the quota once on the category and let the group rows be
    // names. Only fall back to per-row counts when they actually differ.
    const uniform = gs.length > 1 && gs.every(g => g.count === gs[0].count);
    const groups = gs.map(g =>
      `<li><span class="cd-comp__gname">${_esc(g.name)}</span>`
      + (uniform ? '' : `<span class="cd-comp__gnum">${g.count}</span>`)
      + `</li>`
    ).join('');
    const quota = uniform
      ? `<span class="cd-comp__quota">${gs.length} groups × ${gs[0].count} agents</span>`
      : '';
    return `
      <div class="cd-comp__row">
        <div class="cd-comp__head">
          <span class="cd-comp__dot" style="background:${tint}"></span>
          <span class="cd-comp__label">${_esc(r.label)}</span>
          ${quota}
          <span class="cd-comp__count">${r.count.toLocaleString()}</span>
          <span class="cd-comp__pct">${pct}%</span>
        </div>
        <div class="cd-comp__bar"><i style="width:${pct}%;background:${tint}"></i></div>
        ${groups ? `<ul class="cd-comp__groups">${groups}</ul>` : ''}
      </div>`;
  }).join('');
  return `
    <div class="cd-comp reveal">
      <div class="cd-comp__top">
        <h4 class="cd-comp__title">Who the simulation was made of</h4>
        <span class="cd-comp__total">${c.total.toLocaleString()} agents</span>
      </div>
      <div class="cd-comp__rows">${rows}</div>
      ${c.note ? `<p class="cd-comp__note">${_esc(c.note)}</p>` : ''}
    </div>`;
}

// A static, dark "snapshot" of the simulated knowledge graph, drawn from the
// case's anchor entities (deterministic layout — no WebGL, no randomness).
const KG_COLORS = ['#2a5bd7', '#5b83e3', '#2a5bd7', '#7f9ae8', '#2a5bd7', '#4a72de', '#5b83e3'];
function _kgSnapshot(demo) {
  const W = 760, H = 380, cx = W / 2, cy = H / 2;
  const anchors = (demo.kg && demo.kg.nodes ? demo.kg.nodes : []).filter(n => n.type !== 'Metric');
  const N = Math.max(anchors.length, 1);
  const aPos = anchors.map((a, i) => {
    const ang = (i / N) * Math.PI * 2 - Math.PI / 2;
    const jitter = 0.62 + 0.34 * (((i * 7) % 5) / 5);
    return { ...a, x: cx + Math.cos(ang) * W * 0.30 * jitter, y: cy + Math.sin(ang) * H * 0.32 * jitter };
  });
  const sats = [], edges = [];
  aPos.forEach((a, ai) => {
    const count = 12 + ((ai * 5) % 9);
    for (let k = 0; k < count; k++) {
      const ang = k * 2.399963; // golden angle
      const rad = 16 + (k % 6) * 8;
      sats.push({ x: a.x + Math.cos(ang) * rad, y: a.y + Math.sin(ang) * rad, r: 1.4 + (k % 3) * 0.6 });
      edges.push([a.x, a.y, a.x + Math.cos(ang) * rad, a.y + Math.sin(ang) * rad]);
    }
  });
  aPos.forEach((a, i) => { const b = aPos[(i + 1) % aPos.length]; edges.push([a.x, a.y, b.x, b.y]); });
  const E = edges.map(([x1, y1, x2, y2]) => `<line x1="${x1.toFixed(0)}" y1="${y1.toFixed(0)}" x2="${x2.toFixed(0)}" y2="${y2.toFixed(0)}" stroke="rgba(255,255,255,0.07)" stroke-width="0.7"/>`).join('');
  const S = sats.map(s => `<circle cx="${s.x.toFixed(0)}" cy="${s.y.toFixed(0)}" r="${s.r.toFixed(1)}" fill="rgba(255,255,255,0.32)"/>`).join('');
  const A = aPos.map((a, i) => {
    const right = a.x > cx;
    const lx = right ? a.x - 9 : a.x + 9;
    return `<circle cx="${a.x.toFixed(0)}" cy="${a.y.toFixed(0)}" r="6" fill="${KG_COLORS[i % KG_COLORS.length]}"/>`
      + `<text x="${lx.toFixed(0)}" y="${(a.y + 3).toFixed(0)}" text-anchor="${right ? 'end' : 'start'}" fill="rgba(255,255,255,0.82)" font-family="Inter Tight, sans-serif" font-size="10.5">${a.name}</text>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">${E}${S}${A}</svg>`;
}

function _esc(s) { return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }

// Decode the handful of HTML entities that appear in hero metric strings (e.g.
// "6→&lt;1%"). Hero stats render via innerHTML so the browser decodes these for
// free, but the ECharts endpoint label is drawn as PLAIN text — without this it
// would show a literal "&lt;". Applied wherever a metric is parsed to a string.
function _decodeEntities(s) {
  return String(s == null ? '' : s)
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&').replace(/&nbsp;/g, ' ')
    .replace(/&#x27;/g, "'").replace(/&quot;/g, '"');
}

// Refined schematic illustrations for each modelling stage — the pinned left
// visual of the 02 split-screen. On-brand (gold/navy, no external images), drawn
// on a faint grid backdrop so each reads as a deliberate "instrument view" rather
// than placeholder line-art. viewBox 300×360 matches the 5:6 frame.
// Stage 1 (knowledge graph) reuses the real KG snapshot, injected by the caller.
const _G = 'rgba(91,131,227,0.95)';  // bright gold
const _GM = 'rgba(42,91,215,0.72)';  // mid gold
const _GD = 'rgba(42,91,215,0.42)';  // faint gold
const _W = 'rgba(233,238,244,0.58)';  // faint white
function _methodStageArt(i, ctx = {}) {
  // LANDSCAPE instrument panels (640x360) — the method card now runs the panel
  // across the FULL card width, so the art is composed for a wide frame and
  // micro-copy sits at 10.5-13px (legible at ~700px rendered width).
  const stamp = ['SYS/01 · MODEL', 'SYS/02 · GRAPH', 'SYS/03 · FUTURES', 'SYS/04 · CAL/VAL', 'SYS/05 · REPORT'][i] || 'SYS';
  const mono = (x, y, text, col = _GD, size = 11, anchor = 'start') =>
    `<text x="${x}" y="${y}" fill="${col}" font-family="JetBrains Mono, monospace" font-size="${size}" letter-spacing="1.2" text-anchor="${anchor}">${text}</text>`;
  const chrome = (readout) => `
    <defs>
      <radialGradient id="mg${i}" cx="50%" cy="42%" r="70%">
        <stop offset="0%" stop-color="rgba(42,91,215,0.12)"/>
        <stop offset="100%" stop-color="rgba(0,0,0,0)"/>
      </radialGradient>
    </defs>
    <rect x="0" y="0" width="640" height="360" fill="url(#mg${i})"/>
    ${Array.from({ length: 7 }, (_, k) => `<line x1="0" y1="${45 + k * 45}" x2="640" y2="${45 + k * 45}" stroke="rgba(255,255,255,0.05)" stroke-width="1"/>`).join('')}
    ${Array.from({ length: 9 }, (_, k) => `<line x1="${64 + k * 64}" y1="0" x2="${64 + k * 64}" y2="360" stroke="rgba(255,255,255,0.05)" stroke-width="1"/>`).join('')}
    <g stroke="${_GD}" stroke-width="1.3" fill="none">
      <path d="M12 22V12H22 M618 12H628V22 M628 338V348H618 M22 348H12V338"/>
    </g>
    ${mono(22, 33, stamp, _GM, 10.5)}
    ${readout ? mono(22, 344, readout, _GD, 10.5) : ''}`;
  const wrap = (inner, readout) => `<svg viewBox="0 0 640 360" preserveAspectRatio="xMidYMid meet" fill="none" aria-hidden="true">${chrome(readout)}${inner}</svg>`;
  const dot = (x, y, r, c) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`;

  switch (i) {
    case 0: { // Model design — four subsystem blocks wired through a live hub
      const blocks = [
        [140, 104, 'SECTORS'], [500, 104, 'CAPITAL'],
        [140, 262, 'LABOR'], [500, 262, 'POLICY'],
      ];
      const hub = [320, 183];
      return wrap(`
        ${blocks.map(([x, y, lbl]) => `
          <rect x="${x - 62}" y="${y - 36}" width="124" height="72" rx="10" stroke="${_GM}" stroke-width="1.6" fill="rgba(42,91,215,0.06)"/>
          ${mono(x, y - 16, lbl, _GM, 10.5, 'middle')}
          ${[0, 1, 2].map((b) => `<rect x="${x - 42 + b * 30}" y="${y + 24 - (10 + ((x + y + b * 37) % 15))}" width="20" height="${10 + ((x + y + b * 37) % 15)}" rx="2" fill="${b === 1 ? _GM : _GD}"/>`).join('')}
          <path class="adash" d="M${x + (x < hub[0] ? 62 : -62)} ${y} L${hub[0]} ${hub[1]}" stroke="${_GM}" stroke-width="1.4"/>`).join('')}
        <circle class="apulse" cx="${hub[0]}" cy="${hub[1]}" r="48" stroke="${_GD}" stroke-width="1.2" fill="none"/>
        <circle cx="${hub[0]}" cy="${hub[1]}" r="33" stroke="${_G}" stroke-width="2" fill="rgba(11,18,28,0.8)"/>
        ${mono(hub[0], hub[1] + 4, 'WORLD', _G, 11, 'middle')}
        ${dot(hub[0], hub[1] - 33, 3, _G)}${dot(hub[0], hub[1] + 33, 3, _G)}
        ${dot(hub[0] - 33, hub[1], 3, _G)}${dot(hub[0] + 33, hub[1], 3, _G)}`,
      'levers 12 · channels 04');
    }
    case 1: { // Knowledge graph — wide mini-network with REAL anchor labels
      const cx = 320, cy = 186;
      const ring = Array.from({ length: 8 }, (_, k) => {
        const a = (k / 8) * Math.PI * 2 - Math.PI / 2;
        const r = 150 + (k % 2) * 40;
        return [cx + Math.cos(a) * r, cy + Math.sin(a) * r * 0.62];
      });
      const sats = Array.from({ length: 30 }, (_, k) => {
        const base = ring[k % ring.length];
        const a = (k * 2.4);
        const r = 26 + (k % 4) * 14;
        return [base[0] + Math.cos(a) * r, base[1] + Math.sin(a) * r];
      }).filter(([x, y]) => x > 26 && x < 614 && y > 50 && y < 330);
      const names = (ctx.anchors || []).slice(0, 4).map((n) => (n.length > 16 ? n.slice(0, 15) + '…' : n));
      return wrap(`
        <g stroke="${_GD}" stroke-width="1">
          ${ring.map(([x, y]) => `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}"/>`).join('')}
          ${ring.map(([x, y], k) => { const [nx, ny] = ring[(k + 1) % ring.length]; return k % 2 ? `<line x1="${x}" y1="${y}" x2="${nx}" y2="${ny}" opacity="0.5"/>` : ''; }).join('')}
          ${sats.map(([x, y], k) => { const b = ring[k % ring.length]; return `<line x1="${b[0]}" y1="${b[1]}" x2="${x}" y2="${y}" opacity="0.55"/>`; }).join('')}
        </g>
        ${sats.map(([x, y], k) => dot(x, y, 2.2 + (k % 3), k % 5 ? _GD : _GM)).join('')}
        ${ring.map(([x, y], k) => dot(x, y, 4.6 + (k % 2) * 1.6, _GM)).join('')}
        <circle class="apulse" cx="${cx}" cy="${cy}" r="22" stroke="${_GD}" stroke-width="1.2" fill="none"/>
        ${dot(cx, cy, 9, _G)}
        ${names.map((n, k) => {
          const p = ring[k * 2] || [cx, cy - 40];
          return `<rect x="${p[0] + 8}" y="${p[1] - 24}" width="${n.length * 7 + 14}" height="19" rx="3.5" fill="rgba(11,18,28,0.75)"/>` +
            mono(p[0] + 15, p[1] - 10, n, '#e9eef4', 10.5);
        }).join('')}`,
      `entities ${(ctx.entityCount || 480).toLocaleString('en-US')}`);
    }
    case 2: { // Scenario engine — three futures + probability cone
      const o = [70, 185];
      return wrap(`
        <path d="M${o[0]} ${o[1]} C 260 185, 360 78, 560 60 L 560 316 C 360 292, 260 185, ${o[0]} ${o[1]} Z" fill="rgba(91,131,227,0.07)"/>
        <line x1="${o[0]}" y1="64" x2="${o[0]}" y2="318" stroke="${_GD}" stroke-width="1.1" stroke-dasharray="3 5"/>
        ${mono(o[0], 54, 'T0', _GD, 10.5, 'middle')}
        <path d="M${o[0]} ${o[1]} C 260 185, 360 78, 560 60" stroke="${_GM}" stroke-width="2.6"/>
        <path class="adash" d="M${o[0]} ${o[1]} C 260 185, 370 180, 560 172" stroke="${_G}" stroke-width="3.2"/>
        <path d="M${o[0]} ${o[1]} C 260 185, 360 292, 560 316" stroke="${_W}" stroke-width="2.4"/>
        <circle cx="${o[0]}" cy="${o[1]}" r="8" stroke="${_G}" stroke-width="2.2" fill="rgba(11,18,28,0.85)"/>
        ${dot(560, 60, 6, _GM)}${dot(560, 172, 7, _G)}${dot(560, 316, 6, _W)}
        ${mono(572, 64, 'UPSIDE', _GM, 10.5)}
        ${mono(572, 176, 'CENTRAL', _G, 10.5)}
        ${mono(572, 320, 'DOWNSIDE', _W, 10.5)}`,
      '3 futures · feedback on');
    }
    case 3: { // Calibrate & validate — stress gauge left, pass checklist right
      const cx = 190, cy = 216, r = 118;
      const checks = ['elasticities within bounds', 'backtest 2016–24', 'sensitivity ±1σ', 'counterfactual holdout'];
      return wrap(`
        <path d="M${cx - r} ${cy} A${r} ${r} 0 0 1 ${cx + r} ${cy}" stroke="${_GD}" stroke-width="12" stroke-linecap="round"/>
        <path d="M${cx - r} ${cy} A${r} ${r} 0 0 1 ${cx + r * 0.26} ${cy - r * 0.97}" stroke="${_G}" stroke-width="12" stroke-linecap="round"/>
        <line x1="${cx}" y1="${cy}" x2="${cx + 60}" y2="${cy - 74}" stroke="${_G}" stroke-width="3.6" stroke-linecap="round"/>
        <circle cx="${cx}" cy="${cy}" r="7.5" fill="${_G}"/>
        ${mono(cx - r, cy + 24, '0', _GD, 10.5, 'middle')}${mono(cx + r, cy + 24, '1σ', _GD, 10.5, 'middle')}
        ${checks.map((c, k) => `
          <path d="M400 ${102 + k * 52} l8 8 l15 -17" stroke="${_G}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
          ${mono(438, 108 + k * 52, c, _W, 12.5)}
          <line x1="400" y1="${124 + k * 52}" x2="600" y2="${124 + k * 52}" stroke="rgba(255,255,255,0.07)" stroke-width="1"/>`).join('')}`,
      'fit Δ 2.1% · stress 240 runs · pass');
    }
    case 4: { // Output — report sheet left, headline metric writ large right
      const headline = ctx.endLabel || '+8%';
      const fs = headline.length > 8 ? 40 : 56;
      return wrap(`
        <rect x="84" y="56" width="188" height="252" rx="12" stroke="${_GM}" stroke-width="1.8" fill="rgba(255,255,255,0.025)"/>
        ${mono(108, 92, 'FINDINGS', _GD, 10.5)}
        ${[116, 134, 152].map((y) => `<line x1="108" y1="${y}" x2="248" y2="${y}" stroke="${_W}" stroke-width="1.6"/>`).join('')}
        <line x1="108" y1="170" x2="206" y2="170" stroke="${_W}" stroke-width="1.6"/>
        ${[0, 1, 2, 3].map((k) => `<rect x="${108 + k * 32}" y="${284 - (30 + k * 17)}" width="20" height="${30 + k * 17}" rx="2.5" fill="${k === 3 ? _G : _GD}"/>`).join('')}
        <circle cx="242" cy="280" r="15" stroke="${_GM}" stroke-width="1.2" fill="none"/>
        ${mono(242, 284, 'L', _GM, 10.5, 'middle')}
        ${mono(340, 150, 'CENTRAL CASE', _GD, 11)}
        <text x="340" y="${150 + fs + 14}" fill="${_G}" font-family="Source Serif 4, serif" font-size="${fs}" font-weight="600">${headline}</text>
        <line x1="340" y1="${150 + fs + 34}" x2="580" y2="${150 + fs + 34}" stroke="rgba(42,91,215,0.35)" stroke-width="1"/>
        ${mono(340, 150 + fs + 56, 'BY HORIZON END · CITED', _GD, 10.5)}`,
      '8 sections · sources cited');
    }
    default:
      return wrap(dot(320, 180, 6, _G), '');
  }
}

// Parse a hero metric string ("58–62%", "1.7–1.8×", "+6.5–8.2%", "$9.2B") into
// { first, final } — first = the leading numeric to count up from 0, final =
// the full display string (esc'd) shown once the count finishes.
function _countParts(raw) {
  // Strip tags WITHOUT inserting whitespace, so "<em>58–62</em>%" → "58–62%"
  // (not "58–62 %"). Then collapse any real runs of spaces.
  const final = _decodeEntities(String(raw || '').replace(/<[^>]*>/g, '')).replace(/\s+/g, ' ').trim();
  const m = final.match(/-?\d+(?:\.\d+)?/);
  return { first: m ? m[0] : null, final };
}


function _stripHtml(html) {
  return String(html || '')
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/<[^>]*>/g, ' ')
    .replace(/&nbsp;/g, ' ')
    .replace(/&amp;/g, '&')
    .replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'")
    .replace(/\s+/g, ' ')
    .trim();
}

function _truncate(text, max = 180) {
  const clean = _stripHtml(text);
  return clean.length > max ? `${clean.slice(0, max - 1).trim()}...` : clean;
}

function _sectionByTitle(report, re) {
  return (report.sections || []).find(s => re.test(s.title || '')) || null;
}

// Pull up to `max` distinct real source domains from the report — sourced
// citations write "SourceName (domain.com): …" inside data-source blockquotes,
// with inline "(domain.com)" mentions as a fallback. Used to give evidence
// cards a real citation instead of a generic label.
function _extractSourceDomains(report, max = 3) {
  const body = (report.sections || []).map(s => s.body || '').join('\n');
  const out = [];
  const seen = new Set();
  const push = (d) => {
    const key = d.toLowerCase();
    if (d && !seen.has(key)) { seen.add(key); out.push(d); }
  };
  // Prefer domains that appear inside a cited blockquote parenthetical.
  const bq = /<blockquote[^>]*data-source[^>]*>[\s\S]*?\(([a-z0-9][a-z0-9.-]*\.[a-z]{2,})\)/gi;
  let m;
  while ((m = bq.exec(body)) && out.length < max) push(m[1]);
  if (out.length < max) {
    const inline = /\(([a-z0-9][a-z0-9.-]*\.(?:com|org|gov|net|io|edu|int|sa|ae)[a-z.]*)\)/gi;
    while ((m = inline.exec(body)) && out.length < max) push(m[1]);
  }
  return out.slice(0, max);
}

// "ResearchAndAdvisoryFirm" / "sovereign_wealth_fund" → "Research And Advisory Firm"
function _prettyName(s) {
  const spaced = String(s || '')
    .replace(/[_-]+/g, ' ')
    .replace(/([a-z\d])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .replace(/\s+/g, ' ')
    .trim();
  return spaced.length > 22 ? spaced.slice(0, 21).trimEnd() + '…' : spaced;
}

function _kicker(label) {
  return `<div class="cd-kicker reveal"><span class="dot"></span><span>${_esc(label)}</span></div>`;
}

function _initRiskGauges(root) {
  const NS = 'http://www.w3.org/2000/svg';
  root.querySelectorAll('[data-gauge]').forEach((el) => {
    const v = parseFloat(el.getAttribute('data-gauge'));
    const s = document.createElementNS(NS, 'svg');
    s.setAttribute('width', '46');
    s.setAttribute('height', '28');
    s.setAttribute('viewBox', '0 0 46 28');
    function arc(a0, a1, col) {
      const r = 18;
      const cx = 23;
      const cy = 24;
      const p = document.createElementNS(NS, 'path');
      const x0 = cx + r * Math.cos(Math.PI - a0 * Math.PI);
      const y0 = cy - r * Math.sin(Math.PI - a0 * Math.PI);
      const x1 = cx + r * Math.cos(Math.PI - a1 * Math.PI);
      const y1 = cy - r * Math.sin(Math.PI - a1 * Math.PI);
      p.setAttribute('d', `M${x0} ${y0} A18 18 0 0 1 ${x1} ${y1}`);
      p.setAttribute('fill', 'none');
      p.setAttribute('stroke', col);
      p.setAttribute('stroke-width', '3.4');
      p.setAttribute('stroke-linecap', 'round');
      return p;
    }
    s.appendChild(arc(0, 0.4, '#5f7d63'));   // scn-up (cool green)
    s.appendChild(arc(0.4, 0.7, '#2a5bd7')); // accent gold
    s.appendChild(arc(0.7, 1, '#a2503a'));   // risk-high (cool brick)
    const ang = Math.PI - v * Math.PI;
    const nx = 23 + 15 * Math.cos(ang);
    const ny = 24 - 15 * Math.sin(ang);
    const n = document.createElementNS(NS, 'line');
    n.setAttribute('x1', '23');
    n.setAttribute('y1', '24');
    n.setAttribute('x2', String(nx));
    n.setAttribute('y2', String(ny));
    n.setAttribute('stroke', '#1c2530');
    n.setAttribute('stroke-width', '1.6');
    n.setAttribute('stroke-linecap', 'round');
    s.appendChild(n);
    const c = document.createElementNS(NS, 'circle');
    c.setAttribute('cx', '23');
    c.setAttribute('cy', '24');
    c.setAttribute('r', '2');
    c.setAttribute('fill', '#1c2530');
    s.appendChild(c);
    el.appendChild(s);
  });
}

// Derive x-axis tick labels from a case's timeHorizon (≤6 ticks, legible).
function _horizonTicks(horizon) {
  const h = String(horizon || '').trim().toLowerCase();
  const m = h.match(/^(\d+)\s*(y|mo|w)$/);
  if (m) {
    const n = parseInt(m[1], 10), unit = m[2];
    if (unit === 'y') {
      // Years: cap at 6 ticks — long horizons step (15y → Today, Y3…Y15).
      const step = Math.ceil(n / 5);
      const t = ['Today'];
      for (let y = step; y <= n; y += step) t.push(`Y${y}`);
      return t;
    }
    if (unit === 'mo') return ['Today', 'M2', 'M4', 'M6', 'M9', `M${n}`];
    if (unit === 'w') { // weeks: evenly spaced Wk0…WkN
      const t = ['Wk0'];
      const step = Math.max(1, Math.round(n / 5));
      for (let w = step; w <= n; w += step) t.push(`Wk${w}`);
      if (t[t.length - 1] !== `Wk${n}`) t.push(`Wk${n}`);
      return t.slice(0, 6);
    }
  }
  return ['Today', '·', '·', '·', '·', 'Horizon']; // fallback
}

// Parse a hero `num` into a numeric target + its unit, so the chart can honestly
// label the endpoint and pick a percentage vs indexed y-axis.
function _metricTarget(num) {
  // Strip tags WITHOUT inserting whitespace so "<em>58–62</em>%" → "58–62%".
  const clean = _decodeEntities(String(num || '').replace(/<[^>]*>/g, '')).replace(/\s+/g, ' ').trim(); // e.g. "58–62%", "$9.2B", "3×"
  const nums = (clean.match(/\d+(?:\.\d+)?/g) || []).map(parseFloat);
  const isPct = /%/.test(clean) && !/\$/.test(clean);
  const isX = /×|x\b/i.test(clean);
  // Value used for a percentage y-axis (upper of a range, else the single value).
  const val = nums.length ? nums[nums.length - 1] : null;
  return { clean, val, isPct, isX };
}

// Build the chart config for a case from its headline metric + horizon.
function _chartData(demo) {
  const hero0 = (demo.hero || [])[0] || {};
  const title = _stripHtml((hero0.label || '').split('<br>')[0]) || 'Central trajectory';
  const horizon = (demo.params && demo.params.timeHorizon) || '';
  const { clean, val, isPct } = _metricTarget(hero0.num || '');
  return { title, horizon, endLabel: clean, target: val, isPct };
}

// Report-number-driven outcome chart: a horizontal range/dot plot of the real
// headline estimate against comparators (peer forecasters or scenario cases).
// Used instead of the synthetic trajectory chart whenever demo.outcome exists —
// honest numbers, read at a glance, no fabricated time series.
function _fmtOutcome(v, o) {
  const sign = v < 0 ? '−' : (v > 0 && o.signed ? '+' : '');
  const a = Math.abs(v);
  if (o.unit === 'usdM') {
    if (a === 0) return '≈$0';
    return a >= 1000 ? `${sign}$${(a / 1000).toFixed(1)}B` : `${sign}$${a}M`;
  }
  // Runs denominated in a non-USD currency need the code spelled out — a bare
  // "$320M" on a Canadian fiscal case reads as USD and silently misstates the
  // figure by ~35%. Keep the same magnitude formatting, swap the prefix.
  const CODES = { cadM: 'CAD', sgdM: 'SGD', hkdM: 'HKD', aedM: 'AED' };
  if (CODES[o.unit]) {
    const c = CODES[o.unit];
    if (a === 0) return `≈${c} 0`;
    return a >= 1000 ? `${sign}${c} ${(a / 1000).toFixed(1)}B` : `${sign}${c} ${a}M`;
  }
  // JPY has no sub-billion "M" convention worth showing at these magnitudes —
  // the Osaka figures run in the tens of billions of yen.
  if (o.unit === 'jpyB') {
    if (a === 0) return '≈¥0';
    return `${sign}¥${a}B`;
  }
  if (o.unit === 'pct') return `${sign}${a}%`;
  return `${sign}${a}${o.unitSuffix || ''}`;
}
// Report bodies arrive as HTML, but a run occasionally emits a table as raw
// markdown pipes instead of <table> — those rendered as a wall of "| … | … |"
// text mid-chapter. Convert any pipe block carrying a |---|---| separator row.
//
// The whole block usually arrives wrapped in a single <p>, so the opening tag
// is part of the match and is dropped (a <table> cannot live inside a <p> —
// the browser would hoist it out and leave the wrapper empty). A trailing
// </p> on the last row is consumed for the same reason.
const _MD_TABLE_RE = new RegExp(
  '(^|\\n|<p>)[ \\t]*\\|(.+)\\|[ \\t]*\\n'          // header row
  + '[ \\t]*\\|[ \\t]*:?-{2,}[-|: \\t]*\\|[ \\t]*\\n' // |---|---| separator
  + '((?:[ \\t]*\\|.*\\|[ \\t]*(?:<\\/p>)?[ \\t]*(?:\\n|$))+)', 'g');
// Every sim-quote blockquote the report pipeline emits is missing the ">" that
// should close its opening tag — it runs `<blockquote … style="…;"<p>quote…`.
// The parser then swallows the "<p" as a stray attribute and the orphaned
// "</p>" later materialises an empty paragraph, so each quote left a phantom
// blank block behind it (135 of them across the eight live cases). Repaired on
// read so already-generated modules render correctly; the emitter needs the
// same fix to stop producing it.
function _fixUnclosedTags(html) {
  return html.replace(/(<blockquote\b[^>]*?")(<)/g, '$1>$2');
}
function _mdTablesToHtml(html) {
  if (!html) return '';
  html = _fixUnclosedTags(html);
  if (html.indexOf('|') < 0) return html;
  const cells = (line) => line.trim()
    .replace(/<\/p>\s*$/, '')
    .replace(/^\||\|$/g, '')
    .split('|').map(c => c.trim());
  return html.replace(_MD_TABLE_RE, (m, lead, headRow, bodyRows) => {
    const head = cells(headRow);
    const rows = bodyRows.trimEnd().split('\n').filter(l => l.includes('|')).map(cells);
    if (head.length < 2 || !rows.length) return m;
    const th = head.map(c => `<th>${c}</th>`).join('');
    const tb = rows.map(r => {
      // Pad or trim to the header's column count — models emit ragged rows and
      // separator rows with the wrong number of dashes, which would otherwise
      // throw the column alignment out.
      const cs = r.slice(0, head.length);
      while (cs.length < head.length) cs.push('');
      return `<tr>${cs.map(c => `<td>${c}</td>`).join('')}</tr>`;
    }).join('');
    // Keep a real newline lead, drop a <p> lead.
    const keep = lead === '<p>' ? '' : lead;
    return `${keep}<table><thead><tr>${th}</tr></thead><tbody>${tb}</tbody></table>\n`;
  });
}
function _outcomeRangeHtml(o) {
  const est = (o && o.estimates) || [];
  if (!est.length) return '';
  const vals = est.flatMap(e => [e.lo, e.hi]).filter(Number.isFinite);
  let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  if (lo === hi) { lo -= 1; hi += 1; }
  const span = hi - lo, padd = span * 0.1;
  lo -= padd; hi += padd;
  // Value labels sit to the right of each bar, so the right gutter has to fit
  // the longest one. A fixed 78px reserve clipped currency labels like
  // "CAD 320M … CAD 338M" (~145px at 12.5px bold monospace) straight out of the
  // viewBox. Measure in advance: monospace advance is ~0.6em.
  const CH = 12.5 * 0.61;
  const labelOf = (e) => (e.lo === e.hi
    ? _fmtOutcome(e.lo, o)
    : `${_fmtOutcome(e.lo, o)} … ${_fmtOutcome(e.hi, o)}`);
  const maxLabelW = Math.max(...est.map(e => labelOf(e).length * CH), 0);
  const W = 640, rowH = 48, top = 14, left = 188;
  const right = Math.max(78, Math.ceil(maxLabelW) + 22);
  const plotW = W - left - right;
  const X = (v) => left + ((v - lo) / (hi - lo)) * plotW;
  const H = top + est.length * rowH + 26;
  const x0 = X(0);
  let rows = '';
  est.forEach((e, i) => {
    const y = top + i * rowH + rowH / 2;
    const xa = X(Math.min(e.lo, e.hi)), xb = X(Math.max(e.lo, e.hi));
    const isDot = e.lo === e.hi;
    // Light "document" palette (o.light) for the paper-themed case pages;
    // default is the dark-band palette (gold on navy).
    const col = o.light
      ? (e.primary ? '#2a5bd7' : '#9aa3ad')
      : (e.primary ? '#5b83e3' : 'rgba(255,255,255,0.42)');
    const nameCol = o.light
      ? (e.primary ? '#18191b' : '#54585c')
      : (e.primary ? '#fff' : 'rgba(255,255,255,0.72)');
    const valCol = o.light
      ? (e.primary ? '#2a5bd7' : '#54585c')
      : (e.primary ? '#5b83e3' : 'rgba(255,255,255,0.68)');
    const label = labelOf(e);
    // Flip inward when the label itself — not just its anchor point — would
    // cross the right edge.
    const labelW = label.length * CH;
    const fits = (anchorX) => anchorX + 12 + labelW <= W - 4;
    let shape, valX, valAnchor;
    if (o.barsFromZero) {
      // Bar-chart mode: every row is a bar from the zero baseline to its value.
      const xv = X(e.hi);
      const bx = Math.min(x0, xv), bw = Math.max(3, Math.abs(xv - x0));
      shape = `<rect x="${bx}" y="${y - 8}" width="${bw}" height="16" rx="3" fill="${col}"/>`;
      valX = fits(xv) ? xv + 12 : xv - 12;
      valAnchor = fits(xv) ? 'start' : 'end';
    } else if (isDot) {
      shape = `<circle cx="${xa}" cy="${y}" r="6.5" fill="${col}"/>`;
      valX = fits(xb) ? xb + 12 : xa - 12;
      valAnchor = fits(xb) ? 'start' : 'end';
    } else {
      shape = `<rect x="${xa}" y="${y - 6}" width="${Math.max(3, xb - xa)}" height="12" rx="6" fill="${col}"/>`;
      valX = fits(xb) ? xb + 12 : xa - 12;
      valAnchor = fits(xb) ? 'start' : 'end';
    }
    rows += `<text x="${left - 14}" y="${y + 4}" text-anchor="end" font-size="12" fill="${nameCol}" font-weight="${e.primary ? 700 : 400}">${_esc(e.name)}</text>`
      + shape
      + `<text x="${valX}" y="${y + 4}" text-anchor="${valAnchor}" font-size="12.5" font-family="'JetBrains Mono',monospace" font-weight="700" fill="${valCol}">${label}</text>`;
  });
  const zeroStroke = o.light ? 'rgba(24,25,27,0.28)' : 'rgba(255,255,255,0.3)';
  const zeroText = o.light ? 'rgba(24,25,27,0.5)' : 'rgba(255,255,255,0.5)';
  const zero = `<line x1="${x0}" y1="${top - 2}" x2="${x0}" y2="${H - 22}" stroke="${zeroStroke}" stroke-dasharray="3 4"/>`
    + `<text x="${x0}" y="${H - 6}" text-anchor="middle" font-size="11" fill="${zeroText}" font-family="'JetBrains Mono',monospace">0</text>`;
  return `<svg class="cd-outcome-range" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${_esc(o.axisLabel || 'Estimate range')}">${zero}${rows}</svg>`;
}

// Absolute-error bar chart — same idiom as #benchmark hub cards (errCard):
// bar height = |forecast − observed|, shorter is better; grey bars are nulls.
// Palette copied as literals so case-detail does not pull dark-landing.css.
const _ERR_CH = {
  loka: '#7f4bf3', remi: '#cc785c', comparator: '#cc785c',
  mirofish: '#1f1f1f', dsge: '#1f1f1f', null: '#c4c4c4', pend: '#c4c4c4',
  faint: '#949494', line: '#d9d9d9', soft: '#ececec', actual: '#2f7d4f',
};
const _ERR_SANS = "suisseIntl, Inter, ui-sans-serif, system-ui, sans-serif";
const _ERR_MONO = "ui-monospace, 'JetBrains Mono', Menlo, monospace";
function _errFmt(v, unit) {
  if (unit === '%') return `${v}%`;
  if (unit === '$') return `$${Number(v).toLocaleString('en-US')}`;
  return String(v);
}
// One chart's ranked bars. Shared by the single-card shape (gold / WTO) and
// each cell of a multi-card grid (US macro / SEP).
function _outcomeErrorBarsPack(chart) {
  const obs = chart && chart.observed && chart.observed.value;
  if (!Number.isFinite(obs)) return null;
  const unit = chart.unit || '';
  const bars = (chart.errorBars || [])
    .filter((b) => Number.isFinite(b.value))
    .map((b) => ({
      name: b.name,
      full: b.full || b.name,
      colour: _ERR_CH[b.colour] || (b.isNull ? _ERR_CH.null : _ERR_CH.comparator),
      value: b.value,
      shown: b.shown != null ? String(b.shown) : _errFmt(b.value, unit),
      isNull: !!b.isNull,
      why: b.why || '',
      err: +Math.abs(b.value - obs).toFixed(3),
    }))
    .sort((a, b) => a.err - b.err);
  if (!bars.length) return null;
  return {
    chartTitle: chart.chartTitle || 'Absolute error vs observed',
    obs, unit, bars,
    observed: chart.observed || {},
  };
}
// Accept either `errorCharts: [...]` (SEP-style grid) or the single-card shape
// used by gold / WTO (`observed` + `errorBars` on the outcome itself).
function _normalizeErrorCharts(o) {
  if (!o) return [];
  if (Array.isArray(o.errorCharts) && o.errorCharts.length) {
    return o.errorCharts.map(_outcomeErrorBarsPack).filter(Boolean);
  }
  const one = _outcomeErrorBarsPack(o);
  return one ? [one] : [];
}
function _errCardHtml(pack, cols, withObsFooter) {
  const { chartTitle, obs, unit, bars, observed: a } = pack;
  const payload = JSON.stringify({
    obs, unit, cols,
    bars: bars.map(({ name, full, colour, value, shown, isNull, why, err }) =>
      ({ name, full, colour, value, shown, isNull, why, err })),
  });
  return `
    <div class="cd-err-card">
      <div class="cd-err-top">
        <span class="cd-err-sw"></span>
        <p class="cd-err-title">${_esc(chartTitle)}</p>
      </div>
      <p class="cd-err-note">Observed ${_esc(_errFmt(obs, unit))}</p>
      <div class="cd-err-plot" data-err='${payload.replace(/&/g, '&amp;').replace(/'/g, '&#39;')}' style="height:212px"></div>
      ${withObsFooter ? `
      <div class="cd-err-obs">
        <span class="cd-err-obs-lbl">Observed</span>
        <span class="cd-err-obs-val">${_esc(a.band || _errFmt(obs, unit))}</span>
        <span class="cd-err-obs-sub">${_esc(a.asOf || 'what happened')}</span>
      </div>` : ''}
    </div>`;
}
// Shell markup only — ECharts mounts into each .cd-err-plot after the DOM is
// live (same reason hub charts instantiate on activate: zero width while hidden).
function _outcomeErrorBarsHtml(o) {
  const charts = _normalizeErrorCharts(o);
  if (!charts.length) return '';
  const multi = charts.length > 1;
  // Single-card cases (gold, WTO) keep the observed footer strip under the
  // bars — matching errCardWide on the hub. Multi-card grids drop it: each
  // vertical card already prints "Observed X" above the plot, like errCard.
  const anyNull = charts.some((c) => c.bars.some((b) => b.isNull));
  const legend = `Bar length is the distance from the observed figure — shorter is better.${
    anyNull ? ' Grey is a null: what somebody with no model would have said.' : ''}`;
  return `
    <div class="cd-err${multi ? ' cd-err--multi' : ''}">
      <div class="cd-err-grid${multi ? '' : ' is-single'}">${
        charts.map((c) => _errCardHtml(c, charts.length, !multi)).join('')
      }</div>
      <p class="cd-err-legend">${_esc(legend)}</p>
    </div>`;
}
function _mountOneErrPlot(host, data) {
  if (!host || !data || !(data.bars || []).length) return () => {};
  const { obs, unit, bars: all } = data;
  const cols = data.cols || 1;
  const max = Math.max(...all.map((e) => e.err), 0.001) * 1.06;
  const longest = Math.max(...all.map((e) => String(e.name).length));
  // Same fit rule as benchmark errCard: rotate only when labels won't fit
  // unrotated in the available category slot.
  const cell = cols <= 2 ? 580 : 1160 / cols;
  const per = cell / all.length;
  const rot = (longest * 6.2 + 8 <= per) ? 0 : 34;
  const labelColour = (v) => ((all.find((e) => e.name === v) || {}).isNull ? _ERR_CH.faint : '#33332f');
  let disposed = false;
  let chart = null;
  const onResize = () => { if (chart) chart.resize(); };
  import('echarts').then((mod) => {
    if (disposed) return;
    const echarts = mod.default || mod;
    if (!echarts || !echarts.init) return;
    chart = echarts.init(host, null, { renderer: 'canvas' });
    chart.setOption({
      animationDuration: 700,
      grid: { left: 2, right: 2, top: 20, bottom: 2, containLabel: true },
      tooltip: {
        trigger: 'item', appendToBody: true,
        backgroundColor: '#fff', borderColor: _ERR_CH.line, borderWidth: 1,
        textStyle: { color: '#1a1a1a', fontSize: 12, fontFamily: _ERR_SANS },
        extraCssText: 'box-shadow:0 4px 16px rgba(28,37,48,0.10);border-radius:6px;max-width:260px;',
        formatter: (p) => {
          const e = all[p.dataIndex];
          if (!e) return '';
          const head = `<div style="font-weight:600;margin-bottom:4px">${_esc(e.full)}</div>`;
          const said = e.isNull
            ? `Null said ${_errFmt(e.value, unit)}`
            : `Said ${_esc(e.shown)}`;
          const gap = ` · error ${_errFmt(e.err, unit)} vs observed ${_errFmt(obs, unit)}`;
          const why = e.why ? `<div style="margin-top:4px;color:${_ERR_CH.faint}">${_esc(e.why)}</div>` : '';
          return head + said + gap + why;
        },
      },
      xAxis: {
        type: 'category', data: all.map((e) => e.name),
        axisTick: { show: false }, axisLine: { lineStyle: { color: _ERR_CH.line } },
        axisLabel: {
          interval: 0, rotate: rot, align: rot ? 'right' : 'center', margin: 9,
          fontSize: 10.5, fontFamily: _ERR_SANS, color: labelColour,
        },
      },
      yAxis: {
        type: 'value', max,
        axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false },
        splitLine: { lineStyle: { color: _ERR_CH.soft, type: 'dashed' } },
      },
      series: [{
        type: 'bar', barWidth: '48%',
        data: all.map((e) => ({
          value: e.err,
          itemStyle: { color: e.colour, borderRadius: [3, 3, 0, 0] },
          label: {
            show: true, position: 'top', distance: 5,
            formatter: String(e.err),
            fontSize: 12, fontFamily: _ERR_MONO, color: '#1a1a1a', fontWeight: 600,
          },
        })),
      }],
    });
    requestAnimationFrame(() => { if (!disposed && chart) chart.resize(); });
    window.addEventListener('resize', onResize);
  }).catch(() => {});
  return () => {
    disposed = true;
    window.removeEventListener('resize', onResize);
    if (chart) { try { chart.dispose(); } catch (e) { /* noop */ } chart = null; }
  };
}
function _mountOutcomeErrorBars(main) {
  const hosts = main ? Array.from(main.querySelectorAll('.cd-err-plot[data-err]')) : [];
  if (!hosts.length) return () => {};
  const teardowns = hosts.map((host) => {
    let data = null;
    try { data = JSON.parse(host.getAttribute('data-err')); } catch (e) { data = null; }
    return _mountOneErrPlot(host, data);
  });
  return () => { teardowns.forEach((td) => { try { td(); } catch (e) { /* noop */ } }); };
}

// Multi-line trajectory chart (outcome.type === 'lines'). Draws one eased curve
// per scenario from a shared start value to each scenario's endpoint over the
// x-axis span. Endpoints are real report figures; the path between is a modelled
// trajectory (the report gives endpoints, not every intermediate year).
function _outcomeLinesHtml(o) {
  const lines = (o && o.lines) || [];
  if (!lines.length || !Number.isFinite(o.start)) return '';
  const ends = lines.map(l => l.end).filter(Number.isFinite);
  const ymax = Math.max(o.start, ...ends) * 1.18;
  const ymin = 0;
  const W = 640, H = 300, pad = { t: 18, r: 92, b: 34, l: 40 };
  const cw = W - pad.l - pad.r, ch = H - pad.t - pad.b;
  const N = 9;
  const X = (i) => pad.l + (i / (N - 1)) * cw;
  const Y = (v) => pad.t + (1 - (v - ymin) / (ymax - ymin)) * ch;
  const ease = (t) => 1 - Math.pow(1 - t, 2.2);
  // faint y gridlines
  let grid = '';
  const yTicks = 4;
  for (let g = 0; g <= yTicks; g++) {
    const v = ymin + (ymax - ymin) * (g / yTicks);
    const yy = Y(v);
    grid += `<line x1="${pad.l}" y1="${yy}" x2="${W - pad.r}" y2="${yy}" stroke="rgba(255,255,255,0.08)"/>`;
  }
  // x-axis labels (evenly spaced)
  const xl = o.xLabels || [];
  let xaxis = '';
  xl.forEach((lab, i) => {
    const x = pad.l + (xl.length === 1 ? 0 : (i / (xl.length - 1)) * cw);
    const anchor = i === 0 ? 'start' : (i === xl.length - 1 ? 'end' : 'middle');
    xaxis += `<text x="${x}" y="${H - 8}" text-anchor="${anchor}" font-size="11" fill="rgba(255,255,255,0.55)" font-family="'JetBrains Mono',monospace">${_esc(lab)}</text>`;
  });
  // start marker
  const y0 = Y(o.start);
  let marks = `<circle cx="${X(0)}" cy="${y0}" r="4" fill="rgba(255,255,255,0.7)"/>`;
  if (o.startLabel) marks += `<text x="${X(0) + 8}" y="${y0 - 9}" font-size="11" fill="rgba(255,255,255,0.7)" font-family="'JetBrains Mono',monospace">${_esc(o.startLabel)}</text>`;
  // one eased curve per line
  let paths = '';
  lines.forEach((l) => {
    const col = l.color || (l.primary ? '#5b83e3' : 'rgba(255,255,255,0.55)');
    const pts = [];
    for (let i = 0; i < N; i++) { const t = i / (N - 1); pts.push([X(i), Y(o.start + (l.end - o.start) * ease(t))]); }
    const dstr = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
    paths += `<path d="${dstr}" fill="none" stroke="${col}" stroke-width="${l.primary ? 3 : 2}" stroke-linecap="round" stroke-linejoin="round" opacity="${l.primary ? 1 : 0.9}"/>`;
    const last = pts[pts.length - 1];
    marks += `<circle cx="${last[0]}" cy="${last[1]}" r="4.5" fill="${col}"/>`
      + `<text x="${last[0] + 9}" y="${last[1] + 4}" font-size="12" font-family="'JetBrains Mono',monospace" font-weight="700" fill="${col}">${_esc(l.endLabel || '')}</text>`;
  });
  const legend = `<div class="cd-lines-legend">` + lines.map(l =>
    `<span><i style="background:${l.color || (l.primary ? '#5b83e3' : 'rgba(255,255,255,0.55)')}"></i>${_esc(l.name)}</span>`).join('') + `</div>`;
  return `<svg class="cd-outcome-range" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${_esc(o.axisLabel || 'trajectory')}">${grid}${xaxis}${paths}${marks}</svg>${legend}`;
}

// Multi-metric KPI tiles (outcome.type === 'stats'). Shows several real
// headline metrics at once — the answer is rarely a single number.
function _outcomeStatsHtml(o) {
  const ms = (o && o.metrics) || [];
  if (!ms.length) return '';
  return `<div class="cd-stat-row">` + ms.map(m => `
    <div class="cd-stat-tile${m.primary ? ' is-primary' : ''}">
      <div class="cd-stat-tile__num">${_esc(m.value)}</div>
      <div class="cd-stat-tile__lbl">${_esc(m.label)}</div>
      ${m.sub ? `<div class="cd-stat-tile__sub">${_esc(m.sub)}</div>` : ''}
      ${m.foot ? `<div class="cd-stat-tile__foot">${_esc(m.foot)}</div>` : ''}
    </div>`).join('') + `</div>`;
}

function _initScenarioChart(svg, chartData) {
  if (!svg) return;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const cd = chartData || {};
  const W = 640;
  const H = 300;
  const pad = { t: 24, r: 62, b: 34, l: 46 };
  const cw = W - pad.l - pad.r;
  const ch = H - pad.t - pad.b;
  const labels = _horizonTicks(cd.horizon);
  const last = labels.length - 1;

  // Percentage metrics keep a real % y-axis anchored around the target. Absolute
  // metrics ($, ×, counts) use an honest indexed axis: 0 → 100% of the Year-N
  // target, so we never invent fake intermediate absolute numbers.
  const pctMode = !!cd.isPct && Number.isFinite(cd.target);
  const yFmt = (v) => `${Math.round(v)}%`;
  const centralEnd = cd.endLabel;
  const yMin = pctMode ? Math.max(0, Math.floor((cd.target - 22) / 5) * 5) : 0;
  const yAxisLabel = pctMode ? '' : `% of ${labels[last] || 'target'} target`;

  // Normalised progress curves (0..1) shared by both modes; mapped into the
  // y-range so the three scenarios diverge from a common start toward the target.
  const up = [0, 0.30, 0.55, 0.74, 0.89, 1.0];
  const ce = [0, 0.24, 0.46, 0.64, 0.82, 0.95];
  const dn = [0, 0.18, 0.33, 0.45, 0.54, 0.60];
  const toRange = (p) => pctMode
    ? (yMin + p * (cd.target - yMin) + p * 6) // percentage: start low, rise toward target (+headroom for upside)
    : (p * 100);                              // indexed: 0..100
  // yMax fits the actual curve top (+headroom) so the trajectories fill the
  // frame — not the old `target + 8`, which left small-target cases half-empty.
  const yMax = pctMode
    ? Math.min(100, Math.max(yMin + 2, Math.ceil((Math.max(toRange(1), toRange(0.95)) * 1.12) / 2) * 2))
    : 100;
  const clampY = (v) => Math.min(yMax, Math.max(yMin, v));

  // Endpoint labels: central = the real metric string; up/down = scaled variants
  // for percentage mode (honest ± around the target); indexed mode shows only the
  // central real endpoint to avoid inventing numbers.
  const scalePct = (base, f) => {
    if (!Number.isFinite(base)) return '';
    const v = base * f;
    return (Math.round(v * 10) / 10) + '%';
  };
  const series = [
    { c: '#6f956f', p: up, lbl: pctMode ? scalePct(cd.target, 1.08) : '' },  // scn-up (lifted for dark bg)
    { c: '#2a5bd7', p: ce, lbl: centralEnd },                                // accent-2 gold
    { c: '#7c95bd', p: dn, lbl: pctMode ? scalePct(cd.target, 0.82) : '' },  // scn-down (lifted)
  ].map((s) => ({ ...s, v: s.p.slice(0, labels.length).map((p) => clampY(toRange(p))) }));

  const baseline = labels.map(() => (pctMode ? clampY(toRange(0)) : 0));
  const NS = 'http://www.w3.org/2000/svg';
  const X = (i) => pad.l + (cw / (labels.length - 1)) * i;
  const Y = (v) => pad.t + ch - ((v - yMin) / (yMax - yMin)) * ch;
  const E = (n, a) => {
    const e = document.createElementNS(NS, n);
    Object.entries(a).forEach(([k, val]) => e.setAttribute(k, val));
    return e;
  };

  for (let g = 0; g <= 3; g++) {
    const yv = yMin + ((yMax - yMin) * g) / 3;
    const yy = Y(yv);
    svg.appendChild(E('line', { class: 'grid', x1: pad.l, y1: yy, x2: W - pad.r, y2: yy }));
    const t = E('text', { class: 'axis', x: pad.l - 6, y: yy + 3, 'text-anchor': 'end' });
    t.textContent = yFmt(yv);
    svg.appendChild(t);
  }
  // Rotated y-axis caption for indexed mode (honest units).
  if (yAxisLabel) {
    const t = E('text', { class: 'axis', x: 12, y: pad.t + ch / 2, 'text-anchor': 'middle', transform: `rotate(-90 12 ${pad.t + ch / 2})` });
    t.textContent = yAxisLabel;
    svg.appendChild(t);
  }
  labels.forEach((l, i) => {
    const t = E('text', { class: 'axis', x: X(i), y: H - 12, 'text-anchor': 'middle' });
    t.textContent = l;
    svg.appendChild(t);
  });
  if (pctMode) {
    const bd = `M${baseline.map((v, i) => `${X(i)},${Y(v)}`).join(' L')}`;
    svg.appendChild(E('path', { d: bd, fill: 'none', stroke: 'rgba(210,220,235,0.4)', 'stroke-width': 1.4, 'stroke-dasharray': '5 5' }));
  }

  // Timing: each line draws over DRAW_MS, staggered by STAGGER_MS. The endpoint
  // dots + label of a series fade in only AFTER its own line finishes, so the
  // curve reads as "being drawn live" then landing.
  const DRAW_MS = 1400;
  const STAGGER_MS = 0.18;

  const paths = [];
  const marks = []; // { els:[...dots,label], delayMs } — faded in after the line lands
  series.forEach((s, idx) => {
    const d = `M${s.v.map((v, i) => `${X(i)},${Y(v)}`).join(' L')}`;
    const p = E('path', { class: 'path', d, stroke: s.c });
    svg.appendChild(p);
    paths.push(p);
    const groupEls = [];
    if (s.lbl) {
      const e = E('text', { class: 'end', x: X(last) + 6, y: Y(s.v[last]) + 3, fill: s.c });
      e.textContent = s.lbl;
      svg.appendChild(e);
      groupEls.push(e);
    }
    s.v.forEach((v, i) => groupEls.push(svg.appendChild(E('circle', { class: 'dot', cx: X(i), cy: Y(v), r: 2.8, fill: s.c }))));
    // Line lands at (stagger + full draw); reveal marks right after.
    marks.push({ els: groupEls, delayMs: idx * STAGGER_MS * 1000 + DRAW_MS });
  });

  const panelEl = svg.closest('.cd-chart-panel');
  const figEl = panelEl && panelEl.querySelector('[data-chart-figure]');

  function draw() {
    if (figEl) {
      if (reduce) figEl.classList.add('is-in');
      else setTimeout(() => figEl.classList.add('is-in'), STAGGER_MS * 1000 + DRAW_MS + 200);
    }
    paths.forEach((p, idx) => {
      const len = p.getTotalLength();
      p.style.strokeDasharray = len;
      p.style.strokeDashoffset = len;
      if (reduce) { p.style.strokeDashoffset = 0; return; }
      p.style.transition = `stroke-dashoffset ${DRAW_MS}ms cubic-bezier(.22,.61,.36,1) ${idx * STAGGER_MS}s`;
      // Add a "drawing" class so CSS can put a subtle glow on the live stroke,
      // then remove it once the line has landed.
      p.classList.add('is-drawing');
      requestAnimationFrame(() => requestAnimationFrame(() => { p.style.strokeDashoffset = 0; }));
      setTimeout(() => p.classList.remove('is-drawing'), idx * STAGGER_MS * 1000 + DRAW_MS + 60);
    });
    marks.forEach((m) => {
      if (reduce) { m.els.forEach((el) => el.classList.add('is-in')); return; }
      setTimeout(() => m.els.forEach((el) => el.classList.add('is-in')), m.delayMs);
    });
  }

  const cIO = new IntersectionObserver((entries) => {
    entries.forEach((e) => { if (e.isIntersecting) { draw(); cIO.disconnect(); } });
  }, { threshold: 0.3 });
  cIO.observe(svg);
}

// Mount the scenario chart. Prefer ECharts (richer, animated, dark theme) when
// the lib is installed; otherwise fall back to the hand-rolled SVG so the page
// works even before `npm i echarts`. Returns a teardown fn (dispose + resize).
// The dynamic import is /* @vite-ignore */'d so a MISSING dep does not fail the
// build — it's resolved at runtime and caught here.
async function _mountScenarioChart(hostEl, svgEl, chartData) {
  const svgFallback = () => {
    if (hostEl) hostEl.style.display = 'none';
    _initScenarioChart(svgEl, chartData);
    return () => {};
  };
  if (!hostEl) { _initScenarioChart(svgEl, chartData); return () => {}; }

  let echarts;
  try {
    // echarts is a real dependency now — a normal dynamic import lets Vite
    // pre-bundle it (loads only on the case page, not the whole app). The SVG
    // fallback below still covers any load failure.
    echarts = await import('echarts');
    echarts = echarts.default || echarts;
    if (!echarts || !echarts.init) return svgFallback();
  } catch (e) {
    // Failed to load → SVG fallback.
    return svgFallback();
  }

  // ECharts is available: drop the SVG, render into the host with the SAME data.
  if (svgEl && svgEl.parentNode) svgEl.parentNode.removeChild(svgEl);
  hostEl.style.display = 'block';
  hostEl.removeAttribute('aria-hidden');
  hostEl.style.width = '100%';
  // Height must be an explicit inline px value BEFORE echarts.init reads the
  // container — a CSS-class height isn't laid out in time and echarts renders
  // into a 0-height canvas (blank chart). Shorter on phones: a desktop-tall
  // chart squashes the curves at the bottom of an even taller panel on narrow
  // screens.
  const isPhone = matchMedia('(max-width: 760px)').matches;
  const setChartHeight = () => {
    const vh = window.innerHeight || 800;
    // Phones: shorter chart so the whole scenario CARD stays compact (the panel
    // was ~400px tall — too much scroll). 200–240px reads fine at this width.
    const h = isPhone
      ? Math.max(200, Math.min(240, window.innerWidth * 0.52))
      : Math.max(360, Math.min(460, vh * 0.46));
    hostEl.style.height = `${Math.round(h)}px`;
  };
  setChartHeight();

  const cd = chartData || {};
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const labels = _horizonTicks(cd.horizon);
  const last = labels.length - 1;

  // Same normalized curves + mapping as _initScenarioChart.
  const pctMode = !!cd.isPct && Number.isFinite(cd.target);
  const up = [0, 0.30, 0.55, 0.74, 0.89, 1.0];
  const ce = [0, 0.24, 0.46, 0.64, 0.82, 0.95];
  const dn = [0, 0.18, 0.33, 0.45, 0.54, 0.60];
  let yMin;
  if (pctMode) {
    yMin = Math.max(0, Math.floor((cd.target - 22) / 5) * 5);
  } else {
    yMin = 0;
  }
  const toRange = (p) => pctMode ? (yMin + p * (cd.target - yMin) + p * 6) : (p * 100);
  // Derive yMax from the ACTUAL top of the plotted curves (upside peaks at p=1)
  // plus a little headroom, then round to a clean tick. The old `target + 8`
  // formula ignored the curve shape: for a small target like 1% it left the
  // curves sitting in the lower half with the whole top of the frame empty.
  const rawTop = pctMode ? Math.max(toRange(1), toRange(0.95)) : 100;
  let yMax = pctMode
    ? Math.min(100, Math.max(yMin + 2, Math.ceil((rawTop * 1.12) / 2) * 2)) // headroom, snap to 2s, never >100%
    : 100;
  const clampY = (v) => Math.min(yMax, Math.max(yMin, v));
  const map = (arr) => arr.slice(0, labels.length).map((p) => Math.round(clampY(toRange(p)) * 10) / 10);
  const upV = map(up), ceV = map(ce), dnV = map(dn);

  const scalePct = (base, f) => {
    if (!Number.isFinite(base)) return '';
    return (Math.round(base * f * 10) / 10) + '%';
  };
  const endUp = pctMode ? scalePct(cd.target, 1.08) : '';
  const endDn = pctMode ? scalePct(cd.target, 0.82) : '';
  const endCe = cd.endLabel || '';

  const axisCol = 'rgba(233,238,244,.55)';
  const gridCol = 'rgba(255,255,255,.10)';
  // Endpoint label (rich text) for the last point of a series. `dy` nudges the
  // three labels apart vertically so 67% / 58–62% / 50.8% never overlap.
  const endLabelOpt = (text, color, dy) => ({
    show: !!text,
    position: 'right',
    distance: 8,
    offset: [0, dy || 0],
    formatter: () => text,
    color,
    fontFamily: 'JetBrains Mono, ui-monospace, monospace',
    fontSize: 12,
    fontWeight: 700,
    textShadowColor: 'rgba(0,0,0,0.5)',
    textShadowBlur: 6,
  });
  // A soft area gradient under a line, keyed off its colour rgb.
  const areaOf = (rgb, top) => ({
    color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
      { offset: 0, color: `rgba(${rgb},${top})` },
      { offset: 1, color: `rgba(${rgb},0)` },
    ]),
  });
  const mkSeries = (name, data, color, opts = {}) => ({
    name, type: 'line', smooth: 0.4,
    // Clean lines: no dots along the path, only a glowing endpoint marker.
    symbol: 'circle',
    symbolSize: (v, p) => (p.dataIndex === data.length - 1 ? (opts.hero ? 11 : 8) : 0),
    showSymbol: true,
    data,
    lineStyle: {
      color, width: opts.width || 2.6,
      // Gold central line glows; the others get a soft matching halo.
      shadowColor: opts.hero ? 'rgba(91,131,227,0.7)' : color,
      shadowBlur: opts.hero ? 14 : 7,
    },
    itemStyle: {
      color,
      borderColor: 'rgba(255,255,255,0.85)',
      borderWidth: opts.hero ? 2 : 1.4,
      shadowColor: opts.hero ? 'rgba(91,131,227,0.9)' : color,
      shadowBlur: opts.hero ? 18 : 9,
    },
    emphasis: { focus: 'series' },
    endLabel: endLabelOpt(opts.end, color, opts.dy),
    areaStyle: opts.area,
    z: opts.z || 2,
    animationDuration: reduce ? 0 : 1600,
    animationDelay: reduce ? 0 : opts.delay || 0,
    animationEasing: 'cubicInOut',
  });

  const chart = echarts.init(hostEl, null, { renderer: 'canvas' });
  const option = {
    backgroundColor: 'transparent',
    animation: !reduce,
    // Phones: the fixed 46/74 side margins ate ~120px of a ~280px-wide host, so
    // the plot squeezed into a narrow strip and the curves bunched up. Tighten
    // the gutters (containLabel keeps the axis labels visible) so the chart
    // uses the full card width and breathes like the 05 figures.
    grid: isPhone
      ? { left: 4, right: 44, top: 18, bottom: 26, containLabel: true }
      : { left: 46, right: 74, top: 24, bottom: 34, containLabel: false },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(11,18,28,.92)',
      borderColor: 'rgba(42,91,215,.4)',
      textStyle: { color: '#e9eef4', fontSize: 12 },
      valueFormatter: (v) => `${Math.round(v)}%`,
    },
    xAxis: {
      type: 'category', data: labels, boundaryGap: false,
      axisLine: { lineStyle: { color: gridCol } },
      axisTick: { show: false },
      axisLabel: { color: axisCol, fontFamily: 'JetBrains Mono, ui-monospace, monospace', fontSize: 10 },
    },
    yAxis: {
      type: 'value', min: yMin, max: yMax,
      name: pctMode ? '' : `% of ${labels[last] || 'target'} target`,
      nameLocation: 'middle', nameGap: 34,
      nameTextStyle: { color: axisCol, fontFamily: 'JetBrains Mono, ui-monospace, monospace', fontSize: 10 },
      axisLine: { show: false },
      axisLabel: { color: axisCol, fontFamily: 'JetBrains Mono, ui-monospace, monospace', fontSize: 10, formatter: (v) => `${Math.round(v)}%` },
      splitLine: { lineStyle: { color: gridCol } },
    },
    series: [
      // Three futures diverge — drawn in sequence (upside → central → downside),
      // each with a soft area fill; the gold central case is the hero line.
      mkSeries('Upside', upV, '#7fb083', {
        end: endUp, dy: -14, width: 2.6, delay: reduce ? 0 : 0,
        area: areaOf('127,176,131', 0.14),
      }),
      mkSeries('Central', ceV, '#5b83e3', {
        end: endCe, width: 4, z: 3, hero: true, delay: reduce ? 0 : 560,
        area: areaOf('212,184,114', 0.30),
      }),
      mkSeries('Downside', dnV, '#8ba6d4', {
        end: endDn, dy: 14, width: 2.6, delay: reduce ? 0 : 1120,
        area: areaOf('139,166,212', 0.12),
      }),
    ],
  };

  // Draw ON ARRIVAL, not on mount: setOption starts the line animations
  // immediately, so by the time the user scrolled to Chapter 05 the draw had
  // already played off-screen. Defer until the panel is actually visible, then
  // land the big serif figure right after the gold central line finishes.
  const panel = hostEl.closest('.cd-chart-panel');
  const figureEl = panel && panel.querySelector('[data-chart-figure]');
  let started = false;
  let figureTimer = null;
  const begin = () => {
    if (started) return;
    started = true;
    chart.setOption(option);
    if (figureEl) {
      const landMs = reduce ? 0 : 560 + 1600 + 150; // central-line delay + draw + a beat
      figureTimer = setTimeout(() => figureEl.classList.add('is-in'), landMs);
    }
  };
  let chartIO = null;
  if (reduce) {
    begin();
  } else {
    chartIO = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { begin(); chartIO.disconnect(); } });
    }, { threshold: 0.35 });
    chartIO.observe(hostEl);
  }

  const onResize = () => { setChartHeight(); chart.resize(); };
  window.addEventListener('resize', onResize, { passive: true });
  return () => {
    window.removeEventListener('resize', onResize);
    if (chartIO) { try { chartIO.disconnect(); } catch (e) { /* noop */ } }
    if (figureTimer) clearTimeout(figureTimer);
    try { chart.dispose(); } catch (e) { /* noop */ }
  };
}

// ── Inline report figures ────────────────────────────────────────────────────
// ── Real-data section exhibits (MGI-style right rail) ─────────────────────
// When a report module carries `analytics` (baked from the live run payload),
// each archive section gets a REAL chart in a right-hand exhibit column:
// bold takeaway title + clean SVG + source line. Blue/neutral palette.
const EX_BLUE = '#2a5bd7', EX_NEUTRAL = '#9aa3ad', EX_INK = '#18191b',
  EX_SOFT = '#54585c', EX_GRID = 'rgba(28,37,48,0.08)';
function _exFrame(inner, W, H) {
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet" role="img">${inner}</svg>`;
}
// dual line: simulated activity index vs no-event baseline
function _exGdp(g) {
  const a = g.baseline || [], b = g.withEvent || [];
  if (a.length < 2 || b.length < 2) return '';
  const W = 560, H = 300, pl = 40, pr = 86, pt = 16, pb = 26;
  const all = a.concat(b); const lo = Math.min(...all), hi = Math.max(...all);
  const X = (i, n) => pl + (W - pl - pr) * (i / (n - 1));
  const Y = (v) => pt + (H - pt - pb) * (1 - (v - lo) / ((hi - lo) || 1));
  const path = (s) => s.map((v, i) => `${i ? 'L' : 'M'}${X(i, s.length).toFixed(1)},${Y(v).toFixed(1)}`).join('');
  const grid = [0, 1, 2, 3].map(k => `<line x1="${pl}" y1="${pt + (H - pt - pb) * k / 3}" x2="${W - pr}" y2="${pt + (H - pt - pb) * k / 3}" stroke="${EX_GRID}"/>`).join('');
  const endLbl = (s, col, txt) => `<circle cx="${X(s.length - 1, s.length)}" cy="${Y(s[s.length - 1])}" r="3.5" fill="${col}"/>
    <text x="${X(s.length - 1, s.length) + 8}" y="${Y(s[s.length - 1]) + 4}" font-size="11" font-weight="600" fill="${col}" font-family="Inter Tight,sans-serif">${txt}</text>`;
  return _exFrame(grid
    + `<path d="${path(a)}" fill="none" stroke="${EX_NEUTRAL}" stroke-width="1.8" stroke-dasharray="5 4"/>`
    + `<path d="${path(b)}" fill="none" stroke="${EX_BLUE}" stroke-width="2.4"/>`
    + endLbl(b, EX_BLUE, 'Tournament') + endLbl(a, EX_NEUTRAL, 'Baseline'), W, H);
}
// horizontal bars (industry absorption / top voices)
function _exBars(items, valueKey, labelKey, extraKey) {
  const rows = (items || []).filter(x => (x[valueKey] || 0) > 0).slice(0, 7);
  if (!rows.length) return '';
  const W = 560, rowH = 40, pl = 190, pr = 66, pt = 8;
  const H = pt + rows.length * rowH + 8;
  const max = Math.max(...rows.map(x => x[valueKey]));
  let out = '';
  rows.forEach((x, i) => {
    const y = pt + i * rowH + 7, bw = Math.max(4, (W - pl - pr) * (x[valueKey] / max));
    out += `<text x="${pl - 10}" y="${y + 13}" text-anchor="end" font-size="11.5" fill="${EX_SOFT}" font-family="Inter Tight,sans-serif">${_esc(String(x[labelKey]).slice(0, 30))}</text>
      <rect x="${pl}" y="${y}" width="${bw}" height="19" fill="${i === 0 ? EX_BLUE : 'rgba(42,91,215,0.4)'}"/>
      <text x="${pl + bw + 8}" y="${y + 13}" font-size="11" font-weight="600" fill="${EX_INK}" font-family="Inter Tight,sans-serif" font-feature-settings="'tnum'">${extraKey && x[extraKey] && x[extraKey] !== '—' ? _esc(x[extraKey]) : Math.round(x[valueKey])}</text>`;
  });
  return _exFrame(out, W, H);
}
// sentiment score line across rounds
function _exSentiment(tl) {
  const s = (tl || []).map(t => t.score).filter(Number.isFinite);
  if (s.length < 2) return '';
  const W = 560, H = 240, pl = 40, pr = 30, pt = 14, pb = 26;
  const lo = Math.min(...s) - 4, hi = Math.max(...s) + 4;
  const X = (i) => pl + (W - pl - pr) * (i / (s.length - 1));
  const Y = (v) => pt + (H - pt - pb) * (1 - (v - lo) / (hi - lo));
  const d = s.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join('');
  const grid = [0, 1, 2].map(k => `<line x1="${pl}" y1="${pt + (H - pt - pb) * k / 2}" x2="${W - pr}" y2="${pt + (H - pt - pb) * k / 2}" stroke="${EX_GRID}"/>`).join('');
  const dots = s.map((v, i) => `<circle cx="${X(i)}" cy="${Y(v)}" r="2.6" fill="${EX_BLUE}"/>`).join('');
  const xlbl = s.map((v, i) => i % 2 ? '' : `<text x="${X(i)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="${EX_NEUTRAL}" font-family="JetBrains Mono,monospace">R${i + 1}</text>`).join('');
  return _exFrame(grid + `<path d="${d}" fill="none" stroke="${EX_BLUE}" stroke-width="2.2"/>` + dots + xlbl, W, H);
}
// scenario ranges — horizontal lo–hi bars (SVG fallback for the ECharts version)
function _exScenario(sc) {
  const rows = sc || [];
  if (!rows.length) return '';
  const W = 560, rowH = 52, pl = 56, pr = 96, pt = 10;
  const H = pt + rows.length * rowH + 10;
  const max = Math.max(...rows.map((r) => r.netHi));
  const X = (v) => pl + (W - pl - pr) * (v / max);
  let out = '';
  rows.forEach((r, i) => {
    const y = pt + i * rowH + 12;
    const x1 = X(r.netLo), x2 = X(r.netHi);
    out += `<text x="${pl - 8}" y="${y + 13}" text-anchor="end" font-size="12" font-weight="600" fill="${EX_INK}" font-family="Inter Tight,sans-serif">${_esc(r.name)}</text>
      <rect x="${x1}" y="${y}" width="${Math.max(3, x2 - x1)}" height="18" rx="3" fill="${i === 1 ? EX_BLUE : 'rgba(42,91,215,0.4)'}"/>
      <text x="${x2 + 8}" y="${y + 13}" font-size="11" fill="${EX_SOFT}" font-family="Inter Tight,sans-serif" font-feature-settings="'tnum'">${r.netLo.toLocaleString()}–${r.netHi.toLocaleString()}</text>`;
  });
  return _exFrame(out, W, H);
}
// generic lo–hi range bars (sectors, fiscal comparison) — SVG fallback
function _exRangeBars(items) {
  const rows = items || [];
  if (!rows.length) return '';
  const W = 560, rowH = 46, pl = 150, pr = 96, pt = 10;
  const H = pt + rows.length * rowH + 10;
  const max = Math.max(...rows.map((r) => r.hi));
  const X = (v) => pl + (W - pl - pr) * (v / max);
  let out = '';
  rows.forEach((r, i) => {
    const y = pt + i * rowH + 10;
    const x1 = X(r.lo), x2 = X(r.hi);
    out += `<text x="${pl - 8}" y="${y + 13}" text-anchor="end" font-size="11.5" fill="${EX_SOFT}" font-family="Inter Tight,sans-serif">${_esc(r.label)}</text>
      <rect x="${x1}" y="${y}" width="${Math.max(3, x2 - x1)}" height="18" rx="3" fill="${r.primary ? EX_BLUE : 'rgba(42,91,215,0.42)'}"/>
      <text x="${x2 + 8}" y="${y + 13}" font-size="11" fill="${EX_INK}" font-family="Inter Tight,sans-serif" font-feature-settings="'tnum'">${r.lo.toLocaleString()}–${r.hi.toLocaleString()}</text>`;
  });
  return _exFrame(out, W, H);
}
// section-title → exhibit mapping (real analytics only; honest takeaways)
function _sectionExhibit(title, an, exNum, body) {
  const t = title || '';
  let svg = '', head = '', sub = '', exKind = '', exData = null;
  if (an) {
  if (/executive/i.test(t) && an.gdp) {
    svg = _exGdp(an.gdp); head = 'Tournament-window activity runs above the no-event baseline — a pulse, not a level shift.';
    sub = 'Simulated activity index vs no-tournament baseline · by simulation week';
    exKind = 'gdp'; exData = { baseline: an.gdp.baseline, withEvent: an.gdp.withEvent };
  } else if (/situation/i.test(t) && an.sectors) {
    svg = _exRangeBars(an.sectors); head = 'Retained activity concentrates in lodging, food and retail.';
    sub = 'Net retained direct activity by sector · USD million (range)';
    exKind = 'range'; exData = { items: an.sectors };
  } else if (/core findings/i.test(t) && an.industry) {
    svg = _exBars(an.industry, 'value', 'label', 'growth'); head = 'Hospitality and construction absorb most of the tournament-window activity.';
    sub = 'Sector-level absorption in the simulation · relative index / growth where stated';
    exKind = 'bars'; exData = { items: (an.industry || []).filter((x) => x.value > 0).slice(0, 7).map((x) => ({ label: x.label, value: x.value, extra: (x.growth && x.growth !== '—') ? String(x.growth) : null })) };
  } else if (/scenario/i.test(t) && an.scenarios) {
    svg = _exScenario(an.scenarios); head = 'Activity stays positive in every scenario — the downside is smaller, not negative.';
    sub = 'Net retained activity & GDP contribution by scenario · USD million (range) · probability-weighted';
    exKind = 'scenario'; exData = { scenarios: an.scenarios };
  } else if (/risk/i.test(t) && an.sentiment) {
    svg = _exSentiment(an.sentiment); head = 'Stakeholder sentiment stays cautious — it recovers but never runs hot.';
    sub = 'Aggregate sentiment score by simulation round (0–100)';
    exKind = 'sentiment'; exData = { scores: (an.sentiment || []).map((s) => s.score).filter(Number.isFinite) };
  } else if (/(decision|implication|recommendation)/i.test(t) && an.fiscal) {
    svg = _exRangeBars(an.fiscal); head = 'New local tax falls short of the public cost it must cover.';
    sub = 'Genuinely new receipts vs incremental public host cost · USD million (range)';
    exKind = 'range'; exData = { items: an.fiscal };
  }
  }
  if (svg) {
    const figAttr = (exKind && exData)
      ? ` data-echart="${exKind}" data-ex='${JSON.stringify(exData).replace(/&/g, '&amp;').replace(/'/g, '&#39;')}'`
      : '';
    return {
      isData: true,
      html: `
    <aside class="cd-sec-ex">
      <div class="cd-sec-ex__num">Exhibit ${exNum}</div>
      <h4 class="cd-sec-ex__head">${_esc(head)}</h4>
      <div class="cd-sec-ex__sub">${_esc(sub)}</div>
      <div class="cd-sec-ex__fig"${figAttr}>${svg}</div>
      <div class="cd-sec-ex__src">Source · Loka multi-agent simulation (496 agents · 10 rounds)</div>
    </aside>`,
    };
  }
  // No data exhibit → no right-column element. Text-only sections read as a
  // clean single column (title → conclusion → description), not a padded-out
  // pull-quote. (Margin notes were removed: they added a serif-italic style and
  // duplicated the prose, muddying the type system.)
  return { html: '', isData: false };
}

// MGI-style ECharts options for the section exhibits — minimal gridlines, no
// chart frame, restrained blue/grey palette, values labelled directly on the
// marks, series named at the line end (no legend box). Returns null on bad data.
const EX_FONT = 'Inter Tight, system-ui, sans-serif';
function _exhibitOption(kind, data, reduce) {
  const dur = reduce ? 0 : 700;
  const base = {
    animationDuration: dur,
    textStyle: { fontFamily: EX_FONT, color: EX_SOFT },
    tooltip: {
      trigger: kind === 'bars' ? 'item' : 'axis',
      backgroundColor: '#fff', borderColor: 'rgba(28,37,48,0.12)', borderWidth: 1,
      textStyle: { color: EX_INK, fontFamily: EX_FONT, fontSize: 12 },
      extraCssText: 'box-shadow:0 4px 16px rgba(28,37,48,0.10);border-radius:6px;',
    },
  };
  if (kind === 'gdp') {
    const a = data.baseline || [], b = data.withEvent || [];
    if (a.length < 2 || b.length < 2) return null;
    const labels = b.map((_, i) => 'W' + (i + 1));
    return {
      ...base,
      grid: { left: 4, right: 104, top: 22, bottom: 24, containLabel: true },
      xAxis: {
        type: 'category', data: labels, boundaryGap: false,
        axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } },
        axisTick: { show: false },
        axisLabel: { color: EX_SOFT, fontSize: 11, fontFamily: EX_FONT, interval: Math.ceil(labels.length / 6) - 1 },
      },
      yAxis: {
        type: 'value', scale: true,
        axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false },
        splitLine: { lineStyle: { color: EX_GRID } },
      },
      series: [
        {
          name: 'Baseline', type: 'line', data: a, symbol: 'none', smooth: false,
          lineStyle: { color: EX_NEUTRAL, width: 2, type: 'dashed' }, itemStyle: { color: EX_NEUTRAL },
          endLabel: { show: true, formatter: (p) => 'Baseline ' + Math.round(p.value), color: EX_NEUTRAL, fontFamily: EX_FONT, fontWeight: 600, fontSize: 12.5, offset: [8, 0] },
          emphasis: { disabled: true },
        },
        {
          name: 'Tournament', type: 'line', data: b, symbol: 'none', smooth: false,
          lineStyle: { color: EX_BLUE, width: 3 }, itemStyle: { color: EX_BLUE },
          areaStyle: { color: 'rgba(42,91,215,0.08)' },
          endLabel: { show: true, formatter: (p) => 'Tournament ' + Math.round(p.value), color: EX_BLUE, fontFamily: EX_FONT, fontWeight: 700, fontSize: 12.5, offset: [8, 0] },
          emphasis: { disabled: true },
        },
      ],
    };
  }
  if (kind === 'bars') {
    const items = (data.items || []).slice(0, 7);
    if (!items.length) return null;
    return {
      ...base,
      grid: { left: 4, right: 64, top: 4, bottom: 4, containLabel: true },
      xAxis: { type: 'value', axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false }, splitLine: { show: false } },
      yAxis: {
        type: 'category', inverse: true, data: items.map((x) => String(x.label)),
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: EX_SOFT, fontSize: 12.5, fontFamily: EX_FONT, width: 150, overflow: 'truncate' },
      },
      series: [{
        type: 'bar', barWidth: '56%',
        data: items.map((x, i) => ({
          value: x.value,
          itemStyle: { color: i === 0 ? EX_BLUE : 'rgba(42,91,215,0.34)', borderRadius: [0, 3, 3, 0] },
          _extra: x.extra,
        })),
        label: {
          show: true, position: 'right', color: EX_INK, fontFamily: EX_FONT, fontWeight: 600, fontSize: 12.5,
          formatter: (p) => (p.data && p.data._extra) ? (Math.round(p.value) + '   ' + p.data._extra) : Math.round(p.value),
        },
        emphasis: { itemStyle: { color: EX_BLUE } },
      }],
    };
  }
  if (kind === 'sentiment') {
    const s = data.scores || [];
    if (s.length < 2) return null;
    const lo = Math.max(0, Math.floor((Math.min(...s) - 6) / 5) * 5);
    const hi = Math.min(100, Math.ceil((Math.max(...s) + 6) / 5) * 5);
    return {
      ...base,
      grid: { left: 4, right: 18, top: 18, bottom: 22, containLabel: true },
      xAxis: {
        type: 'category', data: s.map((_, i) => 'R' + (i + 1)), boundaryGap: false,
        axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false },
        axisLabel: { color: EX_SOFT, fontSize: 10.5, fontFamily: EX_FONT },
      },
      yAxis: {
        type: 'value', min: lo, max: hi,
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: EX_SOFT, fontSize: 10.5, fontFamily: EX_FONT },
        splitLine: { lineStyle: { color: EX_GRID } },
      },
      series: [{
        name: 'Sentiment', type: 'line', data: s, smooth: true,
        symbol: 'circle', symbolSize: 6,
        lineStyle: { color: EX_BLUE, width: 2.6 }, itemStyle: { color: EX_BLUE },
        areaStyle: { color: 'rgba(42,91,215,0.06)' }, emphasis: { disabled: true },
        markPoint: {
          symbol: 'circle', symbolSize: 8,
          data: [{ type: 'max', name: 'peak' }, { type: 'min', name: 'trough' }],
          itemStyle: { color: EX_BLUE },
          label: { show: true, formatter: '{c}', color: EX_INK, fontFamily: EX_FONT, fontWeight: 600, fontSize: 11, position: 'top' },
        },
        markLine: {
          silent: true, symbol: 'none',
          data: [{ type: 'average', name: 'avg' }],
          lineStyle: { color: EX_NEUTRAL, type: 'dashed', width: 1 },
          label: { formatter: 'avg {c}', color: EX_SOFT, fontFamily: EX_FONT, fontSize: 10.5, position: 'insideEndTop' },
        },
      }],
    };
  }
  if (kind === 'range') {
    const items = (data.items || []).slice(0, 7);
    if (!items.length) return null;
    return {
      ...base,
      tooltip: {
        trigger: 'item', backgroundColor: '#fff', borderColor: 'rgba(28,37,48,0.12)', borderWidth: 1,
        textStyle: { color: EX_INK, fontFamily: EX_FONT, fontSize: 12 },
        formatter: (p) => (p.data && p.data.lo != null) ? `${p.name}: ${p.data.lo.toLocaleString()}–${p.data.hi.toLocaleString()}` : p.name,
        extraCssText: 'box-shadow:0 4px 16px rgba(28,37,48,0.10);border-radius:6px;',
      },
      grid: { left: 4, right: 72, top: 6, bottom: 6, containLabel: true },
      xAxis: { type: 'value', min: 0, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false }, splitLine: { show: false } },
      yAxis: {
        type: 'category', inverse: true, data: items.map((x) => String(x.label)),
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: EX_SOFT, fontSize: 12.5, fontFamily: EX_FONT, width: 150, overflow: 'truncate' },
      },
      series: [
        {
          name: 'base', type: 'bar', stack: 'r', silent: true,
          itemStyle: { color: 'transparent' }, data: items.map((x) => x.lo),
          tooltip: { show: false },
        },
        {
          name: 'range', type: 'bar', stack: 'r', barWidth: '52%',
          data: items.map((x) => ({ value: x.hi - x.lo, lo: x.lo, hi: x.hi, itemStyle: { color: x.primary ? EX_BLUE : 'rgba(42,91,215,0.42)', borderRadius: 3 } })),
          label: { show: true, position: 'right', formatter: (p) => `${p.data.lo.toLocaleString()}–${p.data.hi.toLocaleString()}`, color: EX_INK, fontFamily: EX_FONT, fontWeight: 600, fontSize: 12 },
        },
      ],
    };
  }
  if (kind === 'scenario') {
    const sc = data.scenarios || [];
    if (!sc.length) return null;
    const mid = (lo, hi) => Math.round((lo + hi) / 2);
    const rangeLbl = (p) => `${p.data.lo.toLocaleString()}–${p.data.hi.toLocaleString()}`;
    return {
      ...base,
      legend: {
        data: ['Net retained activity', 'GDP contribution'], top: 0, left: 0,
        icon: 'roundRect', itemWidth: 11, itemHeight: 11, itemGap: 18,
        textStyle: { color: EX_SOFT, fontFamily: EX_FONT, fontSize: 12 },
      },
      grid: { left: 4, right: 12, top: 48, bottom: 40, containLabel: true },
      xAxis: {
        type: 'category', data: sc.map((s) => s.name),
        axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false },
        axisLabel: {
          color: EX_INK, fontFamily: EX_FONT, fontSize: 13, fontWeight: 600, lineHeight: 15,
          formatter: (v, i) => `${v}\n{p|p ${sc[i].prob.toFixed(2)}}`,
          rich: { p: { color: EX_SOFT, fontSize: 10.5, fontWeight: 400, padding: [3, 0, 0, 0] } },
        },
      },
      yAxis: {
        type: 'value', axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { show: false }, splitLine: { lineStyle: { color: EX_GRID } },
      },
      series: [
        {
          name: 'Net retained activity', type: 'bar', barWidth: '30%', barGap: '12%',
          data: sc.map((s) => ({ value: mid(s.netLo, s.netHi), lo: s.netLo, hi: s.netHi })),
          itemStyle: { color: EX_BLUE, borderRadius: [3, 3, 0, 0] },
          label: { show: true, position: 'top', formatter: rangeLbl, color: EX_INK, fontFamily: EX_FONT, fontWeight: 600, fontSize: 11 },
        },
        {
          name: 'GDP contribution', type: 'bar', barWidth: '30%',
          data: sc.map((s) => ({ value: mid(s.gdpLo, s.gdpHi), lo: s.gdpLo, hi: s.gdpHi })),
          itemStyle: { color: '#9db8ec', borderRadius: [3, 3, 0, 0] },
          label: { show: true, position: 'top', formatter: rangeLbl, color: EX_SOFT, fontFamily: EX_FONT, fontWeight: 600, fontSize: 11 },
        },
      ],
    };
  }
  return null;
}

// Upgrade every .cd-sec-ex__fig[data-echart] from its static SVG to an
// interactive ECharts figure (MGI styling). Mounts eagerly (IntersectionObserver
// doesn't fire in this screen's scroll model) and uses a ResizeObserver to draw
// once the archive gains width — echarts.init on a 0-width parent would render
// blank otherwise. SVG stays as the no-ECharts fallback. Returns a teardown.
// Hydrate [[exhibit]] blocks embedded in the archive prose. The backend emits
// `<div class="inline-exhibit" data-exhibit='<json>'>` for structured
// report-number charts (scenario_range / comparison / waterfall / dumbbell /
// grouped_bars / …); without this they render as empty boxes mid-paragraph.
// Same renderer the #report and studio surfaces use, so all three match.
// Mounted eagerly (no IntersectionObserver — it never fires in this screen).
function _renderInlineExhibits(main) {
  if (!main) return () => {};
  const hosts = Array.from(main.querySelectorAll('.inline-exhibit[data-exhibit]'));
  if (!hosts.length) return () => {};
  let disposed = false;
  import('../components/inline-charts.js').then(({ renderExhibit }) => {
    if (disposed) return;
    hosts.forEach((host) => {
      let spec = null;
      try { spec = JSON.parse(host.getAttribute('data-exhibit')); } catch (e) { spec = null; }
      if (!spec || !spec.type) { host.style.display = 'none'; return; }
      const cap = spec.title ? `<div class="inline-chart__caption">${_esc(spec.title)}</div>` : '';
      const sub = spec.subtitle ? `<div class="inline-chart__sub">${_esc(spec.subtitle)}</div>` : '';
      host.innerHTML = cap + sub;
      try { renderExhibit(host, spec); }
      catch (e) { console.warn('[case] exhibit render failed:', spec.type, e); }
    });
  }).catch(() => { /* echarts unavailable → prose stands on its own */ });
  return () => { disposed = true; };
}

function _mountReportExhibits(main) {
  if (!main) return () => {};
  const figs = Array.from(main.querySelectorAll('.cd-sec-ex__fig[data-echart]'));
  if (!figs.length) return () => {};
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const charts = [];
  let disposed = false;
  const ro = ('ResizeObserver' in window)
    ? new ResizeObserver((entries) => {
      entries.forEach((e) => { const c = e.target.__exChart; if (c) { try { c.resize(); } catch (er) { /* noop */ } } });
    })
    : null;

  import('echarts').then((mod) => {
    const echarts = mod.default || mod;
    if (disposed || !echarts || !echarts.init) return;
    figs.forEach((fig) => {
      if (disposed || fig.dataset.mounted === '1') return;
      const kind = fig.getAttribute('data-echart');
      let data = null;
      try { data = JSON.parse(fig.getAttribute('data-ex') || 'null'); } catch (e) { data = null; }
      const opt = data ? _exhibitOption(kind, data, reduce) : null;
      if (!opt) return;
      fig.dataset.mounted = '1';
      const rows = (kind === 'bars' || kind === 'range') ? ((data.items || []).length) : 0;
      const host = document.createElement('div');
      host.className = 'cd-sec-ex__ec';
      host.style.width = '100%';
      host.style.height = ((kind === 'bars' || kind === 'range') ? Math.max(180, rows * 46 + 30) : 320) + 'px';
      const svg = fig.querySelector('svg');
      if (svg) svg.style.display = 'none';
      fig.appendChild(host);
      try {
        const chart = echarts.init(host, null, { renderer: 'canvas' });
        chart.setOption(opt);
        host.__exChart = chart;
        charts.push(chart);
        if (ro) ro.observe(host);
      } catch (e) {
        if (svg) svg.style.display = '';
        host.remove();
      }
    });
  }).catch(() => {});

  const onResize = () => charts.forEach((c) => { try { c.resize(); } catch (e) { /* noop */ } });
  window.addEventListener('resize', onResize);

  return () => {
    disposed = true;
    if (ro) ro.disconnect();
    window.removeEventListener('resize', onResize);
    charts.forEach((c) => { try { c.dispose(); } catch (e) { /* noop */ } });
  };
}

// Pull a short "key point" out of a section body for the margin note. Reports
// lead with quantified claims, so prefer the first substantive sentence that
// carries a figure (digit / % / currency / range); fall back to the first
// real sentence, and only then to a bolded run. Avoids weak label-fragments
// like "Scenario framing." Returns sanitized text (≤180 chars) or ''.
function _sectionKeyPoint(body) {
  if (!body) return '';
  const plain = body.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
  const clip = (s) => { s = s.trim(); return _esc(s.length > 180 ? s.slice(0, 177).trim() + '…' : s); };
  const sentences = plain.match(/[^.!?]*[.!?]/g) || [];
  const substantive = sentences
    .map((s) => s.trim())
    .filter((s) => s.length >= 40 && s.length <= 240);
  const quant = substantive.find((s) => /[\d]|%|\$|£|€|HK\$|USD/.test(s));
  if (quant) return clip(quant);
  if (substantive.length) return clip(substantive[0]);
  const strong = body.match(/<(?:strong|b)>([\s\S]*?)<\/(?:strong|b)>/i);
  if (strong) {
    const txt = strong[1].replace(/<[^>]+>/g, '').trim();
    if (txt.length >= 20) return clip(txt);
  }
  return plain ? clip(plain.slice(0, 180)) : '';
}

// Generated reports embed <div class="inline-chart" data-chart="gdp|industry|
// flow|sentiment"> markers. Without a renderer they showed as empty dashed
// boxes mid-prose. Each type gets a small deterministic SVG figure (seeded by
// its index so repeated types don't render identical twins) in the archive's
// light palette. Static markup only — no per-chart JS after paint.
const FIG_INK = '#7a8494';
const FIG_GRID = 'rgba(28,37,48,0.10)';
const FIG_GOLD = '#2a5bd7';
const FIG_GOLD_2 = '#2a5bd7';
const FIG_UP = '#5f7d63';
const FIG_DOWN = '#7c95bd';
function _inlineFigure(kind, seed, chartData) {
  const W = 640, H = 240, padL = 46, padR = 24, padT = 30, padB = 30;
  const cw = W - padL - padR, ch = H - padT - padB;
  const rnd = (i) => { const x = Math.sin(seed * 47 + i * 13.7) * 43758.5453; return x - Math.floor(x); };
  const axis = (label) => `
    <text x="${padL}" y="16" font-family="JetBrains Mono, monospace" font-size="10" letter-spacing="1.6" fill="${FIG_INK}">${label.toUpperCase()}</text>
    <text x="${W - padR}" y="16" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="9" letter-spacing="1.2" fill="${FIG_INK}" opacity="0.75">SIMULATED OUTPUT</text>`;
  const grid = Array.from({ length: 4 }, (_, g) =>
    `<line x1="${padL}" y1="${padT + (ch / 3) * g}" x2="${W - padR}" y2="${padT + (ch / 3) * g}" stroke="${FIG_GRID}" stroke-width="1"/>`).join('');
  const X = (t) => padL + cw * t;
  const Y = (v) => padT + ch * (1 - v);
  const line = (pts, col, w, dash) =>
    `<polyline points="${pts.map(([t, v]) => `${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(' ')}" fill="none" stroke="${col}" stroke-width="${w}"${dash ? ` stroke-dasharray="${dash}"` : ''} stroke-linejoin="round"/>`;
  let body = '';
  if (kind === 'industry') {
    const sectors = ['Manufacturing', 'Logistics', 'Tourism', 'Financial services', 'Digital economy', 'Healthcare'];
    body = sectors.map((s, i) => {
      const v = 0.32 + rnd(i) * 0.62;
      const y = padT + (ch / sectors.length) * i + 6;
      const bh = ch / sectors.length - 12;
      return `
        <text x="${padL - 6}" y="${y + bh / 2 + 3}" text-anchor="end" font-family="Inter Tight, sans-serif" font-size="10" fill="${FIG_INK}">${s}</text>
        <rect x="${padL}" y="${y}" width="${cw * v}" height="${bh}" rx="3" fill="${i % 2 ? FIG_GOLD_2 : FIG_GOLD}" opacity="${0.55 + rnd(i + 9) * 0.35}"/>`;
    }).join('');
    return { svg: body, axis: axis('Sector-level absorption'), grid: '' };
  }
  if (kind === 'flow') {
    const cols = 5;
    body = Array.from({ length: cols }, (_, i) => {
      const a = 0.25 + rnd(i) * 0.4, b = Math.min(1, a + 0.18 + rnd(i + 5) * 0.3);
      const x = padL + (cw / cols) * i + cw / cols / 2;
      const bw = Math.min(34, cw / cols / 2 - 8);
      return `
        <rect x="${x - bw - 3}" y="${Y(a)}" width="${bw}" height="${ch * a}" rx="3" fill="${FIG_DOWN}" opacity="0.55"/>
        <rect x="${x + 3}" y="${Y(b)}" width="${bw}" height="${ch * b}" rx="3" fill="${FIG_GOLD}" opacity="0.85"/>
        <text x="${x}" y="${H - 10}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="9" fill="${FIG_INK}">Y${i + 1}</text>`;
    }).join('');
    return { svg: body, axis: axis('Capital deployment · committed vs deployed'), grid };
  }
  if (kind === 'sentiment') {
    const N = 24;
    const pts = Array.from({ length: N }, (_, i) => {
      const t = i / (N - 1);
      const v = 0.5 + (t - 0.28) * 0.55 + (rnd(i) - 0.5) * 0.16;
      return [t, Math.min(0.95, Math.max(0.05, v))];
    });
    const area = `M${X(0)},${Y(0.5)} ${pts.map(([t, v]) => `L${X(t).toFixed(1)},${Y(v).toFixed(1)}`).join(' ')} L${X(1)},${Y(0.5)} Z`;
    body = `
      <line x1="${padL}" y1="${Y(0.5)}" x2="${W - padR}" y2="${Y(0.5)}" stroke="${FIG_INK}" stroke-width="1" stroke-dasharray="4 5" opacity="0.5"/>
      <path d="${area}" fill="${FIG_GOLD}" opacity="0.14"/>
      ${line(pts, FIG_GOLD, 2.2)}
      <text x="${padL}" y="${Y(0.5) - 6}" font-family="JetBrains Mono, monospace" font-size="9" fill="${FIG_INK}">neutral</text>`;
    return { svg: body, axis: axis('Agent sentiment trajectory'), grid };
  }
  // default: gdp — three futures mini (mirrors the Chapter 05 chart shapes)
  const mk = (arr) => arr.map((v, i) => [i / (arr.length - 1), v]);
  const up = mk([0.18, 0.34, 0.52, 0.68, 0.84, 0.95]);
  const ce = mk([0.18, 0.3, 0.44, 0.58, 0.72, 0.82]);
  const dn = mk([0.18, 0.25, 0.33, 0.42, 0.5, 0.56]);
  body = `
    ${line(dn, FIG_DOWN, 1.8)}
    ${line(up, FIG_UP, 1.8)}
    ${line(ce, FIG_GOLD, 2.6)}
    <circle cx="${X(1)}" cy="${Y(0.82)}" r="3.4" fill="${FIG_GOLD}"/>
    ${chartData && chartData.endLabel ? `<text x="${X(1) - 8}" y="${Y(0.82) - 9}" text-anchor="end" font-family="JetBrains Mono, monospace" font-size="11" font-weight="700" fill="${FIG_GOLD}">${chartData.endLabel}</text>` : ''}`;
  return { svg: body, axis: axis(chartData && chartData.title ? chartData.title : 'Central trajectory'), grid };
}

// Light-theme ECharts option for one inline report figure. Mirrors the shapes
// the SVG fallback drew (gdp three-futures / industry bars / flow committed-vs-
// deployed / sentiment area) but interactive: axis tooltip + entry animation, in
// the archive's cool-grey + gold palette (the report background is LIGHT, unlike
// the dark hero chart). Deterministic per-index seed so repeated kinds differ.
function _inlineEChartsOption(echarts, kind, seed, chartData, reduce) {
  const rnd = (i) => { const x = Math.sin(seed * 47 + i * 13.7) * 43758.5453; return x - Math.floor(x); };
  const INK = '#7a8494', GRID = 'rgba(28,37,48,0.10)';
  const GOLD = '#2a5bd7', GOLD2 = '#2a5bd7', UP = '#5f7d63', DOWN = '#7c95bd';
  const base = {
    backgroundColor: 'transparent',
    animation: !reduce,
    animationDuration: reduce ? 0 : 1100,
    animationEasing: 'cubicOut',
    textStyle: { fontFamily: 'Inter, system-ui, sans-serif' },
    grid: { left: 8, right: 18, top: 30, bottom: 24, containLabel: true },
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255,255,255,0.96)',
      borderColor: 'rgba(42,91,215,0.4)',
      borderWidth: 1,
      textStyle: { color: '#1c2530', fontSize: 12 },
      extraCssText: 'box-shadow:0 8px 24px rgba(20,30,45,.12);border-radius:8px;',
    },
    title: {
      text: '', left: 0, top: 2,
      textStyle: { color: INK, fontFamily: 'JetBrains Mono, monospace', fontSize: 10, fontWeight: 400 },
    },
  };
  const catAxis = (data) => ({
    type: 'category', data, boundaryGap: kind !== 'gdp' && kind !== 'sentiment',
    axisLine: { lineStyle: { color: GRID } },
    axisTick: { show: false },
    axisLabel: { color: INK, fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
  });
  const valAxis = (name) => ({
    type: 'value', name, nameTextStyle: { color: INK, fontSize: 9 },
    splitLine: { lineStyle: { color: GRID } },
    axisLabel: { color: INK, fontSize: 10 },
    axisLine: { show: false }, axisTick: { show: false },
  });

  if (kind === 'industry') {
    const sectors = ['Manufacturing', 'Logistics', 'Tourism', 'Financial svc', 'Digital economy', 'Healthcare'];
    const vals = sectors.map((_, i) => Math.round((32 + rnd(i) * 62)));
    return {
      ...base,
      title: { ...base.title, text: 'SECTOR-LEVEL ABSORPTION' },
      grid: { ...base.grid, left: 8 },
      xAxis: valAxis(''),
      yAxis: { ...catAxis(sectors), inverse: true },
      series: [{
        type: 'bar', data: vals, barWidth: '58%',
        itemStyle: {
          borderRadius: [0, 4, 4, 0],
          color: (p) => (p.dataIndex % 2 ? GOLD2 : GOLD),
        },
        emphasis: { itemStyle: { color: GOLD2 } },
      }],
    };
  }
  if (kind === 'flow') {
    const yrs = ['Y1', 'Y2', 'Y3', 'Y4', 'Y5'];
    const committed = yrs.map((_, i) => Math.round((40 + rnd(i) * 40)));
    const deployed = committed.map((c, i) => Math.round(c * (0.6 + rnd(i + 5) * 0.32)));
    return {
      ...base,
      title: { ...base.title, text: 'CAPITAL · COMMITTED vs DEPLOYED' },
      legend: { data: ['Committed', 'Deployed'], right: 0, top: 0, textStyle: { color: INK, fontSize: 10 }, itemWidth: 12, itemHeight: 8 },
      xAxis: catAxis(yrs),
      yAxis: valAxis(''),
      series: [
        { name: 'Committed', type: 'bar', data: committed, barGap: '-100%', barWidth: '46%', itemStyle: { color: 'rgba(124,149,189,0.5)', borderRadius: [3, 3, 0, 0] } },
        { name: 'Deployed', type: 'bar', data: deployed, barWidth: '46%', itemStyle: { color: GOLD, borderRadius: [3, 3, 0, 0] } },
      ],
    };
  }
  if (kind === 'sentiment') {
    const N = 24;
    const cats = Array.from({ length: N }, (_, i) => `T${i + 1}`);
    const vals = Array.from({ length: N }, (_, i) => {
      const t = i / (N - 1);
      const v = 50 + (t - 0.28) * 55 + (rnd(i) - 0.5) * 16;
      return Math.round(Math.min(95, Math.max(5, v)));
    });
    return {
      ...base,
      title: { ...base.title, text: 'AGENT SENTIMENT TRAJECTORY' },
      xAxis: { ...catAxis(cats), axisLabel: { show: false } },
      yAxis: valAxis(''),
      series: [{
        type: 'line', data: vals, smooth: 0.3, showSymbol: false,
        lineStyle: { color: GOLD, width: 2.2 },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
          { offset: 0, color: 'rgba(42,91,215,0.18)' }, { offset: 1, color: 'rgba(42,91,215,0)' },
        ]) },
        markLine: { silent: true, symbol: 'none', data: [{ yAxis: 50 }], lineStyle: { color: INK, type: 'dashed', opacity: 0.5 }, label: { formatter: 'neutral', color: INK, fontSize: 9 } },
      }],
    };
  }
  // default: gdp — three futures (Bull / Base / Bear)
  const labels = _horizonTicks((chartData && chartData.horizon) || '');
  const n = labels.length;
  const mk = (arr) => arr.slice(0, n).map((v) => Math.round(v * 100));
  const up = mk([0.18, 0.34, 0.52, 0.68, 0.84, 0.95]);
  const ce = mk([0.18, 0.30, 0.44, 0.58, 0.72, 0.82]);
  const dn = mk([0.18, 0.25, 0.33, 0.42, 0.50, 0.56]);
  const mkLine = (name, data, color, w) => ({
    name, type: 'line', data, smooth: 0.4, showSymbol: false,
    lineStyle: { color, width: w }, emphasis: { focus: 'series' },
  });
  return {
    ...base,
    title: { ...base.title, text: (chartData && chartData.title ? String(chartData.title).toUpperCase() : 'THREE FUTURES') },
    legend: { data: ['Bull', 'Base', 'Bear'], right: 0, top: 0, textStyle: { color: INK, fontSize: 10 }, itemWidth: 14, itemHeight: 8 },
    xAxis: catAxis(labels),
    yAxis: valAxis(''),
    series: [
      mkLine('Bull', up, UP, 1.8),
      mkLine('Bear', dn, DOWN, 1.8),
      mkLine('Base', ce, GOLD, 2.6),
    ],
  };
}

// Evidence layer for the case-detail archive. Wraps the shared evidence.js
// helpers: pill-ify inline citations + per-section bars across the case page's
// .cd-report-section bodies, then append an "Evidence & Sources" section into
// the report column and a matching sub-row into the archive's rail TOC so it
// scroll-spies like the other archive sections.
function _applyCaseEvidence(main) {
  if (!main) return;
  try {
    const ev = applyEvidence(main, { sectionSelector: '.cd-report-section' });
    if (!ev) return;

    // The References chapter (03) renders an empty mount at build time; fill it
    // here, once the report sections are in the DOM and citations are collected.
    const mount = main.querySelector('#cd-evidence-mount');
    if (mount && mount.dataset.filled !== '1') {
      mount.innerHTML = (ev.totals.uniqueSources === 0 && ev.totals.simCitations === 0)
        ? '<p class="cd-ev-empty">No external sources were detected for this case.</p>'
        : renderEvidenceSummaryHtml(ev);
      mount.dataset.filled = '1';
    }

    // Hero stat: "sources cited" used to be a bare label sitting between two
    // numbered stats ("500 agents · 10 rounds · 9 report sections · sources
    // cited"), which read like a number had failed to render. Fill it from the
    // same de-duplicated count the References chapter uses, so the two can
    // never disagree — and drop the stat entirely when nothing was cited
    // rather than showing a zero.
    const srcStat = main.querySelector('[data-cd-src-stat]');
    if (srcStat) {
      const n = ev.totals.uniqueSources || 0;
      if (n > 0) {
        srcStat.querySelector('b').textContent = String(n);
        srcStat.hidden = false;
      } else {
        srcStat.remove();
      }
    }
  } catch (e) {
    console.warn('[case_detail] evidence layer failed:', e);
  }
}

// Render each inline report figure: draw the SVG fallback immediately (so it's
// never an empty box), then lazily upgrade visible ones to an interactive
// ECharts chart. Returns a teardown that disposes charts + drops the observer.
function _renderInlineCharts(main, chartData) {
  const divs = Array.from(main.querySelectorAll('.report-section__body .inline-chart'));
  if (!divs.length) return () => {};

  // 1) immediate SVG fallback in every figure (keeps layout + covers no-ECharts)
  divs.forEach((div, i) => {
    const kind = (div.getAttribute('data-chart') || 'gdp').toLowerCase();
    const { svg, axis, grid } = _inlineFigure(kind, i + 1, chartData);
    div.classList.add('inline-chart--rendered');
    div.innerHTML = `<svg viewBox="0 0 640 240" role="img" aria-label="Report figure">${grid}${axis}${svg}</svg>`;
  });

  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const charts = [];
  let disposed = false;

  const upgrade = (div, i, echarts) => {
    if (disposed) return;
    const kind = (div.getAttribute('data-chart') || 'gdp').toLowerCase();
    // ECharts host replaces the SVG (kept in DOM but hidden as ultimate fallback)
    const host = document.createElement('div');
    host.className = 'inline-chart__ec';
    host.style.width = '100%';
    host.style.height = '240px';
    div.appendChild(host);
    const svg = div.querySelector('svg');
    if (svg) svg.style.display = 'none';
    try {
      const chart = echarts.init(host, null, { renderer: 'canvas' });
      chart.setOption(_inlineEChartsOption(echarts, kind, i + 1, chartData, reduce));
      charts.push(chart);
    } catch (e) {
      // init failed → restore the SVG, drop the dead host
      if (svg) svg.style.display = '';
      host.remove();
    }
  };

  let io = null;
  import('echarts').then((mod) => {
    const echarts = mod.default || mod;
    if (disposed || !echarts || !echarts.init) return;
    io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting) return;
        const div = e.target;
        io.unobserve(div);
        upgrade(div, divs.indexOf(div), echarts);
      });
    }, { rootMargin: '200px' });
    divs.forEach((div) => io.observe(div));
  }).catch(() => { /* keep SVG fallback */ });

  const onResize = () => charts.forEach((c) => { try { c.resize(); } catch (e) { /* noop */ } });
  window.addEventListener('resize', onResize, { passive: true });

  return () => {
    disposed = true;
    if (io) { try { io.disconnect(); } catch (e) { /* noop */ } }
    window.removeEventListener('resize', onResize);
    charts.forEach((c) => { try { c.dispose(); } catch (e) { /* noop */ } });
  };
}

export function createCaseDetail() {
  const el = document.createElement('div');
  el.className = 'screen flow-screen flow-screen--case';
  el.id = 'screen-case-detail';
  // Full-bleed root — no fixed rail/TOC. The floating pill nav lives inside
  // .cd-main (rendered per-case) and replaces the old sidebar.
  el.innerHTML = `<div class="cd-shell"><div class="cd-main"></div></div>`;
  const shell = el.querySelector('.cd-shell');
  const main = el.querySelector('.cd-main');

  // ── interactive knowledge graph (3d-force-graph, lazy-mounted) ──
  // Same renderer as the Live Demo / Simulation modules. Mounted only once
  // the graph scrolls into view (heavy WebGL), and torn down when the screen
  // is left so we don't leak a GPU context per visit.
  let kgApi = null, kgModal = null, currentDemo = null;
  let magicApi = null;
  let chartTeardown = null; // ECharts dispose + resize cleanup
  let inlineTeardown = null; // inline report charts dispose + observer cleanup
  let exhibitTeardown = null; // section-exhibit ECharts dispose + observer cleanup
  let inlineExhibitTeardown = null; // [[exhibit]] blocks in the archive prose
  let kgPlayed = false;   // growth/rotate has run this visit
  let kgIO = null;        // viewport observer that triggers the animation
  let navScroll = null;   // toggles the transparent-over-hero nav state
  function _teardownKG() {
    if (kgIO) { try { kgIO.disconnect(); } catch (e) { /* noop */ } kgIO = null; }
    kgPlayed = false;
    if (kgApi && kgApi.destroy) { try { kgApi.destroy(); } catch (e) { /* noop */ } }
    kgApi = null;
    if (kgModal && kgModal.parentNode) kgModal.parentNode.removeChild(kgModal);
    kgModal = null;
  }
  async function _mountKG(host, demo) {
    if (kgApi) return;
    try {
      const [{ mount3DGraph }, { createAgentModal }] = await Promise.all([
        import('./kg-3d.js'),
        import('../components/agent-modal.js'),
      ]);
      if (!host.isConnected || kgApi) return;
      const data = densifyKG(demo.kg || { nodes: [], edges: [] }, KG_TARGET);
      kgModal = createAgentModal();
      document.body.appendChild(kgModal);
      host.innerHTML = ''; // clear the static-snapshot fallback before the live graph
      // Hero uses the gold brand theme (other pages keep the shared multi-colour
      // look). Wheel inside the graph zooms the camera; outside, the page scrolls.
      kgApi = mount3DGraph(host, kgModal, () => data, { theme: 'gold' });
      // Mount in a COMPLETE static state first (rebuild, not grow). The growth
      // animation + auto-rotate are deferred until the graph actually scrolls
      // into view — otherwise they'd play (and finish) while the tilted Hero
      // screen is still off-screen, so the user never sees them and, worse, an
      // off-screen graph spins for no reason.
      if (kgApi && kgApi.rebuild) kgApi.rebuild();
      // Frame the dense core (percentile-radius fit, aspect-aware) — the plain
      // bbox fit leaves the core floating small when stray satellites stretch
      // the bounding box.
      setTimeout(() => { if (kgApi && kgApi.fitCore) kgApi.fitCore(700); }, 1400);

      // Trigger the "world model builds itself" growth + slow auto-rotate the
      // first time the screen is genuinely visible (>45%).
      kgIO = new IntersectionObserver((entries) => {
        entries.forEach((e) => {
          if (!e.isIntersecting || kgPlayed || !kgApi) return;
          kgPlayed = true;
          if (kgApi.grow) {
            kgApi.grow({ totalDurationMs: 6000 });
            // Re-frame AFTER growth (the one-shot engine-stop fit fires on the
            // first settled batch, leaving the camera inside the cluster), then
            // start the slow orbit from that close-up. fitCore frames the dense
            // core aspect-aware — not the satellite-inflated bounding box.
            setTimeout(() => { if (kgApi && kgApi.fitCore) kgApi.fitCore(800); }, 6900);
            setTimeout(() => { if (kgApi && kgApi.startAutoRotate) kgApi.startAutoRotate(52); }, 7900);
          } else if (kgApi.startAutoRotate) {
            kgApi.startAutoRotate(52);
          }
          kgIO.disconnect();
        });
      }, { threshold: 0.45 });
      kgIO.observe(host);
    } catch (e) {
      console.warn('[case-detail] KG mount failed — falling back to static snapshot', e);
      host.innerHTML = _kgSnapshot(demo);
    }
  }
  // Router hooks (goToScreen in main.js). Mount the live graph into the Hero's
  // "screen" once the page is active + sized; tear the WebGL context down when we
  // leave (one context total — freed on deactivate).
  el._onActivate = () => {
    // Transparent nav while the hero image fills the viewport; solid once the
    // hero has scrolled up past the nav bar (~64px).
    const photo = shell.querySelector('.cd-hero-photo');
    navScroll = () => {
      if (!photo) return;
      const overHero = photo.getBoundingClientRect().bottom > 72;
      document.body.classList.toggle('is-case-hero', overHero);
    };
    window.addEventListener('scroll', navScroll, { passive: true });
    navScroll();

    const host = shell.querySelector('[data-hero-kg-host]');
    if (kgApi || !currentDemo) return;
    // setTimeout (not rAF) — rAF is paused when the tab isn't visible, which
    // would leave the graph unmounted in background/headless contexts.
    if (host) setTimeout(() => { if (!kgApi) _mountKG(host, currentDemo); }, 0);
  };
  el._onDeactivate = () => {
    if (navScroll) { window.removeEventListener('scroll', navScroll); navScroll = null; }
    document.body.classList.remove('is-case-hero');
    _teardownKG();
    if (magicApi) { magicApi.destroy(); magicApi = null; }
    if (chartTeardown) { try { chartTeardown(); } catch (e) { /* noop */ } chartTeardown = null; }
    if (inlineTeardown) { try { inlineTeardown(); } catch (e) { /* noop */ } inlineTeardown = null; }
    if (exhibitTeardown) { try { exhibitTeardown(); } catch (e) { /* noop */ } exhibitTeardown = null; }
    if (inlineExhibitTeardown) { try { inlineExhibitTeardown(); } catch (e) { /* noop */ } inlineExhibitTeardown = null; }
  };

  el._loadCase = (index) => {
    _teardownKG();
    if (magicApi) { magicApi.destroy(); magicApi = null; }
    if (chartTeardown) { try { chartTeardown(); } catch (e) { /* noop */ } chartTeardown = null; }
    if (inlineTeardown) { try { inlineTeardown(); } catch (e) { /* noop */ } inlineTeardown = null; }
    if (exhibitTeardown) { try { exhibitTeardown(); } catch (e) { /* noop */ } exhibitTeardown = null; }
    if (inlineExhibitTeardown) { try { inlineExhibitTeardown(); } catch (e) { /* noop */ } inlineExhibitTeardown = null; }
    const demo = getDemoForIndex(index);
    if (!demo) return;
    currentDemo = demo;
    el._caseIndex = index;
    const r = enrichReport(demo);
    const kg = densifyKG(demo.kg || { nodes: [], edges: [] }, KG_TARGET);
    const agents = (demo.run && Number.isFinite(demo.run.agents) ? demo.run.agents : null)
      || (demo.params && demo.params.agentCount) || 2000;
    const horizon = (demo.params && demo.params.timeHorizon) || '—';
    const anchors = (demo.kg && demo.kg.nodes ? demo.kg.nodes : [])
      .filter(n => n.type && !['Metric'].includes(n.type)).slice(0, 8).map(n => n.name);


    // Cite real source domains pulled from the report; fall back to the generic
    // label only when the report carries no citations.
    const srcDomains = _extractSourceDomains(r, 3);

    // Method stages — copy is BUILT PER CASE (entity names, horizon, section
    // count injected) so two cases never read word-for-word identical.
    const a0 = anchors.map(_prettyName);
    const archiveStages = [
      ['Model design', `Define the sectors, capital routes, labor markets, and policy levers that shape this scenario's world.`],
      ['Knowledge graph', `Map ${kg.nodes.length.toLocaleString()} entities — ${a0.slice(0, 2).join(', ') || 'the scenario actors'} and their relationships — into the world the agents inhabit.`],
      ['Scenario engine', `Run three futures over the ${horizon} horizon with feedback loops and agent adaptation.`],
      ['Calibrate & validate', `Anchor to real-world precedents, stress-test assumptions, and validate against historical trends.`],
      ['Output', `Quantify impacts with risks and confidence limits — ${(r.sections || []).length} sections, fully cited.`],
    ];
    // Signals lead with the NUMBER itself (serif, large) — no generic line
    // icons. First item is the headline metric and renders as the featured
    // dark card spanning the grid.
    const evidenceItems = [
      ...(demo.hero || []).slice(0, 3).map((h, i) => ({
        // _countParts strips tags WITHOUT inserting spaces, so "<em>58–62</em>%"
        // stays "58–62%" (matches the Key Highlights rail). _stripHtml would
        // turn it into "58–62 %".
        value: _countParts(h.num).final,
        label: _stripHtml((h.label || '').split('<br>')[0]),
        note: '',
        source: srcDomains[i] || 'Loka generated scenario range',
      })),
      {
        value: kg.nodes.length.toLocaleString(),
        label: 'Graph entities mapped',
        note: anchors.slice(0, 3).map(_prettyName).join(', ') || 'Scenario entities',
        source: 'Knowledge graph extraction',
      },
    ];
    // Editorial infographics (AI-generated, per case) dropped into the archive.
    // Each self-removes via onerror when the per-case asset is absent, so cases
    // without figures render exactly as before — no empty frames.
    //   fig-a →章首总览 (prepended to the stack)
    //   fig-b → Scenario Analysis section
    //   fig-c → Risk Register section
    const infographic = (suffix, alt) => `
      <figure class="cd-infographic reveal" data-shot>
        <img class="cd-infographic__img" src="/case-media/case-${index}-fig-${suffix}.png" alt="${_esc(alt)}"
             loading="lazy" onerror="this.closest('.cd-infographic').remove()">
        <figcaption class="cd-infographic__cap">Multi-agent simulation · forward projection</figcaption>
      </figure>`;

    let secUid = 0;
    let figBUsed = false;
    let figCUsed = false;
    // Real-analytics exhibits (MGI two-column layout) when the module carries
    // `analytics`; otherwise the classic single-column archive.
    const secAnalytics = (r && r.analytics) || null;
    let exNum = 0;
    const reportSectionsHtml = (r.sections || []).map(s => {
      const sid = `cd-sec-${secUid++}`;
      const title = s.title || '';
      // Append the matching infographic INTO the section it illustrates —
      // each figure at most ONCE (first matching section wins).
      let fig = '';
      if (!figBUsed && /scenario|outlook|trajector|forecast/i.test(title)) {
        fig = infographic('b', 'Scenario comparison — simulated'); figBUsed = true;
      } else if (!figCUsed && /\brisk\b|threat/i.test(title)) {
        fig = infographic('c', 'Risk matrix — simulated'); figCUsed = true;
      }
      const ex = secAnalytics ? _sectionExhibit(title, secAnalytics, exNum + 1, s.body || '') : { html: '', isData: false };
      const exhibit = ex.html;
      if (exhibit && ex.isData) exNum++;
      const colsMod = exhibit && !ex.isData ? ' cd-sec-cols--note' : '';
      const bodyHtml = `<div class="report-section__body cd-report-section__body">${_mdTablesToHtml(s.body)}${fig}</div>`;
      return `
      <section class="report-section cd-report-section${exhibit ? ' cd-report-section--cols' : ''}">
        <h2 class="cd-report-section__h cd-anchor" id="${sid}">${s.num ? `<span>${/^\d$/.test(s.num) ? '0' + s.num : s.num}</span>` : ''}${_esc(s.title || '')}</h2>
        ${exhibit ? `<div class="cd-sec-cols${colsMod}">${bodyHtml}${exhibit}</div>` : bodyHtml}
      </section>`;
    }).join('');
    // Overview infographic leads the whole archive.
    const reportStackHtml = infographic('a', 'How the licensing regime builds a hub — simulated') + reportSectionsHtml;

    // Scenario chart, derived from the headline metric + horizon (per case).
    const chartData = _chartData(demo);
    // Non-% metrics: the axis is indexed to the Year-N target — say that,
    // instead of repeating the endpoint figure that already lands top-right.
    const chartUnit = chartData.isPct ? 'Percentage' : 'Indexed to target';
    const chartSub = `${chartUnit} · ${horizon} horizon`;
    // Real report-number outcome chart (range/dot plot) when the demo carries it.
    const _rawOutcome = demo.outcome && ((demo.outcome.estimates || []).length || (demo.outcome.lines || []).length || (demo.outcome.kpis || []).length || (demo.outcome.errorBars || []).length || (demo.outcome.errorCharts || []).length) ? demo.outcome : null;
    // Doc/paper cases (demo.research) render on a WHITE page → force the light
    // (blue/grey) chart palette so the Result chart isn't gold-on-white.
    const outcome = _rawOutcome ? { ..._rawOutcome, light: demo.research ? true : _rawOutcome.light } : null;
    // A headline is used as the big editorial LEAD only when it's a real
    // sentence. Bare figures ("58–62%", "4–6×", "$4–6B") are NOT leads — they'd
    // render as a lone, meaningless big number above the conclusion; let the
    // conclusion lead instead (the figure still shows in the chart panel).
    const _leadIsSentence = !!(outcome && outcome.headline && /[a-z]/.test(outcome.headline) && outcome.headline.trim().length > 24);

    // <div> (not <p>): the abstract HTML may contain a <blockquote>, which the
    // browser would hoist OUT of a <p> (invalid nesting), leaving the styled
    // wrapper empty and the text unstyled. A <div> keeps it nested + styled.
    const reportTitle = _esc((demo.report && demo.report.title) || '');
    // The landing use-case card for this demo (matched by index) — its catchy
    // hook title + scenario + output drive the hero so page and card agree.
    const card = USE_CASES.find((c) => c.i === index) || null;
    const cardTitle = card ? _esc(card.title) : reportTitle;
    const cardScenario = card ? _esc(card.scenario) : '';
    const cardOutput = card ? _esc(card.output) : '';
    const cardHorizon = card ? _esc(String(card.horizon)) : _esc(String(horizon));
    // "What the run did" stats — REAL telemetry only (from demo.run, captured
    // from the actual Loka run). Fields we don't have a true value for are
    // omitted entirely rather than fabricated. sections is always real.
    const runInfo = demo.run || {};
    const _abbr = (n) => (n >= 1000 ? Math.round(n / 1000) + 'K' : String(n));
    const runAgents = Number.isFinite(runInfo.agents) ? runInfo.agents : null;
    const runRounds = Number.isFinite(runInfo.rounds) ? runInfo.rounds : null;
    const runStats = [
      runAgents != null && { n: runAgents.toLocaleString(), l: 'autonomous agents instantiated' },
      runRounds != null && { n: String(runRounds), l: 'simulation rounds' },
      Number.isFinite(runInfo.conversations) && { n: _abbr(runInfo.conversations), l: 'agent conversations' },
      Number.isFinite(runInfo.behaviours) && { n: _abbr(runInfo.behaviours), l: 'individual behaviours' },
      Number.isFinite(runInfo.runtimeMin) && { n: runInfo.runtimeMin + ' min', l: 'wall-clock runtime' },
      { n: String((r.sections || []).length), l: 'report sections, fully cited' },
    ].filter(Boolean);
    const cardDomain = card ? (card.domain.charAt(0).toUpperCase() + card.domain.slice(1)) : 'Simulation';
    // Editorial hero uses the topical card image (correct per case) over the
    // per-case hero photo, which is a placeholder for the newer topics.
    const heroImg = card ? card.img : `/case-media/case-${index}-hero.jpg`;
    // Short label for the hero kicker + rail context (before any colon).
    const rawTitle = (demo.report && demo.report.title) || demo.scenario || '';
    const shortName = _esc(_stripHtml(rawTitle).split(/[:—–]/)[0].trim().slice(0, 42));

    // Evidence cards — the metric IS the visual: signal tag, big serif value,
    // label, real source domain footer. First card = featured dark panel.
    // Evidence as STICKY STACKING CARDS (the interaction moved here from 02):
    // each signal is a full card that pins and the next slides up over it, so the
    // reader is walked through the evidence one weighty figure at a time — more
    // narrative than a flat grid, and it earns the deck interaction that no
    // longer fits 02's now-single-glance pipeline diagram.
    const pointHtml = evidenceItems.map((it, i) => `
      <article class="cd-estack__card reveal" style="--i:${i}">
        <div class="cd-estack__tag">0${i + 1} · Signal</div>
        <div class="cd-estack__value">${_esc(it.value)}</div>
        <h3 class="cd-estack__label">${_esc(it.label)}</h3>
        ${it.note ? `<p class="cd-estack__note">${_esc(it.note)}</p>` : ''}
        <div class="cd-estack__src">${_esc(it.source)}</div>
      </article>`).join('');

    // Methodology as an INTERACTIVE STEPPER (React-Bits style, rewritten in
    // vanilla JS): a horizontal row of numbered step indicators + a connector
    // progress line at the top, one stage's content shown at a time below, with
    // Back / Next controls. Showing ONE stage at a time kills the 5-across
    // crowding, and the indicator line is HORIZONTAL so it never competes with
    // the page's vertical gold report timeline on the left. Behaviour wired by
    // initMethodStepper in case-magic; markup here renders step 1 as active and
    // is fully readable even before JS runs. Hand-drawn glyphs mark each stage.
    // Lucide icons (MIT) — inlined as raw paths on a 24×24 viewBox, one per
    // stage. Professionally drawn + a single consistent stroke family, so they
    // read as a real icon set rather than hand-rolled / AI-generated glyphs.
    const methodGlyphs = [
      // 01 Model design — pencil-ruler (blueprint / design)
      '<path d="M13 7 9 3 5 7l4 4"/><path d="m17 11 4 4-4 4-4-4"/><path d="m8 12 4 4"/><path d="m16 8-8 8"/><path d="m4 20 1.5-1.5"/><path d="M18.5 5.5 20 4"/>',
      // 02 Knowledge graph — share-2 (connected nodes)
      '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>',
      // 03 Scenario engine — git-fork (diverging futures)
      '<circle cx="12" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><circle cx="18" cy="6" r="3"/><path d="M18 9v2c0 .6-.4 1-1 1H7c-.6 0-1-.4-1-1V9"/><path d="M12 12v3"/>',
      // 04 Calibrate & validate — target (calibrate / align)
      '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
      // 05 Output — file-text (report document)
      '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M16 13H8"/><path d="M16 17H8"/><path d="M10 9H8"/>',
    ];
    const nStages = archiveStages.length;
    const stepDots = archiveStages.map((_, i) => `
      ${i ? `<div class="cd-step__conn" data-conn="${i}"></div>` : ''}
      <button type="button" class="cd-step__dot${i === 0 ? ' is-active' : ''}" data-step-dot="${i}" aria-label="Step ${i + 1}">
        <span class="cd-step__dotnum">${i + 1}</span>
        <svg class="cd-step__dotcheck" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 13l4 4L19 7"/></svg>
      </button>`).join('');
    const stepPanels = archiveStages.map(([t, d], i) => `
      <div class="cd-step__panel${i === 0 ? ' is-active' : ''}" data-step-panel="${i}"${i === 0 ? '' : ' hidden'}>
        <div class="cd-step__glyphwrap">
          <svg class="cd-step__glyph" viewBox="0 0 24 24" aria-hidden="true">${methodGlyphs[i] || ''}</svg>
        </div>
        <div class="cd-step__body">
          <div class="cd-step__eyebrow">Step ${String(i + 1).padStart(2, '0')} / ${String(nStages).padStart(2, '0')}</div>
          <h4 class="cd-step__title">${t}</h4>
          <p class="cd-step__copy">${d}</p>
        </div>
      </div>`).join('');
    const methodHtml = `
      <div class="cd-stepper" data-method-stepper data-total="${nStages}" aria-label="How Loka simulated this — ${nStages} stages">
        <div class="cd-step__rail">${stepDots}</div>
        <div class="cd-step__stage">${stepPanels}</div>
        <div class="cd-step__nav">
          <button type="button" class="cd-step__btn cd-step__btn--back" data-step-back disabled>Back</button>
          <div class="cd-step__count"><span data-step-current>1</span> / ${nStages}</div>
          <button type="button" class="cd-step__btn cd-step__btn--next" data-step-next>Next</button>
        </div>
      </div>`;

    // ── Chapter registry — single source of truth for chapters + TOC ──
    // Each: { id, num, toc, title, html, band ('light'|'dark') }. All chapters
    // render in the shared right column of the .cd-report grid; dark ones add
    // .cd-chapter--dark and paint a full-bleed dark background via CSS.
    const chapters = [
      {
        id: 'ch-question', num: '01',
        toc: demo.research ? 'Research question' : 'The Question',
        title: demo.research ? 'Research question & approach' : 'The Question', band: 'dark',
        html: demo.research ? `
          <img class="cd-chapter__bg" src="/case-media/case-${index}-question.jpg" alt="" loading="lazy" onerror="this.remove()">
          <div class="cd-q-grid">
            <div class="cd-q-main">
              <div class="cd-tagline cd-tagline--dark reveal">Research question · submitted to ${agents.toLocaleString()} agents</div>
              <blockquote class="cd-scenario-quote cd-scenario-quote--dark reveal">${_esc(demo.research.question)}</blockquote>
              <dl class="cd-research reveal d1">
                ${demo.research.decision ? `<div class="cd-research__row"><dt>Decision</dt><dd>${_esc(demo.research.decision)}</dd></div>` : ''}
                <div class="cd-research__row"><dt>Shock</dt><dd>${_esc(demo.research.shock)}</dd></div>
                <div class="cd-research__row"><dt>Baseline</dt><dd>${_esc(demo.research.baseline)}</dd></div>
                <div class="cd-research__row"><dt>Outcome variables</dt><dd>${_esc(demo.research.outcomeVars)}</dd></div>
                <div class="cd-research__row"><dt>Horizon</dt><dd>${_esc(demo.research.horizonLabel || cardHorizon)}</dd></div>
              </dl>
            </div>
          </div>` : `
          <img class="cd-chapter__bg" src="/case-media/case-${index}-question.jpg" alt="" loading="lazy" onerror="this.remove()">
          <div class="cd-q-grid">
            <div class="cd-q-main">
              <div class="cd-tagline cd-tagline--dark reveal">The question · submitted to ${agents.toLocaleString()} agents</div>
              <blockquote class="cd-scenario-quote cd-scenario-quote--dark reveal">${reportTitle || shortName}</blockquote>
              <p class="cd-chapter__lead cd-chapter__lead--dark reveal d1"><b>Setup —</b> ${demo.scenario ? _esc(_stripHtml(demo.scenario)) : ''}</p>
              <p class="cd-chapter__lead cd-chapter__lead--dark reveal d2"><b>What we predict —</b> ${(demo.hero || []).slice(0, 3).map((h) => _esc(_stripHtml((h.label || '').split('<br>')[0]))).filter(Boolean).join(' · ') || '—'} · over ${cardHorizon}</p>
            </div>
          </div>`,
      },
      {
        id: 'ch-run', num: '02',
        toc: demo.method ? 'Method' : 'The Run',
        title: demo.method ? 'Method' : 'What the run actually did', band: 'light',
        html: `
          ${demo.methodHeadline ? `<p class="cd-lead-head reveal">${demo.methodHeadline}</p>` : ''}
          <p class="cd-run-intro${demo.methodHeadline ? ' cd-lead-desc' : ''}">${demo.methodNarrative
            || (demo.method
              ? 'Not a lookup — a live multi-agent world. Here is the engine that ran it and the real-world sources every figure is grounded in.'
              : 'Not a lookup — a live multi-agent world. Here is what the engine actually ran to produce the result above.')}</p>
          ${demo.method ? `
          <div class="cd-method-panel reveal">
            ${demo.method.filter((m) => m.status === 'active').map((m) => `
              <div class="cd-method-card is-${m.status}">
                <div class="cd-method-card__head">
                  <span class="cd-method-card__title">${_esc(m.title)}</span>
                  <span class="cd-method-card__badge">${m.status === 'active' ? 'Live' : 'Roadmap'}</span>
                </div>
                <p class="cd-method-card__detail">${_esc(m.detail)}</p>
              </div>`).join('')}
          </div>` : ''}
          <div class="cd-run-grid">
            ${runStats.map(s => `<div class="cd-run-stat"><div class="cd-run-num">${s.n}</div><div class="cd-run-lbl">${s.l}</div></div>`).join('')}
          </div>
          ${_compositionHtml(demo)}
          <div class="cd-hero-stage cd-run-stage">
            <div class="cd-hero-screen cd-run-screen">
              <div class="cd-hero-screen__bezel">
                <div class="cd-hero-screen__label"><span class="dot"></span>World model · ${kg.nodes.length.toLocaleString()} entities<span class="cd-hero-screen__hint">drag to rotate · scroll to zoom</span></div>
                <div class="cd-hero-screen__kg" data-hero-kg-host>${_kgSnapshot(demo)}</div>
              </div>
            </div>
          </div>`,
      },
      {
        id: 'ch-scenario', num: '03', toc: 'The Result', title: 'The Result', band: 'dark',
        html: outcome ? `
          ${_leadIsSentence ? `<p class="cd-lead-head reveal">${outcome.headline}</p>` : ''}
          ${outcome.conclusion ? `<p class="cd-sc-lead reveal${_leadIsSentence ? ' cd-lead-desc' : ''}">${outcome.conclusion}</p>` : ''}
          ${(outcome.kpis || []).length ? `<div class="cd-kpi-band reveal d1">${_outcomeStatsHtml({ metrics: outcome.kpis })}</div>` : ''}
          ${((outcome.estimates || []).length || (outcome.lines || []).length || (outcome.errorBars || []).length || (outcome.errorCharts || []).length) ? `
          <figure class="cd-chart-panel cd-chart-panel--dark${outcome.exhibitLabel ? ' cd-exhibit' : ''}${outcome.type === 'errorBars' ? ' cd-exhibit--err' : ''} reveal d1">
            <div class="cd-chart-panel__head">
              <div>
                ${outcome.exhibitLabel ? `<div class="cd-exhibit-lbl">${_esc(outcome.exhibitLabel)}</div>` : ''}
                <div class="cd-chart-panel__title">${_esc(outcome.metric || chartData.title)}</div>
                <div class="cd-chart-panel__sub">${_esc(outcome.axisLabel || chartSub)}${outcome.horizon ? ` · <span class="cd-chart-horizon">${_esc(outcome.horizon)}</span>` : ''}</div>
              </div>
              ${outcome.headline && !(outcome.kpis || []).length ? `
              <div class="cd-chart-figure" data-chart-figure aria-hidden="true">
                <span class="cd-chart-figure__num">${_esc(outcome.headline)}</span>
                <span class="cd-chart-figure__lbl">${_esc(outcome.headlineLabel || 'Central estimate')}</span>
              </div>` : ''}
            </div>
            <div class="cd-chart-wrap cd-chart-wrap--range${outcome.type === 'errorBars' ? ' cd-chart-wrap--err' : ''}">${
              outcome.type === 'lines' ? _outcomeLinesHtml(outcome)
                : outcome.type === 'errorBars' ? _outcomeErrorBarsHtml(outcome)
                : _outcomeRangeHtml(outcome)
            }</div>
            ${outcome.exhibitNote ? `<figcaption class="cd-exhibit-note">${outcome.exhibitNote}</figcaption>` : ''}
            ${outcome.exhibitSource ? `<div class="cd-exhibit-src">${_esc(outcome.exhibitSource)}</div>` : ''}
          </figure>` : ''}
          ${(outcome.findings || []).length ? `<ol class="cd-findings reveal d2">${outcome.findings.map((f) => `
            <li class="cd-finding">
              <div class="cd-finding__n">${_esc(f.n)}</div>
              <div class="cd-finding__body"><h4 class="cd-finding__title">${_esc(f.title)}</h4><p>${f.body}</p></div>
            </li>`).join('')}</ol>` : ((outcome.details || []).length ? `<ul class="cd-sc-details reveal d2">${outcome.details.map((d) => `<li>${d}</li>`).join('')}</ul>` : (outcome.note ? `<p class="cd-sc-note cd-sc-note--dark reveal d2">${_esc(outcome.note)}</p>` : ''))}
          ${outcome.distribution ? `
          <div class="cd-dist reveal d2">
            <div class="cd-dist__col cd-dist__col--win">
              <div class="cd-dist__h">${_esc(outcome.distribution.winLabel || 'Who captures the gain')}</div>
              <ul>${(outcome.distribution.winners || []).map((w) => `<li>${w}</li>`).join('')}</ul>
            </div>
            <div class="cd-dist__col cd-dist__col--lose">
              <div class="cd-dist__h">${_esc(outcome.distribution.loseLabel || 'Who is displaced or unaffected')}</div>
              <ul>${(outcome.distribution.losers || []).map((l) => `<li>${l}</li>`).join('')}</ul>
            </div>
          </div>` : ''}` : `
          <div class="cd-chart-panel cd-chart-panel--dark reveal">
            <div class="cd-chart-panel__head">
              <div>
                <div class="cd-chart-panel__title">${_esc(chartData.title)}</div>
                <div class="cd-chart-panel__sub">${_esc(chartSub)}</div>
              </div>
              ${chartData.endLabel ? `
              <div class="cd-chart-figure" data-chart-figure aria-hidden="true">
                <span class="cd-chart-figure__num">${_esc(chartData.endLabel)}</span>
                <span class="cd-chart-figure__lbl">Central estimate</span>
              </div>` : ''}
            </div>
            <div class="cd-chart-wrap">
              <!-- ECharts mounts here when the lib is installed; else the SVG
                   below renders (identical data). See _mountScenarioChart. -->
              <div class="cd-chart-echarts" id="cd-echart" aria-hidden="true"></div>
              <svg class="cd-line" id="cd-chart" viewBox="0 0 640 300" role="img" aria-label="${_esc(chartData.title)} trajectory across scenarios"></svg>
            </div>
          </div>
          <div class="cd-sc-list cd-sc-list--dark reveal d1">
            <div class="cd-sc-row"><i style="background:var(--scn-up)"></i><div><b>Upside Case</b><span>Private co-investment crowds in ahead of schedule.</span></div></div>
            <div class="cd-sc-row"><i style="background:var(--scn-base)"></i><div><b>Central Case</b><span>Capital deploys on plan; reforms land with normal friction.</span></div></div>
            <div class="cd-sc-row"><i style="background:var(--scn-down)"></i><div><b>Downside Case</b><span>Disbursement slips and reform friction compounds.</span></div></div>
          </div>`,
      },
      {
        id: 'ch-report', num: '04', toc: 'Full report archive', title: 'Full report archive', band: 'light',
        html: `<div class="cd-report-stack">${reportStackHtml}</div>`,
      },
      {
        id: 'ch-confidence', num: '05', toc: 'Confidence', title: 'Confidence & Limitations', band: 'light',
        html: demo.confidence ? `
          <p class="cd-conf-intro reveal">Confidence is stated against method, not a single number: what is anchored to reality, what the result is most sensitive to, and whether it has been validated out of sample.</p>
          <div class="cd-conf-rows reveal d1">
            <div class="cd-conf-item">
              <div class="cd-conf-item__lbl">Calibration</div>
              <p>${_esc(demo.confidence.calibration)}</p>
            </div>
            <div class="cd-conf-item">
              <div class="cd-conf-item__lbl">Sensitivity</div>
              <p>${_esc(demo.confidence.sensitivity)}</p>
            </div>
            <div class="cd-conf-item">
              <div class="cd-conf-item__lbl">Backtest</div>
              <p>${_esc(demo.confidence.backtest)}</p>
            </div>
          </div>` : `
          <div class="cd-conf-grid">
            <div class="cd-conf-card reveal">
              <div class="cd-conf-card__lbl">Confidence</div>
              <p>This is a representative demonstration run. The figures are scenario estimates, not forecasts or calibrated point predictions. A commissioned run states confidence against calibrated anchors and out-of-sample backtests; see the Benchmark page for the backtesting protocol.</p>
            </div>
            <div class="cd-conf-card reveal d1">
              <div class="cd-conf-card__lbl">Limitations</div>
              <ul class="cd-lim-list">
                <li>Model relies on macro assumptions, historical precedents, and policy commitments.</li>
                <li>Exogenous global shocks not fully endogenous in all scenarios.</li>
                <li>Sectoral data granularity varies across sources.</li>
              </ul>
            </div>
          </div>`,
      },
      {
        id: 'ch-evidence', num: '06', toc: 'References', title: 'Evidence & Sources', band: 'light',
        html: `
          <p class="cd-ev-intro reveal">Every figure in this report is grounded. Below is the de-duplicated list of real-world sources cited throughout, plus the simulation-derived evidence drawn directly from the multi-agent run.</p>
          <div id="cd-evidence-mount" class="cd-ev-mount reveal"></div>`,
      },
    ];

    // A single chapter's markup (used for both light + dark rendering). The
    // number's digits are each wrapped in a span so the report timeline can run
    // through the visual GAP between them (measured), not the box's geometric
    // centre — which for a serif "02" sits off the inter-digit gap.
    const chapterInner = (c) => `
      <div class="cd-chapter__head">
        <span class="cd-chapter__num" aria-hidden="true">${String(c.num).split('').map((d) => `<span class="cd-chapter__num-d">${d}</span>`).join('')}</span>
        <h2 class="cd-chapter__title reveal">${_esc(c.title)}</h2>
      </div>
      <div class="cd-chapter__content">${c.html}</div>`;

    // ── Persistent two-zone report shell ──────────────────────────────────
    // ONE centered --maxw grid wraps the WHOLE report: [left 30% | right 70%].
    // The left zone holds the TOC + Key Highlights rail as a SINGLE sticky
    // element (a direct grid child), so it stays pinned for the entire scroll —
    // across light chapters AND dark bands alike. The right zone holds every
    // chapter (light + dark) in order; dark chapters paint a full-bleed dark
    // background via a CSS pseudo-element (they no longer break out of the grid).
    // Because ALL chapters live in the same right column, each chapter number —
    // pulled left into the shared number gutter by the SAME tokens — lands at
    // one identical center x, so the single gold timeline threads 01→07.
    const railHtml = `
      <aside class="cd-rail" aria-label="On this page">
        <nav class="cd-toc">
          <div class="cd-toc__label">${shortName || 'Contents'}</div>
          __TOC__
        </nav>
      </aside>`;

    // Editorial "on location" photo strip after the climax chapter — a real
    // place image (unified muted grade) grounding the simulation in the world
    // it models. Removes itself when the per-case asset doesn't exist.
    const placeCaption = (demo.media && demo.media.placeCaption) || `On location · ${shortName}`;
    const placeStripHtml = `
        <figure class="cd-place reveal">
          <img class="cd-place__img" src="/case-media/case-${index}-place.jpg" alt="" loading="lazy"
               onerror="this.closest('.cd-place').remove()">
          <figcaption class="cd-place__cap">${_esc(placeCaption)}</figcaption>
        </figure>`;

    // Hand-authored KPI headline band for the archive's opening section — only
    // when the report data supplies `kpis` (an array of {v,l,s}); case-magic's
    // initReportArchive reads this off #ch-report and injects the band. Absent
    // → the opener stays plain prose. Kept per-case because report tables are
    // too heterogeneous to auto-extract a clean headline set.
    const reportKpis = r.kpis || null;
    // URI-encode the JSON so quotes/en-dashes survive as an HTML attribute
    // value intact (HTML-escaping the JSON breaks it on read-back).
    const kpiAttr = (Array.isArray(reportKpis) && reportKpis.length)
      ? ` data-kpi="${encodeURIComponent(JSON.stringify(reportKpis.slice(0, 3)))}"` : '';
    const reportViz = r.dataviz || null;
    const vizAttr = (Array.isArray(reportViz) && reportViz.length)
      ? ` data-viz="${encodeURIComponent(JSON.stringify(reportViz))}"` : '';

    const chaptersHtml = chapters.map(c => {
      const dark = c.band === 'dark';
      const extraAttr = c.id === 'ch-report' ? kpiAttr + vizAttr : '';
      return `
        <section class="cd-chapter${dark ? ' cd-chapter--dark' : ''}" id="${c.id}" data-chapter="${c.id}"${extraAttr}>${chapterInner(c)}</section>${c.id === 'ch-scenario' ? placeStripHtml : ''}`;
    }).join('');

    const flowHtml = `
      <div class="cd-report">
        ${railHtml}
        <div class="cd-report__col">${chaptersHtml}</div>
      </div>`;

    // The archive's own sections get numbered sub-entries nested under 06 —
    // ids match the cd-sec-N anchors stamped onto each .cd-report-section h2.
    // (CSS shows the sub-list only while 06 is the active chapter, so the rail
    // stays compact; case-magic's initTocSpy lights the active sub-row.)
    const archiveTocHtml = (r.sections || []).map((s, i) => {
      const raw = _stripHtml(s.title || '').split(':')[0].trim();
      const label = raw.length > 28 ? raw.slice(0, 27).trim() + '…' : raw;
      const num = s.num ? (/^\d$/.test(s.num) ? '0' + s.num : s.num) : String(i + 1).padStart(2, '0');
      return `
        <a class="cd-toc__subrow" href="#cd-sec-${i}" data-toc-sub="cd-sec-${i}">
          <span class="cd-toc__subnum" aria-hidden="true">${_esc(num)}</span>
          <span>${_esc(label)}</span>
        </a>`;
    }).join('');

    // Each TOC row carries its chapter number (01–09) so it visually rhymes with
    // the big serif numbers threaded by the timeline on the right.
    const tocHtml = chapters.map(c => `
      <a class="cd-toc__row" href="#${c.id}" data-toc="${c.id}">
        <span class="cd-toc__num" aria-hidden="true">${c.num}</span>
        <span class="cd-toc__label-text">${_esc(c.toc)}</span>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/><path d="M13 6l6 6-6 6"/></svg>
      </a>${c.id === 'ch-report' && archiveTocHtml ? `<div class="cd-toc__sub" data-toc-subgroup>${archiveTocHtml}</div>` : ''}`).join('');
    const flowFinal = flowHtml
      .replace('__TOC__', tocHtml);

    // Per-case hook + a shared `cd-doc` marker for the government-lens
    // redesigned cases (research-deliverable "document" look). Reset each render.
    main.className = 'cd-main cd-case--' + (demo.id || 'x') + (demo.research ? ' cd-doc' : '');

    // Nav brand → the report name while reading (MGI-style); main.js restores
    // "LokaWorld" when leaving the case screen.
    try {
      const navName = document.querySelector('.flow-nav__brand-name');
      if (navName) navName.textContent = ((demo.report && demo.report.title) || shortName || 'Report').split(/[:—]/)[0].trim();
    } catch (e) { /* noop */ }

    main.innerHTML = `
        <!-- Report timeline overlay — a single gold line threading chapters 01→07.
             Positioned/sized in JS (initReportTimeline) relative to .cd-main. -->
        <!-- Report timeline: a gold line that grows top→bottom with scroll
             (scaleY, set in JS). Positioned/sized in JS relative to .cd-main. -->
        <div class="cd-timeline" data-report-timeline aria-hidden="true">
          <div class="cd-timeline__track"></div>
          <div class="cd-timeline__grow" data-tl-grow></div>
        </div>
        <!-- Editorial hero (McKinsey/Deloitte-style): big topical image up top with
             the eyebrow + left-aligned title overlaid, then a left-aligned block
             (topic → run meta → result) below. -->
        <section class="cd-hero cd-hero--ed" id="cd-hero">
          <div class="cd-hero-photo">
            <img class="cd-hero-photo__img" src="${heroImg}" alt="" onerror="this.style.display='none'">
            <div class="cd-hero-photo__scrim" aria-hidden="true"></div>
            <div class="cd-hero-cap">
              <div class="cd-hero-eyebrow">Use case · ${cardDomain}</div>
              <h1 class="cd-hero-title">${cardTitle}</h1>
            </div>
          </div>
          <div class="cd-hero-below">
            ${cardScenario ? `<p class="cd-hero-lead">${cardScenario}.</p>` : ''}
            <div class="cd-hero-meta">
              <span>Multi-agent simulation</span>
              ${runAgents != null ? `<span><b>${runAgents.toLocaleString()}</b> agents</span>` : ''}
              ${runRounds != null ? `<span><b>${runRounds}</b> rounds</span>` : ''}
              <span><b>${(r.sections || []).length}</b> report sections</span>
              ${demo.method ? `<span data-cd-src-stat hidden><b></b> sources cited</span>` : ''}
            </div>
            ${demo.heroFinding
              ? `<p class="cd-hero-out cd-hero-out--finding"><span>Finding</span> ${demo.heroFinding}</p>`
              : (cardOutput ? `<p class="cd-hero-out"><span>Result</span> ${cardOutput}</p>` : '')}
            <a class="cd-hero-cue" href="#ch-question">Explore the report
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14"/><path d="M6 13l6 6 6-6"/></svg>
            </a>
          </div>
        </section>

        ${flowFinal}

        <section class="cd-band cd-band--dark cd-closing-band">
          <img class="cd-closing__bg" src="/case-media/case-${index}-closing.jpg" alt="" loading="lazy" onerror="this.remove()">
          <div class="cd-wrap cd-closing">
            <h2 class="cd-closing__h reveal">Intelligence, Simulated.</h2>
            <p class="cd-closing__p reveal d1">Every number above came out of a simulation you can re-run.</p>
            <div class="cd-cta-actions reveal d2">
              <button type="button" class="cd-btn-solid" data-act="run">Watch the live simulation
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14"/><path d="M13 6l6 6-6 6"/></svg>
              </button>
              <button type="button" class="cd-btn-ghost cd-btn-ghost--dark" data-act="own">Run your own scenario</button>
            </div>
          </div>
        </section>

        <div class="cd-progress" aria-hidden="true">
          <div class="cd-wrap cd-progress__inner">
            <span class="cd-progress__label">Reading</span>
            <div class="cd-progress__track"><div class="cd-progress__fill"></div></div>
            <span class="cd-progress__pct">0%</span>
          </div>
        </div>
    `;

    main.querySelectorAll('[data-act="run"]').forEach(b => b.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('loka:start-usecase-demo', { detail: { index } }));
    }));
    main.querySelectorAll('[data-act="own"]').forEach(b => b.addEventListener('click', () => {
      window.dispatchEvent(new CustomEvent('loka:case-detail-own'));
    }));

    magicApi = mountCaseMagic({ screen: el, shell, main });
    // ECharts when installed, else the SVG fallback (identical data). Skipped
    // entirely when the case renders the real report-number outcome chart
    // (static SVG in the markup — no #cd-chart element to mount into).
    // Absolute-error exhibits (type:'errorBars') mount their own echarts bar
    // chart — same idiom as the #benchmark hub cards.
    if (outcome && outcome.type === 'errorBars') {
      chartTeardown = _mountOutcomeErrorBars(main);
    } else if (!outcome) {
      _mountScenarioChart(main.querySelector('#cd-echart'), main.querySelector('#cd-chart'), chartData)
        .then((td) => { chartTeardown = td; })
        .catch(() => {});
    }
    _initRiskGauges(main); // confidence meter arc
    inlineTeardown = _renderInlineCharts(main, chartData); // archive figures → interactive ECharts (SVG fallback)
    exhibitTeardown = _mountReportExhibits(main); // section exhibits → professional ECharts (SVG fallback)
    inlineExhibitTeardown = _renderInlineExhibits(main); // [[exhibit]] blocks inside the archive prose

    // ── Evidence layer (A + B + C) ──────────────────────────────────────
    // Same shared helpers the report screen uses. Highlights inline
    // citations into pills (A), stamps a per-section evidence bar (B), and
    // appends an "Evidence & Sources" section + rail TOC entry (C). The case
    // page renders bodies inside .cd-report-section, so pass that selector.
    _applyCaseEvidence(main);

    if (el.classList.contains('active')) el._onActivate();

    shell.scrollTop = 0;
    el.scrollTop = 0;
    window.scrollTo(0, 0);
  };

  return el;
}
