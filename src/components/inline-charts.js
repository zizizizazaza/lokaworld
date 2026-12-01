// inline-charts.js — small, self-contained chart renderers that accept
// their data as a parameter (unlike analytics.js which reads from module
// globals). Used by the Report screen to render [[chart:xxx]] placeholders
// that the LLM embeds in the generated markdown.
//
// Each renderer takes a canvas element + a data payload matching the
// shape that /api/project/<id>/data returns under `analytics.<id>`.

function setupDpr(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 420;
  const cssH = canvas.clientHeight || 180;
  canvas.width = cssW * dpr;
  canvas.height = cssH * dpr;
  const ctx = canvas.getContext('2d');
  ctx.scale(dpr, dpr);
  return { ctx, w: cssW, h: cssH };
}

// ——— GDP line chart ——————————————————————————————————————————————
export function renderGdpChart(canvas, data) {
  if (!canvas || !data) {
    drawEmpty(canvas, 'No GDP data');
    return;
  }
  // New shape: data.series = [{ name, values, color }, ...]. Old shape
  // (single line via data.withConcert) is still supported as a fallback.
  let seriesArr = Array.isArray(data.series) && data.series.length
    ? data.series
    : (Array.isArray(data.withConcert) && data.withConcert.length
        ? [{ name: 'Base', values: data.withConcert, color: '#2383E2' }]
        : []);
  if (!seriesArr.length) {
    drawEmpty(canvas, 'No GDP data');
    return;
  }
  const { ctx, w, h } = setupDpr(canvas);
  const pad = { top: 20, right: 16, bottom: 30, left: 42 };
  const cw = w - pad.left - pad.right;
  const ch = h - pad.top - pad.bottom;

  const labels = data.labels || [];
  const baseline = data.baseline || [];

  // Compute global y range across all series + baseline
  const allValues = seriesArr.flatMap(s => s.values || []).concat(baseline);
  const maxVal = Math.max(...allValues) * 1.1;
  const minVal = Math.max(0, Math.min(...allValues) * 0.9);
  const refLen = Math.max(1, (seriesArr[0].values || []).length - 1);

  const getX = (i) => pad.left + (cw / refLen) * i;
  const getY = (v) => pad.top + ch - ((v - minVal) / (maxVal - minVal || 1)) * ch;

  // Grid
  ctx.strokeStyle = 'rgba(55,53,47,0.08)'; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (ch / 4) * i;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
  }

  // Baseline (dashed, light gray) — "no scenario" comparison
  if (baseline.length) {
    ctx.beginPath();
    baseline.forEach((v, i) => { i === 0 ? ctx.moveTo(getX(i), getY(v)) : ctx.lineTo(getX(i), getY(v)); });
    ctx.strokeStyle = '#B4B4B0'; ctx.setLineDash([4, 4]); ctx.lineWidth = 1.5; ctx.stroke();
    ctx.setLineDash([]);
  }

  // Draw each scenario series (Bull / Base / Bear, or Optimistic / Pessimistic)
  seriesArr.forEach((s) => {
    const vals = s.values || [];
    const color = s.color || '#2383E2';
    ctx.beginPath();
    vals.forEach((v, i) => { i === 0 ? ctx.moveTo(getX(i), getY(v)) : ctx.lineTo(getX(i), getY(v)); });
    ctx.strokeStyle = color; ctx.lineWidth = 2.2; ctx.stroke();
    vals.forEach((v, i) => {
      ctx.beginPath(); ctx.arc(getX(i), getY(v), 3, 0, Math.PI * 2);
      ctx.fillStyle = color; ctx.fill();
    });
  });

  // Legend (top-left) — only if more than one scenario series
  if (seriesArr.length > 1) {
    ctx.font = '10px Inter'; ctx.textAlign = 'left';
    let lx = pad.left + 4;
    const ly = pad.top - 6;
    seriesArr.forEach((s) => {
      ctx.fillStyle = s.color || '#2383E2';
      ctx.fillRect(lx, ly - 7, 8, 8);
      ctx.fillStyle = '#37352F';
      ctx.fillText(s.name || 'Series', lx + 12, ly);
      lx += ctx.measureText(s.name || 'Series').width + 28;
    });
  }

  // X labels
  ctx.font = '10px Inter'; ctx.fillStyle = '#9B9A97'; ctx.textAlign = 'center';
  labels.forEach((l, i) => ctx.fillText(l, getX(i), h - 8));

  // Y labels (just min and max)
  ctx.textAlign = 'right';
  ctx.fillText(String(Math.round(maxVal)), pad.left - 4, pad.top + 4);
  ctx.fillText(String(Math.round(minVal)), pad.left - 4, h - pad.bottom);
}

// ——— Industry bar chart ——————————————————————————————————————————
export function renderIndustryChart(canvas, data) {
  if (!canvas || !Array.isArray(data) || !data.length) {
    drawEmpty(canvas, 'No industry data');
    return;
  }
  const { ctx, w, h } = setupDpr(canvas);
  const pad = { top: 14, right: 80, bottom: 14, left: 130 };
  const cw = w - pad.left - pad.right;
  const ch = h - pad.top - pad.bottom;

  const sorted = [...data].sort((a, b) => (b.value || 0) - (a.value || 0));
  const maxVal = Math.max(...sorted.map(d => d.value || 0)) * 1.1 || 1;
  const barH = Math.min(22, (ch / sorted.length) - 5);

  sorted.forEach((item, i) => {
    const y = pad.top + (ch / sorted.length) * i + 2;
    const barW = ((item.value || 0) / maxVal) * cw;

    // Label
    ctx.font = '11px Inter';
    ctx.fillStyle = '#37352F'; ctx.textAlign = 'right';
    ctx.fillText(item.label, pad.left - 8, y + barH / 2 + 4);

    // Bar
    ctx.fillStyle = item.color || '#2383E2';
    ctx.fillRect(pad.left, y, barW, barH);

    // Value
    ctx.font = '10px JetBrains Mono';
    ctx.fillStyle = '#37352F'; ctx.textAlign = 'left';
    const valueStr = typeof item.value === 'number' ? `$${item.value.toFixed(0)}M` : '';
    ctx.fillText(valueStr, pad.left + barW + 6, y + barH / 2 + 4);
  });
}

// ——— Action-mix donut (canvas fallback for the ECharts version) ————————
export function renderActionMixChart(canvas, data) {
  const rows = (Array.isArray(data) ? data : []).filter(d => Number.isFinite(d && d.value) && d.value > 0);
  if (!canvas || !rows.length) { drawEmpty(canvas, 'No activity data'); return; }
  const { ctx, w, h } = setupDpr(canvas);
  const cx = w * 0.34, cy = h / 2, r = Math.min(w * 0.3, h * 0.42), inner = r * 0.55;
  const total = rows.reduce((s, d) => s + (d.value || 0), 0) || 1;
  let a0 = -Math.PI / 2;
  rows.forEach((d) => {
    const slice = ((d.value || 0) / total) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(cx, cy); ctx.arc(cx, cy, r, a0, a0 + slice); ctx.closePath();
    ctx.fillStyle = d.color || '#a9853f'; ctx.fill();
    a0 += slice;
  });
  // donut hole
  ctx.globalCompositeOperation = 'destination-out';
  ctx.beginPath(); ctx.arc(cx, cy, inner, 0, Math.PI * 2); ctx.fill();
  ctx.globalCompositeOperation = 'source-over';
  // legend
  const lx = cx + r + 24; let ly = cy - (rows.length * 16) / 2;
  rows.slice(0, 8).forEach((d) => {
    ctx.fillStyle = d.color || '#a9853f'; ctx.fillRect(lx, ly, 10, 10);
    ctx.font = '10px Inter'; ctx.fillStyle = '#37352F'; ctx.textAlign = 'left';
    const pct = (((d.value || 0) / total) * 100).toFixed(0);
    ctx.fillText(`${d.label} · ${pct}%`, lx + 14, ly + 9);
    ly += 16;
  });
}

// ——— Top-voices horizontal bars (canvas fallback for the ECharts version) —
export function renderTopVoicesChart(canvas, data) {
  const rows = (Array.isArray(data) ? data : []).filter(d => Number.isFinite(d && d.value));
  if (!canvas || !rows.length) { drawEmpty(canvas, 'No participant data'); return; }
  const { ctx, w, h } = setupDpr(canvas);
  const pad = { top: 12, right: 44, bottom: 12, left: 150 };
  const cw = w - pad.left - pad.right, ch = h - pad.top - pad.bottom;
  const sorted = [...rows].sort((a, b) => (b.value || 0) - (a.value || 0));
  const maxVal = Math.max(...sorted.map(d => d.value || 0)) * 1.1 || 1;
  const barH = Math.min(20, (ch / sorted.length) - 5);
  sorted.forEach((item, i) => {
    const y = pad.top + (ch / sorted.length) * i + 2;
    const barW = ((item.value || 0) / maxVal) * cw;
    ctx.font = '11px Inter'; ctx.fillStyle = '#37352F'; ctx.textAlign = 'right';
    ctx.fillText(String(item.label).slice(0, 22), pad.left - 8, y + barH / 2 + 4);
    ctx.fillStyle = '#a9853f'; ctx.fillRect(pad.left, y, barW, barH);
    ctx.font = '10px JetBrains Mono'; ctx.fillStyle = '#7a5f28'; ctx.textAlign = 'left';
    ctx.fillText(String(item.value), pad.left + barW + 6, y + barH / 2 + 4);
  });
}

// ——— Flow pie chart ————————————————————————————————————————————
export function renderFlowChart(canvas, data) {
  if (!canvas || !data || !Array.isArray(data.sources) || !data.sources.length) {
    drawEmpty(canvas, 'No flow data');
    return;
  }
  const { ctx, w, h } = setupDpr(canvas);
  const cx = w * 0.35;
  const cy = h / 2;
  const radius = Math.min(w * 0.3, h * 0.42);

  const total = data.sources.reduce((s, src) => s + (src.value || 0), 0) || 1;
  let startAngle = -Math.PI / 2;
  data.sources.forEach((src) => {
    const slice = ((src.value || 0) / total) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.arc(cx, cy, radius, startAngle, startAngle + slice);
    ctx.closePath();
    ctx.fillStyle = src.color || '#2383E2';
    ctx.fill();
    startAngle += slice;
  });

  // Legend
  const legendX = cx + radius + 24;
  let ly = cy - (data.sources.length * 16) / 2;
  data.sources.slice(0, 8).forEach((src) => {
    ctx.fillStyle = src.color || '#2383E2';
    ctx.fillRect(legendX, ly, 10, 10);
    ctx.font = '10px Inter'; ctx.fillStyle = '#37352F'; ctx.textAlign = 'left';
    const pct = (((src.value || 0) / total) * 100).toFixed(0);
    ctx.fillText(`${src.label} · ${pct}%`, legendX + 14, ly + 9);
    ly += 16;
  });
}

// ——— Heatmap (rectangular proxy for the leaflet version) ————————
export function renderHeatmapChart(canvas, data) {
  const hotspots = (data && data.hotspots) || [];
  if (!canvas || !hotspots.length) {
    drawEmpty(canvas, 'No geographic heatmap (non-geographic scenario)');
    return;
  }
  const { ctx, w, h } = setupDpr(canvas);

  // Background
  ctx.fillStyle = '#F7F6F3';
  ctx.fillRect(0, 0, w, h);

  hotspots.forEach((s) => {
    const x = s.x * w, y = s.y * h;
    const r = 14 + s.intensity * 24;
    const grad = ctx.createRadialGradient(x, y, 0, x, y, r);
    grad.addColorStop(0, 'rgba(224,62,62,0.72)');
    grad.addColorStop(1, 'rgba(224,62,62,0)');
    ctx.fillStyle = grad;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();

    ctx.font = '10px Inter';
    ctx.fillStyle = '#37352F'; ctx.textAlign = 'center';
    ctx.fillText(s.label, x, y + r + 11);
  });
}

// ——— Sentiment stacked area ——————————————————————————————————————
export function renderSentimentChart(canvas, data) {
  const timeline = (data && data.timeline) || [];
  if (!canvas || !timeline.length) {
    drawEmpty(canvas, 'No sentiment data');
    return;
  }
  // Two or fewer data points → flat line that looks broken. Tell the
  // user the simulation didn't run long enough or keyword matching
  // produced too few hits, instead of pretending the result is real.
  if (timeline.length < 3) {
    drawEmpty(
      canvas,
      `Insufficient simulation data — only ${timeline.length} round(s) had detectable sentiment. ` +
      'Increase simulation rounds or use richer agent dialogue.'
    );
    return;
  }
  const { ctx, w, h } = setupDpr(canvas);
  const pad = { top: 14, right: 16, bottom: 24, left: 36 };
  const cw = w - pad.left - pad.right;
  const ch = h - pad.top - pad.bottom;

  const getX = (i) => pad.left + (cw / Math.max(1, timeline.length - 1)) * i;

  // Grid
  ctx.strokeStyle = 'rgba(55,53,47,0.06)'; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (ch / 4) * i;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
  }

  // Score curve (0-100 range)
  ctx.beginPath();
  timeline.forEach((pt, i) => {
    const x = getX(i);
    const y = pad.top + ch - ((pt.score || 50) / 100) * ch;
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  });
  ctx.strokeStyle = '#0F7B6C'; ctx.lineWidth = 2.5; ctx.stroke();

  // Fill below
  ctx.lineTo(pad.left + cw, pad.top + ch);
  ctx.lineTo(pad.left, pad.top + ch);
  ctx.closePath();
  ctx.fillStyle = 'rgba(15,123,108,0.12)';
  ctx.fill();

  // X labels
  ctx.font = '9px Inter'; ctx.fillStyle = '#9B9A97'; ctx.textAlign = 'center';
  const step = Math.max(1, Math.floor(timeline.length / 6));
  for (let i = 0; i < timeline.length; i += step) {
    ctx.fillText(`R${timeline[i].round}`, getX(i), h - 6);
  }
}

// ——— Decision-core department sentiment (multi-line) —————————————————
// One line per decision-core department, sentiment score (0-100) per round.
// Shows how each unit's stance evolved over the simulation. Canvas fallback;
// the ECharts path (_echOption) is the primary renderer.
export function renderDeptSentimentChart(canvas, data) {
  const rounds = (data && data.timeline && data.timeline.rounds) || [];
  const series = (data && data.timeline && data.timeline.series) || [];
  if (!canvas || rounds.length < 2 || !series.length) {
    drawEmpty(canvas, 'Not enough per-department signal to chart');
    return;
  }
  const { ctx, w, h } = setupDpr(canvas);
  const pad = { top: 14, right: 16, bottom: 24, left: 36 };
  const cw = w - pad.left - pad.right;
  const ch = h - pad.top - pad.bottom;
  const getX = (i) => pad.left + (cw / Math.max(1, rounds.length - 1)) * i;
  const getY = (score) => pad.top + ch - (score / 100) * ch;

  ctx.strokeStyle = 'rgba(55,53,47,0.06)'; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + (ch / 4) * i;
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
  }

  series.forEach((s) => {
    const pts = s.points || [];
    ctx.beginPath();
    let started = false;
    pts.forEach((v, i) => {
      if (v == null) { started = false; return; }
      const x = getX(i); const y = getY(v);
      if (!started) { ctx.moveTo(x, y); started = true; } else { ctx.lineTo(x, y); }
    });
    ctx.strokeStyle = s.color || '#a9853f'; ctx.lineWidth = 2.2; ctx.stroke();
  });

  ctx.font = '9px Inter'; ctx.fillStyle = '#9B9A97'; ctx.textAlign = 'center';
  const step = Math.max(1, Math.floor(rounds.length / 6));
  for (let i = 0; i < rounds.length; i += step) {
    ctx.fillText(`R${rounds[i]}`, getX(i), h - 6);
  }
}

// ——— Shared empty-state ——————————————————————————————————————————
function drawEmpty(canvas, message) {
  if (!canvas) return;
  const { ctx, w, h } = setupDpr(canvas);
  ctx.fillStyle = '#F7F6F3';
  ctx.fillRect(0, 0, w, h);
  ctx.font = '11px Inter'; ctx.fillStyle = '#B4B4B0'; ctx.textAlign = 'center';
  ctx.fillText(message, w / 2, h / 2 + 4);
}

// Dispatcher so report.js can do `render(chartId, canvas, analyticsPayload)`
// without a switch statement.
const RENDERERS = {
  gdp: (canvas, a) => renderGdpChart(canvas, a.gdp),
  industry: (canvas, a) => renderIndustryChart(canvas, a.industry),
  flow: (canvas, a) => renderFlowChart(canvas, a.flow),
  heatmap: (canvas, a) => renderHeatmapChart(canvas, a.heatmap),
  sentiment: (canvas, a) => renderSentimentChart(canvas, a.sentiment),
  actionmix: (canvas, a) => renderActionMixChart(canvas, a.actionmix),
  topvoices: (canvas, a) => renderTopVoicesChart(canvas, a.topvoices),
  deptsentiment: (canvas, a) => renderDeptSentimentChart(canvas, a.department_positions),
};

// ── ECharts (gold editorial) — aligns the report page's inline figures with
// the case-page archive. Same warm palette + frameless axes. Built from the
// SAME analytics payload the Canvas renderers use, so no data path changes.
// heatmap is an ECharts bubble-scatter (hotspots as intensity-sized circles on
// normalised x/y — not a real map). Any load/build failure falls back to the
// original Canvas renderer, so a figure never goes blank.
// MGI-style palette (was a dated gold). Blue primary + neutral grey, hairline
// grids, sans labels, values printed on the marks. Names kept (_GOLD*) so the
// references below don't all need renaming.
// Number → label. `Math.round` was used everywhere and it silently destroyed
// every small-valued series: a multiplier of 1.7 printed as "2", and on
// scenario_range it set the BAR HEIGHT too, so six distinct ranges rendered as
// two heights. Keep two decimals under 10, one under 100, none above — and strip
// trailing zeros so 2.00 reads as 2.
const _num = (v) => {
  const n = Number(v);
  if (!Number.isFinite(n)) return '';
  const a = Math.abs(n);
  const s = a < 10 ? n.toFixed(2) : (a < 100 ? n.toFixed(1) : String(Math.round(n)));
  return s.replace(/\.0+$/, '').replace(/(\.\d*[1-9])0+$/, '$1');
};

// Cap a wrapped axis label at `lines` lines, cutting on a word boundary.
//
// echarts has `overflow:'break'` (wrap, unbounded height) and
// `overflow:'truncate'` (one line, hard cut) and nothing between them, which is
// the gap that produced both of this chart's label failures — stubs when
// truncating, overlapping neighbours when wrapping. Clipping the STRING before
// it reaches echarts gives the missing middle: it wraps freely inside a known
// ceiling.
//
// `width / 7.6` approximates characters-per-line at 12.5px in this face, and it
// is deliberately PESSIMISTIC. A first pass used 6.6, which is closer to the
// average ASCII advance, and a 100-character label clipped to 85 still wrapped
// to four lines: real labels are full of en-dashes, parentheses and digits that
// run wider than the average. Erring narrow costs a word; erring wide costs an
// overlap, and an overlap is unreadable.
const _clip = (text, width, lines) => {
  const s = String(text == null ? '' : text).trim();
  const max = Math.max(12, Math.floor((width / 7.6) * lines) - 1);
  if (s.length <= max) return s;
  const cut = s.slice(0, max);
  const sp = cut.lastIndexOf(' ');
  return (sp > max * 0.6 ? cut.slice(0, sp) : cut).replace(/[\s(,;:–-]+$/, '') + '…';
};

const _GOLD = '#2a5bd7';
const _GOLD2 = '#5b83e3';
const _INK = '#54585c';
const _GRID = 'rgba(28,37,48,0.08)';
const _GREY = '#9aa3ad';
const _GOLD_RAMP = ['#2a5bd7', '#5b83e3', '#8fb0ef', '#9aa3ad', '#b9cdf6', '#3f6fd8'];
// MGI two-tone: deep navy (hero) + bright blue (comparison) — strong contrast.
const _NAVY = '#0b2948';
const _INK2 = '#1c2530';
const _EXFONT = 'Inter Tight, Inter, system-ui, sans-serif';

function _echOption(echarts, chartId, a) {
  const base = {
    backgroundColor: 'transparent',
    textStyle: { fontFamily: _EXFONT },
    tooltip: {
      backgroundColor: '#fff',
      borderColor: 'rgba(42,91,215,0.35)', borderWidth: 1,
      textStyle: { color: '#1c2530', fontSize: 12, fontFamily: _EXFONT },
      extraCssText: 'box-shadow:0 6px 16px rgba(28,37,48,.10);border-radius:6px;',
    },
  };
  const axisLabel = { color: _INK, fontSize: 11, fontFamily: _EXFONT };

  if (chartId === 'gdp') {
    const series = (a.gdp && a.gdp.series) || (a.gdp && Array.isArray(a.gdp.withConcert)
      ? [{ name: 'Base', values: a.gdp.withConcert }] : []);
    if (!series.length) return null;
    const n = Math.max(...series.map((s) => (s.values || []).length));
    const xs = Array.from({ length: n }, (_, i) => `Y${i + 1}`);
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'axis' },
      grid: { left: 6, right: 96, top: 16, bottom: 22, containLabel: true },
      xAxis: { type: 'category', data: xs, boundaryGap: false, axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false }, axisLabel },
      yAxis: { type: 'value', scale: true, splitLine: { lineStyle: { color: _GRID } }, axisLabel: { show: false }, axisLine: { show: false }, axisTick: { show: false } },
      series: series.map((s, i) => {
        const lead = i === 0;
        return {
          name: s.name, type: 'line', data: s.values, smooth: false, showSymbol: false,
          lineStyle: { color: lead ? _GOLD : _GREY, width: lead ? 3 : 1.8, type: lead ? 'solid' : 'dashed' },
          areaStyle: lead ? { color: 'rgba(42,91,215,0.08)' } : undefined,
          z: lead ? 3 : 1, emphasis: { disabled: true },
          endLabel: { show: true, formatter: (p) => `${s.name} ${_num(p.value)}`, color: lead ? _GOLD : _GREY, fontFamily: _EXFONT, fontWeight: lead ? 700 : 600, fontSize: 12, offset: [8, 0] },
        };
      }),
    };
  }

  if (chartId === 'industry') {
    const rows = (Array.isArray(a.industry) ? a.industry : []).filter((d) => Number.isFinite(d.value));
    if (!rows.length) return null;
    const sorted = [...rows].sort((x, y) => (y.value || 0) - (x.value || 0));
    const hasGrowth = sorted.some((d) => d.growth && d.growth !== '—');
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'item' },
      grid: { left: 4, right: 72, top: 6, bottom: 4, containLabel: true },
      xAxis: { type: 'value', show: false },
      yAxis: { type: 'category', data: sorted.map((d) => d.label), inverse: true, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#1c2530', fontSize: 12, fontFamily: _EXFONT, fontWeight: 600 } },
      series: [{ type: 'bar', data: sorted.map((d, i) => ({ value: d.value, itemStyle: { color: i === 0 ? _GOLD : 'rgba(42,91,215,0.38)', borderRadius: [0, 3, 3, 0] }, _growth: d.growth })), barWidth: '54%',
        label: { show: true, position: 'right', formatter: (p) => (hasGrowth && p.data && p.data._growth && p.data._growth !== '—') ? `${_num(p.value)}   ${p.data._growth}` : `${_num(p.value)}`, fontFamily: _EXFONT, fontSize: 12, fontWeight: 600, color: '#1c2530' } }],
    };
  }

  if (chartId === 'flow') {
    const src = (a.flow && a.flow.sources) || [];
    if (!src.length) return null;
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'item', formatter: (p) => `${p.name}<br/><b>${p.percent}%</b>` },
      legend: { orient: 'vertical', right: 0, top: 'middle', textStyle: { color: _INK, fontSize: 11, fontFamily: _EXFONT }, itemWidth: 12, itemHeight: 12, itemGap: 8 },
      series: [{ type: 'pie', radius: ['46%', '72%'], center: ['30%', '50%'], avoidLabelOverlap: true,
        label: { show: false }, labelLine: { show: false }, itemStyle: { borderColor: '#ffffff', borderWidth: 2 },
        data: src.map((s, i) => ({ name: s.label, value: s.value, itemStyle: { color: _GOLD_RAMP[i % _GOLD_RAMP.length] } })) }],
    };
  }

  if (chartId === 'sentiment') {
    const tl = (a.sentiment && a.sentiment.timeline) || [];
    if (tl.length < 3) return null;
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'axis' },
      grid: { left: 6, right: 16, top: 16, bottom: 22, containLabel: true },
      xAxis: { type: 'category', data: tl.map((p) => `R${p.round}`), boundaryGap: false, axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false }, axisLabel },
      yAxis: { type: 'value', min: 0, max: 100, splitLine: { lineStyle: { color: _GRID } }, axisLabel, axisLine: { show: false }, axisTick: { show: false } },
      series: [{ type: 'line', data: tl.map((p) => (p.score == null ? 50 : p.score)), smooth: true, symbol: 'circle', symbolSize: 6,
        lineStyle: { color: _GOLD, width: 2.6 }, itemStyle: { color: _GOLD },
        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: 'rgba(42,91,215,0.14)' }, { offset: 1, color: 'rgba(42,91,215,0)' }]) },
        markPoint: { symbol: 'circle', symbolSize: 8, data: [{ type: 'max', name: 'peak' }, { type: 'min', name: 'trough' }], itemStyle: { color: _GOLD }, label: { show: true, formatter: '{c}', color: '#1c2530', fontFamily: _EXFONT, fontWeight: 600, fontSize: 11, position: 'top' } },
        markLine: { silent: true, symbol: 'none', data: [{ type: 'average', name: 'avg' }], lineStyle: { color: _GREY, type: 'dashed', width: 1 }, label: { formatter: 'avg {c}', color: _INK, fontFamily: _EXFONT, fontSize: 10, position: 'insideEndTop' } } }],
    };
  }

  if (chartId === 'deptsentiment') {
    // Multi-line: one decision-core department per line, sentiment 0-100 per
    // round. `null` points break the line (a round where that unit was silent).
    const dp = a.department_positions || {};
    const rounds = (dp.timeline && dp.timeline.rounds) || [];
    const series = (dp.timeline && dp.timeline.series) || [];
    if (rounds.length < 2 || !series.length) return null;
    const palette = ['#fb7c4d', '#2383E2', '#0F7B6C', '#a9853f', '#8b5cf6', '#e11d48'];
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'axis' },
      legend: { data: series.map((s) => s.department), top: 0, type: 'scroll',
        textStyle: { color: _INK, fontSize: 10, fontFamily: 'JetBrains Mono, monospace' },
        itemWidth: 14, itemHeight: 8 },
      grid: { left: 6, right: 16, top: 26, bottom: 22, containLabel: true },
      xAxis: { type: 'category', data: rounds.map((r) => `R${r}`), boundaryGap: false,
        axisLine: { lineStyle: { color: _GRID } }, axisTick: { show: false }, axisLabel },
      yAxis: { type: 'value', min: 0, max: 100, splitLine: { lineStyle: { color: _GRID } },
        axisLabel, axisLine: { show: false }, axisTick: { show: false } },
      series: series.map((s, i) => ({
        name: s.department, type: 'line', data: s.points, connectNulls: false,
        smooth: 0.3, showSymbol: false,
        lineStyle: { color: s.color || palette[i % palette.length], width: 2.4 },
        emphasis: { focus: 'series' },
      })),
    };
  }

  if (chartId === 'heatmap') {
    // Bubble scatter: each hotspot is a circle sized by intensity, placed by
    // the normalised x/y (0..1) proxy coords. No real map — a clean ECharts
    // scatter matching the other four charts, with labels + hover tooltip.
    const spots = (a.heatmap && a.heatmap.hotspots) || [];
    if (!spots.length) return null;
    const maxI = Math.max(...spots.map((s) => s.intensity || 0), 0.0001);
    const data = spots.map((s) => ({
      name: s.label,
      // y flipped (1 - y): source coords are screen-space (y grows downward).
      value: [s.x, 1 - s.y, s.intensity || 0],
    }));
    return {
      ...base,
      // One muted explainer line (the outer "Geographic Heatmap" caption is the
      // title; this says how to READ it — users couldn't tell before).
      title: {
        left: 0, top: 0,
        text: 'Bigger bubble = mentioned more often by agents = hotter activity',
        textStyle: { color: '#8a8378', fontSize: 10.5, fontWeight: 400, fontFamily: 'Inter, system-ui, sans-serif' },
      },
      tooltip: {
        ...base.tooltip, trigger: 'item',
        formatter: (p) => `${p.data.name}<br/><b>${Math.round((p.data.value[2] / maxI) * 100)}%</b> of peak activity`,
      },
      // Extra top room for the title; a size legend pinned bottom-right.
      graphic: [{
        type: 'group', right: 8, bottom: 6,
        children: [
          { type: 'circle', shape: { cx: 0, cy: 0, r: 4 }, style: { fill: _GOLD, opacity: 0.55 } },
          { type: 'circle', shape: { cx: 22, cy: 0, r: 9 }, style: { fill: _GOLD, opacity: 0.55 } },
          { type: 'text', style: { x: 36, y: -5, text: 'less  →  more mentioned', fill: '#8a8378', font: '10px Inter, system-ui, sans-serif' } },
        ],
      }],
      grid: { left: 12, right: 12, top: 34, bottom: 26, containLabel: false },
      xAxis: { type: 'value', min: 0, max: 1, show: false },
      yAxis: { type: 'value', min: 0, max: 1, show: false },
      series: [{
        type: 'scatter',
        data,
        // radius scales with intensity (14–46px), like the old canvas gradient
        symbolSize: (v) => 14 + (v[2] / maxI) * 32,
        itemStyle: {
          color: _GOLD,
          opacity: 0.55,
          shadowBlur: 14,
          shadowColor: 'rgba(42,91,215,0.4)',
        },
        emphasis: { itemStyle: { opacity: 0.85 } },
        label: {
          show: true, position: 'bottom', distance: 6,
          formatter: (p) => p.data.name,
          // Hotter spots (≥60% of peak) get a bolder, darker label so the eye
          // reads the hierarchy — the big bubbles ARE the takeaway.
          color: (p) => (p.data.value[2] / maxI >= 0.6 ? _INK : '#9a938a'),
          fontWeight: (p) => (p.data.value[2] / maxI >= 0.6 ? 600 : 400),
          fontSize: 10, fontFamily: 'Inter, system-ui, sans-serif',
        },
        labelLayout: { hideOverlap: true },  // drop labels that would collide
      }],
    };
  }

  if (chartId === 'actionmix') {
    // Donut of action types — is the crowd CREATING opinion or SPREADING it?
    const rows = (Array.isArray(a.actionmix) ? a.actionmix : []).filter((d) => Number.isFinite(d.value) && d.value > 0);
    if (!rows.length) return null;
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'item', formatter: (p) => `${p.name}<br/><b>${p.value}</b> (${p.percent}%)` },
      legend: { orient: 'vertical', right: 0, top: 'middle', textStyle: { color: _INK, fontSize: 11 }, itemWidth: 12, itemHeight: 12, itemGap: 8 },
      series: [{ type: 'pie', radius: ['46%', '72%'], center: ['30%', '50%'], avoidLabelOverlap: true,
        label: { show: false }, labelLine: { show: false }, itemStyle: { borderColor: '#fffefa', borderWidth: 2 },
        data: rows.map((d, i) => ({ name: d.label, value: d.value, itemStyle: { color: d.color || _GOLD_RAMP[i % _GOLD_RAMP.length] } })) }],
    };
  }

  if (chartId === 'topvoices') {
    // Horizontal bar — who took the most actions (agent_name carries the type).
    const rows = (Array.isArray(a.topvoices) ? a.topvoices : []).filter((d) => Number.isFinite(d.value));
    if (!rows.length) return null;
    const sorted = [...rows].sort((x, y) => (y.value || 0) - (x.value || 0));
    return {
      ...base,
      tooltip: { ...base.tooltip, trigger: 'item', formatter: (p) => `${p.name}<br/><b>${p.value}</b> actions` },
      grid: { left: 4, right: 40, top: 6, bottom: 4, containLabel: true },
      xAxis: { type: 'value', show: false },
      yAxis: { type: 'category', data: sorted.map((d) => d.label), inverse: true, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#14202e', fontSize: 11.5, fontWeight: 500 } },
      series: [{ type: 'bar', data: sorted.map((d) => d.value), barWidth: '56%',
        itemStyle: { color: _GOLD, opacity: 0.85, borderRadius: [0, 2, 2, 0] },
        label: { show: true, position: 'right', formatter: (p) => `${p.value}`, fontFamily: 'JetBrains Mono, monospace', fontSize: 11, color: '#1c2530' } }],
    };
  }

  return null;
}

export function renderInlineChart(chartId, canvas, analyticsPayload) {
  const fn = RENDERERS[chartId];
  const a = analyticsPayload || {};
  const canvasFallback = () => {
    if (!fn) { drawEmpty(canvas, `Unknown chart: ${chartId}`); return; }
    fn(canvas, a);
  };
  // heatmap now has an ECharts bubble-scatter option (_echOption), so it goes
  // through the ECharts path like the rest. The Canvas renderHeatmapChart stays
  // as the fallback if ECharts fails to load or produces no option.
  if (!canvas) { canvasFallback(); return; }

  // Try ECharts (gold, matches the case page). Mount into the canvas's parent
  // host; hide the canvas. Fall back to Canvas on any failure — never blank.
  const host = canvas.parentElement;
  if (!host) { canvasFallback(); return; }
  import('echarts').then((mod) => {
    const echarts = mod.default || mod;
    if (!echarts || !echarts.init) { canvasFallback(); return; }
    const option = _echOption(echarts, chartId, a);
    if (!option) { canvasFallback(); return; } // insufficient data → let Canvas show its message
    const div = document.createElement('div');
    div.className = 'inline-chart__ec';
    div.style.width = '100%';
    div.style.height = (canvas.clientHeight ? canvas.clientHeight + 'px' : '220px');
    canvas.style.display = 'none';
    host.appendChild(div);
    try {
      const chart = echarts.init(div, null, { renderer: 'canvas' });
      chart.setOption(option);
      const onResize = () => { try { chart.resize(); } catch (e) { /* noop */ } };
      window.addEventListener('resize', onResize, { passive: true });
    } catch (e) {
      div.remove();
      canvas.style.display = '';
      canvasFallback();
    }
  }).catch(canvasFallback);
}

// Returns true iff the analytics payload contains enough data for the
// given chart id to render anything meaningful. Used by the report
// renderer to hide the whole `[[chart:xxx]]` placeholder when the LLM
// asked for a chart the backend's chart_aggregator didn't produce
// (e.g. a geographic heatmap for a single-city scenario). Without this
// upfront check the user sees an awkward empty box with "No data" text
// even though the section's prose is otherwise complete.
//
// We model "has data" as "the relevant top-level key is a non-empty
// list or object". Different charts have different shapes:
//   gdp:       data.series (preferred) or data.withConcert (legacy)
//   industry:  data.industries / data.values arrays
//   flow:      data.origins / data.values arrays
//   heatmap:   data.hotspots array
//   sentiment: data.series or data.values
// When in doubt we err on the side of showing — better to display a
// "No data" placeholder than silently drop a real chart.
// Every chart the guard rejects, with the reason and what the payload actually
// held. Three of these guards have already shipped checking a field name the
// aggregator never returns — `industry`, `flow` and `sentiment` were each
// invisible for a while with perfectly good data behind them — and the failure
// mode is silent: report.js deletes the placeholder and its caption, so nobody
// can tell "the model never asked for a chart" from "the guard threw one away".
// Read it in the console as `window.__lokaChartDrops`.
const _drops = [];
function _drop(chartId, reason, payload) {
  const keys = payload && typeof payload === 'object'
    ? (Array.isArray(payload) ? `array(${payload.length})` : Object.keys(payload).join(','))
    : String(payload);
  _drops.push({ chartId, reason, sawKeys: keys });
  try {
    // eslint-disable-next-line no-console
    console.warn(`[chart-drop] ${chartId} — ${reason} · payload keys: ${keys}`);
    if (typeof window !== 'undefined') window.__lokaChartDrops = _drops;
  } catch { /* console unavailable — the array still holds the record */ }
  return false;
}

export function hasChartData(chartId, analyticsPayload) {
  if (!analyticsPayload) return _drop(chartId, 'no analytics payload at all', null);
  // The dept-sentiment chart's data lives under `department_positions`, not a
  // key matching its chart id — remap so the guard reads the right object.
  const a = chartId === 'deptsentiment'
    ? analyticsPayload.department_positions
    : analyticsPayload[chartId];
  if (!a || typeof a !== 'object') {
    return _drop(chartId, `payload has no usable "${chartId === 'deptsentiment' ? 'department_positions' : chartId}" object`,
                 analyticsPayload);
  }
  switch (chartId) {
    case 'gdp':
      return ((Array.isArray(a.series) && a.series.length > 0
               && a.series.some(s => Array.isArray(s.values) && s.values.length))
              || (Array.isArray(a.withConcert) && a.withConcert.length > 0))
          || _drop(chartId, 'needs series[].values or withConcert[]', a);
    case 'industry':
      // aggregate_industry returns a BARE array [{label,value,...}] — `a` IS it.
      // (Old guard checked a.industries/a.values, which never exist → the
      // industry chart was always hidden even with real data.)
      return ((Array.isArray(a) && a.some(d => Number.isFinite(d && d.value)))
              || (Array.isArray(a.industries) && a.industries.length > 0))
          || _drop(chartId, 'needs a bare array of {value} or industries[]', a);
    case 'flow':
      // aggregate_flow returns {sources:[...]} — check the real field.
      return ((Array.isArray(a.sources) && a.sources.length > 0)
              || (Array.isArray(a.origins) && a.origins.length > 0))
          || _drop(chartId, 'needs sources[] or origins[]', a);
    case 'heatmap':
      // Geographic Heatmap is intentionally retired — the bubble-scatter proxy
      // was confusing (not a real map) and added little over the other figures.
      // Always report "no data" so report.js hides the placeholder + its caption
      // wherever the LLM still asks for a [[chart:heatmap]]. It is also out of
      // the planner's whitelist now, so reaching here means a stale placeholder.
      return _drop(chartId, 'chart type retired — always hidden', a);
    case 'sentiment':
      // aggregate_sentiment returns {timeline:[{round,score}]}; the renderer
      // needs ≥3 points. (Old guard checked a.series/a.values → sentiment was
      // always hidden even with a full timeline.)
      return ((Array.isArray(a.timeline) && a.timeline.length >= 3)
              || (Array.isArray(a.series) && a.series.length > 0)
              || (Array.isArray(a.values) && a.values.length > 0))
          || _drop(chartId, 'needs timeline[] with 3+ points, or series[]/values[]', a);
    case 'deptsentiment':
      // Department roll-up: chartable only with ≥2 rounds and ≥1 series.
      return !!(a.has_data && a.timeline
                && Array.isArray(a.timeline.rounds) && a.timeline.rounds.length >= 2
                && Array.isArray(a.timeline.series) && a.timeline.series.length > 0)
          || _drop(chartId, 'needs has_data + timeline.rounds>=2 + timeline.series', a);
    case 'actionmix':
    case 'topvoices':
      // These aggregators return a bare array of {label,value}. `a` IS that
      // array — show if it has at least one positive-valued row.
      return (Array.isArray(a) && a.some(d => Number.isFinite(d && d.value) && d.value > 0))
          || _drop(chartId, 'needs a bare array with at least one value > 0', a);
    default:
      // Unknown chart id (no Canvas/ECharts renderer for it) — hide the
      // placeholder instead of rendering a grey "Unknown chart: xxx" box.
      // We can only paint charts we have a renderer for, so if there's no
      // entry in RENDERERS this id can never produce anything meaningful.
      return _drop(chartId, 'no renderer exists for this chart id', a);
  }
}

export const CHART_TITLES = {
  gdp: 'GDP Trajectory',
  industry: 'Industry Impact',
  flow: 'Visitor Origin',
  heatmap: 'Geographic Heatmap',
  sentiment: 'Sentiment Timeline',
  actionmix: 'Discussion Activity',
  topvoices: 'Most Active Participants',
  deptsentiment: 'Core Department Attitude Evolution',
};

// ════════════════════════════════════════════════════════════════════════
// Structured EXHIBITS (Phase 2) — richer MGI-style chart TYPES driven by the
// report's own numbers (not the 7 generic telemetry charts). The backend emits
// <div class="inline-exhibit" data-exhibit='<json>'> where json is:
//   { type, title, subtitle, unit, source, categories?, series, delta?, notes? }
// Supported types: comparison / range_bars, scenario_range, grouped_bars,
// waterfall, timeseries. Same MGI-blue styling as the telemetry charts, plus
// direct value/range labels and an optional delta annotation (the "+76%" touch).
// ════════════════════════════════════════════════════════════════════════
function _exhibitBase() {
  return {
    backgroundColor: 'transparent',
    textStyle: { fontFamily: _EXFONT },
    tooltip: {
      backgroundColor: '#fff', borderColor: 'rgba(42,91,215,0.35)', borderWidth: 1,
      textStyle: { color: '#1c2530', fontSize: 12, fontFamily: _EXFONT },
      extraCssText: 'box-shadow:0 6px 16px rgba(28,37,48,.10);border-radius:6px;',
    },
  };
}

function _exhibitOption(echarts, spec) {
  if (!spec || !spec.type) return null;
  const base = _exhibitBase();
  const axisLabel = { color: _INK, fontSize: 11, fontFamily: _EXFONT };
  const t = spec.type;
  // `spec.delta` is NOT DRAWN. It used to render as a bold accent pinned to the
  // top-right corner — the MGI "+76%" touch — and it collided with something in
  // every layout it was tried in: first the legend, then, after being moved down
  // and width-capped, the bar value labels and the bars themselves.
  //
  // The root cause is not the geometry. The field is specified as a short accent
  // and the model writes whole sentences into it ("Tourism range driven by import
  // content (10–60%), construction by sectoral and labor-income elasticity"), so
  // no fixed corner can hold it. A floating absolutely-positioned text over a
  // 320px plot has nowhere safe to go.
  //
  // Deleted rather than tuned again. The information is not lost: `delta` is a
  // restatement of a conclusion the surrounding prose already carries, and the
  // chart keeps its own value labels. Charts that cannot be laid out reliably
  // are worse than charts without decoration.
  const deltaGraphic = undefined;

  if (t === 'comparison' || t === 'range_bars') {
    const rows = (spec.series || []).slice(0, 8);
    if (!rows.length) return null;
    const fmt = (n) => (n == null ? '' : Number(n).toLocaleString());
    // The LLM emits comparison rows in TWO shapes: lo/hi RANGE bars
    // ({label, lo, hi}) or single-VALUE bars ({label, value}). Detect which so
    // a value-only spec doesn't crash the range formatters (undefined.lo).
    const isRange = rows.some((r) => r.lo != null || r.hi != null);
    // Row labels wrap, but only so far. Both extremes were tried and both
    // failed, in opposite directions:
    //
    //   overflow:'truncate'  → "Gross International Vi…", "Estimated Leakage
    //                          (For…" — the cut-off part is exactly what tells
    //                          one row from another.
    //   overflow:'break', no cap → a label like "Finance Ministry conservative
    //                          case (40–50% demand retention, 1.3x multiplier,
    //                          legacy costs embedded)" wraps to six lines. With
    //                          two rows on a fixed-height chart each category
    //                          band is only a few lines tall, so neighbouring
    //                          labels printed through each other.
    //
    // So: wrap, and cap at three lines. `_clip` cuts on a word boundary at
    // roughly the character count three lines hold, which keeps the
    // distinguishing words that truncation was eating while bounding the height
    // that free wrapping was not.
    const LBL_W = 190;
    const LBL_LINES = 3;
    const commonYAxis = {
      type: 'category', inverse: true,
      data: rows.map((r) => _clip(r.label, LBL_W, LBL_LINES)),
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: {
        color: _INK, fontSize: 12.5, fontFamily: _EXFONT,
        width: LBL_W, overflow: 'break', lineHeight: 15, interval: 0,
      },
    };
    if (!isRange) {
      // Simple value bars (e.g. "2025 Actual 55" vs "2030 Target 65").
      return {
        ...base, graphic: deltaGraphic,
        tooltip: { ...base.tooltip, trigger: 'item', formatter: (p) => `${p.name}: ${fmt(p.value)}${spec.unit ? ' ' + spec.unit : ''}` },
        grid: { left: 4, right: 84, top: 6, bottom: 4, containLabel: true },
        xAxis: { type: 'value', min: 0, show: false },
        yAxis: commonYAxis,
        series: [
          { name: 'value', type: 'bar', barWidth: '52%',
            data: rows.map((r) => ({ value: r.value != null ? r.value : 0, itemStyle: { color: r.primary ? _GOLD : 'rgba(42,91,215,0.42)', borderRadius: 3 } })),
            label: { show: true, position: 'right', formatter: (p) => `${fmt(p.value)}${spec.unit ? ' ' + spec.unit : ''}`, color: '#1c2530', fontFamily: _EXFONT, fontWeight: 600, fontSize: 12 } },
        ],
      };
    }
    // Range bars now START AT ZERO, with the interval shown as a lighter tip.
    //
    // They used to float: a transparent spacer of width `lo` followed by a
    // visible bar of width `hi − lo`, so each bar hung in mid-air between its
    // bounds. That is a defensible way to draw an interval and a bad way to draw
    // a comparison, because the length a reader actually sees encodes the RANGE
    // WIDTH rather than the value. A shipped chart made the point:
    //
    //   Gross    6.8–11.4  → width 4.6 → the LONGEST bar
    //   Leakage  1.8–2.9   → width 1.1 → the SHORTEST bar
    //   Net      5–8.5     → width 3.5
    //
    // The ordering happened to survive there, but a wide-but-small quantity
    // would have out-drawn a narrow-but-large one. Length now runs 0 → hi, which
    // is the reading people bring to a bar chart, and the solid/light boundary
    // sits at `lo` so the interval is still visible as the pale tip.
    //
    // The value axis is also drawn now. A floating bar with no scale gave a
    // reader nothing to locate its left edge against; zero-based bars need the
    // axis less, but the ticks make the tip widths comparable across rows.
    const softFor = (r) => (r.primary ? 'rgba(42,91,215,0.30)' : 'rgba(42,91,215,0.16)');
    return {
      ...base, graphic: deltaGraphic,
      tooltip: {
        ...base.tooltip, trigger: 'item',
        formatter: (p) => ((p.data && p.data.lo != null)
          ? `${p.name}: ${fmt(p.data.lo)}–${fmt(p.data.hi)}${spec.unit ? ' ' + spec.unit : ''}`
          : p.name),
      },
      grid: { left: 4, right: 92, top: 6, bottom: 4, containLabel: true },
      xAxis: {
        type: 'value', min: 0,
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: _INK, fontFamily: _EXFONT, fontSize: 10 },
        splitLine: { lineStyle: { color: _GRID } },
      },
      yAxis: commonYAxis,
      series: [
        // 0 → lo, solid: the part of the estimate that is not in dispute.
        { name: 'low', type: 'bar', stack: 'r', barWidth: '52%',
          data: rows.map((r) => ({
            value: r.lo || 0, lo: r.lo, hi: r.hi,
            itemStyle: { color: r.primary ? _GOLD : 'rgba(42,91,215,0.42)' },
          })) },
        // lo → hi, pale: the width of the range itself.
        { name: 'range', type: 'bar', stack: 'r', barWidth: '52%',
          data: rows.map((r) => ({
            value: Math.max((r.hi || 0) - (r.lo || 0), 0), lo: r.lo, hi: r.hi,
            itemStyle: { color: softFor(r), borderRadius: [0, 3, 3, 0] },
          })),
          label: { show: true, position: 'right', formatter: (p) => `${fmt(p.data.lo)}–${fmt(p.data.hi)}`, color: '#1c2530', fontFamily: _EXFONT, fontWeight: 600, fontSize: 12 } },
      ],
    };
  }

  if (t === 'scenario_range') {
    const cats = spec.categories || [];
    const series = spec.series || [];
    if (!cats.length || !series.length) return null;
    // Bar height is the midpoint of the [lo, hi] pair. It must NOT be rounded to
    // an integer, which is what this did until a shipped report exposed it: a
    // chart of economic multipliers came through as
    //   0.8–0.95 → 1   1.3–1.6 → 1   1.6–1.8 → 2   1.5–1.65 → 2   2–2.2 → 2
    // so six distinct ranges rendered as two short bars and four identical tall
    // ones, and "1.5–1.65" stood exactly as tall as "2–2.2". The labels were
    // right and the bars were wrong, which is the worst failure mode available —
    // the chart looks correct.
    //
    // Any series under ~10 was destroyed by this: multipliers, ratios,
    // percentage points, interest rates. Keep the real midpoint and let the
    // value axis scale itself.
    const mid = (pair) => (((Number(pair[0]) || 0) + (Number(pair[1]) || 0)) / 2);
    const rangeLbl = (p) => { const d = (series[p.seriesIndex].data[p.dataIndex]) || []; return `${(d[0] || 0).toLocaleString()}–${(d[1] || 0).toLocaleString()}`; };
    return {
      ...base, graphic: deltaGraphic,
      legend: { data: series.map((s) => s.name), top: 0, left: 0, icon: 'roundRect', itemWidth: 11, itemHeight: 11, itemGap: 18, textStyle: { color: _INK, fontSize: 12, fontFamily: _EXFONT } },
      grid: { left: 4, right: 12, top: 44, bottom: 8, containLabel: true },
      xAxis: { type: 'category', data: cats, axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false },
        // `spec.notes` is NOT DRAWN. It used to append a second line under each
        // category label ("p 0.25 (Conservative)"), which was fine for a short
        // probability tag and unusable once the model started writing sentences
        // into it ("Tourism assumes 70–75% post-event demand retention; Finance
        // assumes 40–50%"). An axis label is not a place for a sentence, and the
        // scenario names in the legend already say which is which.
        //
        // Category label only, wrapped inside a fixed width, every one shown.
        axisLabel: { color: '#1c2530', fontFamily: _EXFONT, fontSize: 13, fontWeight: 600, lineHeight: 15,
          interval: 0, width: 110, overflow: 'break' } },
      yAxis: { type: 'value', axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false }, splitLine: { lineStyle: { color: _GRID } } },
      series: series.map((s, si) => ({ name: s.name, type: 'bar', barWidth: '30%',
        itemStyle: { color: si === 0 ? _GOLD : '#9db8ec', borderRadius: [3, 3, 0, 0] },
        data: (s.data || []).map((pair) => mid(pair)),
        label: { show: true, position: 'top', formatter: rangeLbl, color: si === 0 ? '#1c2530' : _INK, fontFamily: _EXFONT, fontWeight: 600, fontSize: 11 } })),
    };
  }

  if (t === 'grouped_bars') {
    const cats = spec.categories || [];
    const series = spec.series || [];
    if (!cats.length || !series.length) return null;
    // MGI two-tone: hero series = deep navy, comparison = bright blue.
    // Three or more series used to paint every series after the first navy, so
    // e.g. "median" and "best 10%" were indistinguishable. Past two series use
    // a light→dark ramp (ordered series such as low/median/high read naturally).
    const _RAMP3 = ['#8fb0ef', _GOLD, _NAVY, '#9aa3ad', '#b9cdf6', '#3f6fd8'];
    const colorFor = (si) => (series.length <= 1 ? _GOLD
      : series.length === 2 ? (si === 0 ? _GOLD : _NAVY)
      : _RAMP3[si % _RAMP3.length]);
    return {
      ...base, graphic: deltaGraphic,
      legend: series.length > 1 ? { data: series.map((s) => s.name), top: 0, right: 0, icon: 'rect', itemWidth: 11, itemHeight: 11, itemGap: 16, textStyle: { color: _INK2, fontSize: 12, fontFamily: _EXFONT } } : undefined,
      // Top room is now only for the legend. The old `hasRatios ? 58` reserved a
      // band for the ratio callouts that are no longer drawn, which left an empty
      // strip above the bars. bottom 8 rather than 24 because `containLabel`
      // already grows the grid to fit the wrapped category labels.
      grid: { left: 4, right: 12, top: series.length > 1 ? 40 : 14, bottom: 8, containLabel: true },
      // Same reasoning as scenario_range: keep every category visible and let a
      // long one wrap rather than be silently dropped.
      xAxis: { type: 'category', data: cats, axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false },
        axisLabel: { color: _INK2, fontFamily: _EXFONT, fontSize: 12, fontWeight: 500,
          interval: 0, width: 100, overflow: 'break', lineHeight: 14 } },
      yAxis: { type: 'value', axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false }, splitLine: { lineStyle: { color: _GRID } } },
      series: series.map((s, si) => ({ name: s.name, type: 'bar', barWidth: series.length > 1 ? '30%' : '46%', barGap: '10%',
        itemStyle: { color: colorFor(si), borderRadius: [2, 2, 0, 0] },
        data: s.data,
        label: { show: true, position: 'top', formatter: (p) => `${p.value}`, color: _INK2, fontFamily: _EXFONT, fontWeight: 600, fontSize: 11 } })),
    };
  }

  // `waterfall` no longer draws a waterfall. It draws plain columns from zero.
  //
  // The floating version was a real waterfall — each step stacked on a
  // transparent base holding the running total — and it failed in a way that
  // read as a rendering fault rather than a data one. A step carrying `value`
  // but no `delta` and not flagged `isTotal` fell to `d = 0`, so its column had
  // zero height and simply did not appear. In a shipped report that produced
  // seven category labels under six visible bars, which makes EVERY label look
  // shifted one position to the right.
  //
  // Two further problems came with the float, independent of that bug: a bar
  // that starts partway up has no zero line to read against (this chart hides
  // its value axis), and the running total means one bad step silently displaces
  // every step after it.
  //
  // Columns from zero fix all three. Each bar is its own number, negatives drop
  // below the axis on their own, a missing `delta` falls back to `value` instead
  // of vanishing, and nothing downstream depends on the step before it. The
  // arithmetic story is carried by the signed labels (+3.2, −3.5) and the
  // distinct colour on the total, which is what a reader was using anyway.
  if (t === 'waterfall') {
    const steps = spec.series || [];
    if (!steps.length) return null;
    const cats = steps.map((s) => s.label);
    // One number per step, whichever field the model actually filled. The old
    // code read `delta` only, which is why a value-only step disappeared.
    const vals = steps.map((s) => {
      const n = (s.delta != null) ? s.delta : s.value;
      return Number.isFinite(n) ? n : 0;
    });
    return {
      ...base, graphic: deltaGraphic,
      // Own formatter. The axis-trigger default prints "● <series name> <value>",
      // and a column chart has exactly one series, so that line carries no
      // information — a shipped report showed `● v  100` on hover, `v` being the
      // series' internal name. Restating the bar's own label instead keeps hover
      // and print identical (same sign, same total handling) and adds the unit,
      // which the printed label has no room for.
      tooltip: {
        ...base.tooltip, trigger: 'axis',
        formatter: (ps) => {
          const p = Array.isArray(ps) ? ps[0] : ps;
          if (!p) return '';
          const v = vals[p.dataIndex];
          const s = steps[p.dataIndex] || {};
          const shown = s.isTotal ? `${v}` : (v > 0 ? '+' : '') + v;
          return `${p.name}<br/><b>${shown}</b>${spec.unit ? ' ' + spec.unit : ''}`;
        },
      },
      // bottom 8 rather than 24: `containLabel` already reserves room for the
      // rotated labels below, and the old fixed 24 stacked on top of that
      // pushed the plot up until the bars lost half their height.
      grid: { left: 4, right: 12, top: 16, bottom: 8, containLabel: true },
      // Every step label must show — a hidden step is a missing part of the
      // arithmetic — so `interval: 0` stays. Two things were tried and dropped:
      // no width cap at all (labels printed through each other into one
      // illegible line) and rotate+truncate (produced unreadable stubs: "ine GDP
      // Att…", "Less: Capex debt…", "Net Fiscal Benef…").
      //
      // Wrapping upright is the version that works. `break` keeps whole words,
      // so a three-line label is still readable where a truncated one is not,
      // and `containLabel` grows the grid to fit whatever height results.
      xAxis: {
        type: 'category', data: cats,
        axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false },
        axisLabel: {
          ...axisLabel, interval: 0, width: 88, overflow: 'break',
          lineHeight: 13, margin: 10,
        },
      },
      // The zero line is now the reference every bar is read against, so it is
      // drawn — a column chart with negatives and no axis line is unreadable.
      yAxis: {
        type: 'value',
        axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false },
        splitLine: { lineStyle: { color: _GRID } },
      },
      series: [
        // Named even though the tooltip above no longer prints it: `v` was a
        // scratch name that leaked to the reader once already.
        { name: 'Value', type: 'bar', barWidth: '50%',
          data: steps.map((s, i) => ({
            value: vals[i],
            itemStyle: {
              // Total keeps its own colour so the summary bar still reads as a
              // summary; negatives are red; everything else is the house blue.
              color: s.isTotal ? _GOLD : (vals[i] < 0 ? '#c96b6b' : 'rgba(42,91,215,0.5)'),
              borderRadius: 2,
            },
          })),
          // `position: 'top'` puts a negative bar's label at the TOP of that bar
          // — i.e. on the zero line, printed over the axis and the gridline.
          // 'outside' is the position that means "away from zero" for both
          // directions: above a positive column, below a negative one.
          label: {
            show: true, position: 'outside',
            formatter: (p) => {
              const v = vals[p.dataIndex];
              const s = steps[p.dataIndex];
              if (s.isTotal) return `${v}`;
              return (v > 0 ? '+' : '') + v;
            },
            color: '#1c2530', fontFamily: _EXFONT, fontSize: 11, fontWeight: 600,
          },
        },
      ],
    };
  }

  if (t === 'timeseries') {
    const series = spec.series || [];
    if (!series.length) return null;
    const cats = spec.categories && spec.categories.length ? spec.categories : (series[0].data || []).map((_, i) => 'T' + (i + 1));
    return {
      ...base, graphic: deltaGraphic, tooltip: { ...base.tooltip, trigger: 'axis' },
      grid: { left: 6, right: 124, top: 16, bottom: 22, containLabel: true },
      xAxis: { type: 'category', data: cats, boundaryGap: false, axisLine: { lineStyle: { color: 'rgba(28,37,48,0.16)' } }, axisTick: { show: false }, axisLabel },
      yAxis: { type: 'value', scale: true, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { show: false }, splitLine: { lineStyle: { color: _GRID } } },
      series: series.map((s, i) => { const lead = s.lead || i === 0; return {
        name: s.name, type: 'line', data: s.data, smooth: false, showSymbol: false,
        lineStyle: { color: lead ? _GOLD : _GREY, width: lead ? 3 : 1.8, type: lead ? 'solid' : 'dashed' },
        areaStyle: lead ? { color: 'rgba(42,91,215,0.08)' } : undefined, emphasis: { disabled: true },
        endLabel: { show: true, formatter: (p) => `${s.name} ${_num(p.value)}`, color: lead ? _GOLD : _GREY, fontFamily: _EXFONT, fontWeight: lead ? 700 : 600, fontSize: 12, offset: [8, 0] } }; }),
    };
  }

  // Connected scatter + frontier (ECharts — polished axes/ticks). Each series is
  // a trajectory of [x,y] points; optional frontier drawn as a bold envelope.
  if (t === 'connected_scatter') {
    const series = (spec.series || []).filter((s) => Array.isArray(s.points) && s.points.length);
    if (!series.length) return null;
    const ramp = ['#0b2948', '#2a5bd7', '#d63f7a', '#0f9d8c', '#c98a2a', '#7a5bd0', '#3f9dd8'];
    const nameTxt = (align) => ({ color: _INK, fontFamily: _EXFONT, fontSize: 11, fontWeight: 600, align });
    const ser = series.map((s, i) => { const c = s.color || ramp[i % ramp.length]; return {
      name: s.name, type: 'line', data: s.points, smooth: true, showSymbol: true, symbolSize: 7,
      lineStyle: { color: c, width: 1.8, opacity: 0.5 }, itemStyle: { color: c }, emphasis: { disabled: true },
      endLabel: { show: true, formatter: s.name, color: c, fontFamily: _EXFONT, fontWeight: 600, fontSize: 12 } }; });
    if (spec.frontier && Array.isArray(spec.frontier.points) && spec.frontier.points.length) {
      ser.push({ name: 'frontier', type: 'line', data: spec.frontier.points.slice().sort((a, b) => a[0] - b[0]),
        smooth: true, showSymbol: false, lineStyle: { color: _INK2, width: 2.5 }, z: 1, silent: true, emphasis: { disabled: true },
        endLabel: spec.frontier.label ? { show: true, formatter: spec.frontier.label, color: _INK2, fontFamily: _EXFONT, fontStyle: 'italic', fontSize: 11 } : undefined });
    }
    return {
      ...base, tooltip: { ...base.tooltip, trigger: 'item', formatter: (p) => `${p.seriesName}<br/>${(+p.value[0]).toLocaleString()} · ${p.value[1]}` },
      grid: { left: 8, right: 104, top: 18, bottom: 42, containLabel: true },
      xAxis: { type: 'value', scale: true, name: spec.xLabel || '', nameLocation: 'end', nameGap: 6, nameTextStyle: nameTxt('right'),
        axisLine: { lineStyle: { color: 'rgba(28,37,48,0.25)' } }, axisTick: { show: false }, splitLine: { show: false },
        axisLabel: { color: _INK, fontFamily: _EXFONT, fontSize: 10, formatter: (v) => (Math.abs(v) >= 1000 ? (v / 1000) + 'k' : v) } },
      yAxis: { type: 'value', scale: true, name: spec.yLabel || '', nameLocation: 'end', nameGap: 8, nameTextStyle: nameTxt('left'),
        axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: _INK, fontFamily: _EXFONT, fontSize: 10 }, splitLine: { lineStyle: { color: _GRID } } },
      series: ser,
    };
  }

  // Bubble scatter — x, y, size (magnitude), colour by category. MGI-style.
  if (t === 'bubble_scatter') {
    const pts = (spec.points || []).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
    if (!pts.length) return null;
    const maxS = Math.max(...pts.map((p) => p.size || 1), 1);
    const nameTxt = (align) => ({ color: _INK, fontFamily: _EXFONT, fontSize: 11, fontWeight: 600, align });
    return {
      ...base, tooltip: { ...base.tooltip, trigger: 'item', formatter: (p) => `${p.data.name}<br/>${spec.xLabel || 'x'}: ${p.data.value[0]}<br/>${spec.yLabel || 'y'}: ${p.data.value[1]}` },
      grid: { left: 8, right: 24, top: 18, bottom: 42, containLabel: true },
      xAxis: { type: 'value', scale: true, name: spec.xLabel || '', nameLocation: 'end', nameGap: 6, nameTextStyle: nameTxt('right'),
        axisLine: { lineStyle: { color: 'rgba(28,37,48,0.25)' } }, axisTick: { show: false }, splitLine: { lineStyle: { color: _GRID } }, axisLabel: { color: _INK, fontFamily: _EXFONT, fontSize: 10 } },
      yAxis: { type: 'value', scale: true, name: spec.yLabel || '', nameLocation: 'end', nameGap: 8, nameTextStyle: nameTxt('left'),
        axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: _GRID } }, axisLabel: { color: _INK, fontFamily: _EXFONT, fontSize: 10 } },
      series: [{ type: 'scatter',
        data: pts.map((p) => ({ name: p.name, value: [p.x, p.y], symbolSize: 12 + (p.size || 1) / maxS * 38, itemStyle: { color: p.color || _GOLD, opacity: 0.6, borderColor: '#fff', borderWidth: 1 } })),
        label: { show: true, position: 'right', formatter: (p) => p.data.name, color: _INK2, fontFamily: _EXFONT, fontSize: 11 }, labelLayout: { hideOverlap: true } }],
    };
  }

  // Dumbbell — two points per category joined by a thin connector (before/after,
  // baseline/scenario). rows: [{label, lo, hi}]. loLabel/hiLabel name the ends.
  if (t === 'dumbbell') {
    const rows = (spec.series || []).filter((r) => Number.isFinite(r.lo) && Number.isFinite(r.hi));
    if (!rows.length) return null;
    const cats = rows.map((r) => r.label);
    const loName = spec.loLabel || 'Low', hiName = spec.hiLabel || 'High';
    return {
      ...base, tooltip: { ...base.tooltip, trigger: 'item' },
      legend: { data: [loName, hiName], top: 0, right: 0, icon: 'circle', itemWidth: 10, itemHeight: 10, itemGap: 16, textStyle: { color: _INK2, fontSize: 12, fontFamily: _EXFONT } },
      grid: { left: 8, right: 40, top: 34, bottom: 10, containLabel: true },
      xAxis: { type: 'value', axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: _GRID } }, axisLabel: { color: _INK, fontFamily: _EXFONT, fontSize: 10 } },
      yAxis: { type: 'category', inverse: true, data: cats, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: _INK2, fontFamily: _EXFONT, fontSize: 12.5, fontWeight: 500 } },
      series: [
        { name: 'connector', type: 'bar', stack: 'd', silent: true, itemStyle: { color: 'transparent' }, data: rows.map((r) => Math.min(r.lo, r.hi)), barWidth: 2, tooltip: { show: false }, z: 1 },
        { name: 'connector2', type: 'bar', stack: 'd', data: rows.map((r) => Math.abs(r.hi - r.lo)), barWidth: 2, itemStyle: { color: 'rgba(28,37,48,0.28)' }, tooltip: { show: false }, z: 1 },
        { name: loName, type: 'scatter', data: rows.map((r) => [r.lo, r.label]), symbolSize: 13, itemStyle: { color: '#9db8ec' }, z: 3, label: { show: true, position: 'left', formatter: (p) => p.value[0], color: _INK2, fontFamily: _EXFONT, fontSize: 11, fontWeight: 600 } },
        { name: hiName, type: 'scatter', data: rows.map((r) => [r.hi, r.label]), symbolSize: 13, itemStyle: { color: _GOLD }, z: 3, label: { show: true, position: 'right', formatter: (p) => p.value[0], color: _INK2, fontFamily: _EXFONT, fontSize: 11, fontWeight: 600 } },
      ],
    };
  }

  return null;
}

// Mount a structured exhibit into `host`. Returns nothing; on any failure the
// host is left empty (caller decides fallback). Used by report.js to hydrate
// <div class="inline-exhibit" data-exhibit='<json>'> placeholders.
export function renderExhibit(host, spec) {
  if (!host || !spec) return;
  import('echarts').then((mod) => {
    const echarts = mod.default || mod;
    if (!echarts || !echarts.init) return;
    const option = _exhibitOption(echarts, spec);
    if (!option) return;
    const div = document.createElement('div');
    div.className = 'inline-chart__ec';
    div.style.width = '100%';
    const rows = (spec.type === 'comparison' || spec.type === 'range_bars') ? (spec.series || []).length : 0;
    div.style.height = ((spec.type === 'comparison' || spec.type === 'range_bars') ? Math.max(160, rows * 46 + 30) : 320) + 'px';
    host.appendChild(div);
    try {
      const chart = echarts.init(div, null, { renderer: 'canvas' });
      chart.setOption(option);
      // `spec.ratios` is NOT DRAWN. It used to paint a 22px bold "hero ratio"
      // above each group, positioned by converting a category to a pixel offset
      // AFTER render and re-running that on every resize. Three things made it
      // the wrong trade: the pixel map is only valid for the layout that existed
      // when it was read, `top: 20` puts the text inside the plot where the bars
      // and their own value labels already are, and it competed for the same
      // corner the delta accent was competing for.
      //
      // Charts here now carry only what echarts lays out itself — axes, legend,
      // bars, and each bar's own value label. Nothing is absolutely positioned
      // over the plot any more, which is why nothing can collide with it.
      // Removing this also drops a second setOption pass per chart.
      const ro = ('ResizeObserver' in window)
        ? new ResizeObserver(() => { try { chart.resize(); } catch (e) { /* noop */ } })
        : null;
      if (ro) ro.observe(div);
      window.addEventListener('resize', () => { try { chart.resize(); } catch (e) { /* noop */ } }, { passive: true });
    } catch (e) {
      div.remove();
    }
  }).catch(() => { /* noop */ });
}

