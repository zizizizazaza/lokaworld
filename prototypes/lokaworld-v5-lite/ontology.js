// Organisation ontology for the 建组织 demo (文明模拟 · 准备阶段).
//
// Shapes follow docs/文明模拟--哈佛商学院整体流程和接口文档.pdf so the page can
// later talk to the real service (/ontology/templates, /from-template,
// /from-text + /jobs/{id}, /{id}, /validate, /publish) with little change:
//   body = { positions: {id: {label, rank}},
//            actions:   {id: {label, executable_by: [pos], delegable, irreversible}},
//            separations: [[actionA, actionB], …],   // never the same position
//            checks:    {id: {on: action, when, then: 'block', message, enabled}} }
// Everything here is local mock data; nothing is sent anywhere.

export const TEMPLATES = [
  {
    id: 'tmpl_fund', name: '投资机构', desc: '研究员提判断，管事的下注，风控盯线，管钱的管赎回，流程官管封存',
    body: {
      positions: {
        analyst: { label: '研究员', rank: 1 },
        manager: { label: '管事的', rank: 3 },
        risk: { label: '风控', rank: 2 },
        treasury: { label: '管钱的', rank: 2 },
        ops: { label: '流程官', rank: 2 },
      },
      actions: {
        submit_view: { label: '提交判断', executable_by: ['analyst'], delegable: false },
        set_position: { label: '下注', executable_by: ['manager'], delegable: false, irreversible: true },
        cut_position: { label: '强制减仓', executable_by: ['risk'], delegable: false, irreversible: true },
        handle_redemption: { label: '处理赎回', executable_by: ['treasury'], delegable: false },
        seal: { label: '封存', executable_by: ['ops'], delegable: false, irreversible: true },
      },
      separations: [['submit_view', 'seal'], ['set_position', 'cut_position']],
      checks: {
        four_signatures: { on: 'seal', when: 'count(signatures) >= 4', then: 'block', message: '签名不满四个，不许封存', enabled: true },
        vendor_diversity: { on: 'seal', when: 'count(distinct(signatures.vendor)) == 1', then: 'block', message: '四个签名来自同一家厂商，只值一个', enabled: true },
        risk_forced_deleverage: { on: 'set_position', when: 'vol_20d >= vol_trigger', then: 'block', message: '波动超线，强制减仓，不可建仓', enabled: true },
        ir_redemption: { on: 'set_position', when: 'redemption_pct >= 0.2', then: 'block', message: '赎回超过两成，必须卖出', enabled: true },
        cut_needs_trigger: { on: 'cut_position', when: 'drawdown < cut_line', then: 'block', message: '没跌到减仓线，风控不能随手砍仓', enabled: true },
      },
    },
  },
  {
    id: 'tmpl_campaign', name: '竞选团队', desc: '策略定口径，民调出数据，发言人对外，金主关系管捐款',
    body: {
      positions: {
        strategist: { label: '策略', rank: 3 },
        pollster: { label: '民调', rank: 1 },
        spokesperson: { label: '发言人', rank: 2 },
        donor_rel: { label: '金主关系', rank: 2 },
      },
      actions: {
        set_message: { label: '定口径', executable_by: ['strategist'], delegable: false },
        publish_poll: { label: '发布民调', executable_by: ['pollster'], delegable: false },
        speak: { label: '对外发言', executable_by: ['spokesperson'], delegable: true, irreversible: true },
        accept_donation: { label: '接受捐款', executable_by: ['donor_rel'], delegable: false, irreversible: true },
      },
      separations: [['set_message', 'publish_poll'], ['set_message', 'accept_donation']],
      checks: {
        fact_check: { on: 'speak', when: 'claims.unverified > 0', then: 'block', message: '有没核实的说法，不许对外讲', enabled: true },
        donation_cap: { on: 'accept_donation', when: 'amount > donation_cap', then: 'block', message: '单笔捐款超过上限', enabled: true },
      },
    },
  },
  {
    id: 'tmpl_negotiate', name: '谈判双方', desc: '主谈出价，底线把控批让步，对外口径管说什么',
    body: {
      positions: {
        lead: { label: '主谈', rank: 3 },
        redline: { label: '底线把控', rank: 2 },
        comms: { label: '对外口径', rank: 1 },
      },
      actions: {
        make_offer: { label: '报价', executable_by: ['lead'], delegable: false, irreversible: true },
        approve_concession: { label: '批准让步', executable_by: ['redline'], delegable: false },
        public_statement: { label: '公开表态', executable_by: ['comms'], delegable: false, irreversible: true },
      },
      separations: [['make_offer', 'approve_concession']],
      checks: {
        below_redline: { on: 'make_offer', when: 'offer < redline', then: 'block', message: '报价低于底线，不许报', enabled: true },
        leak_guard: { on: 'public_statement', when: 'talks.open && mentions_terms', then: 'block', message: '谈判没结束，不许对外透露条款', enabled: true },
      },
    },
  },
  {
    id: 'tmpl_company', name: '公司内部', desc: '业务提方案，财务批预算，法务过合同，一把手签字',
    body: {
      positions: {
        bu_head: { label: '业务', rank: 2 },
        finance: { label: '财务', rank: 2 },
        legal: { label: '法务', rank: 2 },
        ceo: { label: '一把手', rank: 3 },
      },
      actions: {
        propose_deal: { label: '提方案', executable_by: ['bu_head'], delegable: true },
        approve_budget: { label: '批预算', executable_by: ['finance'], delegable: false },
        legal_review: { label: '过法务', executable_by: ['legal'], delegable: false },
        sign_contract: { label: '签合同', executable_by: ['ceo'], delegable: false, irreversible: true },
      },
      separations: [['propose_deal', 'approve_budget'], ['propose_deal', 'legal_review']],
      checks: {
        budget_limit: { on: 'sign_contract', when: 'amount > approved_budget', then: 'block', message: '超出批过的预算，不许签', enabled: true },
        legal_required: { on: 'sign_contract', when: '!legal_review.passed', then: 'block', message: '法务没过，不许签', enabled: true },
      },
    },
  },
  {
    id: 'tmpl_market', name: '平台与商家', desc: '平台定规则，商家上架，买家下单，客服管退款',
    body: {
      positions: {
        platform: { label: '平台', rank: 3 },
        seller: { label: '商家', rank: 1 },
        buyer: { label: '买家', rank: 1 },
        support: { label: '客服', rank: 2 },
      },
      actions: {
        set_rules: { label: '定规则', executable_by: ['platform'], delegable: false },
        list_item: { label: '上架商品', executable_by: ['seller'], delegable: true },
        place_order: { label: '下单', executable_by: ['buyer'], delegable: false, irreversible: true },
        refund: { label: '退款', executable_by: ['support'], delegable: false, irreversible: true },
      },
      separations: [['list_item', 'refund'], ['set_rules', 'list_item']],
      checks: {
        fraud_check: { on: 'place_order', when: 'risk_score >= fraud_line', then: 'block', message: '风险分超线，订单先拦下', enabled: true },
        refund_cap: { on: 'refund', when: 'amount > refund_cap', then: 'block', message: '退款超过上限，要平台复核', enabled: true },
      },
    },
  },
];

const clone = (x) => JSON.parse(JSON.stringify(x));

/** POST /ontology/from-template — a clean draft. */
export function fromTemplate(id) {
  const t = TEMPLATES.find((x) => x.id === id) || TEMPLATES[0];
  return { ontology_id: 'ont_' + Math.random().toString(16).slice(2, 6), state: 'draft', version: 'v1', template: t.id, name: t.name, body: clone(t.body) };
}

const KEYWORDS = [
  ['tmpl_campaign', /竞选|选举|候选人|民调|拉票|议员/],
  ['tmpl_negotiate', /谈判|报价|底线|让步|并购谈/],
  ['tmpl_market', /平台|商家|买家|卖家|客服|电商|上架/],
  ['tmpl_company', /公司|法务|财务|预算|合同|部门|一把手|CEO/i],
  ['tmpl_fund', /基金|投资|仓位|研究员|交易|风控|赎回/],
];

/** Guess an organisation name from the text ("我们是一家全球宏观基金，…" → 全球宏观基金). */
function guessName(text, fallback) {
  const m = text.match(/我们是(?:一家|一个|一支)?([^，,。.\s]{2,12})/);
  return m ? m[1] : fallback;
}

/**
 * POST /ontology/from-text — what the ~25 s job produces. A model-written draft
 * isn't perfect, so (as in the API doc's validate example) it comes back with
 * a separation broken, an irreversible action whose checks are left off, and a
 * position with nothing to do — exactly what 校验 and 人工审核 are for.
 */
export function fromText(text) {
  const tid = (KEYWORDS.find(([, re]) => re.test(text)) || ['tmpl_fund'])[0];
  const draft = fromTemplate(tid);
  draft.name = guessName(text, draft.name);
  draft.source = 'text';
  const b = draft.body;
  const acts = Object.keys(b.actions);
  // 1) a separated pair handed to the same position (E002)
  const [a1, a2] = b.separations[0];
  b.actions[a2].executable_by = [...b.actions[a1].executable_by];
  // 2) checks on one irreversible action left switched off (E004)
  const irr = acts.find((k) => b.actions[k].irreversible && Object.values(b.checks).some((c) => c.on === k));
  Object.values(b.checks).forEach((c) => { if (c.on === irr) c.enabled = false; });
  // 3) a position the text mentions but gives nothing to do (W101)
  if (tid === 'tmpl_fund') delete b.actions.handle_redemption;
  else b.positions.advisor = { label: '顾问', rank: 1 };
  draft.stats = {
    input_words: text.replace(/\s/g, '').length,
    elapsed_seconds: 25.3,
    positions: Object.keys(b.positions).length,
    actions: Object.keys(b.actions).length,
    review_items: reviewItems(b).length,
  };
  return draft;
}

const labelOf = (b, kind, id) => (b[kind][id] ? b[kind][id].label : id);
const who = (b, ids) => ids.map((p) => labelOf(b, 'positions', p)).join('、') || '没人';

/** POST /ontology/{id}/validate — the codes from the API doc, plus two the demo needs. */
export function validate(body) {
  const errors = [];
  const warnings = [];
  const acts = body.actions;
  Object.entries(acts).forEach(([id, a]) => {
    if (!a.executable_by.length) errors.push({ code: 'E001', path: `actions.${id}`, message: `「${a.label}」没有任何岗位能做` });
  });
  body.separations.forEach(([x, y], i) => {
    if (!acts[x] || !acts[y]) return;
    const both = acts[x].executable_by.filter((p) => acts[y].executable_by.includes(p));
    both.forEach((p) => errors.push({ code: 'E002', path: `separations[${i}]`, message: `岗位「${labelOf(body, 'positions', p)}」同时拿到了「${acts[x].label}」和「${acts[y].label}」，这两件事不能由同一个人做` }));
  });
  Object.entries(acts).forEach(([id, a]) => {
    if (!a.irreversible) return;
    const guarded = Object.values(body.checks).some((c) => c.on === id && c.enabled !== false);
    if (!guarded) errors.push({ code: 'E004', path: `actions.${id}`, message: `「${a.label}」是不可撤销的动作，前面必须至少有一道拦截检查` });
  });
  Object.entries(body.positions).forEach(([id, p]) => {
    const has = Object.values(acts).some((a) => a.executable_by.includes(id));
    if (!has) warnings.push({ code: 'W101', path: `positions.${id}`, message: `「${p.label}」这个岗位没有任何动作可做` });
  });
  Object.entries(body.checks).forEach(([id, c]) => {
    if (c.enabled === false) warnings.push({ code: 'W102', path: `checks.${id}`, message: `规矩「${c.message}」是关着的，这期不会生效` });
  });
  return { ok: errors.length === 0, errors, warnings };
}

/** What a person must confirm before publishing (人工审核). */
export function reviewItems(body) {
  const items = [];
  Object.entries(body.actions).forEach(([id, a]) => {
    if (a.irreversible) items.push({ id: 'irr_' + id, text: `「${a.label}」做了就撤不回，只能由「${who(body, a.executable_by)}」来做` });
    if (a.delegable) items.push({ id: 'del_' + id, text: `「${a.label}」允许委托给别人代做` });
  });
  body.separations.forEach(([x, y], i) => items.push({ id: 'sep_' + i, text: `「${labelOf(body, 'actions', x)}」和「${labelOf(body, 'actions', y)}」不能由同一个人做` }));
  Object.entries(body.checks).forEach(([id, c]) => items.push({ id: 'chk_' + id, text: `规矩「${c.message}」符合我们的实际情况${c.enabled === false ? '（目前关着）' : ''}` }));
  return items;
}

/** Canonical JSON (sorted keys) → SHA-256 hex; the 16-hex prefix is the fingerprint. */
function canonical(x) {
  if (Array.isArray(x)) return '[' + x.map(canonical).join(',') + ']';
  if (x && typeof x === 'object') return '{' + Object.keys(x).sort().map((k) => JSON.stringify(k) + ':' + canonical(x[k])).join(',') + '}';
  return JSON.stringify(x);
}

export async function fingerprint(body) {
  const bytes = new TextEncoder().encode(canonical(body));
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
  return { full: hex, short: hex.slice(0, 16) };
}

// "我建的组织" — published organisations, kept in this browser.
const KEY = 'loka.lite.orgs.v1';
export function myOrgs() {
  try { const v = JSON.parse(localStorage.getItem(KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; }
}
export function savePublished(org) {
  const list = myOrgs().filter((o) => o.ontology_id !== org.ontology_id);
  list.unshift(org);
  try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 20))); } catch (e) { /* private mode */ }
}
