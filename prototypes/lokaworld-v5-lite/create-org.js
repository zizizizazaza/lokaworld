// 建一个组织 — the 准备阶段 of the civilisation-simulation flow, as a front-end
// demo: 选模板 / 写一段话(≈25 s) → 草稿 → 校验(报错到具体哪一行) → 人工审核 →
// 发布 + 指纹. Data and rules live in ontology.js (mock, API-shaped).

import { TEMPLATES, fromTemplate, fromText, validate, reviewItems, fingerprint, myOrgs, savePublished } from './ontology.js';

const SAMPLE = '我们是一家全球宏观基金。研究员每天看数据、写判断，基金经理根据判断决定下多少注，风控盯着波动和回撤，管钱的负责投资人的申购和赎回，流程官最后把这一期的判断封存。下注和砍仓不能是同一个人，研究员也不能自己封存自己的判断。';
const JOB_MS = 25300;
const STAGES = ['读取你写的这段话', '找出里面的角色', '正在归类概念', '拆出每个岗位能做的事', '推断要写死的规矩', '生成草稿'];
const STEP_NAMES = ['起草', '校验', '人工审核', '发布'];

const state = {
  view: 'start',          // start | job | result | draft | review | published
  text: SAMPLE,
  draft: null,
  validation: null,
  job: null,              // { started, speed, timer }
  checked: {},
  reviewer: '我',
  published: null,
};

// --- tiny DOM helper -----------------------------------------------------------------
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) el.append(k.nodeType ? k : document.createTextNode(String(k)));
  return el;
}

const view = document.getElementById('view');
const dock = document.getElementById('dock');
const go = (v) => { state.view = v; render(); window.scrollTo({ top: 0, behavior: 'smooth' }); };
const btn = (cls, label, onclick, extra = {}) => h('button', { type: 'button', class: 'btn ' + cls, onclick, ...extra }, label);

function renderSteps() {
  const cur = { start: 0, job: 0, result: 0, draft: 1, review: 2, published: 3 }[state.view];
  document.getElementById('steps').replaceChildren(...STEP_NAMES.map((n, i) =>
    h('li', { class: i === cur ? 'on' : i < cur ? 'done' : '', 'aria-current': i === cur ? 'step' : null }, h('b', {}, i < cur ? '✓' : i + 1), n)));
}

// phone only: the next step docked to the bottom edge (desktop has it in the side rail)
function setDock(...kids) {
  const on = kids.length > 0;
  dock.hidden = !on;
  document.body.classList.toggle('has-dock', on);
  dock.replaceChildren(...kids);
}

function render() {
  renderSteps();
  // the intro paragraph only matters on the first screen
  document.getElementById('head').classList.toggle('compact', !['start', 'job'].includes(state.view));
  setDock();
  const fn = { start: viewStart, job: viewJob, result: viewResult, draft: viewDraft, review: viewReview, published: viewPublished }[state.view];
  view.replaceChildren(fn());
}

// --- 起草: two ways in ---------------------------------------------------------------------
function viewStart() {
  const count = h('span', { class: 'muted' }, state.text.replace(/\s/g, '').length + ' 字');
  const textArea = h('textarea', { id: 'org-text', 'aria-labelledby': 'way-b', oninput: (e) => { state.text = e.target.value; count.textContent = e.target.value.replace(/\s/g, '').length + ' 字'; } }, state.text);
  const mine = myOrgs();
  return h('div', { class: 'stack' },
    h('div', { class: 'ways' },
      h('section', { class: 'card', 'aria-labelledby': 'way-a' },
        h('div', { class: 'way-head' }, h('span', { class: 'way-tag', 'aria-hidden': 'true' }, 'A'), h('h2', { class: 'h2', id: 'way-a' }, '选一个模板')),
        h('p', { class: 'sub' }, '常见的组织都有现成的规矩，点一下就生成草稿，之后还能改。'),
        h('div', { class: 'tpls' }, TEMPLATES.map((t) => h('button', {
          type: 'button', class: 'tpl',
          onclick: () => { state.draft = fromTemplate(t.id); state.draft.source = 'template'; state.validation = null; go('draft'); },
        }, h('strong', {}, t.name), h('small', {}, t.desc),
          h('span', { class: 'pos' }, Object.values(t.body.positions).map((p) => h('em', {}, p.label))))))),
      h('section', { class: 'card', 'aria-labelledby': 'way-b' },
        h('div', { class: 'way-head' }, h('span', { class: 'way-tag', 'aria-hidden': 'true' }, 'B'), h('h2', { class: 'h2', id: 'way-b' }, '写一段话，让 AI 起草')),
        h('p', { class: 'sub' }, '说说你们是什么组织、谁负责什么、哪些事必须拦着。下面是一段示例，可以直接改。'),
        textArea,
        h('div', { class: 'row way-foot' }, count, btn('btn-y', '生成草稿 · 约 25 秒', startJob)))),
    mine.length ? h('section', { class: 'card', 'aria-labelledby': 'mine-title' },
      h('h2', { class: 'h2', id: 'mine-title', style: 'margin-bottom:14px' }, `我建的组织 · ${mine.length}`),
      h('ul', { class: 'mine' }, mine.map((o) => h('li', {},
        h('strong', {}, o.name),
        h('span', { class: 'muted' }, `${o.positions} 个岗位 · ${o.checks} 条规矩 · ${new Date(o.published_at).toLocaleDateString('zh-CN')}`),
        h('code', {}, '指纹 ' + o.fingerprint),
        h('a', { class: 'mine-go', href: 'map.html', onclick: () => { try { localStorage.setItem('loka.lite.activeOrg.v1', o.ontology_id); } catch (e) { /* ignore */ } } }, '让它去地图推演 →'))))) : null);
}

// --- the ~25 s job (mocks POST /ontology/from-text + GET /jobs/{id}) -------------------------------
function startJob() {
  const text = (state.text || '').trim();
  if (text.replace(/\s/g, '').length < 10) { alert('多写几句吧：至少说说有哪些人、各管什么。'); return; }
  state.job = { started: performance.now(), speed: 1, elapsed: 0, last: performance.now() };
  go('job');
  const tick = () => {
    if (state.view !== 'job') return;
    const now = performance.now();
    state.job.elapsed += (now - state.job.last) * state.job.speed;
    state.job.last = now;
    if (state.job.elapsed >= JOB_MS) {
      state.draft = fromText(text);
      state.validation = null;
      go('result');
      return;
    }
    updateJob();
    state.job.timer = requestAnimationFrame(tick);
  };
  state.job.timer = requestAnimationFrame(tick);
}

function viewJob() {
  return h('section', { class: 'card job', 'aria-labelledby': 'job-title' },
    h('div', { class: 'big', id: 'job-secs' }, '0.0 秒'),
    h('div', { class: 'bar', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': 'AI 起草进度', id: 'job-bar' }, h('i', { style: 'width:0%' })),
    h('div', { class: 'stage', id: 'job-title' }, STAGES[0] + '…'),
    h('ul', { class: 'stage-list', id: 'job-stages' }, STAGES.map((s) => h('li', {}, s))),
    h('div', { class: 'actions', style: 'justify-content:center' },
      btn('btn-g btn-sm', '演示加速 ×6', () => { state.job.speed = state.job.speed === 1 ? 6 : 1; updateJob(); }, { id: 'job-speed' }),
      btn('btn-g btn-sm', '取消', () => go('start'))));
}

function updateJob() {
  const p = Math.min(1, state.job.elapsed / JOB_MS);
  const si = Math.min(STAGES.length - 1, Math.floor(p * STAGES.length));
  const secs = document.getElementById('job-secs');
  if (!secs) return;
  secs.textContent = (state.job.elapsed / 1000).toFixed(1) + ' 秒';
  document.querySelector('#job-bar i').style.width = (p * 100).toFixed(1) + '%';
  document.getElementById('job-bar').setAttribute('aria-valuenow', String(Math.round(p * 100)));
  document.getElementById('job-title').textContent = STAGES[si] + '…';
  document.querySelectorAll('#job-stages li').forEach((li, i) => { li.className = i < si ? 'done' : i === si ? 'now' : ''; });
  document.getElementById('job-speed').textContent = state.job.speed === 1 ? '演示加速 ×6' : '恢复正常速度';
}

// --- "25 秒出了什么" ----------------------------------------------------------------------------
function viewResult() {
  const s = state.draft.stats;
  const fact = (k, v, unit, hot) => h('div', { class: hot ? 'hot' : null }, h('dt', {}, k), h('dd', {}, v, h('small', {}, unit)));
  return h('section', { class: 'card result', 'aria-labelledby': 'res-title' },
    h('h2', { class: 'h2', id: 'res-title' }, `草稿好了：一个「${state.draft.name}」`),
    h('dl', { class: 'facts' },
      fact('读了', s.input_words, '字'),
      fact('用了', s.elapsed_seconds, '秒'),
      fact('岗位', s.positions, '个'),
      fact('动作', s.actions, '个'),
      fact('要你确认', s.review_items, '条', true)),
    h('p', { class: 'sub' }, 'AI 起草了岗位、谁能做什么和要写死的规矩，但不一定对。下一步先校验，有问题会直接告诉你错在哪一行。'),
    h('div', { class: 'actions' },
      btn('btn-y', '查看草稿 →', () => go('draft')),
      btn('btn-g', '重新写', () => go('start'))));
}

// --- 草稿 + 校验 ------------------------------------------------------------------------------
const posLabel = (b, id) => (b.positions[id] ? b.positions[id].label : id);
const actLabel = (b, id) => (b.actions[id] ? b.actions[id].label : id);
const invalidate = () => { state.validation = null; render(); };
const maxRank = (b) => Math.max(3, ...Object.values(b.positions).map((p) => p.rank || 0));
const toReview = () => { state.checked = {}; go('review'); };

function validationStatus(v) {
  if (!v) return { cls: 'idle', text: '改完点「校验」' };
  if (!v.ok) return { cls: 'bad', text: `${v.errors.length} 个错误要改${v.warnings.length ? ` · ${v.warnings.length} 条提醒` : ''}` };
  return { cls: 'ok', text: `校验通过${v.warnings.length ? ` · ${v.warnings.length} 条提醒` : ''}` };
}

function viewDraft() {
  const d = state.draft;
  const b = d.body;
  const v = state.validation;
  const top = maxRank(b);

  const positions = h('div', { class: 'positions' }, Object.entries(b.positions).map(([id, p]) =>
    h('div', { class: 'position', 'data-path': `positions.${id}` },
      h('b', {}, p.label),
      h('span', { class: 'rank', title: `级别 ${p.rank}`, 'aria-label': `级别 ${p.rank}` }, Array.from({ length: top }, (_, i) => h('i', { class: i < p.rank ? 'on' : '' }))))));

  const actRows = Object.entries(b.actions).map(([id, a]) => h('tr', { 'data-path': `actions.${id}` },
    h('td', { class: 'act' }, h('strong', {}, a.label)),
    h('td', { class: 'who' }, h('div', { class: 'chips', role: 'group', 'aria-label': `谁能做「${a.label}」` }, Object.entries(b.positions).map(([pid, p]) => {
      const on = a.executable_by.includes(pid);
      return h('button', {
        type: 'button', class: 'chip' + (on ? ' on' : ''), 'aria-pressed': String(on),
        onclick: () => { a.executable_by = on ? a.executable_by.filter((x) => x !== pid) : [...a.executable_by, pid]; invalidate(); },
      }, p.label);
    }))),
    h('td', {}, h('div', { class: 'chips' },
      a.irreversible ? h('span', { class: 'badge irr' }, '不可撤销') : null,
      h('span', { class: 'badge del' }, a.delegable ? '可委托' : '不可委托')))));

  const seps = h('ul', { class: 'seps' }, b.separations.map(([x, y], i) =>
    h('li', { 'data-path': `separations[${i}]` },
      h('span', { class: 'pill' }, actLabel(b, x)), h('span', { class: 'neq', 'aria-label': '和' }, '≠'), h('span', { class: 'pill' }, actLabel(b, y)),
      h('span', { class: 'muted' }, '不能由同一个人做'))));

  const checks = h('div', { class: 'checks' }, Object.entries(b.checks).map(([id, c]) => {
    const on = c.enabled !== false;
    return h('div', { class: 'check' + (on ? '' : ' off'), 'data-path': `checks.${id}` },
      h('span', { class: 'msg' }, c.message),
      h('button', { type: 'button', class: 'toggle' + (on ? '' : ' off'), 'aria-pressed': String(on), 'aria-label': `${c.message}：${on ? '开着' : '关着'}`, onclick: () => { c.enabled = !on; invalidate(); } }, on ? '开着' : '关着'),
      h('div', { class: 'meta' },
        h('span', {}, `管「${actLabel(b, c.on)}」`),
        h('span', {}, '条件 ', h('code', {}, c.when)),
        h('span', {}, '一到就拦下')));
  }));

  const st = validationStatus(v);
  const issues = v ? [...v.errors.map((e) => ['e', e]), ...v.warnings.map((w) => ['w', w])] : [];
  const canSubmit = v && v.ok;
  const validateBtn = (cls) => btn(cls, v ? '重新校验' : '校验', runValidate);
  const submitBtn = () => btn('btn-y', '提交人工审核 →', toReview);

  const rail = h('aside', { class: 'rail', 'aria-label': '草稿状态' },
    h('div', { class: 'card' },
      h('label', { class: 'field' }, h('span', {}, '组织名称'),
        h('input', { class: 'text', value: d.name, oninput: (e) => { d.name = e.target.value; } })),
      h('div', { class: 'meta-line' },
        h('span', { class: 'tag' }, `草稿 ${d.version}`),
        d.source === 'text' ? h('span', { class: 'tag ai' }, 'AI 起草 · 请仔细看') : h('span', { class: 'tag' }, '来自模板')),
      h('hr', { class: 'divider' }),
      h('div', { class: 'status ' + st.cls, id: 'val', role: 'status' }, st.text),
      issues.length ? h('ul', { class: 'vlist', 'aria-label': '校验问题，点一条跳到出错的地方' }, issues.map(([k, e]) =>
        h('li', {}, h('button', { type: 'button', class: 'err-row ' + k, onclick: () => locate(e.path) },
          h('b', {}, e.code), h('span', {}, e.message), h('small', {}, '定位到这一行 →'))))) : null,
      !v ? h('p', { class: 'muted', style: 'margin:0' }, '校验会检查：每件事都有人能做、互斥的事没落到同一个人、关键规矩没被关掉。') : null,
      h('div', { class: 'actions' }, canSubmit ? [submitBtn(), validateBtn('btn-g')] : validateBtn('btn-y')),
      h('button', { type: 'button', class: 'btn btn-g btn-sm', style: 'align-self:flex-start', onclick: () => go('start') }, '← 换个模板 / 重新写')));

  setDock(h('span', {}, st.text), canSubmit ? submitBtn() : validateBtn('btn-y'));

  return h('div', { class: 'split' },
    h('div', { class: 'stack' },
      h('section', { class: 'card' }, h('h2', { class: 'h2' }, '岗位'), h('p', { class: 'sub' }, '这个组织有哪些人。格子越多，级别越高、权力越大。'), positions),
      h('section', { class: 'card' }, h('h2', { class: 'h2' }, '谁能做什么'), h('p', { class: 'sub' }, '点岗位名字，把这件事分给他或收回来。做了就撤不回的事标着「不可撤销」。'),
        h('table', { class: 'act-table' }, h('thead', {}, h('tr', {}, h('th', {}, '动作'), h('th', {}, '谁能做'), h('th', {}, '标记'))), h('tbody', {}, actRows))),
      h('section', { class: 'card' }, h('h2', { class: 'h2' }, '哪些事不能由同一个人做'), h('p', { class: 'sub' }, '防止一个人既当运动员又当裁判。'), seps),
      h('section', { class: 'card' }, h('h2', { class: 'h2' }, '写死的规矩'), h('p', { class: 'sub' }, '每条规矩管一个动作：条件一到，系统直接拦下，谁说话都没用。'), checks)),
    rail);
}

function runValidate() {
  state.validation = validate(state.draft.body);
  render();
  if (window.matchMedia('(max-width: 1020px)').matches) requestAnimationFrame(() => document.getElementById('val')?.scrollIntoView({ behavior: 'smooth', block: 'center' }));
}

function locate(path) {
  const el = document.querySelector(`[data-path="${CSS.escape(path)}"]`);
  if (!el) return;
  el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  el.classList.remove('flash');
  void el.offsetWidth;
  el.classList.add('flash');
}

// --- 人工审核 ----------------------------------------------------------------------------------
function viewReview() {
  const items = reviewItems(state.draft.body);
  const done = items.filter((it) => state.checked[it.id]).length;
  const all = done === items.length;
  const publishBtn = () => btn('btn-y', '审核通过，发布', publish, { disabled: !all });
  setDock(h('span', {}, all ? '全部确认了' : `还差 ${items.length - done} 条`), publishBtn());
  return h('div', { class: 'split' },
    h('section', { class: 'card review', 'aria-labelledby': 'rev-title' },
      h('div', { class: 'row' },
        h('h2', { class: 'h2', id: 'rev-title' }, `逐条确认 · ${items.length} 条`),
        btn('btn-g btn-sm', '演示：全部勾上', () => { items.forEach((it) => { state.checked[it.id] = true; }); render(); })),
      h('p', { class: 'sub' }, `「${state.draft.name}」的规矩校验过了，但对不对还得人说了算。每一条都勾上才能发布。`),
      items.map((it) => h('label', { class: state.checked[it.id] ? 'on' : null },
        h('input', { type: 'checkbox', checked: !!state.checked[it.id], onchange: (e) => { state.checked[it.id] = e.target.checked; render(); } }),
        h('span', {}, it.text)))),
    h('aside', { class: 'rail', 'aria-label': '审核进度' },
      h('div', { class: 'card' },
        h('div', { class: 'row' }, h('span', { class: 'h3' }, '审核进度'), h('span', { class: 'muted' }, `${done} / ${items.length}`)),
        h('div', { class: 'meter', role: 'progressbar', 'aria-label': '审核进度', 'aria-valuemin': '0', 'aria-valuemax': String(items.length), 'aria-valuenow': String(done) }, h('i', { style: `width:${items.length ? (done / items.length) * 100 : 0}%` })),
        h('label', { class: 'field' }, h('span', {}, '审核人'),
          h('input', { class: 'text', value: state.reviewer, oninput: (e) => { state.reviewer = e.target.value; } })),
        h('p', { class: 'muted', style: 'margin:0' }, '发布后规矩就定了，要改只能发新版本。'),
        h('div', { class: 'actions' }, publishBtn()),
        h('button', { type: 'button', class: 'btn btn-g btn-sm', style: 'align-self:flex-start', onclick: () => go('draft') }, '← 回去改草稿'))));
}

async function publish() {
  const d = state.draft;
  const fp = await fingerprint(d.body);
  state.published = {
    ontology_id: d.ontology_id, name: (d.name || '未命名组织').trim(), template: d.template, version: d.version,
    state: 'published', fingerprint: fp.short, fingerprint_full: fp.full, published_at: new Date().toISOString(),
    reviewer: state.reviewer || '我', positions: Object.keys(d.body.positions).length,
    actions: Object.keys(d.body.actions).length, checks: Object.values(d.body.checks).filter((c) => c.enabled !== false).length,
    body: JSON.parse(JSON.stringify(d.body)),   // kept so 结算 can recompute the fingerprint
  };
  savePublished(state.published);
  try { localStorage.setItem('loka.lite.activeOrg.v1', state.published.ontology_id); } catch (e) { /* private mode */ }   // the city uses it next
  go('published');
}

// --- 发布 + 指纹 -------------------------------------------------------------------------------
function viewPublished() {
  const p = state.published;
  return h('section', { class: 'pub on-dark', 'aria-labelledby': 'pub-title' },
    h('div', { class: 'pub-main' },
      h('span', { class: 'stamp' }, '已发布 · 规矩锁定'),
      h('h2', { id: 'pub-title' }, `「${p.name}」建好了`),
      h('span', { class: 'lbl' }, '组织指纹'),
      h('div', { class: 'fp' }, p.fingerprint),
      h('div', { class: 'full' }, 'SHA-256 ' + p.fingerprint_full),
      h('div', { class: 'actions' },
        h('a', { class: 'btn btn-y', href: 'map.html#ask' }, '去模拟，让它参与推演 →'),
        h('a', { class: 'btn btn-g', href: 'me.html#org' }, '去我的 · 组织'),
        btn('btn-g', '再建一个', () => { state.draft = null; state.validation = null; go('start'); }))),
    h('div', { class: 'pub-side' },
      h('dl', {},
        h('dt', {}, '岗位'), h('dd', {}, `${p.positions} 个`),
        h('dt', {}, '动作'), h('dd', {}, `${p.actions} 个`),
        h('dt', {}, '规矩'), h('dd', {}, `${p.checks} 条开着`),
        h('dt', {}, '版本'), h('dd', {}, p.version),
        h('dt', {}, '审核人'), h('dd', {}, p.reviewer),
        h('dt', {}, '发布时间'), h('dd', {}, new Date(p.published_at).toLocaleString('zh-CN', { hour12: false }))),
      h('div', {},
        h('h3', { class: 'h3' }, '指纹是什么'),
        h('p', {}, '把这份规矩按固定格式排好，算出一串 SHA-256。规矩里改一个字，这串数字就完全不同。以后每次封存判断，信封里都带着这个指纹；到期拆封时重算一遍，就能证明这期用的规矩没被偷偷改过。'))));
}

render();
