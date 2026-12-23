// v2_blueprint.js — Scope-specific Simulation Blueprint builder & renderer (v22)
// Pure ES module using data-bp-* attributes (zero global inline handlers).

import {
  BLUEPRINT_DATA,
  BP_SCOPE_EXTRA,
  BP_SCOPE_COPY,
  BP_TYPE_LABELS,
} from './v2_blueprint_data.js';

function cloneBp(obj) {
  return JSON.parse(JSON.stringify(obj));
}

export function getBlueprintKey(state) {
  if (state.nlRuleKey === 'buyHome') return 'NL-BUYHOME';
  if (state.nlRuleKey === 'quitJob') return 'NL-QUITJOB';
  return (state.active && state.active.id && BLUEPRINT_DATA[state.active.id])
    ? state.active.id
    : (state.scope === 'world' ? 'LW-024' : 'LW-021');
}

export function getAudCounts(audiences, totalAgents) {
  const list = Array.isArray(audiences) ? audiences : [];
  const total = Math.max(10, Number(totalAgents) || 100);
  const sum = list.reduce((acc, a) => acc + Math.max(5, Number(a.share) || 10), 0) || 1;
  const counts = list.map(a => Math.max(1, Math.round((Math.max(5, Number(a.share) || 10) / sum) * total)));
  const diff = total - counts.reduce((x, y) => x + y, 0);
  if (diff !== 0 && counts.length) {
    let maxI = 0;
    counts.forEach((v, i) => { if (v > counts[maxI]) maxI = i; });
    counts[maxI] = Math.max(1, counts[maxI] + diff);
  }
  const pcts = counts.map(c => Math.round((c / total) * 100));
  return { counts, pcts };
}

function buildAudiencesFromAnalyzedRoles(state, lang) {
  const isEn = lang === 'en';
  const cohorts = Array.isArray(state.analyzedCohorts) ? state.analyzedCohorts : [];
  const insts = Array.isArray(state.analyzedInsts) ? state.analyzedInsts : [];
  const merged = [...cohorts, ...insts].slice(0, 6);
  if (!merged.length) return null;
  const baseShare = Math.max(10, Math.round(100 / merged.length));
  return merged.map((item) => {
    const rawW = String(item.w || '').match(/(\d+)/);
    const parsedShare = rawW ? Math.max(10, Math.min(70, parseInt(rawW[1], 10))) : baseShare;
    const tags = Array.isArray(item.p)
      ? item.p.slice(0, 2).map(([k, v]) => `${k}: ${v}`)
      : [item.w || (isEn ? 'AI-drafted' : 'AI 拆解')];
    return {
      name: String(item.name || (isEn ? 'Stakeholder' : '参与群体')),
      share: parsedShare,
      desc: String(item.d || ''),
      tags: tags.filter(Boolean),
    };
  });
}

function getMatchingAiBlueprint(state, scope, lang) {
  const ai = state && state.aiBlueprint;
  if (!ai || typeof ai !== 'object') return null;
  if (ai.scope && ai.scope !== scope) return null;
  if (ai.lang && ai.lang !== lang) return null;
  const curQ = String(state.currentQuestion || '').trim();
  const aiQ = String(ai.question || '').trim();
  if (aiQ && curQ && aiQ !== curQ) return null;
  const data = (ai.data && typeof ai.data === 'object') ? ai.data : ai;
  const hasContent = (Array.isArray(data.assumptions) && data.assumptions.length)
    || (Array.isArray(data.audiences) && data.audiences.length)
    || (Array.isArray(data.factors) && data.factors.length)
    || (Array.isArray(data.levers) && data.levers.length)
    || (data.rule && (data.rule.win || data.rule.lose));
  return hasContent ? data : null;
}

function applyAiBlueprintBlocks(bp, aiData, scope) {
  if (!bp || !aiData) return;

  if (Array.isArray(aiData.assumptions) && aiData.assumptions.length) {
    const cleanAssumps = aiData.assumptions
      .filter(a => a && typeof a === 'object')
      .map((a) => {
        const label = String(a.label || '').trim();
        const val = String(a.val ?? a.value ?? '').trim();
        const note = String(a.note || '').trim();
        return {
          label,
          val,
          note,
          origVal: val,
          edited: false,
          isOdds: Boolean(a.isOdds),
        };
      })
      .filter(a => a.label && a.val);
    if (cleanAssumps.length) bp.assumptions = cleanAssumps;
  }

  if (Array.isArray(aiData.audiences) && aiData.audiences.length) {
    const cleanAuds = aiData.audiences
      .filter(a => a && typeof a === 'object')
      .map((a) => ({
        name: String(a.name || '').trim(),
        share: Math.max(5, Math.min(85, Math.round(Number(a.share) || 25))),
        desc: String(a.desc || a.description || '').trim(),
        tags: Array.isArray(a.tags)
          ? a.tags.map(t => String(t || '').trim()).filter(Boolean).slice(0, 3)
          : [],
      }))
      .filter(a => a.name);
    if (cleanAuds.length) bp.audiences = cleanAuds;
  }

  if (scope === 'world' && Array.isArray(aiData.levers) && aiData.levers.length) {
    const cleanLevers = aiData.levers
      .filter(lv => lv && typeof lv === 'object')
      .map((lv, idx) => ({
        on: typeof lv.on === 'boolean' ? lv.on : idx === 0,
        name: String(lv.name || '').trim(),
        val: String(lv.val ?? lv.value ?? '').trim(),
        desc: String(lv.desc || lv.description || '').trim(),
      }))
      .filter(lv => lv.name);
    if (cleanLevers.length) bp.levers = cleanLevers;
  }

  if (scope === 'personal' && Array.isArray(aiData.factors) && aiData.factors.length) {
    const cleanFactors = aiData.factors
      .filter(f => f && typeof f === 'object')
      .map((f, idx) => ({
        on: typeof f.on === 'boolean' ? f.on : idx < 3,
        name: String(f.name || '').trim(),
        desc: String(f.desc || f.description || '').trim(),
      }))
      .filter(f => f.name);
    if (cleanFactors.length) bp.factors = cleanFactors;
  }

  if (aiData.rule && typeof aiData.rule === 'object' && (aiData.rule.win || aiData.rule.lose)) {
    bp.rule = {
      win: String(aiData.rule.win || bp.rule?.win || '').trim(),
      lose: String(aiData.rule.lose || bp.rule?.lose || '').trim(),
    };
  }

  if (Array.isArray(aiData.rulePresets) && aiData.rulePresets.length) {
    const cleanPresets = aiData.rulePresets
      .filter(p => p && typeof p === 'object')
      .map((p) => ({
        label: String(p.label || '').trim(),
        win: String(p.win || '').trim(),
        lose: String(p.lose || '').trim(),
      }))
      .filter(p => p.label && (p.win || p.lose));
    if (cleanPresets.length) bp.rulePresets = cleanPresets;
  }

  bp.selectedAudIdx = -1;
  bp._hydratedFromAi = true;
  bp._hydratedFromAiBlueprint = true;
}

export function buildBlueprint(state, { forceRebuild = false, hydrateFromAnalysis = false } = {}) {
  const key = getBlueprintKey(state);
  const scope = state.scope || 'personal';
  const lang = state.uiLang === 'en' ? 'en' : 'zh';
  const isEn = lang === 'en';
  const aiData = getMatchingAiBlueprint(state, scope, lang);

  if (
    !forceRebuild
    && state.blueprint
    && state.blueprint.sourceKey === key
    && state.blueprint.lang === lang
    && state.blueprint.scope === scope
  ) {
    if (aiData && !state.blueprint.dirty && !state.blueprint._hydratedFromAiBlueprint) {
      applyAiBlueprintBlocks(state.blueprint, aiData, scope);
    } else if (
      hydrateFromAnalysis
      && !state.blueprint.dirty
      && !state.blueprint._hydratedFromAi
      && !state.blueprint._hydratedFromAiBlueprint
    ) {
      const aiAuds = buildAudiencesFromAnalyzedRoles(state, lang);
      if (aiAuds && aiAuds.length) {
        state.blueprint.audiences = aiAuds;
        state.blueprint._hydratedFromAi = true;
      }
    }
    return state.blueprint;
  }

  const entry = BLUEPRINT_DATA[key] || BLUEPRINT_DATA['LW-021'];
  const base = cloneBp(entry[lang] || entry.zh);
  const extra = (BP_SCOPE_EXTRA[key] && BP_SCOPE_EXTRA[key][lang]) ? cloneBp(BP_SCOPE_EXTRA[key][lang]) : {};

  let plans = extra.plans || [
    {
      letter: 'A',
      name: (state.slots && state.slots.target) || (isEn ? 'Plan A' : '方案 A'),
      tactic: isEn ? 'Primary growth / monetization path from your prompt' : '来自首页设定的主推实验路径 A',
      budget: isEn ? 'Base budget' : '基准预算',
    },
    {
      letter: 'B',
      name: (state.slots && state.slots.pathB) || (isEn ? 'Plan B (control)' : '方案 B（对照）'),
      tactic: isEn ? 'Alternative control strategy tested under the same budget' : '同预算下的对照组实验路径 B',
      budget: isEn ? 'Same budget' : '同档预算',
    },
  ];
  if (scope === 'org') {
    if (state.slots && state.slots.target && !extra.plans) plans[0].name = state.slots.target;
    if (state.slots && state.slots.pathB && !extra.plans) plans[1].name = state.slots.pathB;
    const extras = Array.isArray(state.extraPlans)
      ? state.extraPlans.map((v, i) => ({ letter: String.fromCharCode(67 + i), val: String(v || '').trim() })).filter(x => x.val)
      : [];
    extras.forEach(ex => {
      if (!plans.some(p => p.letter === ex.letter)) {
        plans.push({
          letter: ex.letter,
          name: ex.val,
          tactic: isEn ? 'Added custom candidate option from composer' : '来自首页追加的自定义对比方案',
          budget: isEn ? 'TBD / Equal' : '待定 / 同预算',
        });
      }
    });
  }

  if (scope === 'org' && base.questions[0] && base.questions[0].type === 'single' && Array.isArray(base.questions[0].options)) {
    plans.forEach(pl => {
      const label = isEn ? `Plan ${pl.letter}: ${pl.name}` : `方案 ${pl.letter}：${pl.name}`;
      if (pl.letter >= 'C' && !base.questions[0].options.includes(label)) base.questions[0].options.push(label);
    });
  }

  const levers = extra.levers || (isEn ? [
    { on: true, name: 'Shock intensifies by +25%', val: '+25%', desc: 'Tests nonlinear tipping point under stronger stress' },
    { on: false, name: 'Regulatory / policy buffer steps in', val: 'Moderate', desc: 'Adds cooling measures around month 3 to absorb panic' },
    { on: false, name: 'Key rival reacts aggressively', val: '-20% price', desc: 'Triggers competitive retaliation across affected cohorts' },
  ] : [
    { on: true, name: '核心冲击强度上调', val: '+25%', desc: '测试更极端压力下是否提前触发临界崩点' },
    { on: false, name: '外部监管或缓冲政策介入', val: '中等力度', desc: '模拟第 3 个月后出台对冲措施能否稳住盘面' },
    { on: false, name: '头部对手采取激进反击', val: '降价 20%', desc: '观察连锁反应是否加速行业洗牌与阵营倒戈' },
  ]);

  const assumptions = (base.assumptions || []).map((a, idx) => ({
    ...a,
    origVal: a.val,
    edited: false,
    isOdds: Boolean(extra.oddsIdx === idx),
  }));

  const factors = extra.factors || (isEn ? [
    { on: true, name: 'Return & payback speed', desc: 'How fast the choice pays back real value' },
    { on: true, name: 'Downside & worst-case risk', desc: 'How painful it is if things go wrong' },
    { on: true, name: 'Time & energy cost', desc: 'Focus required alongside daily life' },
  ] : [
    { on: true, name: '收益与回款速度', desc: '多久能看到真实回报或现金流' },
    { on: true, name: '风险与最大回撤', desc: '最坏情况下的亏损或心理压力' },
    { on: true, name: '时间与精力成本', desc: '是否影响主业或日常生活节奏' },
  ]);

  const aiAuds = (!aiData && hydrateFromAnalysis) ? buildAudiencesFromAnalyzedRoles(state, lang) : null;

  state.blueprint = {
    sourceKey: key,
    scope,
    lang,
    audiences: (aiAuds && aiAuds.length) ? aiAuds : base.audiences,
    _hydratedFromAi: Boolean(aiAuds && aiAuds.length),
    _hydratedFromAiBlueprint: false,
    assumptions,
    questions: base.questions || [],
    factors,
    plans,
    levers,
    rule: base.rule || { win: '', lose: '' },
    rulePresets: base.rulePresets || [],
    selectedAudIdx: -1,
    dirty: false,
  };
  if (aiData) {
    applyAiBlueprintBlocks(state.blueprint, aiData, scope);
  }
  return state.blueprint;
}

function renderAssumpSectionHtml(bp, isEn, esc, num, title, sub, isOddsLabel) {
  const hasEdited = bp.assumptions.some(a => a.edited || a.custom);
  return `
    <section class="bp-section">
      <div class="bp-sec-head">
        <div class="bp-sec-title-wrap">
          <span class="bp-num">${num}</span>
          <h3 class="bp-sec-title">${esc(title)}</h3>
          <span class="bp-sec-sub">${esc(sub)}</span>
        </div>
        <button type="button" class="bp-link-btn muted ${hasEdited ? '' : 'hidden'}" data-ref="btnResetAssump" data-bp-action="reset-assumps">${isEn ? 'Reset defaults' : '重置默认'}</button>
      </div>
      <div class="bp-assump-grid" data-ref="bpAssumpGrid">
        ${bp.assumptions.map((a, i) => `
          <div class="bp-assump-card ${a.isOdds ? 'is-odds' : ''} ${a.edited ? 'edited' : ''}" data-bp-assump-card="${i}">
            <div class="bp-assump-top">
              <span class="bp-assump-lbl">${esc(a.label)}</span>
              <span class="bp-assump-right">
                ${a.isOdds ? `<span class="bp-odds-pill">${esc(isOddsLabel || (isEn ? 'Market Odds' : '盘口基准'))}</span>` : ''}
                ${a.edited ? `<span class="bp-edited-pill">${isEn ? 'Edited' : '已调'}</span>` : ''}
                ${bp.assumptions.length > 2 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-assump" data-bp-idx="${i}" aria-label="Remove">×</button>` : ''}
              </span>
            </div>
            <input class="bp-num-input" type="text" value="${esc(a.val)}" data-bp-input="assump-val" data-bp-idx="${i}" />
            <div class="bp-assump-note">${esc(a.note || '')}</div>
          </div>
        `).join('')}
      </div>
      <div class="bp-add-bar">
        <input class="bp-add-input" data-ref="newAssumpLabel" type="text" placeholder="${bp.scope === 'world' ? (isEn ? 'Add variable, e.g. License tax' : '新增参数名称，如：牌照配额税') : (isEn ? 'Add variable, e.g. Reply rate' : '新增前提名称，如：冷邮件回复率')}" />
        <input class="bp-add-input val" data-ref="newAssumpVal" type="text" placeholder="${isEn ? 'Value / range' : '数值/区间'}" />
        <button type="button" class="bp-link-btn" data-bp-action="add-assump">${isEn ? '+ Add' : '+ 加一条'}</button>
      </div>
    </section>`;
}

function renderAudSectionHtml(bp, totalAgents, isEn, esc, num, title, sub) {
  const { counts, pcts } = getAudCounts(bp.audiences, totalAgents);
  const idx = bp.selectedAudIdx;
  const editorHtml = (idx >= 0 && bp.audiences[idx]) ? `
    <div class="bp-aud-editor">
      <div>
        <label class="bp-field-lbl">${isEn ? 'Group name' : '人群名称'}</label>
        <input class="bp-inline-input" type="text" value="${esc(bp.audiences[idx].name)}" data-bp-input="aud-field" data-bp-idx="${idx}" data-bp-field="name" />
      </div>
      <div>
        <label class="bp-field-lbl">${isEn ? 'Traits / behavior' : '核心特征与顾虑'}</label>
        <input class="bp-inline-input" type="text" value="${esc(bp.audiences[idx].desc)}" data-bp-input="aud-field" data-bp-idx="${idx}" data-bp-field="desc" />
      </div>
      <button type="button" class="bp-del-btn" data-bp-action="remove-aud" data-bp-idx="${idx}">${isEn ? 'Remove' : '删除'}</button>
    </div>` : '';
  return `
    <section class="bp-section">
      <div class="bp-sec-head">
        <div class="bp-sec-title-wrap">
          <span class="bp-num">${num}</span>
          <h3 class="bp-sec-title">${esc(title)}</h3>
          <span class="bp-sec-sub">${esc(sub)}</span>
        </div>
        <span class="bp-head-badge num" data-ref="bpAudTotal">${isEn ? `${totalAgents} agents total` : `共 ${totalAgents} 位模拟对象`}</span>
      </div>
      <div class="bp-aud-grid" data-ref="bpAudGrid">
        ${bp.audiences.map((a, i) => `
          <div class="bp-aud-card ${idx === i ? 'editing' : ''}" data-bp-action="select-aud" data-bp-idx="${i}">
            <div class="bp-aud-top">
              <span class="bp-aud-name">${esc(a.name)}</span>
              <span class="bp-aud-count num">${counts[i]}${isEn ? '' : ' 人'}</span>
            </div>
            <p class="bp-aud-desc">${esc(a.desc)}</p>
            <div class="bp-aud-tags">${(a.tags || []).map(t => `<span class="bp-tag">${esc(t)}</span>`).join('')}</div>
            <div class="bp-aud-foot">
              <div class="bp-stepper">
                <button type="button" class="bp-step-btn" data-bp-action="adj-aud-share" data-bp-idx="${i}" data-bp-delta="-5" aria-label="Decrease">−</button>
                <span class="bp-step-pct num">${pcts[i]}%</span>
                <button type="button" class="bp-step-btn" data-bp-action="adj-aud-share" data-bp-idx="${i}" data-bp-delta="5" aria-label="Increase">+</button>
              </div>
              <span class="bp-aud-edit-tip">${idx === i ? (isEn ? 'Editing' : '编辑中') : (isEn ? 'Edit' : '点击编辑')}</span>
            </div>
          </div>
        `).join('')}
      </div>
      ${editorHtml}
      <div class="bp-add-bar">
        <input class="bp-add-input" data-ref="newAudInput" type="text" placeholder="${isEn ? 'Add a group or faction…' : '追加一类人群或利益阵营…'}" />
        <button type="button" class="bp-link-btn" data-bp-action="add-aud">${bp.scope === 'world' ? (isEn ? '+ Add faction' : '+ 添加阵营') : (isEn ? '+ Add group' : '+ 添加人群')}</button>
      </div>
    </section>`;
}

function renderQuestionsListHtml(bp, isEn, esc) {
  const typeMap = BP_TYPE_LABELS[isEn ? 'en' : 'zh'] || BP_TYPE_LABELS.zh;
  return `
    <div class="bp-q-list" data-ref="bpQList">
      ${(bp.questions || []).map((q, i) => {
        const optsHtml = q.type === 'single'
          ? `<div class="bp-q-opts">
              ${(q.options || []).map((opt, oi) => `
                <span class="bp-opt-pill">${esc(opt)}${(q.options.length > 2) ? `<button type="button" class="bp-x-btn" data-bp-action="remove-q-opt" data-bp-idx="${i}" data-bp-oi="${oi}" aria-label="Remove">×</button>` : ''}</span>
              `).join('')}
              <input class="bp-opt-add-input" type="text" data-bp-q-opt-add="${i}" placeholder="${isEn ? '+ Add option' : '+ 添加选项'}" />
            </div>`
          : (q.type === 'scale'
              ? `<div class="bp-q-open-tip">${isEn ? 'Collected as a 1–10 score distribution.' : '收集全体模拟对象的 1–10 分打分分布与中位数。'}</div>`
              : `<div class="bp-q-open-tip">${isEn ? 'Collected as real objections & quotes for the roundtable.' : '收集真实顾虑原话，自动提炼进圆桌争议与报告。'}</div>`);
        return `
          <div class="bp-q-card">
            <div class="bp-q-head">
              <span class="bp-q-idx">Q${i + 1}</span>
              <button type="button" class="bp-q-type ${q.type}" data-bp-action="cycle-q-type" data-bp-idx="${i}">${typeMap[q.type] || typeMap.open}</button>
              <input class="bp-q-input" type="text" value="${esc(q.text)}" data-bp-input="q-text" data-bp-idx="${i}" />
              ${bp.questions.length > 1 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-q" data-bp-idx="${i}" aria-label="Remove">×</button>` : ''}
            </div>
            ${optsHtml}
          </div>`;
      }).join('')}
    </div>`;
}

function renderOrgPlansSectionHtml(bp, isEn, esc, num, title, sub) {
  const colsCls = bp.plans.length >= 3 ? 'cols-3' : '';
  return `
    <section class="bp-section">
      <div class="bp-sec-head">
        <div class="bp-sec-title-wrap">
          <span class="bp-num">${num}</span>
          <h3 class="bp-sec-title">${esc(title)}</h3>
          <span class="bp-sec-sub">${esc(sub)}</span>
        </div>
        <button type="button" class="bp-link-btn" data-bp-action="add-plan">${isEn ? '+ Add plan' : '+ 添加对比方案'}</button>
      </div>
      <div class="bp-plan-grid ${colsCls}">
        ${bp.plans.map((p, i) => `
          <div class="bp-plan-card">
            <div class="bp-plan-top">
              <span class="bp-plan-badge">${isEn ? `Plan ${p.letter}` : `方案 ${p.letter}`}</span>
              ${bp.plans.length > 2 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-plan" data-bp-idx="${i}" aria-label="Remove plan">×</button>` : ''}
            </div>
            <input class="bp-inline-input" style="font-weight:700;" type="text" value="${esc(p.name)}" data-bp-input="plan-field" data-bp-idx="${i}" data-bp-field="name" placeholder="${isEn ? 'Plan name' : '方案名称'}" />
            <textarea class="bp-inline-input bp-plan-tactic" rows="2" data-bp-input="plan-field" data-bp-idx="${i}" data-bp-field="tactic" placeholder="${isEn ? 'Core tactic in 1 sentence' : '一句话打法说明'}">${esc(p.tactic)}</textarea>
            <div class="bp-plan-budget-row">
              <span>${isEn ? 'Cost:' : '投入：'}</span>
              <input class="bp-plan-budget-input" type="text" value="${esc(p.budget)}" data-bp-input="plan-field" data-bp-idx="${i}" data-bp-field="budget" />
            </div>
          </div>
        `).join('')}
      </div>
    </section>`;
}

function renderPersonalFactorsSectionHtml(bp, isEn, esc, num, title, sub) {
  const list = bp.factors || [];
  const activeCnt = list.filter(f => f.on).length;
  return `
    <section class="bp-section">
      <div class="bp-sec-head">
        <div class="bp-sec-title-wrap">
          <span class="bp-num">${num}</span>
          <h3 class="bp-sec-title">${esc(title)}</h3>
          <span class="bp-sec-sub">${esc(sub)}</span>
        </div>
        <span class="bp-head-badge num">${isEn ? `${activeCnt}/${list.length} selected` : `已勾选 ${activeCnt}/${list.length}`}</span>
      </div>
      <div class="bp-factor-grid">
        ${list.map((f, i) => `
          <div class="bp-factor-card ${f.on ? 'on' : ''}">
            <button type="button" class="bp-switch ${f.on ? 'on' : ''}" data-bp-action="toggle-factor" data-bp-idx="${i}" aria-label="Toggle factor"></button>
            <div class="bp-factor-body">
              <div class="bp-factor-top">
                <input class="bp-factor-name" type="text" value="${esc(f.name)}" data-bp-input="factor-name" data-bp-idx="${i}" />
                ${list.length > 1 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-factor" data-bp-idx="${i}" aria-label="Remove factor">×</button>` : ''}
              </div>
              <div class="bp-factor-desc">${esc(f.desc || '')}</div>
            </div>
          </div>
        `).join('')}
      </div>
      <div class="bp-add-bar">
        <input class="bp-add-input" data-ref="newFactorInput" type="text" placeholder="${isEn ? 'Add a factor you care about…' : '补充你在意的因素，如：不想影响主业绩效'}" />
        <button type="button" class="bp-link-btn" data-bp-action="add-factor">${isEn ? '+ Add factor' : '+ 添加考量因素'}</button>
      </div>
    </section>`;
}

function renderWorldLeversSectionHtml(bp, isEn, esc, num, title, sub) {
  const list = bp.levers || [];
  const activeCnt = list.filter(l => l.on).length;
  return `
    <section class="bp-section">
      <div class="bp-sec-head">
        <div class="bp-sec-title-wrap">
          <span class="bp-num">${num}</span>
          <h3 class="bp-sec-title">${esc(title)}</h3>
          <span class="bp-sec-sub">${esc(sub)}</span>
        </div>
        <span class="bp-head-badge num">${isEn ? `${activeCnt}/${list.length} active` : `已启用 ${activeCnt}/${list.length}`}</span>
      </div>
      <div class="bp-lever-list">
        ${list.map((lv, i) => `
          <div class="bp-lever-card ${lv.on ? 'on' : ''}">
            <button type="button" class="bp-switch ${lv.on ? 'on' : ''}" data-bp-action="toggle-lever" data-bp-idx="${i}" aria-label="Toggle lever"></button>
            <div class="bp-lever-body">
              <div class="bp-lever-top">
                <input class="bp-lever-name" type="text" value="${esc(lv.name)}" data-bp-input="lever-field" data-bp-idx="${i}" data-bp-field="name" />
                <input class="bp-lever-val" type="text" value="${esc(lv.val)}" data-bp-input="lever-field" data-bp-idx="${i}" data-bp-field="val" />
                ${list.length > 1 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-lever" data-bp-idx="${i}" aria-label="Remove lever">×</button>` : ''}
              </div>
              <div class="bp-lever-desc">${esc(lv.desc || '')}</div>
            </div>
          </div>
        `).join('')}
      </div>
      <div class="bp-add-bar">
        <input class="bp-add-input" data-ref="newLeverName" type="text" placeholder="${isEn ? 'Add policy or catalyst trigger…' : '新增干预政策或倒戈催化信号…'}" />
        <input class="bp-add-input val" data-ref="newLeverVal" type="text" placeholder="${isEn ? 'Threshold / intensity' : '强度/阈值'}" />
        <button type="button" class="bp-link-btn" data-bp-action="add-lever">${isEn ? '+ Add lever' : '+ 添加开关'}</button>
      </div>
    </section>`;
}

function renderRuleSectionHtml(bp, isEn, esc, num, title, sub, winLbl, loseLbl) {
  return `
    <section class="bp-section">
      <div class="bp-sec-head">
        <div class="bp-sec-title-wrap">
          <span class="bp-num">${num}</span>
          <h3 class="bp-sec-title">${esc(title)}</h3>
          <span class="bp-sec-sub">${esc(sub)}</span>
        </div>
      </div>
      <div class="bp-rule-box">
        <div class="bp-rule-row">
          <label class="bp-rule-lbl">${esc(winLbl)}</label>
          <input class="bp-inline-input" data-ref="bpRuleWin" type="text" value="${esc(bp.rule.win)}" data-bp-input="rule-field" data-bp-field="win" />
        </div>
        <div class="bp-rule-row">
          <label class="bp-rule-lbl lose">${esc(loseLbl)}</label>
          <input class="bp-inline-input" data-ref="bpRuleLose" type="text" value="${esc(bp.rule.lose)}" data-bp-input="rule-field" data-bp-field="lose" />
        </div>
        <div class="bp-rule-presets">
          ${(bp.rulePresets || []).map((p, idx) => (
            `<button type="button" class="bp-preset-chip" data-bp-action="apply-rule-preset" data-bp-idx="${idx}">${isEn ? 'Switch: ' : '切换尺子：'}${esc(p.label)}</button>`
          )).join('')}
        </div>
      </div>
    </section>`;
}

export function renderBlueprintSectionsHtml(bp, state, esc) {
  const isEn = state.uiLang === 'en';
  const sc = BP_SCOPE_COPY[isEn ? 'en' : 'zh'] || BP_SCOPE_COPY.zh;
  const scope = bp.scope || 'personal';
  const totalAgents = Number(state.agents) || 100;
  const titles = sc.t[scope] || sc.t.personal;
  const subs = sc.s[scope] || sc.s.personal;

  if (scope === 'org') {
    const ctxHtml = (state.orgContexts && state.orgContexts.length)
      ? `<div class="bp-ctx-note">${isEn ? 'Attached project context: ' : '已挂载项目背景：'}${esc(state.orgContexts.map(x => x.label).join(' · '))}</div>`
      : '';
    const hasEdited = bp.assumptions.some(a => a.edited || a.custom);
    const block3 = `
      <section class="bp-section">
        <div class="bp-sec-head">
          <div class="bp-sec-title-wrap">
            <span class="bp-num">03</span>
            <h3 class="bp-sec-title">${esc(titles[2])}</h3>
            <span class="bp-sec-sub">${esc(subs[2])}</span>
          </div>
          <button type="button" class="bp-link-btn muted ${hasEdited ? '' : 'hidden'}" data-ref="btnResetAssump" data-bp-action="reset-assumps">${isEn ? 'Reset' : '重置默认'}</button>
        </div>
        ${ctxHtml}
        <div class="bp-assump-grid" data-ref="bpAssumpGrid" style="margin-bottom:4px;">
          ${bp.assumptions.map((a, i) => `
            <div class="bp-assump-card ${a.edited ? 'edited' : ''}" data-bp-assump-card="${i}">
              <div class="bp-assump-top">
                <span class="bp-assump-lbl">${esc(a.label)}</span>
                <span class="bp-assump-right">
                  ${a.edited ? `<span class="bp-edited-pill">${isEn ? 'Edited' : '已调'}</span>` : ''}
                  ${bp.assumptions.length > 2 ? `<button type="button" class="bp-x-btn" data-bp-action="remove-assump" data-bp-idx="${i}" aria-label="Remove">×</button>` : ''}
                </span>
              </div>
              <input class="bp-num-input" type="text" value="${esc(a.val)}" data-bp-input="assump-val" data-bp-idx="${i}" />
              <div class="bp-assump-note">${esc(a.note || '')}</div>
            </div>
          `).join('')}
        </div>
        <div class="bp-sub-divider">
          <span class="bp-sub-kicker">${isEn ? 'Buyer / audience A/B poll' : '面向受众的 A/B 实测题'}</span>
          <button type="button" class="bp-link-btn" data-bp-action="add-q">${isEn ? '+ Add question' : '+ 添加问题'}</button>
        </div>
        ${renderQuestionsListHtml(bp, isEn, esc)}
      </section>`;
    return (
      renderOrgPlansSectionHtml(bp, isEn, esc, '01', titles[0], subs[0])
      + renderAudSectionHtml(bp, totalAgents, isEn, esc, '02', titles[1], subs[1])
      + block3
      + renderRuleSectionHtml(bp, isEn, esc, '04', titles[3], subs[3], sc.winLbl.org, sc.loseLbl.org)
    );
  }

  if (scope === 'world') {
    return (
      renderAssumpSectionHtml(bp, isEn, esc, '01', titles[0], subs[0])
      + renderAudSectionHtml(bp, totalAgents, isEn, esc, '02', titles[1], subs[1])
      + renderWorldLeversSectionHtml(bp, isEn, esc, '03', titles[2], subs[2])
      + renderRuleSectionHtml(bp, isEn, esc, '04', titles[3], subs[3], sc.winLbl.world, sc.loseLbl.world)
    );
  }

  return (
    renderAssumpSectionHtml(bp, isEn, esc, '01', titles[0], subs[0])
    + renderAudSectionHtml(bp, totalAgents, isEn, esc, '02', titles[1], subs[1])
    + renderPersonalFactorsSectionHtml(bp, isEn, esc, '03', titles[2], subs[2])
    + renderRuleSectionHtml(bp, isEn, esc, '04', titles[3], subs[3], sc.winLbl.personal, sc.loseLbl.personal)
  );
}

export function formatBlueprintContextBlock(bp, state) {
  if (!bp) return '';
  const totalAgents = Number(state.agents) || 100;
  const { counts, pcts } = getAudCounts(bp.audiences, totalAgents);
  const lines = ['[Simulation Blueprint]'];
  if (state.rawNlPrompt) lines.push(`Original Prompt: ${state.rawNlPrompt}`);
  if (bp.assumptions?.length) {
    lines.push('Basic Parameters: ' + bp.assumptions.map(a => `${a.label}=${a.val}`).join('; '));
  }
  if (bp.audiences?.length) {
    lines.push('Audience Groups: ' + bp.audiences.map((a, i) => `${a.name} (${pcts[i]}%, ${counts[i]} agents): ${a.desc}`).join(' | '));
  }
  if (bp.scope === 'world' && bp.levers?.length) {
    const active = bp.levers.filter(l => l.on).map(l => `${l.name} (${l.val})`);
    if (active.length) lines.push('Active Policy / Event Switches: ' + active.join('; '));
  } else if (bp.scope === 'org' && bp.plans?.length) {
    lines.push('Plans Compared: ' + bp.plans.map(p => `Plan ${p.letter}: ${p.name} (${p.budget}) - ${p.tactic}`).join(' | '));
  } else if (bp.factors?.length) {
    const active = bp.factors.filter(f => f.on).map(f => f.name);
    if (active.length) lines.push('Key Personal Factors: ' + active.join('; '));
  }
  if (bp.rule && (bp.rule.win || bp.rule.lose)) {
    lines.push(`Judging Rule — Goal: ${bp.rule.win} | Stop/Invalid if: ${bp.rule.lose}`);
  }
  return lines.join('\n');
}
