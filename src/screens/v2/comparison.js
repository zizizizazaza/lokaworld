// Preserve the requested observation window. A month is not four weeks.
export function slotsToHorizon(slots = {}) {
  const text = String(slots?.horizon ?? slots).trim().toLowerCase();
  if (!text) return null;
  const match = text.match(/^(\d+)\s*(小时|钟头|hours?|hrs?|h|天|日|days?|d|周|星期|weeks?|wks?|w|个月|月|months?|mos?|m|年|years?|yrs?|y)(?:内|后)?$/);
  if (match && Number(match[1])) {
    const unit = match[2];
    const suffix = /^(小时|钟头|h)/.test(unit) ? 'h'
      : /^(天|日|d)/.test(unit) ? 'd'
      : /^(周|星期|w)/.test(unit) ? 'w'
      : /^(个月|月|m)/.test(unit) ? 'm'
      : 'y';
    return String(Number(match[1])) + suffix;
  }
  // Clock-time windows such as "周五17:00至19:00" or "17:00-19:00" -> exact hour span
  const clock = text.match(/(\d{1,2})\s*[:：]\s*(\d{2})\s*(?:至|到|-|~|—|–|to)\s*(\d{1,2})\s*[:：]\s*(\d{2})/);
  if (clock) {
    const startMin = Number(clock[1]) * 60 + Number(clock[2]);
    const endMin = Number(clock[3]) * 60 + Number(clock[4]);
    let diff = endMin - startMin;
    if (diff <= 0) diff += 24 * 60;
    const hrs = Math.max(1, Math.min(720, Math.ceil(diff / 60)));
    return `${hrs}h`;
  }
  // Common Chinese / English shorthand windows
  if (/^(半年|half\s+a?\s*year)$/.test(text)) return '6m';
  if (/^(一季度|一个季度|1\s*quarter|one\s+quarter)$/.test(text)) return '3m';
  if (/^(一年|one\s+year)$/.test(text)) return '1y';
  if (/^(今天|今晚|当天|今日|today|tonight|same\s*day)$/.test(text)) return '1d';
  if (/^(本周|这周|this\s+week)$/.test(text)) return '1w';
  if (/^(本月|这个月|this\s+month)$/.test(text)) return '1m';
  if (/^(今年|this\s+year)$/.test(text)) return '1y';
  // Embedded explicit duration inside a short phrase like "未来 3 个月" or "within 2 hours"
  const embedded = text.match(/(\d+)\s*(小时|钟头|hours?|hrs?|天|日|days?|周|星期|weeks?|个月|months?|年|years?)/);
  if (embedded && Number(embedded[1])) {
    const unit = embedded[2];
    const suffix = /^(小时|钟头|h)/.test(unit) ? 'h'
      : /^(天|日|d)/.test(unit) ? 'd'
      : /^(周|星期|w)/.test(unit) ? 'w'
      : /^(个月|m)/.test(unit) ? 'm'
      : 'y';
    return String(Number(embedded[1])) + suffix;
  }
  return null;
}

// Only enable the cash-flow editor when both the options and the intended
// quantity are recognizable. Other questions retain their own metric.
export const measures = {
  rank: { zh: '净收益排名第一的概率', en: 'Probability of ranking first by net return' },
  positive: { zh: '累计正现金流概率', en: 'Probability of positive cumulative cash flow' },
  net: { zh: '累计净现金流', en: 'Cumulative net cash flow' },
};

export function comparisonSetup(slots, scope) {
  if (scope !== 'personal') return null;
  const text = String(slots.metric || '').trim();
  const kind = /胜率|排名第一|win[ -]?rate|rank(?:ing)? first/i.test(text) ? 'rank'
    : /正现金流|现金流转正|positive (?:cumulative )?(?:net )?cash\s*flow/i.test(text) ? 'positive'
    : /净现金流|净收益|net (cash|return)/i.test(text) ? 'net' : '';
  if (!kind || /单月|当月|末月|每月|月度|final month|monthly|per month|month \d+ alone|变化|变动|提升|提高|下降|降低|百分点|差值|增幅|降幅|增长|\b(?:change|delta|increase|decrease|percentage points?)\b/i.test(text)) return null;
  const target = String(slots.target || '').trim();
  if (kind === 'rank' && !/[$¥￥]|副业|净收益|营收|盈利|投资|现金流|收入|预算|创业|生意|金额|财务|利润|成本|创业|转化率|business|side hustle|budget|cash|net return|revenue|sales|profit|invest|income|USD|CNY|SaaS/i.test([slots.event, target, text].join(' '))) return null;
  const separator = target.includes('、') ? /、|与|或者?|还是/g
    : /\s+(?:vs\.?|versus|or)\s+|还是|或者?|对比/i;
  const labels = [...new Set(target.split(separator).map(s => s.trim()).filter(Boolean))];
  if (labels.length < 2 || labels.length > 6) return null;
  const currency = /[$]|USD|美元/i.test(slots.event) ? 'USD' : /[¥￥]|CNY|人民币|元/i.test(slots.event) ? 'CNY' : '';
  return { kind, currency, labels };
}

export function scenarioPlan(label, currency, inputs) {
  const plan = { label };
  if (currency) plan.currency = currency;
  for (const key of ['base_return', 'cost', 'risk', 'conversion']) {
    const value = inputs[key];
    if (value == null || value === '') continue;
    plan[key] = Number(value) / (key === 'risk' || key === 'conversion' ? 100 : 1);
  }
  return plan;
}

// Only current analysis and user additions may feed the workflow axes.
export function sandboxRoles({ resuming, analyzedInsts, analyzedCohorts, customCohorts }, extraInsts = []) {
  if (resuming) return { insts: [], cohorts: [] };
  return {
    insts: [...(analyzedInsts || []), ...extraInsts],
    cohorts: [...(analyzedCohorts || []), ...(customCohorts || [])],
  };
}
