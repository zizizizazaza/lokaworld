// ECharts config for the benchmark twin panels. We keep the original
// narrative device — pred and act share the SAME noise seed, so the two
// curves rhyme and only the endpoint differs — by feeding echarts the points
// makeSeries() produced, NOT by letting echarts interpolate two endpoints.
//
// Tree-shaken echarts 6 build: only the pieces we use are registered.
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, MarkPointComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

echarts.use([LineChart, GridComponent, TooltipComponent, MarkPointComponent, CanvasRenderer]);

const INK = '#101116';
const BLUE = '#2547f4';
const GRID = 'rgba(0,0,0,0.06)';
const AXIS = '#9a9aa0';
const MONO = "'JetBrains Mono', ui-monospace, monospace";

// month labels along x — as-of on the left, then +N mo / +N yrs
function monthLabels(asOf, months, n) {
  const step = months / n;
  const [y, m] = asOf.split('-').map(Number);
  const out = [];
  for (let i = 0; i <= n; i++) {
    const total = (m - 1) + Math.round(i * step);
    const yy = y + Math.floor(total / 12);
    const mm = (total % 12) + 1;
    out.push(`${yy}-${String(mm).padStart(2, '0')}`);
  }
  return out;
}

function horizonMonths(horizon) {
  const mm = (horizon.match(/(\d+)\s*mo/) || [])[1];
  return mm ? parseInt(mm, 10) : 180;
}

// axis tick formatter reused from the unit
function fmtVal(v, u) {
  const r = Math.abs(v) >= 100 ? Math.round(v) : Math.round(v * 10) / 10;
  if (u === '%') return `${r}%`;
  if (u === '$') return Math.abs(r) >= 1000 ? `$${Math.round(r / 1000)}k` : `$${r}`;
  if (u === '$M') return `$${r}M`;
  if (u === '$B') return `$${r}B`;
  if (u === 'k') return Math.abs(r) >= 1000 ? `${(r / 1000).toFixed(1)}M` : `${r}k`;
  return String(r);
}

// Build the option for one panel. `ys` is the makeSeries() array; `ciBands`
// (pred only) is {lower:[], upper:[]} riding the same track.
export function buildOption({ c, which, ys, ciBands }) {
  const cu = c.viz.curve;
  const isPred = which === 'pred';
  const color = isPred ? BLUE : INK;
  const months = horizonMonths(c.horizon);
  const N = ys.length - 1;
  const labels = monthLabels(c.asOf, months, N);

  const series = [];

  // CI band (pred only): a lower baseline (invisible) + an upper stack area
  if (isPred && ciBands) {
    series.push({
      name: 'ci-lower', type: 'line', data: ciBands.lower,
      lineStyle: { opacity: 0 }, stack: 'ci', symbol: 'none', silent: true, z: 1,
    });
    series.push({
      name: 'ci-upper', type: 'line',
      // stacked delta so the fill sits between lower and upper
      data: ciBands.upper.map((u, i) => u - ciBands.lower[i]),
      lineStyle: { opacity: 0 }, stack: 'ci', symbol: 'none', silent: true, z: 1,
      areaStyle: { color: 'rgba(37,71,244,0.10)' },
    });
  }

  series.push({
    name: which, type: 'line', data: ys, smooth: 0.35, symbol: 'none',
    z: 3, lineStyle: { color, width: 2 },
    // draw-in animation echoes the old stroke-dashoffset reveal
    animationDuration: 1400, animationEasing: 'cubicOut',
    animationDelay: isPred ? 200 : 500,
    markPoint: {
      symbol: 'circle', symbolSize: 7, z: 4,
      data: [{ coord: [N, ys[N]] }],
      itemStyle: { color, borderColor: '#fff', borderWidth: 1.5 },
      label: { show: false },
    },
  });

  return {
    animation: true,
    grid: { left: 46, right: 16, top: 22, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#101116', borderWidth: 0, padding: [7, 10],
      textStyle: { color: '#fff', fontFamily: MONO, fontSize: 11 },
      axisPointer: { type: 'line', lineStyle: { color: 'rgba(0,0,0,0.35)', width: 1, type: 'dashed' } },
      formatter: (ps) => {
        const p = ps.find(x => x.seriesName === which) || ps[0];
        const moFromStart = Math.round((p.dataIndex / N) * months);
        const when = p.dataIndex === 0 ? `as of ${c.asOf}` : `+${moFromStart} mo`;
        return `<div style="opacity:.6;font-size:10px;letter-spacing:.06em">${when}</div>` +
               `<div style="font-weight:700;font-size:13px;margin-top:2px">${fmtVal(p.value, cu.u)}</div>`;
      },
    },
    xAxis: {
      type: 'category', data: labels, boundaryGap: false,
      axisLine: { lineStyle: { color: 'rgba(0,0,0,0.28)' } },
      axisTick: { show: false },
      axisLabel: {
        color: AXIS, fontFamily: MONO, fontSize: 9, letterSpacing: 1,
        interval: (i) => i === 0 || i === Math.round(N / 2) || i === N,
        formatter: (val, i) => {
          if (i === 0) return c.asOf.slice(0, 7);
          if (i === Math.round(N / 2)) return months >= 48 ? `+${(months / 24).toFixed(1)}Y` : `+${months / 2}MO`;
          if (i === N) return months >= 48 ? `+${Math.round(months / 12)}Y` : `+${months}MO`;
          return '';
        },
      },
    },
    yAxis: {
      type: 'value', min: cu.min, max: cu.max,
      splitNumber: 3,
      axisLine: { show: false }, axisTick: { show: false },
      splitLine: { lineStyle: { color: GRID } },
      axisLabel: { color: AXIS, fontFamily: MONO, fontSize: 9, formatter: (v) => fmtVal(v, cu.u) },
    },
    series,
  };
}

// Combined option — Simulated (blue) + Reality (ink) on ONE chart, sharing the
// pred CI band. `pred`/`act` are each { ys, ciBands } from seriesFor().
export function buildCombinedOption({ c, pred, act }) {
  const cu = c.viz.curve;
  const months = horizonMonths(c.horizon);
  const N = pred.ys.length - 1;
  const labels = monthLabels(c.asOf, months, N);

  const series = [];
  if (pred.ciBands) {
    series.push({
      name: 'ci-lower', type: 'line', data: pred.ciBands.lower,
      lineStyle: { opacity: 0 }, stack: 'ci', symbol: 'none', silent: true, z: 1,
    });
    series.push({
      name: 'ci-upper', type: 'line',
      data: pred.ciBands.upper.map((u, i) => u - pred.ciBands.lower[i]),
      lineStyle: { opacity: 0 }, stack: 'ci', symbol: 'none', silent: true, z: 1,
      areaStyle: { color: 'rgba(37,71,244,0.10)' },
    });
  }
  const line = (name, ys, color, z, delay, dash) => ({
    name, type: 'line', data: ys, smooth: 0.35, symbol: 'none', z,
    lineStyle: { color, width: 2, type: dash ? 'dashed' : 'solid' },
    animationDuration: 1400, animationEasing: 'cubicOut', animationDelay: delay,
    markPoint: {
      symbol: 'circle', symbolSize: 7, z: z + 1, data: [{ coord: [N, ys[N]] }],
      itemStyle: { color, borderColor: '#fff', borderWidth: 1.5 }, label: { show: false },
    },
  });
  // Reality solid underneath; Simulated dashed on top, so the two stay legible
  // even where the curves nearly coincide (an accurate call).
  series.push(line('act', act.ys, INK, 2, 500, false));
  series.push(line('pred', pred.ys, BLUE, 3, 200, true));

  return {
    animation: true,
    grid: { left: 46, right: 18, top: 16, bottom: 26 },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#101116', borderWidth: 0, padding: [7, 10],
      textStyle: { color: '#fff', fontFamily: MONO, fontSize: 11 },
      axisPointer: { type: 'line', lineStyle: { color: 'rgba(0,0,0,0.35)', width: 1, type: 'dashed' } },
      formatter: (ps) => {
        const idx = ps[0].dataIndex;
        const moFromStart = Math.round((idx / N) * months);
        const when = idx === 0 ? `as of ${c.asOf}` : `+${moFromStart} mo`;
        const p = ps.find(x => x.seriesName === 'pred');
        const a = ps.find(x => x.seriesName === 'act');
        let rows = '';
        if (p) rows += `<div style="color:#6f88ff;font-weight:700;font-size:13px;margin-top:2px">Simulated ${fmtVal(p.value, cu.u)}</div>`;
        if (a) rows += `<div style="font-weight:700;font-size:13px">Reality ${fmtVal(a.value, cu.u)}</div>`;
        return `<div style="opacity:.6;font-size:10px;letter-spacing:.06em">${when}</div>${rows}`;
      },
    },
    xAxis: {
      type: 'category', data: labels, boundaryGap: false,
      axisLine: { lineStyle: { color: 'rgba(0,0,0,0.28)' } },
      axisTick: { show: false },
      axisLabel: {
        color: AXIS, fontFamily: MONO, fontSize: 9, letterSpacing: 1,
        interval: (i) => i === 0 || i === Math.round(N / 2) || i === N,
        formatter: (val, i) => {
          if (i === 0) return c.asOf.slice(0, 7);
          if (i === Math.round(N / 2)) return months >= 48 ? `+${(months / 24).toFixed(1)}Y` : `+${months / 2}MO`;
          if (i === N) return months >= 48 ? `+${Math.round(months / 12)}Y` : `+${months}MO`;
          return '';
        },
      },
    },
    yAxis: {
      type: 'value', min: cu.min, max: cu.max, splitNumber: 3,
      axisLine: { show: false }, axisTick: { show: false },
      splitLine: { lineStyle: { color: GRID } },
      axisLabel: { color: AXIS, fontFamily: MONO, fontSize: 9, formatter: (v) => fmtVal(v, cu.u) },
    },
    series,
  };
}

export { echarts };
