// v2_arena.js — Self-contained 200-Agent Interactive 2D Canvas Replay Engine.
// Supports both curated showcase CASES and real backend `v2_verdict.replay`
// payloads (real agents, cohorts, per-round actions & quotes, dynamic rounds).

import { I18N, localizeCase } from './v2_data.js';

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, m => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]
  ));
}

function seedRand(seed) {
  let s = Math.abs(Math.floor(seed || 1)) % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

function hashStr(str) {
  let h = 29;
  const s = String(str || 'loka');
  for (let i = 0; i < s.length; i++) {
    h = (h * 31 + s.charCodeAt(i)) % 2147483647;
  }
  return h || 137;
}

function lerp(a, b, t) {
  return a + (b - a) * t;
}

function smoothstep(edge0, edge1, x) {
  const denom = edge1 - edge0 || 1;
  const t = Math.max(0, Math.min(1, (x - edge0) / denom));
  return t * t * (3 - 2 * t);
}

function stanceRgb(s) {
  if (s === 'bull') return [37, 99, 235];
  if (s === 'bear') return [220, 38, 38];
  return [168, 162, 158];
}

function mixColor(s1, s2, t, alpha = 1) {
  const a = stanceRgb(s1);
  const b = stanceRgb(s2);
  const r = Math.round(lerp(a[0], b[0], t));
  const g = Math.round(lerp(a[1], b[1], t));
  const bl = Math.round(lerp(a[2], b[2], t));
  return alpha < 1 ? `rgba(${r},${g},${bl},${alpha})` : `rgb(${r},${g},${bl})`;
}

function drawRoundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function cleanShortQuote(raw, maxLen) {
  const s = String(raw || '').replace(/^[“"]|[”"]$/g, '').split(/(?<!\d)\.|[。！？!?]/)[0].trim();
  return s.length > maxLen ? s.slice(0, maxLen) + '…' : s;
}

function parseNum(v, fallback = 0) {
  if (typeof v === 'number' && !Number.isNaN(v)) return v;
  const s = String(v == null ? '' : v);
  const m = s.match(/([+-]?\d+(?:,\d+)*(?:\.\d+)?)/);
  if (!m) return fallback;
  const n = parseFloat(m[1].replace(/,/g, ''));
  return Number.isNaN(n) ? fallback : n;
}

function roundNumericVal(it, idx) {
  if (!it) return idx;
  if (typeof it.metric_value === 'number' && !Number.isNaN(it.metric_value)) return it.metric_value;
  if (typeof it.val_num === 'number' && !Number.isNaN(it.val_num)) return it.val_num;
  if (typeof it.score === 'number' && !Number.isNaN(it.score)) return it.score;
  return parseNum(it.v, idx);
}

function normalizeStance(raw) {
  const s = String(raw || '').toLowerCase();
  if (s.includes('bull') || s.includes('pos') || s.includes('gain') || s.includes('sup')) return 'bull';
  if (s.includes('bear') || s.includes('neg') || s.includes('hurt') || s.includes('opp')) return 'bear';
  return 'neutral';
}

/**
 * Create a self-contained V2 200-agent Canvas arena controller.
 *
 * @param {object} els
 * @param {HTMLCanvasElement} els.canvas
 * @param {HTMLElement} els.inspector
 * @param {HTMLElement} els.phase
 * @param {HTMLElement} els.stats
 * @param {HTMLElement} els.playBtn
 * @param {HTMLElement} els.speedBtn
 * @param {HTMLInputElement} els.scrub
 * @param {HTMLElement} els.ticks
 * @param {HTMLElement} els.readout
 * @param {HTMLElement} els.feedBigVal
 * @param {HTMLElement} els.feedBigLbl
 * @param {HTMLElement} els.feedMiniSvg
 * @param {HTMLElement} els.feedList
 * @param {HTMLElement} [els.tabEl]
 * @param {HTMLElement} [els.screenEl]
 * @param {() => 'zh'|'en'} getUiLang
 */
export function createV2Arena(els, getUiLang = () => 'zh') {
  const arena = {
    progress: 0,
    maxProgress: 5,
    playing: false,
    speed: 1,
    rafId: null,
    lastTs: 0,
    lastRoundRendered: -1,
    caseId: null,
    rawCase: null,
    agents: [],
    packets: [],
    ripples: [],
    hoverId: -1,
    pinnedId: -1,
    clock: 0,
    spawnAcc: 0,
    screenPos: [],
    destroyed: false,
  };

  function uiLang() {
    try { return getUiLang() === 'en' ? 'en' : 'zh'; } catch { return 'zh'; }
  }

  function tr(k) {
    return I18N[uiLang()][k];
  }

  function activeCase() {
    return localizeCase(arena.rawCase, uiLang());
  }

  function getRoundsList(c) {
    if (c && Array.isArray(c.replay) && c.replay.length) return c.replay;
    if (c && c.v2Replay && Array.isArray(c.v2Replay.rounds) && c.v2Replay.rounds.length) {
      return c.v2Replay.rounds;
    }
    return [{ r: '', v: '', d: '' }];
  }

  function getCohorts3(c) {
    const src = (c && Array.isArray(c.cohorts) && c.cohorts.length) ? c.cohorts : [];
    const fallback = uiLang() === 'en'
      ? [{ name: 'Core Cohort' }, { name: 'Affected Group' }, { name: 'Market / Observers' }]
      : [{ name: '核心群体' }, { name: '受影响群体' }, { name: '市场观察方' }];
    return [0, 1, 2].map(i => src[i] || fallback[i]);
  }

  function stanceName(s) {
    if (uiLang() === 'en') return s === 'bull' ? 'Gain' : (s === 'bear' ? 'Hurt' : 'Neutral');
    return s === 'bull' ? '受益' : (s === 'bear' ? '受损' : '观望');
  }

  function initAgents(c) {
    if (!c) return;
    const list = getRoundsList(c);
    arena.maxProgress = Math.max(1, list.length - 1);
    if (els.scrub) {
      els.scrub.max = String(arena.maxProgress);
    }

    const key = `${c.id || c.projectId || 'case'}:${list.length}`;
    if (arena.caseId === key && arena.agents.length > 0) return;
    arena.caseId = key;

    const rng = seedRand(hashStr(key));
    const realAgents = Array.isArray(c.replayAgents) && c.replayAgents.length
      ? c.replayAgents
      : (c.v2Replay && Array.isArray(c.v2Replay.agents) && c.v2Replay.agents.length ? c.v2Replay.agents : null);

    const configuredCount = Number(c.agents) > 0 ? Math.min(200, Math.max(10, Math.round(Number(c.agents)))) : 0;
    const count = realAgents
      ? Math.min(200, realAgents.length)
      : (configuredCount || 200);
    const sent = Array.isArray(c.sent) && c.sent.length === 3 ? c.sent : [34, 33, 33];
    const [bullPct, neutPct, bearPct] = sent;
    const agents = [];

    for (let i = 0; i < count; i++) {
      const real = realAgents ? realAgents[i % realAgents.length] : null;
      const isDirectReal = realAgents && i < realAgents.length;
      const homeGroup = (real && typeof real.group === 'number' && real.group >= 0 && real.group <= 2)
        ? real.group
        : (i < Math.round(count * 0.38) ? 0 : (i < Math.round(count * 0.71) ? 1 : 2));
      const repSlots = [0, 1, Math.round(count * 0.38), Math.round(count * 0.38) + 1, Math.round(count * 0.71), Math.round(count * 0.71) + 1];
      const isRep = (real && real.isRep) || repSlots.includes(i);
      const angle = rng() * Math.PI * 2;
      const rad = isRep ? (0.08 + rng() * 0.25) : Math.sqrt(rng());

      let finalStance;
      if (real && real.stance) {
        finalStance = normalizeStance(real.stance);
      } else {
        const roll = rng() * 100;
        finalStance = roll < bearPct ? 'bear' : (roll < bearPct + neutPct ? 'neutral' : 'bull');
        if (homeGroup === 0 && c.tone === 'neg' && rng() < 0.48) finalStance = 'bear';
        if (homeGroup === 2 && c.tone === 'neg' && rng() < 0.45) finalStance = 'bull';
      }
      const startStance = (real && real.startStance)
        ? normalizeStance(real.startStance)
        : (rng() < 0.62 ? 'neutral' : (rng() < 0.84 ? 'bull' : 'bear'));

      const willMigrate = homeGroup === 0 && !isRep && rng() < 0.42;
      const targetGroup = (real && typeof real.targetGroup === 'number')
        ? Math.max(0, Math.min(2, real.targetGroup))
        : (willMigrate ? 1 : homeGroup);
      const flipAt = (0.08 + rng() * 0.76) * arena.maxProgress;
      const migrateAt = (0.18 + rng() * 0.5) * arena.maxProgress;

      agents.push({
        id: i,
        name: (isDirectReal && real.name) ? String(real.name) : null,
        role: (isDirectReal && real.role) ? String(real.role) : null,
        quote: (isDirectReal && real.quote) ? String(real.quote) : null,
        homeGroup,
        targetGroup,
        isRep,
        ox: Math.cos(angle) * rad * 0.92,
        oy: Math.sin(angle) * rad * 0.88,
        dx: Math.cos(angle + 1.1) * Math.sqrt(rng()) * 0.86,
        dy: Math.sin(angle + 1.1) * Math.sqrt(rng()) * 0.84,
        phase: rng() * Math.PI * 2,
        size: isRep ? 5.8 : (2.7 + rng() * 1.1),
        startStance,
        finalStance,
        flipAt,
        migrateAt,
        neighbors: [],
      });
    }

    // Group index ranges for neighbor linking
    const byGroup = [[], [], []];
    agents.forEach((ag, idx) => byGroup[ag.homeGroup].push(idx));

    for (let i = 0; i < count; i++) {
      const set = new Set();
      let guard = 0;
      while (set.size < 4 && guard < 40) {
        guard++;
        const cross = rng() < 0.35;
        let target;
        if (cross || !byGroup[agents[i].homeGroup].length) {
          target = Math.floor(rng() * count);
        } else {
          const pool = byGroup[agents[i].homeGroup];
          target = pool[Math.floor(rng() * pool.length)];
        }
        if (target !== i) set.add(target);
      }
      agents[i].neighbors = [...set];
    }

    arena.agents = agents;
    arena.packets = [];
    arena.ripples = [];
    arena.hoverId = -1;
    arena.pinnedId = -1;
    for (let k = 0; k < 7; k++) spawnPacket(rng() * 0.8);
  }

  function spawnPacket(startT = 0) {
    if (!arena.agents.length) return;
    const fromIdx = Math.floor(Math.random() * arena.agents.length);
    const from = arena.agents[fromIdx];
    if (!from || !from.neighbors.length) return;
    const toIdx = from.neighbors[Math.floor(Math.random() * from.neighbors.length)];
    if (toIdx === undefined || !arena.agents[toIdx]) return;
    const to = arena.agents[toIdx];
    const cross = from.homeGroup !== to.homeGroup;
    const c = activeCase();
    const tone = cross ? (c && c.tone === 'neg' ? 'bear' : 'bull') : from.finalStance;
    arena.packets.push({
      from: fromIdx,
      to: toIdx,
      t: startT,
      speed: 0.72 + Math.random() * 0.52,
      tone,
    });
  }

  function findHit(e) {
    const canvas = els.canvas;
    if (!canvas) return -1;
    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    let best = -1;
    let bestD = 16;
    for (let i = 0; i < arena.screenPos.length; i++) {
      const sp = arena.screenPos[i];
      if (!sp) continue;
      const d = Math.hypot(sp.x - mx, sp.y - my);
      if (d < bestD) {
        bestD = d;
        best = i;
      }
    }
    return best;
  }

  function updateInspectorBar() {
    const el = els.inspector;
    if (!el) return;
    const lang = uiLang();
    const fid = arena.hoverId >= 0 ? arena.hoverId : arena.pinnedId;
    if (fid < 0 || !arena.agents[fid]) {
      el.className = 'agent-inspector';
      el.textContent = lang === 'en'
        ? 'Hover or click any agent dot to inspect its interactions'
        : '点击或悬停任意小点，查看 TA 的互动关系';
      return;
    }
    const ag = arena.agents[fid];
    const c = activeCase();
    const cohorts = getCohorts3(c);
    const curGroup = arena.progress > ag.migrateAt + 0.5 ? ag.targetGroup : ag.homeGroup;
    const grpName = cohorts[curGroup] ? cohorts[curGroup].name : '';
    const cT = smoothstep(ag.flipAt - 0.25, ag.flipAt + 0.55, arena.progress);
    const curSt = cT > 0.5 ? ag.finalStance : ag.startStance;
    const peer = arena.agents[ag.neighbors[0]];
    const peerLabel = peer && peer.name ? peer.name : `#${String((peer ? peer.id : 11) + 1).padStart(3, '0')}`;
    const idStr = String(ag.id + 1).padStart(3, '0');
    const displayName = ag.name ? ag.name : `Agent #${idStr}`;
    const roleTag = ag.role
      ? ` · ${ag.role}`
      : (ag.isRep ? (lang === 'en' ? ' (Key voice)' : '（核心代表）') : '');
    const quoteTail = ag.quote ? ` · “${cleanShortQuote(ag.quote, lang === 'en' ? 42 : 22)}”` : '';

    el.className = 'agent-inspector focused';
    if (lang === 'en') {
      el.innerHTML = `<strong>${esc(displayName)}${esc(roleTag)}</strong> · ${esc(grpName)} · ${stanceName(ag.startStance)} → ${stanceName(curSt)} · Linked with ${esc(peerLabel)}${esc(quoteTail)}`;
    } else {
      el.innerHTML = `<strong>${esc(displayName)}${esc(roleTag)}</strong> · ${esc(grpName)} · ${stanceName(ag.startStance)} → ${stanceName(curSt)} · 刚与 ${esc(peerLabel)} 互动${esc(quoteTail)}`;
    }
  }

  function drawFrame() {
    const canvas = els.canvas;
    const c = activeCase();
    if (!canvas || !c) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const W = Math.round(rect.width);
    const H = Math.round(rect.height);
    if (canvas.width !== W * dpr || canvas.height !== H * dpr) {
      canvas.width = W * dpr;
      canvas.height = H * dpr;
    }

    const ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    initAgents(c);
    const list = getRoundsList(c);
    const cohorts = getCohorts3(c);
    const p = arena.progress;
    const rIdx = Math.min(list.length - 1, Math.floor(p + 0.001));
    const focusId = arena.hoverId >= 0 ? arena.hoverId : arena.pinnedId;
    const focusAg = focusId >= 0 ? arena.agents[focusId] : null;
    const focusNeighbors = focusAg ? new Set(focusAg.neighbors) : null;
    const lang = uiLang();

    // 1. Subtle sandbox micro-grid background
    ctx.save();
    ctx.strokeStyle = 'rgba(20, 20, 19, 0.032)';
    ctx.lineWidth = 1;
    for (let gx = 32; gx < W; gx += 36) {
      ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, H); ctx.stroke();
    }
    for (let gy = 32; gy < H; gy += 36) {
      ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke();
    }
    ctx.restore();

    const cols = [W * 0.185, W * 0.5, W * 0.815];
    const cy = H * 0.545;
    const radX = Math.min(104, W * 0.145);
    const radY = 104;

    const grpCounts = [0, 0, 0];
    let bullN = 0;
    let neutN = 0;
    let bearN = 0;
    arena.screenPos = new Array(arena.agents.length);

    for (let i = 0; i < arena.agents.length; i++) {
      const ag = arena.agents[i];
      const mT = smoothstep(ag.migrateAt - 0.35, ag.migrateAt + 0.85, p);
      const cT = smoothstep(ag.flipAt - 0.25, ag.flipAt + 0.55, p);
      const curSt = cT > 0.5 ? ag.finalStance : ag.startStance;
      if (curSt === 'bull') bullN++;
      else if (curSt === 'bear') bearN++;
      else neutN++;

      const hx = cols[ag.homeGroup] + ag.ox * radX;
      const hy = cy + ag.oy * radY;
      const tx = cols[ag.targetGroup] + ag.dx * radX;
      const ty = cy + ag.dy * radY;
      const wobX = Math.sin(arena.clock * 1.15 + ag.phase) * 1.8;
      const wobY = Math.cos(arena.clock * 0.95 + ag.phase * 1.3) * 1.5;
      const x = lerp(hx, tx, mT) + wobX;
      const y = lerp(hy, ty, mT) + wobY;
      arena.screenPos[i] = { x, y, mT, cT, hx, hy, tx, ty };
      if (mT > 0.5) grpCounts[ag.targetGroup]++;
      else grpCounts[ag.homeGroup]++;
    }

    // 2. Open zone watermark headers
    cohorts.forEach((coh, i) => {
      ctx.save();
      ctx.textAlign = 'center';
      ctx.fillStyle = '#141413';
      ctx.font = '600 12.5px "Plus Jakarta Sans", -apple-system, sans-serif';
      const label = (coh.name || '').length > 16 ? `${coh.name.slice(0, 15)}…` : (coh.name || '');
      ctx.fillText(label, cols[i], 30);
      ctx.fillStyle = '#a8a29e';
      ctx.font = '500 11px "Plus Jakarta Sans", -apple-system, sans-serif';
      const unit = lang === 'en' ? `${grpCounts[i]} agents` : `${grpCounts[i]} 人`;
      ctx.fillText(unit, cols[i], 47);
      ctx.restore();
    });

    // Soft zone separation hairlines
    ctx.save();
    ctx.strokeStyle = 'rgba(20, 20, 19, 0.05)';
    ctx.setLineDash([4, 6]);
    [W * 0.34, W * 0.66].forEach(lx => {
      ctx.beginPath(); ctx.moveTo(lx, 62); ctx.lineTo(lx, H - 52); ctx.stroke();
    });
    ctx.restore();

    // 3. Flying interaction arcs + glowing signal dots
    arena.packets.forEach(pk => {
      const a = arena.screenPos[pk.from];
      const b = arena.screenPos[pk.to];
      if (!a || !b) return;
      const midX = (a.x + b.x) / 2;
      const midY = (a.y + b.y) / 2 - Math.min(48, Math.hypot(b.x - a.x, b.y - a.y) * 0.22);
      const rgb = pk.tone === 'bear' ? '220,38,38' : (pk.tone === 'bull' ? '37,99,235' : '168,162,158');
      ctx.save();
      ctx.strokeStyle = `rgba(${rgb}, ${focusAg ? 0.08 : 0.22})`;
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.quadraticCurveTo(midX, midY, b.x, b.y);
      ctx.stroke();

      const u = 1 - pk.t;
      const px = u * u * a.x + 2 * u * pk.t * midX + pk.t * pk.t * b.x;
      const py = u * u * a.y + 2 * u * pk.t * midY + pk.t * pk.t * b.y;
      ctx.beginPath();
      ctx.arc(px, py, 2.5, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${rgb}, ${focusAg ? 0.25 : 0.9})`;
      ctx.fill();
      ctx.restore();
    });

    // Arrival ripples
    arena.ripples.forEach(rp => {
      ctx.save();
      ctx.beginPath();
      ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(${rp.rgb}, ${rp.a})`;
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.restore();
    });

    // 4. Focused Agent Ego-Network links
    if (focusAg) {
      const fp = arena.screenPos[focusId];
      focusAg.neighbors.forEach(nid => {
        const np = arena.screenPos[nid];
        if (!np || !fp) return;
        ctx.save();
        ctx.strokeStyle = 'rgba(37, 99, 235, 0.52)';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(fp.x, fp.y);
        ctx.lineTo(np.x, np.y);
        ctx.stroke();
        ctx.restore();
      });
    }

    // 5. Migration short trails + Agent dots
    for (let i = 0; i < arena.agents.length; i++) {
      const ag = arena.agents[i];
      const sp = arena.screenPos[i];
      if (!sp) continue;
      if (sp.mT > 0.04 && sp.mT < 0.96 && ag.homeGroup !== ag.targetGroup) {
        ctx.save();
        ctx.strokeStyle = `rgba(220, 38, 38, ${focusAg ? 0.08 : 0.22})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(
          lerp(sp.hx, sp.tx, Math.max(0, sp.mT - 0.16)),
          lerp(sp.hy, sp.ty, Math.max(0, sp.mT - 0.16)),
        );
        ctx.lineTo(sp.x, sp.y);
        ctx.stroke();
        ctx.restore();
      }
      const isFocus = i === focusId;
      const isNbr = focusNeighbors && focusNeighbors.has(i);
      const dim = focusAg && !isFocus && !isNbr;
      const alpha = dim ? 0.18 : 0.95;

      ctx.beginPath();
      ctx.arc(sp.x, sp.y, isFocus ? 7.2 : (isNbr ? ag.size + 1.4 : ag.size), 0, Math.PI * 2);
      ctx.fillStyle = mixColor(ag.startStance, ag.finalStance, sp.cT, alpha);
      ctx.fill();

      if (ag.isRep || isFocus || isNbr) {
        ctx.strokeStyle = isFocus ? '#141413' : (isNbr ? '#2563eb' : '#ffffff');
        ctx.lineWidth = isFocus ? 2.2 : 1.5;
        ctx.stroke();
      }
    }

    // 6. Paired dialogue micro-bubbles
    const quotes = (Array.isArray(c.quotes) && c.quotes.length) ? c.quotes : [];
    const roundItem = list[rIdx] || {};
    const roundQuotes = Array.isArray(roundItem.quotes) && roundItem.quotes.length
      ? roundItem.quotes
      : quotes;

    if (!focusAg && roundQuotes.length) {
      const q1 = roundQuotes[rIdx % roundQuotes.length];
      const q2 = roundQuotes[(rIdx + 1) % roundQuotes.length];
      const n = arena.agents.length;
      const idxA = rIdx % 2 === 0 ? 0 : Math.min(n - 1, Math.round(n * 0.38));
      const idxB = rIdx % 2 === 0 ? Math.min(n - 1, Math.round(n * 0.38) + 1) : Math.min(n - 1, Math.round(n * 0.71));
      const repA = arena.screenPos[idxA];
      const repB = arena.screenPos[idxB];
      if (repA && repB && q1 && q2) {
        const maxCh = lang === 'en' ? 30 : 15;
        const t1 = `${q1.name}: ${cleanShortQuote(q1.text, maxCh)}`;
        const t2 = `${q2.name}: ${cleanShortQuote(q2.text, maxCh)}`;

        ctx.save();
        ctx.strokeStyle = 'rgba(217, 119, 87, 0.45)';
        ctx.lineWidth = 1.4;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(repA.x, repA.y);
        ctx.lineTo(repB.x, repB.y);
        ctx.stroke();
        ctx.restore();

        const drawBubble = (pt, text, offsetY, accent) => {
          ctx.save();
          ctx.font = '500 11px "Plus Jakarta Sans", -apple-system, sans-serif';
          const tw = Math.min(W - 24, ctx.measureText(text).width + 20);
          const bx = Math.max(12, Math.min(W - tw - 12, pt.x - tw / 2));
          const by = Math.max(58, Math.min(H - 72, pt.y + offsetY));
          ctx.shadowColor = 'rgba(20, 20, 19, 0.09)';
          ctx.shadowBlur = 10;
          ctx.shadowOffsetY = 3;
          ctx.fillStyle = '#ffffff';
          drawRoundRect(ctx, bx, by, tw, 25, 12.5);
          ctx.fill();
          ctx.shadowColor = 'transparent';
          ctx.strokeStyle = accent ? 'rgba(217,119,87,0.45)' : 'rgba(20,20,19,0.1)';
          ctx.lineWidth = 1;
          ctx.stroke();
          ctx.fillStyle = '#141413';
          ctx.textAlign = 'left';
          ctx.textBaseline = 'middle';
          ctx.fillText(text, bx + 10, by + 13, tw - 18);
          ctx.restore();
        };
        drawBubble(repA, t1, -40, true);
        drawBubble(repB, t2, 18, false);
      }
    }

    // Top faction counters
    const totalCount = arena.agents.length;
    const interactions = Math.round(120 + p * 238 + arena.clock * (arena.playing ? 4 : 0));
    if (els.stats) {
      if (c.content_version >= 3) {
        els.stats.textContent = lang === 'en'
          ? `${c.agents} agents · Illustrative positions`
          : `${c.agents} 位智能体 · 位置为示意`;
      } else if (lang === 'en') {
        els.stats.innerHTML = `<strong>${totalCount} Agents</strong><span class="stat-chip"><i class="lg-dot" style="background:#2563eb"></i>Gain ${bullN}</span><span class="stat-chip"><i class="lg-dot" style="background:#a8a29e"></i>Neutral ${neutN}</span><span class="stat-chip"><i class="lg-dot" style="background:#dc2626"></i>Hurt ${bearN}</span><span>${interactions} msgs</span>`;
      } else {
        els.stats.innerHTML = `<strong>${totalCount} Agents</strong><span class="stat-chip"><i class="lg-dot" style="background:#2563eb"></i>受益 ${bullN}</span><span class="stat-chip"><i class="lg-dot" style="background:#a8a29e"></i>观望 ${neutN}</span><span class="stat-chip"><i class="lg-dot" style="background:#dc2626"></i>受损 ${bearN}</span><span>已互动 ${interactions} 次</span>`;
      }
    }
    updateInspectorBar();
  }

  function updateHud() {
    const c = activeCase();
    if (!c) return;
    const list = getRoundsList(c);
    const rIdx = Math.min(list.length - 1, Math.floor(arena.progress + 0.02));
    const cur = list[rIdx] || { r: '', v: '', d: '' };
    const phases = c._isReal ? [] : tr('phases') || [];
    const phaseLabel = cur.phase || phases[rIdx] || '';

    if (els.phase) {
      els.phase.textContent = `Round ${rIdx + 1} / ${list.length}${phaseLabel ? ` · ${phaseLabel}` : ''}`;
    }
    if (els.readout) {
      els.readout.textContent = cur.v;
      els.readout.className = `arena-metric-readout num ${c.tone || 'blue'}`;
    }
    if (els.scrub && document.activeElement !== els.scrub) {
      els.scrub.max = String(arena.maxProgress);
      els.scrub.value = arena.progress.toFixed(2);
    }
    if (els.ticks) {
      const existing = els.ticks.querySelectorAll('button[data-arena-round]');
      if (existing.length !== list.length) {
        const pivotIdx = list.findIndex(it => it.turning_point);
        els.ticks.innerHTML = list.map((it, i) => (
          `<button type="button" data-arena-round="${i}" class="${i === rIdx ? 'active' : ''} ${i === pivotIdx ? 'pivot' : ''}">${esc(it.r)}</button>`
        )).join('');
      } else {
        existing.forEach((btn, i) => {
          btn.classList.toggle('active', i === rIdx);
        });
      }
    }

    if (els.feedBigVal) {
      els.feedBigVal.textContent = cur.v;
      els.feedBigVal.className = `feed-chart-val num ${c.tone || 'blue'}`;
    }
    if (els.feedBigLbl) {
      els.feedBigLbl.textContent = `${cur.r}${phaseLabel ? ` · ${phaseLabel}` : ''}`;
    }

    if (els.feedMiniSvg && (c.content_version >= 3 || c.historical_warning)) {
      els.feedMiniSvg.replaceChildren();
    } else if (els.feedMiniSvg) {
      const nums = list.map((it, idx) => roundNumericVal(it, idx));
      const minV = Math.min(...nums);
      const maxV = Math.max(...nums);
      const span = maxV - minV || 1;
      const W = 296;
      const H = 96;
      const px = 14;
      const py = 14;
      const pts = list.map((it, i) => ({
        x: px + (i * (W - px * 2)) / Math.max(1, list.length - 1),
        y: py + (1 - (nums[i] - minV) / span) * (H - py * 2),
      }));
      const fullD = pts.map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(' ');
      const segIdx = Math.max(0, Math.min(pts.length - 2, Math.floor(arena.progress)));
      const segT = pts.length > 1 ? Math.max(0, Math.min(1, arena.progress - segIdx)) : 0;
      const headX = pts.length > 1 ? lerp(pts[segIdx].x, pts[segIdx + 1].x, segT) : pts[0].x;
      const headY = pts.length > 1 ? lerp(pts[segIdx].y, pts[segIdx + 1].y, segT) : pts[0].y;
      const progPts = pts.slice(0, segIdx + 1).concat([{ x: headX, y: headY }]);
      const progD = progPts.map((pt, i) => `${i === 0 ? 'M' : 'L'}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(' ');
      els.feedMiniSvg.innerHTML = `
        <svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" style="display:block;">
          <path d="${fullD}" fill="none" stroke="rgba(20,20,19,0.12)" stroke-width="1.5" stroke-dasharray="3 4"/>
          <path d="${progD}" fill="none" stroke="#2563eb" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>
          <circle cx="${headX.toFixed(1)}" cy="${headY.toFixed(1)}" r="4.5" fill="#d97757" stroke="#fff" stroke-width="1.5"/>
        </svg>`;
    }

    if (arena.lastRoundRendered !== rIdx) {
      arena.lastRoundRendered = rIdx;
      const lang = uiLang();
      const quotes = Array.isArray(c.quotes) && c.quotes.length ? c.quotes : [];
      if (els.feedList) {
        els.feedList.innerHTML = list.map((it, i) => {
          const rq = (Array.isArray(it.quotes) && it.quotes[0]) || (!c._isReal && quotes[i % Math.max(1, quotes.length)]);
          const cls = i === rIdx ? 'active' : (i > rIdx ? 'future' : '');
          const pLbl = it.phase || phases[i] || '';
          return `
            <button type="button" class="feed-item ${cls}" data-arena-round="${i}">
              <div class="fi-top">
                <span class="fi-round">${esc(it.r)}${pLbl ? ` · ${esc(pLbl)}` : ''}</span>
                <span class="fi-val num ${c.tone === 'neg' ? 'neg' : ''}">${esc(it.v)}</span>
              </div>
              <div class="fi-desc">${esc(it.d)}</div>
              ${rq ? `<div class="fi-quote">${esc(rq.name)}: ${esc(cleanShortQuote(rq.text, lang === 'en' ? 46 : 24))}</div>` : ''}
            </button>`;
        }).join('');
      }
    }
  }

  function isVisible() {
    if (arena.destroyed) return false;
    if (els.tabEl && els.tabEl.classList.contains('hidden')) return false;
    if (els.screenEl && els.screenEl.classList.contains('hidden')) return false;
    return true;
  }

  function tick(ts) {
    if (!isVisible()) {
      arena.rafId = null;
      return;
    }
    if (!arena.lastTs) arena.lastTs = ts;
    const dt = Math.min(0.08, (ts - arena.lastTs) / 1000);
    arena.lastTs = ts;
    arena.clock += dt;

    if (arena.playing) {
      arena.progress += dt * 0.56 * arena.speed;
      if (arena.progress >= arena.maxProgress) {
        arena.progress = arena.maxProgress;
        stop();
      }
    }

    const rate = arena.playing ? 5.5 * arena.speed : 2.2;
    arena.spawnAcc += dt * rate;
    while (arena.spawnAcc >= 1) {
      arena.spawnAcc -= 1;
      if (arena.packets.length < 11) spawnPacket(0);
    }

    const nextPackets = [];
    arena.packets.forEach(pk => {
      pk.t += dt * pk.speed * (arena.playing ? arena.speed : 0.8);
      if (pk.t >= 1) {
        const dest = arena.screenPos[pk.to];
        if (dest) {
          const rgb = pk.tone === 'bear' ? '220,38,38' : (pk.tone === 'bull' ? '37,99,235' : '168,162,158');
          arena.ripples.push({ x: dest.x, y: dest.y, r: 4, a: 0.55, rgb });
        }
      } else {
        nextPackets.push(pk);
      }
    });
    arena.packets = nextPackets;
    arena.ripples = arena.ripples
      .map(rp => ({ ...rp, r: rp.r + dt * 36, a: rp.a - dt * 0.9 }))
      .filter(rp => rp.a > 0.03);

    drawFrame();
    updateHud();
    arena.rafId = requestAnimationFrame(tick);
  }

  function startLoop() {
    if (arena.destroyed || arena.rafId) return;
    arena.lastTs = 0;
    arena.rafId = requestAnimationFrame(tick);
  }

  function stopLoop() {
    if (arena.rafId) {
      cancelAnimationFrame(arena.rafId);
      arena.rafId = null;
    }
  }

  function syncPlayBtn() {
    if (!els.playBtn) return;
    els.playBtn.textContent = arena.playing ? tr('replayPause') : tr('replayPlay');
  }

  function stop() {
    arena.playing = false;
    syncPlayBtn();
  }

  function togglePlay() {
    if (arena.playing) {
      stop();
      return;
    }
    if (arena.progress >= arena.maxProgress - 0.02) {
      arena.progress = 0;
      arena.lastRoundRendered = -1;
    }
    arena.playing = true;
    for (let k = 0; k < 4; k++) spawnPacket(k * 0.15);
    syncPlayBtn();
    startLoop();
  }

  function setRound(idx) {
    stop();
    arena.progress = Math.max(0, Math.min(arena.maxProgress, Number(idx) || 0));
    arena.lastRoundRendered = -1;
    for (let k = 0; k < 4; k++) spawnPacket(k * 0.18);
    updateHud();
    drawFrame();
  }

  function step(delta) {
    const cur = Math.round(arena.progress);
    setRound(cur + (Number(delta) || 0));
  }

  function reset() {
    arena.progress = 0;
    arena.lastRoundRendered = -1;
    arena.packets = [];
    for (let k = 0; k < 5; k++) spawnPacket(k * 0.12);
    if (!arena.playing) togglePlay();
    else {
      updateHud();
      drawFrame();
    }
  }

  function toggleSpeed() {
    arena.speed = arena.speed === 1 ? 2 : 1;
    if (els.speedBtn) els.speedBtn.textContent = `${arena.speed}×`;
  }

  function scrub(val) {
    stop();
    arena.progress = Math.max(0, Math.min(arena.maxProgress, Number(val) || 0));
    arena.lastRoundRendered = -1;
    updateHud();
    drawFrame();
  }

  function loadCase(caseObj, { autoStartLoop = true } = {}) {
    if (!caseObj) return;
    const changed = !arena.rawCase || arena.rawCase.id !== caseObj.id;
    arena.rawCase = caseObj;
    if (changed) {
      arena.progress = 0;
      arena.playing = false;
    }
    arena.lastRoundRendered = -1;
    initAgents(activeCase());
    syncPlayBtn();
    if (els.speedBtn) els.speedBtn.textContent = `${arena.speed}×`;
    updateHud();
    drawFrame();
    if (autoStartLoop && isVisible()) {
      startLoop();
    }
  }

  function resize() {
    if (!arena.destroyed && isVisible()) {
      drawFrame();
    }
  }

  // Event listeners (bound once, cleaned up in destroy)
  const onMouseMove = (e) => {
    arena.hoverId = findHit(e);
    if (els.canvas) els.canvas.style.cursor = arena.hoverId >= 0 ? 'pointer' : 'crosshair';
    updateInspectorBar();
  };
  const onMouseLeave = () => {
    arena.hoverId = -1;
    updateInspectorBar();
  };
  const onClick = (e) => {
    const hit = findHit(e);
    arena.pinnedId = hit === arena.pinnedId ? -1 : hit;
    updateInspectorBar();
  };
  const onDelegatedRoundClick = (e) => {
    const btn = e.target && e.target.closest('[data-arena-round]');
    if (!btn) return;
    setRound(parseInt(btn.dataset.arenaRound, 10));
  };

  if (els.canvas) {
    els.canvas.addEventListener('mousemove', onMouseMove);
    els.canvas.addEventListener('mouseleave', onMouseLeave);
    els.canvas.addEventListener('click', onClick);
  }
  if (els.ticks) els.ticks.addEventListener('click', onDelegatedRoundClick);
  if (els.feedList) els.feedList.addEventListener('click', onDelegatedRoundClick);
  window.addEventListener('resize', resize);

  function destroy() {
    arena.destroyed = true;
    stop();
    stopLoop();
    if (els.canvas) {
      els.canvas.removeEventListener('mousemove', onMouseMove);
      els.canvas.removeEventListener('mouseleave', onMouseLeave);
      els.canvas.removeEventListener('click', onClick);
    }
    if (els.ticks) els.ticks.removeEventListener('click', onDelegatedRoundClick);
    if (els.feedList) els.feedList.removeEventListener('click', onDelegatedRoundClick);
    window.removeEventListener('resize', resize);
  }

  return {
    loadCase,
    setRound,
    togglePlay,
    stop,
    stopLoop,
    startLoop,
    step,
    reset,
    toggleSpeed,
    scrub,
    resize,
    destroy,
  };
}
