// v2_adapter.js — Backend integration layer for Loka World 2.0.
// Connects V2 3-Scope + 5-Tab screens to real /api/plaza, /api/plaza/activity,
// /api/workflow/* (sim_kind: 'v2'), /api/project/* (extract-doc-text, extract-url,
// data, debate-like, chat, report/video, report.pdf, share), and /api/chat/stream.

import { authFetch } from '../../lib/api.js';
import { isLoggedIn } from '../../lib/auth.js';
import { withShareToken, getShareToken, isShareMode } from '../../lib/share_mode.js';
import { setActiveRun, getActiveRun, clearActiveRun } from '../../lib/participation_state.js';
import {
  analyzeTopic,
  runWorkflow,
  pollRun,
  cancelWorkflowRun,
} from '../../lib/workflow_client.js';
import { adaptReportForFrontend } from '../../lib/project_client.js';
import { buildReportChatPayload, streamReportChat } from '../../lib/report_chat.js';
import { TIERS, AV_COLORS } from './v2_data.js';
import { plazaMeta } from './plaza_card.js';
import { guardArchive, isConditional, metricView, publicationFields } from './publication.js';

const API_BASE = ((import.meta && import.meta.env && import.meta.env.VITE_API_URL) || '').replace(/\/+$/, '');

function resolveApiUrl(path) {
  if (!path || /^https?:\/\//i.test(path)) return path;
  if (API_BASE && path.startsWith('/api/')) return `${API_BASE}${path}`;
  return path;
}

function appendShareParam(url, shareTokenOverride) {
  const tok = (shareTokenOverride || '').trim();
  if (tok) {
    const sep = url.includes('?') ? '&' : '?';
    return `${url}${sep}share=${encodeURIComponent(tok)}`;
  }
  return withShareToken(url);
}

/**
 * Turn Mad-Libs slots (+ optional org Plan B / C / D) into a natural-language question.
 */
export function slotsToQuestion(slots = {}, uiLang = 'zh', scope = 'world', extraPlans = []) {
  const ev = String(slots.event || '').trim();
  const tg = String(slots.target || '').trim();
  const mt = String(slots.metric || '').trim();
  const hz = String(slots.horizon || '').trim();
  const pb = String(slots.pathB || '').trim();
  const extras = Array.isArray(extraPlans)
    ? extraPlans.map((v, i) => ({ letter: String.fromCharCode(67 + i), val: String(v || '').trim() })).filter(x => x.val)
    : [];

  if (scope === 'org' && pb) {
    if (uiLang === 'en') {
      const plans = [`Plan A "${tg}"`, `Plan B "${pb}"`, ...extras.map(x => `Plan ${x.letter} "${x.val}"`)];
      const joined = plans.length > 2
        ? `${plans.slice(0, -1).join(', ')} or ${plans[plans.length - 1]}`
        : plans.join(' or ');
      return `My project goal is ${ev}, if we run ${joined}, predict ${mt} in ${hz}?`;
    }
    const plans = [`方案 A「${tg}」`, `方案 B「${pb}」`, ...extras.map(x => `方案 ${x.letter}「${x.val}」`)];
    const joined = plans.length > 2
      ? `${plans.slice(0, -1).join('、')}或${plans[plans.length - 1]}`
      : plans.join('或');
    return `我的项目目标是「${ev}」，如果用${joined}，预测${mt}在 ${hz} 后会怎样？`;
  }

  if (uiLang === 'en') {
    return `If ${ev}, predict ${tg} on ${mt} in ${hz}?`;
  }
  return `如果${ev}，预测${tg}的${mt}在${hz}后会怎样？`;
}

export { slotsToHorizon } from './comparison.js';

const V2_VALID_CATS = new Set(['personal', 'org', 'world', 'polymarket', 'invest', 'cashflow', 'kol']);

function mapBackendCategoryToV2Cats(cat, scope = '') {
  const out = new Set();
  const s = String(scope || '').trim().toLowerCase();
  if (s === 'personal' || s === 'org' || s === 'world') out.add(s);

  const c = String(cat || '').trim().toLowerCase();
  if (V2_VALID_CATS.has(c)) {
    out.add(c);
  } else if (c === 'finance') {
    out.add('invest');
    out.add('cashflow');
  } else if (c === 'career') {
    out.add('personal');
  } else if (c === 'creator') {
    out.add('kol');
    out.add('cashflow');
  } else if (c === 'tech' || c === 'aiwork') {
    out.add('world');
  } else if (c === 'macro') {
    out.add('world');
  }
  if (!out.size) out.add('world');
  return [...out];
}

function mapV2CatToBackend(cat, scope = '') {
  const c = String(cat || '').trim().toLowerCase();
  if (V2_VALID_CATS.has(c)) return c;
  const s = String(scope || '').trim().toLowerCase();
  if (V2_VALID_CATS.has(s)) return s;
  return 'world';
}

function mapBackendStance(raw) {
  const s = String(raw || '').trim().toLowerCase();
  if (s === 'support' || s === 'bull' || s === 'positive' || s === 'bullish' || s === 'gain') return 'bull';
  if (s === 'oppose' || s === 'bear' || s === 'negative' || s === 'bearish' || s === 'hurt') return 'bear';
  return 'neutral';
}

function formatDurationSec(totalSec) {
  const s = Math.max(15, Math.round(Number(totalSec) || 45));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, '0')}`;
}

export function detectUrlSource(url, backendSource = '') {
  const src = String(backendSource || '').trim().toLowerCase();
  if (src === 'x' || src === 'twitter') return 'X';
  if (src === 'polymarket') return 'Polymarket';
  if (src === 'web' || src === 'news' || src === 'article') return 'Web';
  try {
    const host = new URL(url).hostname.toLowerCase();
    if (host.includes('x.com') || host.includes('twitter.com')) return 'X';
    if (host.includes('polymarket.com')) return 'Polymarket';
  } catch {}
  return 'Web';
}

/**
 * Normalize a single plaza item returned by GET /api/plaza into V2 card shape.
 */
function normalizePlazaItem(item, idx) {
  item = guardArchive(item);
  const projectId = item.project_id || item.projectId || item.id || `live-${idx}`;
  const rawId = item.short_id || item.code || String(projectId).replace(/^proj_/i, '').slice(0, 8).toUpperCase();
  const scope = String(item.scope || (item.slots && item.slots.pathB ? 'org' : '') || '').toLowerCase();
  const cats = Array.isArray(item.cats) && item.cats.length
    ? item.cats.map(c => String(c).toLowerCase())
    : mapBackendCategoryToV2Cats(item.category || item.cat, scope);
  if (scope && V2_VALID_CATS.has(scope) && !cats.includes(scope)) {
    cats.unshift(scope);
  }

  const stat = item.stat || item.headline_stat || item.verdict_stat || 'LIVE';
  const isNeg = typeof item.neg === 'boolean'
    ? item.neg
    : (item.tone === 'neg' || String(stat).trim().startsWith('-'));
  const tone = isNeg ? 'neg' : 'blue';
  const title = item.title || item.scenario || item.question || 'Public Simulation';
  const insight = item.insight || item.sub || item.summary || item.scenario || '';
  const bars = Array.isArray(item.bars) ? item.bars.map(b => ({
    raw_num: b.raw_num,
    label: b.label || '',
    val: b.val || '',
    pct: typeof b.pct === 'number' ? b.pct : 55,
    tone: b.tone || (b.neg ? 'neg' : 'blue'),
  })) : [];
  const compare = item.compare && item.compare.left
    ? item.compare
    : {
        left: bars[0] ? `${bars[0].label} ${bars[0].val}` : `${stat}`,
        right: bars[1] ? `${bars[1].label} ${bars[1].val}` : `${item.agents || 100} Agents · ${item.rounds || 6}R`,
        pct: bars[0] ? Math.max(25, Math.min(82, Number(bars[0].pct) || 62)) : 62,
      };
  const slots = item.slots && item.slots.event
    ? item.slots
    : {
        event: String(item.scenario || title).slice(0, 36),
        target: item.target || '核心受影响群体',
        metric: item.metric?.requested_zh || item.metric?.label_zh || (typeof item.metric === 'string' ? item.metric : '') || bars[0]?.label || '',
        horizon: item.horizon || '12 个月',
      };

  // Preserve bilingual zh/en dicts returned by GET /api/plaza so Plaza cards localize cleanly
  let bilingual = null;
  if ((item.zh && typeof item.zh === 'object') || (item.en && typeof item.en === 'object')) {
    const pickBranch = (br) => {
      if (!br || typeof br !== 'object') return null;
      const bStat = br.stat || stat;
      const bNeg = typeof br.neg === 'boolean' ? br.neg : (br.tone === 'neg' || String(bStat).trim().startsWith('-'));
      const bBars = Array.isArray(br.bars) && br.bars.length
        ? br.bars.map(b => ({ raw_num: b.raw_num, label: b.label || '', val: b.val || '', pct: typeof b.pct === 'number' ? b.pct : 55, tone: b.tone || (b.neg ? 'neg' : 'blue') }))
        : bars;
      return {
        ...publicationFields(br, item),
        title: br.title || title,
        stat: bStat,
        tone: br.tone || (bNeg ? 'neg' : 'blue'),
        insight: br.insight || br.sub || insight,
        compare: (br.compare && br.compare.left) ? br.compare : compare,
        bars: bBars,
        seed: br.seed || item.seed || 'Loka World Live Run',
        slots: (br.slots && br.slots.event) ? br.slots : slots,
      };
    };
    bilingual = {
      zh: pickBranch(item.zh) || { title, stat, tone, insight, compare, bars, seed: item.seed || 'Loka World Live Run', slots },
      en: pickBranch(item.en) || { title, stat, tone, insight, compare, bars, seed: item.seed || 'Loka World Live Run', slots },
    };
  }

  return {
    _isReal: true,
    projectId,
    shareToken: item.share_token || item.shareToken || null,
    id: rawId,
    plaza: plazaMeta(item),
    ...publicationFields(item),
    scope: scope || (cats.includes('org') ? 'org' : (cats.includes('personal') ? 'personal' : 'world')),
    cats,
    stat,
    tone,
    duration: item.duration || '0:45',
    sec: Number(item.sec) || 45,
    title,
    question: String(item.question || item.scenario || '').trim(),
    insight,
    slots,
    seed: item.seed || item.seed_label || item.anchor || 'Loka World Live Run',
    author: item.author || item.author_handle || '@loka_user',
    remixes: Number(item.remixes ?? item.remix_count) || 0,
    views: String(item.views ?? item.views_count ?? 0),
    likes: Number(item.likes ?? item.like_count) || 0,
    videoReady: Boolean(item.video_ready || item.videoReady),
    crowd: Array.isArray(item.crowd) ? item.crowd : [['L', AV_COLORS[idx % AV_COLORS.length]]],
    compare,
    due: item.due || item.resolve_date || '',
    agents: Number(item.agents || item.agent_count) || 100,
    rounds: Number(item.rounds || item.max_rounds) || 6,
    published: true,
    bilingual,
    bars,
    insts: item.insts || item.inst || [],
    cohorts: item.cohorts || [],
    scenes: item.scenes || [],
    copy: item.copy || { x: '', xhs: '', linkedin: '', script: '' },
    quotes: item.quotes || [],
    sent: item.sent || [40, 25, 35],
    debates: item.debates || item.debate || [],
    report: item.report || [],
    replay: item.replay || [],
  };
}

/**
 * Fetch public runs from GET /api/plaza (unauthenticated safe).
 */
export async function fetchPlazaCases() {
  try {
    const res = await fetch(resolveApiUrl('/api/plaza'), {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) return [];
    const body = await res.json();
    const list = Array.isArray(body)
      ? body
      : (Array.isArray(body?.data) ? body.data : (Array.isArray(body?.items) ? body.items : []));
    return list.map((it, i) => normalizePlazaItem(it, i));
  } catch {
    return [];
  }
}

/**
 * Fetch real recent public activity from GET /api/plaza/activity for the top-right live ticker.
 * Returns [] gracefully if backend has no public activity yet or route unavailable.
 */
export async function fetchPlazaActivity() {
  try {
    const res = await fetch(resolveApiUrl('/api/plaza/activity'), {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) return [];
    const body = await res.json();
    const list = Array.isArray(body)
      ? body
      : (Array.isArray(body?.data?.items)
          ? body.data.items
          : (Array.isArray(body?.data) ? body.data : (Array.isArray(body?.items) ? body.items : [])));
    return list.map((it) => {
      if (typeof it === 'string') return { zh: it, en: it };
      if (it.text_zh || it.zh || it.text || it.message) {
        const zh = it.text_zh || it.zh || it.text || it.message || '';
        const en = it.text_en || it.en || it.text || it.message || zh;
        return { zh, en, projectId: it.project_id || it.id || null, shareToken: it.share_token || null };
      }
      const author = it.author || '@loka_user';
      const rawTitle = String(guardArchive(it).title || 'Simulation').trim();
      const shortTitle = rawTitle.length > 26 ? `${rawTitle.slice(0, 26)}…` : rawTitle;
      // The activity feed omits metric labels. A number next to a shortened
      // question could incorrectly imply that it answers the original question.
      const evType = String(it.type || 'publish').toLowerCase();
      let zh = `${author} 发布了「${shortTitle}」`;
      let en = `${author} published "${shortTitle}"`;
      if (evType === 'remix') {
        zh = `${author} Remix 了「${shortTitle}」`;
        en = `${author} remixed "${shortTitle}"`;
      } else if (evType === 'video') {
        zh = `${author} 渲染了解说视频「${shortTitle}」`;
        en = `${author} rendered video for "${shortTitle}"`;
      }
      return { zh, en, projectId: it.project_id || it.id || null, shareToken: it.share_token || null };
    }).filter(x => x.zh || x.en);
  } catch {
    return [];
  }
}

/**
 * Upload a local PDF / CSV / XLSX / JSON / TXT / MD file to
 * POST /api/project/extract-doc-text via authFetch.
 */
export async function uploadSeedDocument(file) {
  if (!file) throw new Error('No file selected');
  const form = new FormData();
  form.append('file', file);
  const res = await authFetch('/api/project/extract-doc-text', {
    method: 'POST',
    body: form,
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    const err = new Error((body && body.error) || `Upload failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return {
    text: body.data.text || '',
    filename: body.data.filename || file.name,
    format: body.data.format || 'text',
    length: body.data.length || (body.data.text || '').length,
  };
}

/**
 * Extract real article / X tweet / Polymarket market data from a URL via
 * POST /api/project/extract-url.
 */
export async function extractUrlContent(url) {
  const cleanUrl = String(url || '').trim();
  if (!cleanUrl) throw new Error('URL is required');
  const res = await authFetch('/api/project/extract-url', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url: cleanUrl }),
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    const err = new Error((body && body.error) || `URL extraction failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  const data = body.data || {};
  const text = String(data.text || data.content || data.summary || '').trim();
  const title = String(data.title || cleanUrl).trim();
  const source = detectUrlSource(cleanUrl, data.source_type || data.source || data.kind || data.provider);
  return {
    url: data.url || cleanUrl,
    title,
    text,
    source,
    length: Number(data.length) || text.length,
    meta: data.meta || null,
  };
}

function smartClip(str, maxLen) {
  const s = String(str || '').replace(/\s+/g, ' ').trim();
  if (!maxLen || s.length <= maxLen) return s;
  let cut = s.slice(0, maxLen);
  if (/[A-Za-z0-9]/.test(cut[cut.length - 1] || '') && /[A-Za-z0-9]/.test(s[maxLen] || '')) {
    const sp = cut.lastIndexOf(' ');
    if (sp >= Math.floor(maxLen * 0.55)) cut = cut.slice(0, sp);
  }
  return cut.replace(/[ ,;:\-/]+$/, '');
}

const CN_SURNAME_EN = {
  '陈': 'Chen', '林': 'Lin', '周': 'Zhou', '张': 'Zhang', '王': 'Wang',
  '李': 'Li', '赵': 'Zhao', '黄': 'Huang', '吴': 'Wu', '徐': 'Xu',
  '孙': 'Sun', '胡': 'Hu', '朱': 'Zhu', '高': 'Gao', '何': 'He',
  '郭': 'Guo', '马': 'Ma', '罗': 'Luo', '梁': 'Liang', '宋': 'Song',
};
const CN_GIVEN_EN = {
  '阿杰': 'Ajie', '明轩': 'Mingxuan', '思雨': 'Siyu', '伟强': 'Weiqiang',
  '嘉禾': 'Jiahe', '宇航': 'Yuhang', '晓东': 'Xiaodong', '静怡': 'Jingyi',
  '浩然': 'Haoran', '子墨': 'Zimo', '志远': 'Zhiyuan', '欣妍': 'Xinyan',
  '俊杰': 'Junjie', '文博': 'Wenbo', '建国': 'Jianguo', '晓敏': 'Xiaomin',
  '明': 'Ming', '思': 'Si', '伟': 'Wei', '嘉': 'Jia', '宇': 'Yu',
  '晓': 'Xiao', '静': 'Jing', '浩': 'Hao', '子': 'Zi', '志': 'Zhi',
  '欣': 'Xin', '俊': 'Jun', '文': 'Wen', '建': 'Jian',
};
const CN_ROLE_EN = [
  ['负责人', 'Director'],
  ['策略总监', 'Strategy Lead'],
  ['风控分析师', 'Risk Analyst'],
  ['合规顾问', 'Compliance Advisor'],
  ['资深从业者', 'Veteran Operator'],
  ['一线老兵', 'Frontline Veteran'],
  ['新晋参与者', 'New Entrant'],
  ['独立观察员', 'Independent Observer'],
  ['交通局', 'Transit Regulator'],
  ['监管', 'Regulator'],
  ['协会', 'Industry Association'],
  ['出租车司机', 'Taxi Driver'],
  ['外卖骑手', 'Delivery Rider'],
  ['平台', 'Platform Operator'],
  ['观察员', 'Observer'],
];

export function localizeAgentName(rawName, isEn) {
  const s = String(rawName || '').trim();
  if (!isEn || !s || !/[\u4e00-\u9fff]/.test(s)) return s || (isEn ? 'Panelist' : '参与方');
  if (CN_GIVEN_EN[s]) return CN_GIVEN_EN[s];
  if (s.length >= 2 && CN_SURNAME_EN[s[0]]) {
    const rest = CN_GIVEN_EN[s.slice(1)] || '';
    return rest ? `${CN_SURNAME_EN[s[0]]} ${rest}` : CN_SURNAME_EN[s[0]];
  }
  return 'Panelist';
}

export function localizeAgentRole(rawRole, isEn) {
  const s = String(rawRole || '').trim();
  if (!s) return isEn ? 'Stakeholder' : '参与角色';
  if (!isEn || !/[\u4e00-\u9fff]/.test(s)) return s;
  for (const [zhKey, enVal] of CN_ROLE_EN) {
    if (s.includes(zhKey)) return enVal;
  }
  return 'Stakeholder';
}

export function cleanReplyTarget(rawName, isEn, fallbackName = '') {
  const s = String(rawName || '').trim().replace(/^@+/, '');
  if (!s || /^(?:agent[_\s-]?)?\d+$/i.test(s)) {
    return fallbackName ? localizeAgentName(fallbackName, isEn) : '';
  }
  return localizeAgentName(s, isEn);
}

/**
 * Call POST /api/workflow/analyze-topic and map into V2 Sandbox role cards.
 */
export async function analyzeV2Scenario(question, lang = 'zh') {
  const isEn = lang === 'en';
  const data = await analyzeTopic(question);
  const structure = Array.isArray(data.structure) ? data.structure : [];
  const axes = Array.isArray(data.axes) ? data.axes : [];
  const countries = Array.isArray(data.countries) ? data.countries : [];

  const inst = structure.slice(0, 6).map((item, i) => {
    if (typeof item === 'string') {
      return {
        name: smartClip(item, 48),
        w: isEn ? `Core #${i + 1}` : `核心 #${i + 1}`,
        d: isEn ? 'Core decision maker & market/policy actor' : '决策核心机构与政策/市场路径',
        p: isEn
          ? [['Tier', 'Core Actor'], ['Angle', data.angle || 'population'], ['Region', countries.join(', ') || 'Global']]
          : [['层级', '核心机构'], ['角度', data.angle || 'population'], ['地区', countries.join(', ') || 'Global']],
      };
    }
    const name = smartClip(item.name || item.title || `Institution ${i + 1}`, 48);
    const children = Array.isArray(item.children) ? item.children.filter(Boolean) : [];
    const desc = item.description || item.role
      || (children.length
        ? children.slice(0, 3).join(' · ')
        : (isEn ? 'Core decision maker & rule-setter' : '决策核心与规则制定方'));
    const w = item.weight || (children.length
      ? (isEn ? `${children.length} units` : `${children.length} 子单元`)
      : (isEn ? `Core #${i + 1}` : `核心 #${i + 1}`));
    const p = isEn
      ? [
          ['Type', item.kind || 'Core Institution'],
          ['Sub-units', children.length ? children.slice(0, 4).join(' / ') : 'Standalone entity'],
          ['Region', countries.join(', ') || 'Global'],
        ]
      : [
          ['类型', item.kind || '核心机构'],
          ['子单元', children.length ? children.slice(0, 4).join(' / ') : '独立实体'],
          ['锚定区域', countries.join(', ') || 'Global'],
        ];
    return { name, w, d: smartClip(desc, 140), p };
  });

  const cohorts = axes.slice(0, 6).map((ax, i) => {
    if (typeof ax === 'string') {
      const parts = ax.split(/[:：]/);
      const name = smartClip(parts[0] || ax, 48);
      const rest = (parts.slice(1).join(isEn ? ': ' : '：')
        || (isEn ? 'Directly & indirectly affected stakeholder cohort' : '受命题直接与二阶传导影响的群体')).trim();
      return {
        name,
        w: isEn ? `Group #${i + 1}` : `群体 #${i + 1}`,
        d: smartClip(rest, 140),
        p: isEn
          ? [['Axis', `#${i + 1}`], ['Profile', smartClip(rest, 60)], ['Mode', 'Autonomous multi-agent']]
          : [['轴线', `#${i + 1}`], ['样本代表', smartClip(rest, 60)], ['模拟方式', '多智能体独立决策']],
      };
    }
    const name = smartClip(ax.name || ax.title || `Cohort ${i + 1}`, 48);
    const desc = ax.description || (Array.isArray(ax.examples) ? ax.examples.join(' · ') : (isEn ? 'Affected observer cohort' : '受影响观察群体'));
    return {
      name,
      w: ax.weight || (isEn ? `Cohort #${i + 1}` : `群体 #${i + 1}`),
      d: smartClip(desc, 140),
      p: isEn
        ? [['Axis', `#${i + 1}`], ['Details', smartClip(desc, 60)], ['Status', 'Sampled']]
        : [['轴线', `#${i + 1}`], ['详情', smartClip(desc, 60)], ['状态', '已纳入抽样']],
    };
  });

  return {
    inst,
    cohorts,
    rawAnalysis: data,
  };
}

/**
 * Call POST /api/workflow/parse-nl to parse any natural-language prompt into
 * v22 scope + structured Mad-Libs slots.
 */
export async function parseNaturalQuestionApi(text, lang = 'zh') {
  const cleanText = String(text || '').trim();
  if (!cleanText) throw new Error('text is required');
  const res = await authFetch('/api/workflow/parse-nl', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      text: cleanText,
      lang: lang === 'en' ? 'en' : 'zh',
    }),
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    const err = new Error((body && body.error) || `parseNaturalQuestion failed (${res.status})`);
    err.status = res.status;
    if (body && body.code) err.code = body.code;
    throw err;
  }
  return body.data;
}

/**
 * Call POST /api/workflow/draft-blueprint to draft all 4 blocks of the v22
 * Simulation Blueprint tailored specifically to the user's question.
 */
export async function draftBlueprintApi({
  question,
  scope = 'personal',
  slots = null,
  lang = 'zh',
  docText = '',
} = {}) {
  const cleanQ = String(question || '').trim();
  if (!cleanQ) throw new Error('question is required');
  const payload = {
    question: cleanQ,
    scope: String(scope || 'personal').toLowerCase(),
    lang: lang === 'en' ? 'en' : 'zh',
  };
  if (slots && typeof slots === 'object') payload.slots = slots;
  if (docText && String(docText).trim()) {
    payload.doc_text = String(docText).trim().slice(0, 8000);
  }
  const res = await authFetch('/api/workflow/draft-blueprint', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    const err = new Error((body && body.error) || `draftBlueprint failed (${res.status})`);
    err.status = res.status;
    if (body && body.code) err.code = body.code;
    throw err;
  }
  return body.data;
}

function mapRunProgress(status) {
  if (!status) return { pct: 5, text: 'Initializing…' };
  const pct = typeof status.progress === 'number'
    ? Math.max(2, Math.min(99, Math.round(status.progress)))
    : 25;
  const stage = status.message || status.stage || status.current_node_id || 'Running multi-agent simulation…';
  return { pct, text: String(stage) };
}

/**
 * Call POST /api/workflow/plan directly with sim_kind: 'v2' (pure-Python V2 engine).
 */
async function planV2Workflow({
  question,
  scope = 'world',
  agentCount = 100,
  maxRounds = 6,
  timeHorizon = '12w',
  economicModels = ['io', 'cge'],
  slots = null,
  seedLabel = '',
  docText = '',
  topicAnalysis = null,
  videoRatio = '9:16',
  subLang = 'bi',
  eagerRun = true,
}) {
  const payload = {
    question,
    mode: 'sandbox',
    sim_kind: 'v2',
    scope,
    agent_count: agentCount,
    max_rounds: maxRounds,
    time_horizon: timeHorizon,
    economic_models: economicModels,
    video_ratio: videoRatio,
    sub_lang: subLang,
    eager_run: Boolean(eagerRun),
  };
  if (slots && typeof slots === 'object') payload.slots = slots;
  if (seedLabel && String(seedLabel).trim()) payload.seed_label = String(seedLabel).trim();
  if (docText && String(docText).trim()) payload.doc_text = String(docText).trim();
  if (topicAnalysis && typeof topicAnalysis === 'object') payload.topic_analysis = topicAnalysis;

  const res = await authFetch('/api/workflow/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let errMsg = `planWorkflow ${res.status}`;
    let errBody = null;
    try {
      errBody = await res.json();
      if (errBody && errBody.error) errMsg = errBody.error;
    } catch {}
    const err = new Error(errMsg);
    err.status = res.status;
    if (res.status === 429 && errBody && errBody.code === 'concurrent_run_blocked') {
      err.code = 'concurrent_run_blocked';
      err.activeRunId = errBody.active_run_id;
      err.activeProjectId = errBody.active_project_id;
    }
    throw err;
  }
  const body = await res.json();
  if (!body || !body.success) throw new Error((body && body.error) || 'planWorkflow failed');
  return body.data;
}

/**
 * Execute a real V2 simulation end-to-end:
 * planV2Workflow (sim_kind: 'v2') -> runWorkflow -> setActiveRun -> pollRun
 * -> optional publishToPlaza (with scope + remixed_from) -> loadProjectAsV2Case.
 */
export async function executeV2Simulation(
  {
    question,
    scope = 'world',
    timeHorizon = '12w',
    tier = 'std',
    agentCount = null,
    maxRounds = null,
    models = ['IO', 'CGE'],
    topicAnalysis = null,
    axes = null,
    customCohorts = null,
    blueprint = null,
    docText = '',
    publishPublic = true,
    category = 'world',
    slots = null,
    seed = '',
    videoRatio = '9:16',
    subLang = 'bi',
    remixedFrom = null,
  },
  callbacks = {},
) {
  const { onProgress, onRunStarted, signal } = callbacks;
  const tCfg = TIERS[tier] || TIERS.std;
  const resolvedAgents = Math.max(20, Math.min(500, Number(agentCount) || tCfg.agents));
  const resolvedRounds = Math.max(2, Math.min(12, Number(maxRounds) || tCfg.rounds));
  const economicModels = (Array.isArray(models) ? models : [])
    .map(m => String(m).toLowerCase())
    .filter(Boolean);

  let mergedTopicAnalysis = topicAnalysis ? { ...topicAnalysis } : null;
  if (Array.isArray(axes) && axes.length) {
    mergedTopicAnalysis = { ...(mergedTopicAnalysis || {}), axes };
  }
  if (Array.isArray(customCohorts) && customCohorts.length) {
    mergedTopicAnalysis = { ...(mergedTopicAnalysis || {}), custom_cohorts: customCohorts };
  }
  if (blueprint && typeof blueprint === 'object') {
    mergedTopicAnalysis = { ...(mergedTopicAnalysis || {}), blueprint };
  }

  onProgress && onProgress(4, 'Compiling V2 simulation workflow…', null);

  const dag = await planV2Workflow({
    question,
    scope,
    agentCount: resolvedAgents,
    maxRounds: resolvedRounds,
    timeHorizon,
    economicModels,
    slots,
    seedLabel: seed,
    docText,
    topicAnalysis: mergedTopicAnalysis,
    videoRatio,
    subLang,
    eagerRun: true,
  });

  onProgress && onProgress(10, `Plan ready (${(dag.nodes || []).length} stages), starting run…`, dag.run_id || null);

  const started = await runWorkflow(dag.workflow_id, {
    dag,
    runId: dag.run_id || null,
  });
  const runId = started.run_id;
  setActiveRun(runId, dag, tier, publishPublic);
  onRunStarted && onRunStarted(runId, dag);

  try {
    const finalStatus = await pollRun(
      runId,
      (st) => {
        const { pct, text } = mapRunProgress(st);
        onProgress && onProgress(pct, text, runId);
      },
      { intervalMs: 1800, signal },
    );

    clearActiveRun();
    const projectId = finalStatus.project_id;
    if (!projectId) {
      throw new Error('Simulation completed without a project_id');
    }

    onProgress && onProgress(98, 'Loading verdict & report…', runId);

    if (publishPublic) {
      try {
        await publishToPlaza(projectId, {
          is_public: true,
          category,
          scope,
          slots: slots || undefined,
          seed: seed || undefined,
          remixed_from: remixedFrom || undefined,
        });
      } catch (pubErr) {
        console.warn('[v2] publishToPlaza skipped:', pubErr);
      }
    }

    const caseObj = await loadProjectAsV2Case(projectId);
    if (slots && slots.event) caseObj.slots = { ...caseObj.slots, ...slots };
    if (seed) caseObj.seed = seed;
    if (scope) caseObj.scope = scope;
    return caseObj;
  } catch (err) {
    if (err.message !== 'aborted') {
      clearActiveRun();
    }
    throw err;
  }
}

export async function cancelV2Run(runId) {
  if (!runId) return null;
  return cancelWorkflowRun(runId);
}

/**
 * On mount/login, check getActiveRun() and re-attach seamlessly if still running.
 */
export async function reattachActiveV2Run(callbacks = {}) {
  if (!isLoggedIn()) return null;
  const saved = getActiveRun();
  if (!saved || !saved.runId) return null;
  const { runId } = saved;

  try {
    const res = await authFetch(`/api/workflow/run/${runId}/status`);
    if (!res.ok) {
      if (res.status === 404 || res.status === 403) clearActiveRun();
      return null;
    }
    const body = await res.json();
    if (!body || !body.success || !body.data) {
      clearActiveRun();
      return null;
    }
    const st = body.data;
    if (st.status === 'completed') {
      clearActiveRun();
      return { runId, status: 'completed', projectId: st.project_id || null };
    }
    if (st.status === 'failed' || st.status === 'cancelled' || st.status === 'interrupted') {
      clearActiveRun();
      return null;
    }

    const { onProgress, signal } = callbacks;
    const { pct, text } = mapRunProgress(st);
    onProgress && onProgress(pct, text, runId);

    const promise = pollRun(
      runId,
      (upd) => {
        const p = mapRunProgress(upd);
        onProgress && onProgress(p.pct, p.text, runId);
      },
      { intervalMs: 2000, signal },
    ).then(async (finalStatus) => {
      clearActiveRun();
      if (!finalStatus.project_id) throw new Error('Run completed without project_id');
      return loadProjectAsV2Case(finalStatus.project_id);
    }).catch((err) => {
      if (err.message !== 'aborted') clearActiveRun();
      throw err;
    });

    return { runId, status: st.status, promise, tier: saved.v2Tier, publishPublic: saved.publishPublic === true, pct, text };
  } catch {
    return null;
  }
}

function extractFallbackStat(md, report) {
  const hay = `${report?.abstract || ''} ${(md || '').slice(0, 1200)}`;
  const m = hay.match(/([+-]\s*\d+(?:\.\d+)?%|[+-]\$[\d,.]+[KMB]?|\d+(?:\.\d+)?%)/);
  if (m) return m[1].replace(/\s+/g, '');
  return 'DONE';
}

function stripHtml(html) {
  return String(html || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
}

/**
 * Normalize backend-generated `article` object (supporting both Truth Ledger
 * `{title, lead, sections, hook}` and v2_publication `{..., closing, sources}`).
 */
function normalizeArticle(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const rawSections = Array.isArray(raw.sections) ? raw.sections : [];
  const sections = rawSections
    .filter(s => s && typeof s === 'object')
    .map(s => {
      const bullets = Array.isArray(s.bullets)
        ? s.bullets.map(x => String(x || '').trim()).filter(Boolean)
        : [];
      return {
        ...s,
        heading: String(s.heading ?? s.h ?? s.title ?? '').trim(),
        body: String(s.body ?? s.b ?? s.text ?? '').trim(),
        ...(bullets.length ? { bullets } : {}),
      };
    })
    .filter(s => s.body || (s.bullets && s.bullets.length));
  const title = String(raw.title || '').trim();
  const lead = String(raw.lead || '').trim();
  const hook = String(raw.hook || '').trim();
  const closing = String(raw.closing || hook || '').trim();
  if (!title && !lead && !sections.length && !hook && !closing) return null;
  return {
    ...raw,
    title,
    lead,
    sections,
    hook: hook || closing,
    closing,
  };
}

/**
 * Normalize a single language branch (root v2_verdict, v2_verdict.zh, or v2_verdict.en)
 * into a clean localized view object.
 */
function normalizeVerdictBranch(src, fallback = {}, ctx = {}) {
  if (!src || typeof src !== 'object') return null;
  const pick = (k, alt) => (src[k] !== undefined && src[k] !== null ? src[k] : (alt !== undefined ? alt : fallback[k]));

  const title = pick('title') || ctx.title || '';
  const question = pick('question') || ctx.question || '';
  const stat = pick('stat') || src.headline_stat || fallback.stat || ctx.stat || 'DONE';
  const isNeg = typeof src.neg === 'boolean'
    ? src.neg
    : (src.tone === 'neg' || String(stat).trim().startsWith('-'));
  const tone = src.tone || (isNeg ? 'neg' : 'blue');
  const insight = src.insight || src.sub || src.verdict_sub || fallback.insight || ctx.insight || '';

  const rawBars = Array.isArray(src.bars) ? src.bars : (Array.isArray(fallback.bars) ? fallback.bars : []);
  const bars = rawBars.map(b => ({
    raw_num: b.raw_num,
    label: b.label || '',
    val: b.val || '',
    pct: typeof b.pct === 'number' ? b.pct : 55,
    tone: b.tone || (b.neg ? 'neg' : 'blue'),
  }));

  const rawInst = (Array.isArray(src.inst) && src.inst.length && src.inst)
    || (Array.isArray(src.insts) && src.insts.length && src.insts)
    || fallback.insts || [];
  const insts = rawInst.map(x => ({
    name: x.name || 'Institution',
    w: x.w || x.tag || (x.count ? `${x.count} agents` : 'Core'),
    d: x.d || x.detail || x.role || '',
    p: Array.isArray(x.p) ? x.p : [['Tag', x.tag || 'Institution'], ['Agents', String(x.count || '—')]],
  }));

  const rawCoh = (Array.isArray(src.cohorts) && src.cohorts.length && src.cohorts) || fallback.cohorts || [];
  const cohorts = rawCoh.map(x => ({
    name: x.name || 'Cohort',
    w: x.w || (x.count ? `${x.count} agents` : (x.tag || 'Cohort')),
    d: x.d || x.detail || '',
    p: Array.isArray(x.p) ? x.p : [['Tag', x.tag || 'Cohort'], ['Agents', String(x.count || '—')]],
  }));

  const rawQuotes = (Array.isArray(src.quotes) && src.quotes.length && src.quotes) || fallback.quotes || [];
  const quotes = rawQuotes.slice(0, 3).map(q => ({
    name: q.name || q.agent || 'Agent',
    role: q.role || q.cohort || 'Participant',
    stance: mapBackendStance(q.stance),
    text: q.text || q.quote || '',
    chips: Array.isArray(q.chips) && q.chips.length ? q.chips : ['What changes your mind?', 'Biggest risk?'],
    reply: q.reply || '',
  }));

  const rawDebate = (Array.isArray(src.debates) && src.debates.length && src.debates)
    || (Array.isArray(src.debate) && src.debate.length && src.debate)
    || fallback.debates || [];
  const debates = rawDebate.map((d, i) => ({
    key: d.key || d.id || null,
    n: d.n || d.agent || d.name || `Agent ${i + 1}`,
    r: typeof d.round === 'number' ? `R${d.round}` : (d.r || `R${i + 1}`),
    role: d.role || '',
    stance: mapBackendStance(d.stance),
    text: String(d.text || ''),
    ref: d.ref || (d.reply_to ? { name: d.reply_to, text: '' } : null),
  }));
  const sent = (Array.isArray(src.sent) && src.sent.length === 3) ? src.sent : fallback.sent;

  const rawScenes = (Array.isArray(src.scenes) && src.scenes.length && src.scenes) || fallback.scenes || [];
  const scenes = rawScenes.map(sc => ({
    t: sc.t || sc.title || title.slice(0, 48),
    s: sc.s || sc.sub || '',
    c: sc.c || sc.cap || '',
    dur: Number(sc.dur) || 10,
  }));

  const srcCopy = src.copy || {};
  const fbCopy = fallback.copy || {};
  const copy = {
    x: srcCopy.x || fbCopy.x || '',
    xhs: srcCopy.xhs || fbCopy.xhs || '',
    linkedin: srcCopy.linkedin || srcCopy.li || fbCopy.linkedin || fbCopy.li || '',
    script: srcCopy.script || fbCopy.script || '',
  };

  let replay = fallback.replay || [];
  if (src.replay) {
    if (Array.isArray(src.replay) && src.replay.length) {
      replay = src.replay.map((rd, idx) => ({
        r: rd.r || rd.label || `R${rd.round || idx + 1}`,
        v: rd.v || rd.value || '',
        metric_value: typeof rd.metric_value === 'number' ? rd.metric_value : (typeof rd.val_num === 'number' ? rd.val_num : undefined),
        d: rd.d || rd.summary || '',
        phase: rd.phase || undefined,
        quotes: Array.isArray(rd.quotes) ? rd.quotes : (Array.isArray(rd.events) ? rd.events.slice(0, 4).map(ev => ({
          name: ev.agent || ev.name || 'Agent',
          role: ev.role || '',
          text: ev.text || '',
        })) : undefined),
      }));
    } else if (typeof src.replay === 'object' && Array.isArray(src.replay.rounds) && src.replay.rounds.length) {
      replay = src.replay.rounds.map((rd, idx) => {
        const snt = rd.sentiment || {};
        const sup = Number(snt.support) || 0;
        const opp = Number(snt.oppose) || 0;
        const neu = Number(snt.neutral) || 0;
        const tot = sup + opp + neu;
        const netVal = rd.v || (tot > 0
          ? `${sup >= opp ? '+' : ''}${Math.round(((sup - opp) / tot) * 100)}%`
          : (idx === src.replay.rounds.length - 1 ? stat : `${Math.round(((idx + 1) / Math.max(1, src.replay.rounds.length)) * 100)}%`));
        return {
          r: rd.r || rd.label || `R${rd.round || idx + 1}`,
          v: netVal,
          metric_value: typeof rd.metric_value === 'number' ? rd.metric_value : (typeof rd.val_num === 'number' ? rd.val_num : undefined),
          d: rd.d || rd.summary || `Round ${rd.round || idx + 1}`,
          phase: rd.phase || undefined,
          quotes: Array.isArray(rd.events)
            ? rd.events.slice(0, 4).map(ev => ({ name: ev.agent || 'Agent', role: ev.role || '', text: ev.text || '' }))
            : undefined,
        };
      });
    }
  }

  const report6 = src.report6 || fallback.report6 || null;
  const report = (Array.isArray(src.report) && src.report.length ? src.report : fallback.report) || [];
  const compare = (src.compare && src.compare.left) ? src.compare : fallback.compare;
  const slots = (src.slots && src.slots.event) ? src.slots : fallback.slots;
  const seed = src.seed || src.seed_label || fallback.seed || '';
  const pub = publicationFields(src, fallback);
  const article = normalizeArticle(src.article);

  return {
    ...pub,
    article,
    title,
    ...(question ? { question } : {}),
    stat,
    tone,
    insight,
    bars,
    insts,
    cohorts,
    quotes,
    sent,
    debates,
    scenes,
    copy,
    replay,
    report,
    report6,
    compare,
    slots,
    seed,
  };
}

/**
 * Load GET /api/project/<projectId>/data and adapt into a complete V2 caseObj,
 * preserving bilingual zh/en trees, structured 6-section report6, econ_quant,
 * real persisted debate_likes, and persisted chat_messages.
 */
export async function loadProjectAsV2Case(projectId, shareTokenOverride = null) {
  if (!projectId) throw new Error('projectId is required');
  const rawPath = `/api/project/${encodeURIComponent(projectId)}/data`;
  const tok = (shareTokenOverride || '').trim() || getShareToken();
  const useShare = Boolean(tok) && (Boolean(shareTokenOverride) || isShareMode() || !isLoggedIn());
  const url = useShare ? resolveApiUrl(appendShareParam(rawPath, tok)) : rawPath;

  const res = useShare
    ? await fetch(url, { headers: { 'Accept-Language': 'en' } })
    : await authFetch(url);
  if (!res.ok) {
    const err = new Error(`Failed to load project (${res.status})`);
    err.status = res.status;
    throw err;
  }
  const body = await res.json();
  if (!body || !body.success || !body.data) {
    throw new Error((body && body.error) || 'Empty project data');
  }
  const bundle = body.data;
  const v2 = guardArchive(bundle.v2_verdict || {});
  const typed = v2.content_version >= 3 || Boolean(v2.historical_warning);
  const adaptedReport = adaptReportForFrontend(bundle);
  const rawMd = bundle.report_markdown || bundle.report?.markdown_content || '';
  const cfg = bundle.config || {};
  const posts = Array.isArray(bundle.simulation?.simulationPosts) ? bundle.simulation.simulationPosts : [];
  const categories = Array.isArray(bundle.agents?.agentCategories) ? bundle.agents.agentCategories : [];

  const title = v2.title || adaptedReport.title || bundle.requirement || `Simulation ${projectId}`;
  const stat = v2.stat || v2.headline_stat || (typed ? '—' : extractFallbackStat(rawMd, adaptedReport));
  const isNeg = typeof v2.neg === 'boolean'
    ? v2.neg
    : (v2.tone === 'neg' || String(stat).trim().startsWith('-'));
  const tone = v2.tone || (isNeg ? 'neg' : 'blue');
  const insight = v2.insight
    || v2.sub
    || v2.verdict_sub
    || stripHtml(adaptedReport.abstract).slice(0, 180)
    || bundle.requirement
    || title;

  const agentsCount = Number(v2.agents || cfg.agent_count || bundle.profileCount) || 100;
  const roundsCount = Number(v2.rounds || cfg.max_rounds) || 6;
  const scope = String(v2.scope || bundle.scope || cfg.scope || (v2.slots && v2.slots.pathB ? 'org' : 'world')).toLowerCase();

  // Bars
  let bars = Array.isArray(v2.bars) && v2.bars.length
    ? v2.bars.map(b => ({
        raw_num: b.raw_num,
        label: b.label || '',
        val: b.val || '',
        pct: typeof b.pct === 'number' ? b.pct : 55,
        tone: b.tone || (b.neg ? 'neg' : 'blue'),
      }))
    : [];
  if (!typed && !bars.length && Array.isArray(bundle.analytics?.industry?.datasets)) {
    const labels = bundle.analytics.industry.labels || [];
    const ds = bundle.analytics.industry.datasets[0]?.data || [];
    bars = labels.slice(0, 4).map((lbl, i) => {
      const val = Number(ds[i]) || 0;
      return {
        label: String(lbl),
        val: `${val >= 0 ? '+' : ''}${val.toFixed(1)}%`,
        pct: Math.max(15, Math.min(95, Math.round(Math.abs(val) * 2.5 + 20))),
        tone: val < 0 ? 'neg' : 'blue',
      };
    });
  }

  // Debates (prefer V2 native `v2.debates` over legacy `v2.debate`)
  const rawDebate = Array.isArray(v2.debates) && v2.debates.length
    ? v2.debates
    : (Array.isArray(v2.debate) && v2.debate.length ? v2.debate : null);
  let debates = [];
  if (rawDebate) {
    debates = rawDebate.map((d, i) => ({
      key: d.key || d.id || null,
      n: d.n || d.agent || d.name || `Agent ${i + 1}`,
      r: typeof d.round === 'number' ? `R${d.round}` : (d.r || `R${i + 1}`),
      role: d.role || '',
      stance: mapBackendStance(d.stance),
      text: String(d.text || ''),
      ref: d.ref || (d.reply_to ? { name: d.reply_to, text: '' } : null),
    }));
  } else if (posts.length) {
    debates = posts.slice(0, 16).map((p, i) => ({
      n: p.author || p.agent_name || p.name || `Agent ${i + 1}`,
      r: p.round ? `R${p.round}` : `R${(i % roundsCount) + 1}`,
      role: p.role || p.category || '',
      stance: mapBackendStance(p.sentiment || p.stance),
      text: String(p.content || p.text || '').slice(0, 280),
    }));
  }

  // Sentiment split [bull, neutral, bear]
  let sent = Array.isArray(v2.sent) && v2.sent.length === 3 ? v2.sent : null;
  if (!sent && debates.length) {
    let bull = 0;
    let neut = 0;
    let bear = 0;
    debates.forEach(d => {
      if (d.stance === 'bull') bull++;
      else if (d.stance === 'bear') bear++;
      else neut++;
    });
    const tot = bull + neut + bear || 1;
    const bPct = Math.round((bull / tot) * 100);
    const nPct = Math.round((neut / tot) * 100);
    sent = [bPct, nPct, Math.max(0, 100 - bPct - nPct)];
  }
  if (!sent && bundle.analytics?.sentiment) {
    const s = bundle.analytics.sentiment;
    const pos = Number(s.positive ?? s.bull ?? 38);
    const neu = Number(s.neutral ?? 24);
    const neg = Number(s.negative ?? s.bear ?? 38);
    const sum = pos + neu + neg || 100;
    const bPct = Math.round((pos / sum) * 100);
    const nPct = Math.round((neu / sum) * 100);
    sent = [bPct, nPct, Math.max(0, 100 - bPct - nPct)];
  }
  if (!sent && !typed) sent = [40, 24, 36];

  // Quotes
  let quotes = Array.isArray(v2.quotes) && v2.quotes.length
    ? v2.quotes.slice(0, 3).map(q => ({
        name: q.name || q.agent || 'Agent',
        role: q.role || q.cohort || 'Participant',
        stance: mapBackendStance(q.stance),
        text: q.text || q.quote || '',
        chips: Array.isArray(q.chips) && q.chips.length ? q.chips : ['What changes your mind?', 'Biggest risk?'],
        reply: q.reply || '',
      }))
    : [];
  if (!typed && !quotes.length && Array.isArray(adaptedReport.executiveSummaryCard?.quotes)) {
    quotes = adaptedReport.executiveSummaryCard.quotes.slice(0, 3).map(q => ({
      name: q.agent || q.name || 'Agent',
      role: q.role || q.cohort || 'Participant',
      text: q.quote || q.text || '',
      chips: ['What changes your mind?', 'Biggest risk?'],
      reply: '',
    }));
  }
  if (!quotes.length && posts.length) {
    quotes = posts.slice(0, 3).map((p, i) => ({
      name: p.author || p.agent_name || p.name || `Agent ${i + 1}`,
      role: p.role || p.category || p.type || 'Participant',
      text: `“${String(p.content || p.text || '').slice(0, 160)}”`,
      chips: ['What changes your mind?', 'Biggest risk?'],
      reply: '',
    }));
  }
  if (!typed && !debates.length) {
    debates = quotes.map((q, i) => ({ n: q.name, r: `R${i + 1}`, role: q.role, stance: q.stance || 'neutral', text: q.text }));
  }

  // Institutions & Cohorts
  const rawInst = Array.isArray(v2.inst) && v2.inst.length
    ? v2.inst
    : (Array.isArray(v2.insts) && v2.insts.length ? v2.insts : null);
  const insts = rawInst
    ? rawInst.map(x => ({
        name: x.name || 'Institution',
        w: x.w || x.tag || (x.count ? `${x.count} agents` : 'Core'),
        d: x.d || x.detail || x.role || 'Core institution in simulation',
        p: Array.isArray(x.p) ? x.p : [['Tag', x.tag || 'Institution'], ['Agents', String(x.count || '—')]],
      }))
    : categories.slice(0, 3).map(cat => ({
        name: cat.label || cat.id || 'Group',
        w: `${cat.count || (cat.agents || []).length} agents`,
        d: (cat.agents || []).slice(0, 3).map(a => a.name).join(' · ') || 'Core simulation entities',
        p: [['Category', cat.label || cat.id], ['Count', String(cat.count || 0)]],
      }));

  const rawCohorts = Array.isArray(v2.cohorts) && v2.cohorts.length ? v2.cohorts : null;
  const cohorts = rawCohorts
    ? rawCohorts.map(x => ({
        name: x.name || 'Cohort',
        w: x.w || (x.count ? `${x.count} agents` : (x.tag || 'Cohort')),
        d: x.d || x.detail || 'Simulated stakeholder group',
        p: Array.isArray(x.p) ? x.p : [['Tag', x.tag || 'Cohort'], ['Agents', String(x.count || '—')]],
      }))
    : (categories.length >= 3
        ? categories.slice(0, 3).map(cat => ({
            name: cat.label || cat.id || 'Cohort',
            w: `${cat.count || (cat.agents || []).length}`,
            d: (cat.agents || []).slice(0, 3).map(a => a.name).join(' · ') || 'Simulated stakeholder group',
            p: [['Category', cat.label || cat.id], ['Agents', String(cat.count || 0)]],
          }))
        : []);

  // Replay rounds & real agents
  let replay = [];
  let replayAgents = null;
  if (v2.replay) {
    if (Array.isArray(v2.replay)) {
      replay = v2.replay;
    } else if (typeof v2.replay === 'object') {
      const rRounds = Array.isArray(v2.replay.rounds) ? v2.replay.rounds : [];
      replay = rRounds.map((rd, idx) => {
        const snt = rd.sentiment || {};
        const sup = Number(snt.support) || 0;
        const opp = Number(snt.oppose) || 0;
        const neu = Number(snt.neutral) || 0;
        const tot = sup + opp + neu;
        const netVal = rd.v || (tot > 0
          ? `${sup >= opp ? '+' : ''}${Math.round(((sup - opp) / tot) * 100)}%`
          : (idx === rRounds.length - 1 ? stat : `${Math.round(((idx + 1) / Math.max(1, rRounds.length)) * 100)}%`));
        const evQuotes = Array.isArray(rd.events)
          ? rd.events.slice(0, 4).map(ev => ({
              name: ev.agent || 'Agent',
              role: ev.role || '',
              text: ev.text || '',
            }))
          : undefined;
        return {
          r: rd.r || rd.label || `R${rd.round || idx + 1}`,
          v: netVal,
          metric_value: typeof rd.metric_value === 'number' ? rd.metric_value : (typeof rd.val_num === 'number' ? rd.val_num : undefined),
          d: rd.d || rd.summary || `Round ${rd.round || idx + 1}`,
          phase: rd.phase || undefined,
          quotes: evQuotes,
        };
      });

      if (Array.isArray(v2.replay.agents) && v2.replay.agents.length) {
        const groupCounts = new Map();
        v2.replay.agents.forEach(ag => {
          const gKey = String(ag.group || 'Public');
          groupCounts.set(gKey, (groupCounts.get(gKey) || 0) + 1);
        });
        const topGroups = [...groupCounts.entries()].sort((a, b) => b[1] - a[1]).map(e => e[0]);
        const groupIndex = new Map();
        topGroups.forEach((gName, idx) => groupIndex.set(gName, idx % 3));
        replayAgents = v2.replay.agents.map(ag => ({
          name: ag.name || 'Agent',
          role: ag.role || '',
          group: typeof ag.group === 'number' ? ag.group : (groupIndex.get(String(ag.group || 'Public')) ?? 0),
          stance: mapBackendStance(ag.stance),
          quote: ag.quote || '',
        }));
      }
    }
  }
  if (!typed && !replay.length) {
    const timeline = Array.isArray(bundle.simulation?.metricsTimeline) ? bundle.simulation.metricsTimeline : [];
    if (timeline.length) {
      replay = timeline.slice(0, 10).map((pt, i) => ({
        r: `R${i + 1}`,
        v: pt.value != null ? String(pt.value) : (pt.label || `${Math.round(((i + 1) / timeline.length) * 100)}%`),
        d: pt.summary || pt.event || (posts[i]?.content ? String(posts[i].content).slice(0, 90) : `Round ${i + 1} simulation step.`),
      }));
    } else {
      const nR = Math.max(3, Math.min(10, roundsCount));
      for (let i = 0; i < nR; i++) {
        const p = posts[i];
        replay.push({
          r: `R${i + 1}`,
          v: i === nR - 1 ? stat : `${Math.round(((i + 1) / nR) * 100)}%`,
          d: p ? `${p.author || p.agent_name || 'Agent'}: ${String(p.content || p.text || '').slice(0, 90)}` : `Round ${i + 1} interaction wave.`,
        });
      }
    }
  }
  if (!replayAgents && categories.length) {
    const flat = [];
    categories.forEach((cat, gi) => {
      (cat.agents || []).forEach(ag => {
        flat.push({
          name: ag.name || ag.username || 'Agent',
          role: ag.role || cat.label || '',
          group: gi % 3,
          stance: mapBackendStance(ag.sentiment || ag.stance),
          quote: ag.bio || ag.summary || '',
        });
      });
    });
    if (flat.length) replayAgents = flat.slice(0, 200);
  }

  // Scenes for storyboard preview
  const scenes = Array.isArray(v2.scenes) && v2.scenes.length
    ? v2.scenes.map(sc => ({
        t: sc.t || sc.title || title.slice(0, 48),
        s: sc.s || sc.sub || '',
        c: sc.c || sc.cap || '',
        dur: Number(sc.dur) || 10,
      }))
    : [
        { t: title.slice(0, 42), s: `${agentsCount} agents · ${roundsCount} rounds simulated.`, c: insight.slice(0, 80), dur: 10 },
        { t: `Verdict: ${stat}`, s: bars[0] ? `${bars[0].label}: ${bars[0].val}` : insight.slice(0, 60), c: bars[1] ? `${bars[1].label}: ${bars[1].val}` : 'Key metrics shifted across cohorts.', dur: 12 },
        { t: quotes[0] ? quotes[0].text.slice(0, 56) : 'Sharpest Roundtable Clash', s: quotes[0] ? `${quotes[0].name} · ${quotes[0].role}` : 'Multi-agent divergence', c: quotes[1] ? quotes[1].text.slice(0, 72) : 'Opposing camps locked in equilibrium.', dur: 11 },
        { t: 'Explore or Remix this run', s: `Loka World · #${String(projectId).replace(/^proj_/i, '').slice(0, 8).toUpperCase()}`, c: 'Inspect the full report or tweak variables to rerun.', dur: 8 },
      ];
  const totalSec = scenes.reduce((acc, sc) => acc + (Number(sc.dur) || 10), 0) || Number(v2.sec) || 45;

  // Social copy
  const shareUrlHint = typeof window !== 'undefined' ? window.location.origin : 'https://world.loka.global';
  const copy = {
    x: (v2.copy && v2.copy.x) || `${title}\n\nHeadline verdict: ${stat}\n${insight}\n\nSimulated with ${agentsCount} agents across ${roundsCount} rounds on Loka World.\n${shareUrlHint}`,
    xhs: (v2.copy && v2.copy.xhs) || `${title}\n\n我们用 ${agentsCount} 位 AI 智能体跑了 ${roundsCount} 轮真实博弈模拟：\n核心裁决：${stat}\n${insight}`,
    linkedin: (v2.copy && (v2.copy.linkedin || v2.copy.li)) || `${title}\n\nKey takeaway (${stat}): ${insight}\n\nModeled via ${agentsCount}-agent simulation (${roundsCount} rounds) on Loka World.`,
    script: (v2.copy && v2.copy.script) || `${title} 我们用 ${agentsCount} 个智能体完整推演了 ${roundsCount} 轮。核心结论是 ${stat}：${insight}`,
  };

  // Report summary sections (fallback)
  const report = Array.isArray(v2.report) && v2.report.length >= 4
    ? v2.report
    : [
        { t: '1. Executive Summary', b: insight },
        { t: '2. Core Verdict', b: `${stat} — ${bars.map(b => `${b.label} (${b.val})`).join(', ')}` },
        { t: '3. Key Dynamics', b: adaptedReport.sections?.[0] ? stripHtml(adaptedReport.sections[0].body).slice(0, 240) : insight },
        { t: '4. Sensitivity & Risks', b: (adaptedReport.risks && adaptedReport.risks[0]) ? String(adaptedReport.risks[0].title || adaptedReport.risks[0]) : 'Adjust policy buffer below to inspect threshold sensitivity.' },
      ];

  const report6 = v2.report6 || bundle.report6 || null;
  const econQuant = v2.econ_quant || bundle.econ_quant || null;

  const shortId = String(v2.id || projectId).replace(/^proj_/i, '').slice(0, 8).toUpperCase();
  const compare = v2.compare && v2.compare.left
    ? v2.compare
    : {
        left: bars[0] ? `${bars[0].label} ${bars[0].val}` : stat,
        right: bars[1] ? `${bars[1].label} ${bars[1].val}` : `${agentsCount} Agents`,
        pct: sent ? Math.max(25, Math.min(82, Math.max(sent[2], sent[0]))) : null,
      };

  const slots = (v2.slots && v2.slots.event)
    ? v2.slots
    : {
        event: (bundle.requirement || title).slice(0, 42),
        target: cohorts[0]?.name || 'Affected Cohorts',
        metric: v2.metric?.requested_zh || v2.metric?.label_zh || bars[0]?.label || 'Headline Metric',
        horizon: cfg.time_horizon || '12w',
      };
  const seed = v2.seed || v2.seed_label || 'Real Loka World Simulation';

  // Build bilingual tree when backend supplies v2.zh and/or v2.en
  const rootPub = publicationFields(v2);
  const rootArticle = !v2.historical_warning
    ? normalizeArticle(v2.article || bundle.article)
    : null;
  const baseNormalized = {
    ...rootPub,
    article: rootArticle,
    title, stat, tone, insight, bars, insts, cohorts, quotes, sent, debates, scenes, copy, replay, report, report6, compare, slots, seed,
  };
  let bilingual = null;
  if ((v2.zh && typeof v2.zh === 'object') || (v2.en && typeof v2.en === 'object')) {
    bilingual = {
      zh: v2.zh ? normalizeVerdictBranch(v2.zh, baseNormalized) : baseNormalized,
      en: v2.en ? normalizeVerdictBranch(v2.en, baseNormalized) : baseNormalized,
    };
  }

  // Persisted debate likes & chat messages from backend
  const debateLikesMap = (bundle.debate_likes && typeof bundle.debate_likes === 'object')
    ? { ...bundle.debate_likes }
    : ((v2.debate_likes && typeof v2.debate_likes === 'object') ? { ...v2.debate_likes } : {});
  const chatMessages = Array.isArray(bundle.chat_messages) ? bundle.chat_messages : [];

  return {
    _isReal: true,
    projectId,
    shareToken: tok || bundle.share_token || null,
    id: shortId,
    plaza: plazaMeta(v2, cfg),
    ...rootPub,
    article: rootArticle,
    scope,
    cats: Array.isArray(v2.cats) && v2.cats.length ? v2.cats : mapBackendCategoryToV2Cats(v2.cat || bundle.category, scope),
    stat,
    tone,
    duration: v2.duration || formatDurationSec(totalSec),
    sec: totalSec,
    title,
    question: String(v2.question || bundle.scenario || cfg.requirement || '').trim(),
    insight,
    slots,
    seed,
    author: v2.author || bundle.author || '@loka_user',
    remixes: Number(v2.remixes ?? bundle.remixes) || 0,
    views: String(v2.views ?? bundle.views ?? '1'),
    likes: Number(v2.likes ?? bundle.likes) || 0,
    videoReady: Boolean(bundle.video_ready || v2.video_ready),
    crowd: [['L', '#2563eb'], ['W', '#d97757']],
    compare,
    due: v2.due || '',
    agents: agentsCount,
    rounds: roundsCount,
    bars,
    insts,
    cohorts,
    scenes,
    copy,
    quotes,
    sent,
    debates,
    report,
    report6,
    econQuant,
    bilingual,
    replay,
    replayAgents,
    debateLikesMap,
    chatMessages,
    rawMarkdown: rawMd,
    rawReport: adaptedReport,
    rawBundle: bundle,
    published: Boolean(bundle.is_public || bundle.published || v2.published),
  };
}

/**
 * Persist or fetch debate message likes via POST /api/project/<id>/debate-like.
 */
export async function toggleProjectDebateLike(projectId, key, delta = 1, shareToken = null) {
  if (!projectId || !key) return null;
  const rawPath = `/api/project/${encodeURIComponent(projectId)}/debate-like`;
  const tok = (shareToken || '').trim() || getShareToken();
  const useShare = Boolean(tok) && !isLoggedIn();
  const url = useShare ? resolveApiUrl(appendShareParam(rawPath, tok)) : rawPath;
  const init = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ key, delta }),
  };
  const res = isLoggedIn() ? await authFetch(rawPath, init) : await fetch(resolveApiUrl(url), init);
  if (!res.ok) return null;
  const body = await res.json().catch(() => null);
  return body && body.success ? body.data : null;
}

/**
 * Fetch persisted project Q&A chat history: GET /api/project/<id>/chat.
 */
export async function fetchProjectChat(projectId, shareToken = null) {
  if (!projectId) return [];
  const rawPath = `/api/project/${encodeURIComponent(projectId)}/chat`;
  const tok = (shareToken || '').trim() || getShareToken();
  const useShare = Boolean(tok) && (Boolean(shareToken) || isShareMode() || !isLoggedIn());
  const url = useShare ? resolveApiUrl(appendShareParam(rawPath, tok)) : rawPath;
  try {
    const res = useShare ? await fetch(url) : await authFetch(url);
    if (!res.ok) return [];
    const body = await res.json();
    const msgs = body && body.success && body.data ? body.data.messages : [];
    return Array.isArray(msgs) ? msgs : [];
  } catch {
    return [];
  }
}

/**
 * Save a Q&A turn to POST /api/project/<id>/chat so it persists across reloads.
 */
export async function saveProjectChat(projectId, { question, answer, target = '', kind = 'roundtable' }) {
  if (!projectId || !question || !answer || !isLoggedIn()) return null;
  try {
    const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, answer, target, kind }),
    });
    if (!res.ok) return null;
    const body = await res.json().catch(() => null);
    return body && body.success ? body.data : null;
  } catch {
    return null;
  }
}

/**
 * Stream a grounded LLM follow-up answer from a specific agent persona or
 * the roundtable panel via POST /api/chat/stream.
 */
export async function streamAgentFollowUp(caseObj, { agentName, agentRole, question, history = [] }, onText) {
  const reportTitle = caseObj?.title || 'Loka World Simulation';
  const fallbackContext = [
    `Scenario: ${reportTitle}`,
    `Headline verdict: ${caseObj?.stat || ''} — ${caseObj?.insight || ''}`,
    ...(caseObj?.bars || []).map(b => `- ${b.label}: ${b.val}`),
    ...(caseObj?.report || []).map(r => `## ${r.t}\n${r.b}`),
    ...(caseObj?.quotes || []).map(q => `${q.name} (${q.role}): ${q.text}`),
  ].join('\n');

  const reportMarkdown = caseObj?.report_markdown || caseObj?.rawMarkdown || fallbackContext;

  const isPanel = !agentName || agentName === 'Roundtable';
  const isZhQuestion = /[\u4e00-\u9fff]/.test(String(question || ''));
  let system;
  if (isZhQuestion) {
    system = isPanel
      ? `你是 Loka World 推演「${reportTitle}」的圆桌主持人。请严格基于本次推演报告与角色博弈事实，综合各方核心分歧给出 2–4 句精炼、直击要害的回答。必须全程严格使用简体中文作答，禁止输出英文段落。`
      : `你正在 Loka World 推演「${reportTitle}」中扮演「${agentName}」（${agentRole || '推演参与方'}）。请用第一人称、贴合自身利益立场与本次推演数据，给出 2–4 句犀利具体的回应。必须全程严格使用简体中文作答，禁止输出英文段落。`;
  } else {
    system = isPanel
      ? `You are moderating the multi-agent roundtable for "${reportTitle}". Answer concisely (2-4 crisp sentences) by synthesizing the key opposing stakeholder perspectives grounded strictly in the simulation report. You MUST reply in English.`
      : `You are role-playing as "${agentName}" (${agentRole || 'Simulation Participant'}) inside the Loka World simulation "${reportTitle}". Speak in first person, stay true to your stakeholder incentives and the simulation's findings, and keep your answer sharp and concrete (2-4 sentences). You MUST reply in English.`;
  }

  if (isConditional(caseObj?.metric)) {
    const view = metricView(caseObj, isZhQuestion ? 'zh' : 'en');
    system += isZhQuestion
      ? ` 原问题指标为「${view.requested}」，只测算了「${view.label}」的条件情景（${view.value}）。保留区间及单位，不能把它解释为原问题的数值。 ${view.reason}`
      : ` The question asked for ${view.requested}. The conditional scenario measures ${view.label} (${view.value}) only. Preserve the range and unit and never substitute this output for the original measure. ${view.reason}`;
  }
  const payload = buildReportChatPayload({
    history,
    userText: question,
    reportTitle,
    reportMarkdown,
    system,
  });

  const finalText = await streamReportChat(payload, onText);
  history.push({ role: 'assistant', content: finalText });
  return finalText;
}

/**
 * Check real explainer video status: GET /api/project/<id>/report/video/status
 */
export async function getVideoStatus(projectId, shareToken = null) {
  if (!projectId) return null;
  const rawPath = `/api/project/${encodeURIComponent(projectId)}/report/video/status`;
  const tok = (shareToken || '').trim() || getShareToken();
  const useShare = Boolean(tok) && (Boolean(shareToken) || isShareMode() || !isLoggedIn());
  const url = useShare ? resolveApiUrl(appendShareParam(rawPath, tok)) : rawPath;
  const res = useShare ? await fetch(url) : await authFetch(url);
  if (!res.ok) return null;
  const body = await res.json();
  return body && body.success ? body.data : null;
}

/**
 * Trigger real explainer MP4 generation with aspect ratio, subtitle language,
 * and selected bonus quotes:
 * Step 1: POST /api/project/<id>/report/video/script
 * Step 2: POST /api/project/<id>/report/video
 */
export async function triggerVideoGeneration(
  projectId,
  { aspect = '9:16', subLang = 'bi', voice = 'male_calm', bonusQuotes = [], force = false } = {},
) {
  if (!projectId) throw new Error('projectId is required');
  const scriptPayload = {
    aspect,
    sub_lang: subLang,
    voice,
    bonus_quotes: Array.isArray(bonusQuotes) ? bonusQuotes : [],
    force: Boolean(force),
  };
  const scriptRes = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video/script`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(scriptPayload),
  });
  let scriptBody = null;
  try { scriptBody = await scriptRes.json(); } catch {}
  if (!scriptRes.ok || !(scriptBody && scriptBody.success)) {
    throw new Error((scriptBody && scriptBody.error) || `Video script failed (${scriptRes.status})`);
  }

  const startPayload = {
    storyboard: scriptBody.data || undefined,
    aspect,
    sub_lang: subLang,
    voice,
    bonus_quotes: Array.isArray(bonusQuotes) ? bonusQuotes : [],
    force: Boolean(force),
  };
  const startRes = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report/video`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(startPayload),
  });
  let startBody = null;
  try { startBody = await startRes.json(); } catch {}
  if (!startRes.ok || !(startBody && startBody.success)) {
    throw new Error((startBody && startBody.error) || `Video render failed (${startRes.status})`);
  }
  return startBody.data;
}

/**
 * Build URL for streaming or downloading /api/project/<id>/report.mp4.
 */
export function getVideoStreamUrl(projectId, shareToken = null, { download = false } = {}) {
  let url = resolveApiUrl(`/api/project/${encodeURIComponent(projectId)}/report.mp4`);
  const tok = (shareToken || '').trim() || getShareToken();
  if (tok) {
    url = appendShareParam(url, tok);
  }
  if (download) {
    url += (url.includes('?') ? '&' : '?') + 'download=1';
  }
  return url;
}

/**
 * Fetch authenticated MP4 blob URL.
 */
export async function fetchAuthorizedVideoBlobUrl(projectId, shareToken = null) {
  const tok = (shareToken || '').trim() || getShareToken();
  if (tok) {
    return getVideoStreamUrl(projectId, tok);
  }
  const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/report.mp4`);
  if (!res.ok) throw new Error(`MP4 fetch ${res.status}`);
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

/**
 * Download one of Ellie's 3 editorial social cards rendered by the backend
 * Playwright renderer:
 *   GET /api/project/<id>/social-card/<cardType>.png?lang=<lang>&download=1
 * Throws on non-OK (e.g. 503 if server renderer unavailable) so the caller can
 * seamlessly fall back to client-side Canvas rendering.
 */
export async function downloadSocialCard(
  projectId,
  cardType,
  { lang = 'zh', shareToken = null, filename = '' } = {},
) {
  const VALID_CARDS = new Set(['x_summary', 'x_twodoors', 'xhs_cover']);
  if (!projectId) throw new Error('projectId is required');
  if (!VALID_CARDS.has(cardType)) throw new Error(`Unsupported cardType: ${cardType}`);

  const cleanLang = lang === 'en' ? 'en' : 'zh';
  const rawPath = `/api/project/${encodeURIComponent(projectId)}/social-card/${encodeURIComponent(cardType)}.png?lang=${encodeURIComponent(cleanLang)}&download=1`;
  const tok = (shareToken || '').trim() || getShareToken();
  const useShare = Boolean(tok) && (Boolean(shareToken) || isShareMode() || !isLoggedIn());
  const url = useShare
    ? resolveApiUrl(appendShareParam(rawPath, tok))
    : (isLoggedIn() ? rawPath : resolveApiUrl(rawPath));

  const res = (useShare || !isLoggedIn())
    ? await fetch(url, { headers: { Accept: 'image/png,image/*;q=0.8' } })
    : await authFetch(url, { headers: { Accept: 'image/png,image/*;q=0.8' } });

  if (!res.ok) {
    const err = new Error(`Social card download failed (${res.status})`);
    err.status = res.status;
    throw err;
  }

  const ct = (res.headers.get('content-type') || '').toLowerCase();
  if (ct && !ct.includes('image/')) {
    const err = new Error(`Unexpected social card response type: ${ct}`);
    err.status = 502;
    throw err;
  }

  const blob = await res.blob();
  if (!blob || blob.size === 0) {
    const err = new Error('Empty social card PNG');
    err.status = 502;
    throw err;
  }

  const outName = filename || `loka-${String(projectId).replace(/^proj_/i, '').slice(0, 8)}-${cardType}.png`;
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = objUrl;
  a.download = outName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
  return outName;
}

/**
 * Download real backend PDF (/api/project/<id>/report.pdf).
 */
export async function downloadReportPdf(projectId, shareToken = null, filename = 'loka-report.pdf', lang = 'zh') {
  const rawPath = `/api/project/${encodeURIComponent(projectId)}/report.pdf?lang=${lang === 'en' ? 'en' : 'zh'}`;
  const tok = (shareToken || '').trim() || getShareToken();
  const useShare = Boolean(tok) && (Boolean(shareToken) || isShareMode() || !isLoggedIn());
  const url = useShare ? resolveApiUrl(appendShareParam(rawPath, tok)) : rawPath;
  const res = useShare ? await fetch(url) : await authFetch(url);
  if (!res.ok) throw new Error(`PDF download failed (${res.status})`);
  const blob = await res.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
}

/**
 * Mint a read-only share link via POST /api/project/<id>/share.
 */
export async function mintShareLink(projectId) {
  const res = await authFetch(`/api/project/${encodeURIComponent(projectId)}/share`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    throw new Error((body && body.error) || `Share link failed (${res.status})`);
  }
  return body.data;
}

/**
 * Publish a completed run to the public Plaza: POST /api/plaza/<id>/publish.
 */
export async function publishToPlaza(projectId, payload = {}) {
  const bodyPayload = {
    is_public: payload.is_public !== undefined ? Boolean(payload.is_public) : true,
    category: mapV2CatToBackend(payload.category, payload.scope),
  };
  if (payload.scope) {
    bodyPayload.scope = String(payload.scope).toLowerCase();
  }
  if (payload.slots && typeof payload.slots === 'object') {
    bodyPayload.slots = payload.slots;
  }
  if (payload.seed && String(payload.seed).trim()) {
    bodyPayload.seed = String(payload.seed).trim();
  }
  if (payload.remixed_from) {
    bodyPayload.remixed_from = payload.remixed_from;
  }
  const res = await authFetch(`/api/plaza/${encodeURIComponent(projectId)}/publish`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(bodyPayload),
  });
  let body = null;
  try { body = await res.json(); } catch {}
  if (!res.ok || !(body && body.success)) {
    throw new Error((body && body.error) || `Publish failed (${res.status})`);
  }
  return body.data;
}

/**
 * Toggle like on a public Plaza run: POST /api/plaza/<id>/like.
 */
export async function togglePlazaLike(projectId, delta = 1) {
  const path = `/api/plaza/${encodeURIComponent(projectId)}/like`;
  const init = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ delta }),
  };
  const res = isLoggedIn()
    ? await authFetch(path, init)
    : await fetch(resolveApiUrl(path), init);
  if (!res.ok) return null;
  const body = await res.json().catch(() => null);
  return body && body.success ? body.data : null;
}
