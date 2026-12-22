// Preserve the requested observation window. A month is not four weeks.
export function slotsToHorizon(slots = {}) {
  const text = String(slots?.horizon ?? slots).trim().toLowerCase();
  const match = text.match(/^(\d+)\s*(天|日|days?|d|周|星期|weeks?|wks?|w|个月|月|months?|mos?|m|年|years?|yrs?|y)(?:内|后)?$/);
  if (!match || !Number(match[1])) return null;
  const unit = match[2];
  const suffix = /^(天|日|d)/.test(unit) ? 'd' : /^(周|星期|w)/.test(unit) ? 'w' : /^(个月|月|m)/.test(unit) ? 'm' : 'y';
  return String(Number(match[1])) + suffix;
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
