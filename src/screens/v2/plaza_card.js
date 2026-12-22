import { isConditional, metricView } from './publication.js';

// Only use reported values. Other views may fill in playback timings, bar
// widths and participant counts for missing data; those aren't feed metadata.
export function plazaMeta(source, fallback = {}) {
  return {
    agents: Number(source.agents || source.agent_count || fallback.agent_count),
    rounds: Number(source.rounds || source.max_rounds || fallback.max_rounds),
    cohorts: source.cohort_count ?? source.cohorts?.length,
    sources: source.source_count ?? source.report6?.sec2_metrics?.sources?.length,
    seconds: Number(source.video_duration_s),
    createdAt: source.created_at || null,
    question: source.scenario || fallback.requirement || '',
    // Do not group on the truncated question or default slots used for Remix.
    slots: source.slots || null,
    compare: source.compare,
    zh: source.zh?.compare,
    en: source.en?.compare,
  };
}

const clean = text => String(text ?? '').normalize('NFKC').trim().replace(/\s+/g, ' ');

// Keep the order of the question intact except for one explicit recurring
// time budget. Do not shuffle terms in comparisons or compound constraints.
function eventKey(text) {
  const event = clean(text).replace(/(\d)\s*(?:小时|hours?\b|hrs?\b|h(?![a-z]))/gi, '$1h');
  const times = [...event.matchAll(/每(?:天|日|周|星期|月|年)\s*[\p{Script=Han}]{0,5}\s*\d+(?:\.\d+)?h/gu)];
  if (times.length !== 1 || /不|仅|分别|至少|最多|超过|少于|限于|前期|后期|或|相比|改为|[<>≤≥]/.test(event)) return event;
  const { 0: phrase, index } = times[0];
  const before = event.slice(0, index).replace(/[ ,]+$/, '');
  const after = event.slice(index + phrase.length).replace(/^[ ,]+/, '');
  return [[before, after].filter(Boolean).join(' '), phrase.replace(/ /g, '')];
}

function questionKey(c) {
  const slots = c.plaza?.slots;
  if (!['event', 'target', 'metric', 'horizon'].every(key =>
    typeof slots?.[key] === 'string' && slots[key].trim())) return null;
  // Match all supplied inputs (including plan assumptions), never titles,
  // output numbers or generated prose. Preserve punctuation, signs and units.
  return JSON.stringify([c.scope, c.seed, Object.keys(slots).sort().map(key => {
    const value = slots[key];
    return [key, key === 'event' ? eventKey(value) : typeof value === 'string' ? clean(value) : value];
  })]);
}

export function needsReview(c) {
  return [c, c.bilingual?.zh, c.bilingual?.en].some(pack =>
    pack?.historical_warning || pack?.metric?.status === 'insufficient');
}

// Public feed order is newest first. Filter before grouping so a category
// can't hide its only matching run behind a representative from another tab.
export function plazaFeed(runs, examples, category) {
  const matches = c => category === 'all' || c.cats?.includes(category);
  const groups = new Map();
  const current = [];
  const pending = [];
  for (const item of runs.filter(matches)) {
    if (needsReview(item)) {
      pending.push({ item });
      continue;
    }
    const key = questionKey(item);
    const group = key && groups.get(key);
    if (group) {
      group.others.push(item);
    } else {
      const entry = { item, others: [] };
      current.push(entry);
      if (key) groups.set(key, entry);
    }
  }
  return [...current, ...pending, ...examples.filter(matches).map(item => ({ item }))];
}

// Compare only like-for-like displayed estimates. Identical headline numbers
// alone aren't enough if the metric, scope, unit or winning option changed.
export function comparisonView(runs, lang) {
  const en = lang === 'en';
  const formatter = new Intl.DateTimeFormat(en ? 'en-US' : 'zh-CN', {
    month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  });
  const parameters = [
    ['agents', n => en ? `${n} agents` : `${n} 位智能体`],
    ['rounds', n => en ? `${n} rounds` : `${n} 轮讨论`],
    ['cohorts', n => en ? `${n} simulated groups` : `${n} 类模拟人群`],
    ['sources', n => en ? `${n} sources` : `${n} 条引用`],
  ];
  const shared = [];
  const differences = runs.map(() => []);
  for (const [key, format] of parameters) {
    const values = runs.map(c => c.plaza?.[key]);
    const valid = n => Number.isSafeInteger(n) && n >= (key === 'sources' ? 0 : 1);
    if (valid(values[0]) && values.every(n => n === values[0])) {
      shared.push(format(values[0]));
    } else {
      values.forEach((n, i) => { if (valid(n)) differences[i].push(format(n)); });
    }
  }
  const rows = runs.map((c, i) => {
    const { stat, title, tone } = plazaCard(c, lang);
    const { createdAt } = c.plaza || {};
    const date = createdAt && new Date(createdAt);
    const details = date && Number.isFinite(date.getTime()) ? formatter.format(date) : '#' + c.id;
    const caption = metricView(c, lang).caption;
    const insight = isConditional(c.metric) ? String(c.insight ?? '').trim() : '';
    return { title, stat, tone, caption, id: c.projectId, details, differences: differences[i].join(' · '), insight };
  });
  const first = runs[0]?.metric;
  const common = !!first?.['label_' + lang] && !!rows[0]?.stat && runs.every((run, i) =>
    ['kind', 'status', 'tier', 'unit', 'currency', 'horizon', 'target'].every(k => run.metric?.[k] === first[k])
    && rows[i].stat === rows[0].stat && rows[i].caption === rows[0].caption && rows[i].tone === rows[0].tone);
  const slots = runs[0]?.plaza?.slots || {};
  const requested = first?.['requested_' + lang] || slots.metric;
  const conditions = [
    [en ? 'Input' : '题设', slots.event],
    [en ? 'Target' : '对象', slots.target],
    [en ? 'Asked about' : '原指标', [requested, slots.horizon].filter(Boolean).join(' · ')],
    [en ? 'Shared setup' : '共同参数', shared.join(' · ')],
  ].filter(([, value]) => value);
  const explanation = common && rows.every(row => row.insight === rows[0].insight) ? rows[0].insight : '';
  const reason = common && isConditional(first) && runs.every(c =>
    c.metric?.['reason_' + lang] === first['reason_' + lang]) ? first['reason_' + lang] : '';
  return { rows, common, conditions, explanation, reason };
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
    badge: lang === 'en' ? 'Demo' : '示例',
    meta: c.duration ? `▶ ${c.duration}` : '',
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
