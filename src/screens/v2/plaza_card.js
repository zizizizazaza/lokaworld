import { metricView } from './publication.js';

// Only use reported values. Other views may fill in playback timings, bar
// widths and participant counts for missing data; those aren't feed metadata.
export function plazaMeta(source, fallback = {}) {
  return {
    agents: Number(source.agents || source.agent_count || fallback.agent_count),
    rounds: Number(source.rounds || source.max_rounds || fallback.max_rounds),
    seconds: Number(source.video_duration_s),
    question: source.scenario || fallback.requirement || '',
    compare: source.compare,
    zh: source.zh?.compare,
    en: source.en?.compare,
  };
}

function activity(c, en) {
  const { agents, rounds, seconds } = c.plaza || {};
  if (c.videoReady && !c.historical_warning) {
    const s = Math.round(seconds);
    return Number.isSafeInteger(s) && s > 0
      ? `▶ ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
      : (en ? '▶ Video' : '▶ 视频');
  }
  if (Number.isSafeInteger(agents) && agents > 0) return en ? `${agents} agents` : `${agents} 位智能体`;
  if (Number.isSafeInteger(rounds) && rounds > 0) return en ? `${rounds} rounds` : `${rounds} 轮`;
  return '';
}

// A range is an interval, never an odds split. Include zero in the scale
// and place both ends on it. Leave unsupported compound formats as text.
function interval(text) {
  const match = text.replace(/[,，\s]/g, '').replaceAll('−', '-').match(
    /^([+-]?)(\p{Sc}?)(\d+(?:\.\d+)?)([%％]?)(?:–|—|~|～|至|-)([+-]?)(\p{Sc}?)(\d+(?:\.\d+)?)([%％]?)(?:[\p{L}/]+)?$/u
  );
  if (!match || (match[6] && match[6] !== match[2]) || (match[4] && !match[8])) return null;
  const lo = Number(match[1] + match[3]);
  const hi = Number(match[5] + match[7]);
  const start = Math.min(0, lo);
  const scale = Math.max(0, hi) - start;
  if (!(lo < hi) || !Number.isFinite(scale)) return null;
  return { type: 'interval', from: (lo - start) / scale * 100, to: (hi - start) / scale * 100 };
}

const percent = value => Number.isFinite(value) && value >= 0 && value <= 100;

// The bundled examples have their own authored comparisons and playback
// timings. Never use this path to fill gaps in an actual report.
export function exampleCard(c, lang) {
  const { left, right, pct } = c.compare || {};
  return {
    title: c.title, stat: c.stat, tone: c.tone === 'neg' ? 'neg' : 'blue',
    meta: [lang === 'en' ? 'Demo' : '示例', c.duration && `▶ ${c.duration}`].filter(Boolean).join(' · '),
    left, right, chart: left && right && percent(pct) ? { type: 'split', pct } : null,
  };
}

export function plazaCard(c, lang) {
  const en = lang === 'en';
  const m = c.metric;
  const { label, reason, conditional } = metricView(c, lang);
  const stat = String(c.stat ?? '').trim();
  const base = { title: c.title, stat, meta: activity(c, en), left: label, right: '', chart: null };
  if (c.historical_warning || m?.status === 'insufficient') {
    const question = c.plaza?.question;
    if (c.historical_warning && c.title === label) {
      const safe = question && !/[-−]\s*\d+(?:\.\d+)?\s*[%％]/.test(question);
      base.title = safe && !(en && /\p{Script=Han}/u.test(question))
        ? question : [label, c.id && '#' + c.id].filter(Boolean).join(' · ');
    }
    return { ...base, tone: 'muted', hint: c.historical_warning || reason,
      left: c.historical_warning ? (en ? 'Archived report' : '历史报告') : label,
      right: c.historical_warning ? (en ? 'Rerun before citing' : '引用前请重新推演')
        : (en ? 'Limited data' : '数据不足') };
  }

  const decline = /降幅|跌幅|下降|减少|\b(decline|drop|decrease|reduction)\b/i.test(label);
  base.tone = c.tone === 'neg' || /^[-−]/.test(stat) || (decline && m?.kind === 'range') ? 'neg' : 'blue';
  if (conditional || m?.kind === 'range') {
    base.left = label.replace(/\s*[（(](情景|scenario)[）)]$/i, '');
    base.right = conditional ? (en ? 'Scenario' : '情景测算') : (en ? 'Range' : '区间');
    if (m.unit?.endsWith('/month') && !stat.includes('/') && /\d$/.test(stat)) base.stat += en ? '/mo' : '/月';
    base.chart = interval(stat);
    return base;
  }

  // Preserve solver order (for cost or payback, the lower value can win).
  // Independent options need two scales of equal size, not a fictitious 100% sum.
  const [a, b] = c.bars || [];
  if (a?.label && b?.label && a.val && b.val && [a.raw_num, b.raw_num].every(Number.isFinite)) {
    const probability = ['probability', 'rank_probability'].includes(m?.kind);
    const scale = probability ? 100 : Math.max(Math.abs(a.raw_num), Math.abs(b.raw_num));
    if (scale && (!probability || [a.raw_num, b.raw_num].every(percent))) {
      base.chart = { type: 'pair', widths: [a, b].map(row => Math.abs(row.raw_num) / scale * 100) };
    }
    return { ...base, left: a.label, leftValue: a.val, right: b.label, rightValue: b.val,
      hint: [label, `${a.label} ${a.val}`, `${b.label} ${b.val}`].join(' · ') };
  }

  const cmp = c.plaza?.[lang] || c.plaza?.compare;
  if (cmp?.left && cmp.right && percent(cmp.pct)) {
    return { ...base, left: cmp.left, right: cmp.right, chart: { type: 'split', pct: cmp.pct } };
  }
  if (m?.kind === 'probability' && !a && /^\d+(?:\.\d+)?\s*[%％]$/.test(stat)) {
    const pct = Number(stat.slice(0, -1));
    if (percent(pct)) {
      const rest = Number((100 - pct).toFixed(10));
      return { ...base, left: `${label} ${stat}`, right: `${en ? 'Other' : '其余'} ${rest}%`,
        chart: { type: 'split', pct } };
    }
  }
  return { ...base, left: a?.label || label, right: a?.label ? label : m?.horizon || '' };
}
