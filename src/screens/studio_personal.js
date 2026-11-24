// studio_personal.js — Studio's 个人决策 (personal decision) mode.
//
// Pure helpers only: the stage list, the profile card, the live run panel and
// their CSS. All state and wiring stay in studio.js; everything here takes
// plain data in and returns HTML, so studio.js only adds the branches.
//
// The backend contract (see backend/app/services/personal/):
//   POST /api/workflow/analyze-personal  → profile info for the card
//   POST /api/workflow/plan {sim_kind:'personal', personal_profile}
//   timeline events: personal_profile, self_world_built, assumptions_ready,
//                    decision_ready, report_ready
//   GET /api/project/<id>/data → config.sim_kind, decision{profile,world,assumptions,results}

// Same 5-step shape as the economic STAGES so the progress header, which
// indexes STAGES positionally, works unchanged. Slugs 'simulate' / 'distill'
// are kept on purpose (studio.js looks them up by name).
export const PERSONAL_STAGES = [
  { slug: 'profile', name: 'Confirm the Person', out: "Read the person's numbers and confirm the profile" },
  { slug: 'world', name: 'Map Their World', out: 'People, organisations and markets around the decision' },
  { slug: 'assume', name: 'Set the Assumptions', out: 'Base rates and payoffs, each with a range and a source' },
  { slug: 'simulate', name: 'Simulate Parallel Lives', out: '10,000 lives per option and per what-if' },
  { slug: 'distill', name: 'Write the Decision', out: 'Conditional conclusion, costs and what-ifs' },
];

// Prefilled in the composer when the user switches to personal mode — the
// leader's acceptance case, in the UI's language. Any language works; the
// report follows the language of the question.
export const PERSONAL_EXAMPLE = "I'm 38. I've built 4 products and none of them took off. "
  + "I have $40k of savings left and a job offer at $150k a year. "
  + "Should I spend 18 more months on a 5th product, or take the job? "
  + "Also show what changes if I'd had one small success before, or twice the savings.";

// Field order and labels for the profile card. `req` mirrors
// person_profile.REQUIRED; monthly_burn is required by the engine but may be
// left empty — the run then estimates it and labels it as estimated.
export const PROFILE_FIELDS = [
  { k: 'age', label: 'Age', unit: 'years', int: true },
  { k: 'prior_failures', label: 'Past attempts that failed', unit: '', int: true, req: true },
  { k: 'prior_successes', label: 'Past small successes', unit: '', int: true },
  { k: 'savings', label: 'Savings', unit: 'money', req: true },
  { k: 'monthly_burn', label: 'Monthly living cost', unit: 'money', optional: 'estimated if empty' },
  { k: 'offer_salary', label: 'Job offer (per year)', unit: 'money', req: true },
  { k: 'attempt_months', label: 'Next attempt length', unit: 'months', int: true, req: true },
  { k: 'horizon_years', label: 'Compare over', unit: 'years', int: true },
];
const REQUIRED_KEYS = PROFILE_FIELDS.filter((f) => f.req).map((f) => f.k);

const CJK = /[一-鿿]/;

export function emptyPersonal(question) {
  const profile = {};
  PROFILE_FIELDS.forEach((f) => { profile[f.k] = null; });
  profile.horizon_years = 10;
  profile.currency = 'USD';
  const zh = CJK.test(question || '');
  return {
    lang: zh ? 'zh' : 'en',
    summary: question || '',
    profile,
    provided: [],
    missing: REQUIRED_KEYS.slice(),
    options: [{ key: 'try', label: zh ? '继续再做一次' : 'Try once more' },
      { key: 'job', label: zh ? '接下这份工作' : 'Take the job' }],
    variants: [],
  };
}

// Fields the Run button still needs (monthly_burn is never blocking).
export function personalBlocking(info) {
  const p = (info && info.profile) || {};
  return REQUIRED_KEYS.filter((k) => p[k] == null || p[k] === '' || Number.isNaN(+p[k]));
}

// The body sent as personal_profile — the backend normalizes it again, but
// sending exactly the card's state keeps "provided" honest (what the user
// confirmed vs what the run will estimate).
export function personalPayload(info) {
  const p = {};
  PROFILE_FIELDS.forEach((f) => {
    const v = info.profile[f.k];
    p[f.k] = (v == null || v === '' || Number.isNaN(+v)) ? null : +v;
  });
  p.currency = info.profile.currency || 'USD';
  return {
    lang: info.lang,
    summary: info.summary,
    profile: p,
    provided: PROFILE_FIELDS.map((f) => f.k).filter((k) => p[k] != null),
    options: info.options,
    variants: (info.variants || []).filter((v) => v && v.profile && Object.keys(v.profile).length),
  };
}

// What-if presets offered under the card when not already present.
export function variantPresets(info) {
  const p = info.profile || {};
  const zh = info.lang === 'zh';
  const out = [];
  if (!(+p.prior_successes > 0)) {
    out.push({ key: 'small_success', label: zh ? '前面有过一次小成功' : 'Had one small success before',
      profile: { prior_successes: 1 } });
  }
  if (+p.savings > 0) {
    out.push({ key: 'double_savings', label: zh ? '存款多一倍' : 'Twice the savings',
      profile: { savings: +p.savings * 2 } });
  }
  if (+p.attempt_months > 0) {
    out.push({ key: 'half_time', label: zh ? '时间减半' : 'Half the time',
      profile: { attempt_months: Math.max(1, Math.round(+p.attempt_months / 2)) } });
  }
  const have = new Set((info.variants || []).map((v) => v.key));
  return out.filter((v) => !have.has(v.key));
}

// ── formatting ────────────────────────────────────────────────────────────
export function fmtMoney(x, currency = 'USD') {
  if (x == null || !Number.isFinite(+x)) return '—';
  const v = +x;
  const sym = { USD: '$', CNY: '¥', RMB: '¥', EUR: '€', GBP: '£' }[String(currency).toUpperCase()];
  const a = Math.abs(v);
  const s = a >= 1e6 ? `${(a / 1e6).toFixed(2).replace(/\.?0+$/, '')}M`
    : a >= 1e4 ? `${Math.round(a / 1e3)}k` : Math.round(a).toLocaleString();
  return `${v < 0 ? '−' : ''}${sym || ''}${s}${sym ? '' : ` ${currency}`}`;
}
export function fmtPct(p) {
  if (p == null || !Number.isFinite(+p)) return '—';
  return `${(+p * 100).toFixed(1)}%`;
}
function fmtMonths(m) {
  if (m == null || !Number.isFinite(+m)) return 'unlimited';
  return `${(+m).toFixed(1).replace(/\.0$/, '')} mo`;
}

// ── Profile card (left, in the ask slot) ────────────────────────────────────
export function personalCardHtml(info, NS, esc) {
  const p = info.profile || {};
  const blocking = personalBlocking(info);
  const cur = p.currency || 'USD';
  const field = (f) => {
    const v = p[f.k];
    const miss = f.req && (v == null || v === '');
    const unit = f.unit === 'money' ? cur : f.unit;
    return `
      <label class="${NS}-pf-field${miss ? ' is-missing' : ''}" data-k="${f.k}">
        <span>${esc(f.label)}${f.optional ? ` <em>${esc(f.optional)}</em>` : ''}</span>
        <span class="${NS}-pf-in">
          <input type="number" inputmode="decimal" min="0" step="${f.int ? 1 : 'any'}"
            data-k="${f.k}" value="${v == null ? '' : esc(String(v))}" placeholder="${miss ? 'required' : ''}">
          ${unit ? `<i>${esc(unit)}</i>` : ''}
        </span>
      </label>`;
  };
  const opts = info.options || [];
  const vars = info.variants || [];
  const presets = variantPresets(info);
  const varLabel = (v) => {
    const ch = Object.entries(v.profile || {}).map(([k, val]) => {
      const f = PROFILE_FIELDS.find((x) => x.k === k);
      const shown = f && f.unit === 'money' ? fmtMoney(val, cur) : val;
      return `${f ? f.label : k} → ${shown}`;
    }).join(', ');
    return `<b>${esc(v.label || v.key)}</b><small>${esc(ch)}</small>`;
  };
  return `
    <div class="${NS}-review ${NS}-step1 ${NS}-pf">
      <div class="${NS}-review-head"><h3>The person</h3>
        <p>Read from your question — check the numbers. Required fields are marked; leave the monthly cost empty and the run will estimate it (and say so in the report).</p></div>
      <div class="${NS}-pf-grid">${PROFILE_FIELDS.map(field).join('')}</div>
      <label class="${NS}-pf-field ${NS}-pf-cur">
        <span>Currency</span>
        <span class="${NS}-pf-in"><input type="text" maxlength="8" data-k="currency" value="${esc(cur)}"></span>
      </label>
      <div class="${NS}-pf-opts">
        <div class="${NS}-pf-sub">The two options</div>
        <div class="${NS}-pf-optrow">
          <input type="text" maxlength="60" data-opt="0" value="${esc((opts[0] && opts[0].label) || '')}" aria-label="Risky option">
          <span>vs</span>
          <input type="text" maxlength="60" data-opt="1" value="${esc((opts[1] && opts[1].label) || '')}" aria-label="Safe option">
        </div>
      </div>
      <div class="${NS}-pf-vars">
        <div class="${NS}-pf-sub">What-ifs at the end · same person, one input changed</div>
        ${vars.length ? vars.map((v, i) => `<div class="${NS}-pf-var">${varLabel(v)}<button type="button" data-delvar="${i}" aria-label="Remove">×</button></div>`).join('')
          : `<p class="${NS}-pf-none">None — add one below.</p>`}
        ${presets.length ? `<div class="${NS}-pf-presets">${presets.map((v, i) => `<button type="button" data-addvar="${i}">+ ${esc(v.label)}</button>`).join('')}</div>` : ''}
      </div>
      <p class="${NS}-pf-block" id="${NS}-pf-block">${blocking.length ? `Still needed: ${esc(blocking.map((k) => (PROFILE_FIELDS.find((f) => f.k === k) || {}).label || k).join(', '))}` : ''}</p>
      <div class="${NS}-step-actions">
        <button type="button" class="${NS}-review-run" id="${NS}-pf-run"${blocking.length ? ' disabled' : ''}>Run decision simulation →</button>
      </div>
    </div>`;
}

// ── Run panel (right, "Run" tab) ────────────────────────────────────────────
// P = { profile, world, assumptions, decision, report } — each filled by its
// timeline event (or by the restored bundle).
const ASSUMPTION_LABELS = {
  base_success_rate: 'Base success rate per attempt',
  prior_strength: 'Evidence per attempt (κ)',
  success_weight: 'Weight of a small success',
  success_value_median: 'Value of a success (median)',
  success_value_p90: 'Value of a success (90th pct)',
  salary_growth: 'Yearly raise',
  reemploy_salary_factor: 'Re-hire salary factor',
  job_search_months_low: 'Job search, months (low)',
  job_search_months_high: 'Job search, months (high)',
  monthly_burn: 'Monthly living cost (estimated)',
};
function fmtAssumption(k, v, cur) {
  if (v == null) return '—';
  if (k === 'base_success_rate' || k === 'salary_growth' || k === 'reemploy_salary_factor' || k === 'success_weight') return fmtPct(v);
  if (k.startsWith('success_value') || k === 'monthly_burn') return fmtMoney(v, cur);
  if (k.startsWith('job_search')) return fmtMonths(v);
  return String(+v);
}

export function personalRunHtml(P, stageIdx, phase, NS, esc) {
  const st = (i) => (phase === 'report' || stageIdx > i ? 'done' : stageIdx === i ? 'active' : 'pending');
  const cur = (P.profile && P.profile.profile && P.profile.profile.currency) || 'USD';
  const step = (i, title, body) => `
    <section class="${NS}-pr-step is-${st(i)}">
      <header><span class="${NS}-pr-dot"></span><h4>${esc(title)}</h4>
        ${st(i) === 'active' ? `<span class="${NS}-spin" aria-hidden="true"></span>` : ''}</header>
      ${body ? `<div class="${NS}-pr-body">${body}</div>` : ''}
    </section>`;

  let prof = '';
  if (P.profile && P.profile.profile) {
    const p = P.profile.profile;
    const rows = PROFILE_FIELDS.filter((f) => p[f.k] != null).map((f) => {
      const v = f.unit === 'money' ? fmtMoney(p[f.k], cur) : `${p[f.k]}${f.unit && f.unit !== 'money' ? ` ${f.unit}` : ''}`;
      return `<div><span>${esc(f.label)}</span><b>${esc(v)}</b></div>`;
    }).join('');
    const burnEst = ((P.assumptions || {}).filled_profile || {}).monthly_burn;
    const est = !(P.profile.missing || []).includes('monthly_burn') ? ''
      : burnEst ? `<p class="${NS}-pr-note">Monthly living cost not given — estimated at ${esc(fmtMoney(burnEst, cur))}.</p>`
        : `<p class="${NS}-pr-note">Monthly living cost not given — the next step estimates it.</p>`;
    prof = `<div class="${NS}-pr-kv">${rows}</div>${est}`;
  }

  let world = '';
  if (P.world) {
    const nodes = (P.world.nodes || []).filter((n) => n.kind !== 'self');
    world = `${P.world.summary ? `<p>${esc(P.world.summary)}</p>` : ''}
      <div class="${NS}-pr-chips">${nodes.map((n) => `<span class="${NS}-pr-chip k-${esc(n.kind || '')}">${esc(n.name)}</span>`).join('')}</div>
      ${P.world.fallback ? `<p class="${NS}-pr-note">The model did not return a usable world; a generic one was used.</p>` : ''}`;
  }

  let assm = '';
  if (P.assumptions && P.assumptions.params) {
    const rows = Object.entries(P.assumptions.params).map(([k, v]) => `
      <tr><td>${esc(ASSUMPTION_LABELS[k] || k)}</td><td>${esc(fmtAssumption(k, v.value, cur))}</td>
        <td class="${NS}-pr-src">${esc(v.source_kind === 'web' ? 'web' : v.source_kind === 'default' ? 'default' : 'model estimate')}</td></tr>`).join('');
    assm = `<table class="${NS}-pr-tbl"><tbody>${rows}</tbody></table>
      ${P.assumptions.sources ? '' : `<p class="${NS}-pr-note">No web sources this run — every assumption is a model estimate.</p>`}`;
  }

  let dec = '';
  const D = P.decision;
  if (D) {
    const mix = D.outcome_mix || {};
    const stop = D.stop_after;
    dec = `<div class="${NS}-pr-kpis">
        <div><b>${esc(fmtPct(D.p_success))}</b><span>next attempt works</span></div>
        <div><b>${esc(fmtMonths(D.runway_months))}</b><span>runway</span></div>
        <div><b>${esc(fmtMoney((D.ev_try || 0) - (D.ev_job || 0), cur))}</b><span>try vs job (expected)</span></div>
      </div>
      <div class="${NS}-pr-bar" title="Outcomes">
        <i style="width:${((mix.success || 0) * 100).toFixed(1)}%" class="b-ok"></i>
        <i style="width:${((mix.ran_out || 0) * 100).toFixed(1)}%" class="b-out"></i>
        <i style="width:${((mix.failed_full_term || 0) * 100).toFixed(1)}%" class="b-fail"></i>
      </div>
      <p class="${NS}-pr-legend"><span class="b-ok"></span>worked ${esc(fmtPct(mix.success))}
        <span class="b-out"></span>ran out of money ${esc(fmtPct(mix.ran_out))}
        <span class="b-fail"></span>ran full term, failed ${esc(fmtPct(mix.failed_full_term))}</p>
      <p>${stop == null ? 'Under these assumptions even the next attempt loses to the job in expectation.'
        : `Trying still beats the job in expectation up to attempt ${esc(String(stop))}.`}</p>
      ${(D.variants || []).length ? `<div class="${NS}-pr-kv">${D.variants.map((v) => `<div><span>${esc(v.label || v.key)}</span><b>${esc(fmtPct(v.p_success))}</b></div>`).join('')}</div>` : ''}`;
  }

  const rep = P.report ? `<p><b>${esc(P.report.title || '')}</b></p><p>${esc(P.report.summary || '')}</p>
      <p class="${NS}-pr-note">The full report is in the <b>Report</b> tab.</p>` : '';

  return `<div class="${NS}-pr">
      ${step(0, 'The person', prof)}
      ${step(1, 'Their world', world)}
      ${step(2, 'Assumptions', assm)}
      ${step(3, 'Parallel lives', dec)}
      ${step(4, 'Decision report', rep)}
    </div>`;
}

// Turn the restored bundle's `decision` block into the same P shape the
// live events build, so the Run tab looks identical after a reload.
export function personalFromBundle(decision) {
  if (!decision) return {};
  const r = decision.results || {};
  const h = r.headline || {};
  return {
    profile: decision.profile || null,
    world: decision.world || null,
    assumptions: decision.assumptions ? {
      params: decision.assumptions.params, sources: (decision.assumptions.sources || []).length,
      filled_profile: decision.assumptions.filled_profile || null,
    } : null,
    decision: r.headline ? {
      p_success: h.p_success_mc, runway_months: r.runway_months, ev_try: h.ev_try, ev_job: h.ev_job,
      stop_after: r.stop_after, outcome_mix: r.outcome_mix,
      variants: (r.variants || []).map((v) => ({ key: v.key, label: v.label, p_success: v.p_success })),
    } : null,
    report: null,
  };
}

export const PERSONAL_CSS = `
  .st-modes{display:flex; align-items:center; gap:.6rem; flex-wrap:wrap; padding:.2rem 0 .1rem;}
  .st-modes > span{font-size:.74rem; color:var(--st-mut); font-family:var(--font-mono, monospace); letter-spacing:.04em; text-transform:uppercase;}
  .st-pf-grid{display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:.55rem .8rem;}
  .st-pf-field{display:flex; flex-direction:column; gap:.25rem; min-width:0; font-size:.76rem; color:var(--st-mut);}
  .st-pf-field em{font-style:normal; opacity:.75;}
  .st-pf-in{display:flex; align-items:center; gap:.35rem; background:var(--st-card); border:1px solid #c7c3b8; border-radius:9px; padding:0 .55rem;}
  .st-pf-in:focus-within{border-color:var(--st-accent);}
  .st-pf-in input{flex:1; min-width:0; border:0; outline:none; background:none; font:inherit; font-size:.88rem; color:var(--st-ink); padding:.45rem 0;}
  .st-pf-in i{font-style:normal; font-size:.72rem; color:var(--st-mut);}
  .st-pf-field.is-missing .st-pf-in{border-color:#d9534f; background:#fff6f5;}
  .st-pf-cur{max-width:9rem;}
  .st-pf-sub{font-size:.72rem; color:var(--st-mut); font-family:var(--font-mono, monospace); letter-spacing:.04em; text-transform:uppercase; margin-bottom:.35rem;}
  .st-pf-optrow{display:flex; align-items:center; gap:.45rem;}
  .st-pf-optrow input{flex:1; min-width:0; font:inherit; font-size:.85rem; border:1px solid #c7c3b8; border-radius:9px; padding:.45rem .55rem; background:var(--st-card); color:var(--st-ink); outline:none;}
  .st-pf-optrow input:focus{border-color:var(--st-accent);}
  .st-pf-optrow span{font-size:.75rem; color:var(--st-mut);}
  .st-pf-var{display:flex; align-items:center; gap:.5rem; background:var(--st-accent-bg); border-radius:9px; padding:.4rem .6rem; margin-bottom:.35rem; font-size:.8rem;}
  .st-pf-var b{font-weight:600; color:var(--st-ink);}
  .st-pf-var small{flex:1; color:var(--st-mut);}
  .st-pf-var button{border:0; background:none; font-size:1rem; color:var(--st-mut); cursor:pointer; line-height:1;}
  .st-pf-presets{display:flex; flex-wrap:wrap; gap:.35rem;}
  .st-pf-presets button{font:inherit; font-size:.76rem; border:1px dashed #c7c3b8; border-radius:14px; background:none; padding:.3rem .65rem; color:var(--st-accent); cursor:pointer;}
  .st-pf-none{font-size:.78rem; color:var(--st-mut); margin:0 0 .35rem;}
  .st-pf-block{font-size:.76rem; color:#c0392b; margin:0; min-height:1em;}
  .st-review-run[disabled]{opacity:.45; cursor:not-allowed;}
  @media (max-width:520px){ .st-pf-grid{grid-template-columns:1fr;} }

  .st-pr{max-width:640px; margin:0 auto; padding:1.2rem 1rem 2rem; display:flex; flex-direction:column; gap:.7rem; overflow-y:auto;}
  .st-pr-step{background:var(--st-card); border:1px solid var(--st-line); border-radius:12px; padding:.75rem .95rem;}
  .st-pr-step header{display:flex; align-items:center; gap:.55rem;}
  .st-pr-step h4{margin:0; font-size:.9rem; font-weight:600; flex:1;}
  .st-pr-dot{width:9px; height:9px; border-radius:50%; background:#cfd2da; flex:none;}
  .st-pr-step.is-active .st-pr-dot{background:var(--st-accent);}
  .st-pr-step.is-done .st-pr-dot{background:var(--st-ok);}
  .st-pr-step.is-pending{opacity:.55;}
  .st-pr-body{margin-top:.55rem; font-size:.82rem; line-height:1.5; color:var(--st-ink);}
  .st-pr-body p{margin:.3rem 0;}
  .st-pr-note{color:var(--st-mut); font-size:.76rem;}
  .st-pr-kv{display:grid; grid-template-columns:1fr 1fr; gap:.25rem .9rem;}
  .st-pr-kv div{display:flex; justify-content:space-between; gap:.5rem; border-bottom:1px dashed var(--st-line-soft); padding:.15rem 0;}
  .st-pr-kv span{color:var(--st-mut);}
  .st-pr-chips{display:flex; flex-wrap:wrap; gap:.3rem;}
  .st-pr-chip{font-size:.74rem; padding:.22rem .55rem; border-radius:11px; background:#f1f2f5;}
  .st-pr-chip.k-person{background:#fdf1e6;} .st-pr-chip.k-organization{background:var(--st-accent-bg);}
  .st-pr-chip.k-market{background:#eaf6ee;} .st-pr-chip.k-channel{background:#f3eefb;}
  .st-pr-tbl{width:100%; border-collapse:collapse; font-size:.78rem;}
  .st-pr-tbl td{padding:.22rem .3rem; border-bottom:1px solid var(--st-line-soft);}
  .st-pr-tbl td:nth-child(2){text-align:right; font-weight:600; white-space:nowrap;}
  .st-pr-src{color:var(--st-mut); text-align:right; white-space:nowrap;}
  .st-pr-kpis{display:grid; grid-template-columns:repeat(3,1fr); gap:.5rem; margin-bottom:.5rem;}
  .st-pr-kpis div{background:#f6f7f9; border-radius:9px; padding:.5rem .6rem; display:flex; flex-direction:column;}
  .st-pr-kpis b{font-size:1.05rem;} .st-pr-kpis span{font-size:.7rem; color:var(--st-mut);}
  .st-pr-bar{display:flex; height:10px; border-radius:6px; overflow:hidden; background:#eef0f3;}
  .st-pr-bar i{display:block; height:100%;}
  .b-ok{background:#16a34a;} .b-out{background:#e0a33a;} .b-fail{background:#c9cdd6;}
  .st-pr-legend{font-size:.72rem; color:var(--st-mut); display:flex; flex-wrap:wrap; align-items:center; gap:.3rem .6rem;}
  .st-pr-legend span{display:inline-block; width:9px; height:9px; border-radius:2px;}
  @media (max-width:520px){ .st-pr-kv, .st-pr-kpis{grid-template-columns:1fr;} }
`;
