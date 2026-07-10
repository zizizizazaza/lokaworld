// Scoping Wizard screen — the population/organization simulation front door.
// Flow: topic → analyze → pick angle → build scope → (population) build a
// synthetic population, run a quick survey, show weighted results + geo roll-up.
// Talks to the camel-free backend: /api/scoping, /api/population, /api/survey.

import { authFetchJson } from '../lib/api.js';
import { panelReportCard } from './report-view.js';

// Neutral, country-agnostic placeholder. The real, topic-appropriate marginals
// (US regions/party for a US election, etc.) come from /api/scoping/analyze —
// never hard-code one country's demographics for every topic.
const SAMPLE_MARGINALS = {
  age: { '18-24': 0.12, '25-34': 0.18, '35-49': 0.25, '50-64': 0.25, '65+': 0.20 },
  gender: { male: 0.49, female: 0.51 },
};

const ANGLES = [
  ['population', '人群 / 选民 / 消费者'],
  ['government', '政府（部委层级）'],
  ['company', '公司（部门层级）'],
  ['institution', '机构 / NGO / 基金会'],
];


const _box = 'border:1px solid #2a2f3a;border-radius:10px;padding:16px;margin:12px 0;background:#141821;';
const _btn = 'padding:10px 18px;border-radius:8px;border:none;background:#3b82f6;color:#fff;cursor:pointer;font-size:14px;';
const _pre = 'white-space:pre-wrap;font-size:12px;color:#cbd5e1;max-height:280px;overflow:auto;';

export function createScoping() {
  const el = document.createElement('section');
  el.className = 'screen scoping-screen';
  el.style.cssText = 'max-width:900px;margin:0 auto;padding:32px 20px;color:#e5e7eb;';
  el.innerHTML = `
    <h1 style="font-size:24px;margin-bottom:4px;">合成人群 / 组织模拟 · 圈定向导</h1>
    <p style="color:#94a3b8;font-size:14px;">输入一个话题，系统分析并帮你圈定模拟范围，再对合成人群做一次快速调研。</p>

    <div style="${_box}">
      <label style="font-size:13px;color:#94a3b8;">① 话题</label>
      <textarea id="sc-topic" rows="2" style="width:100%;margin-top:6px;background:#0d1117;color:#e5e7eb;border:1px solid #2a2f3a;border-radius:8px;padding:10px;"
        placeholder="例如：美国 2028 大选选情 / 对某国征收碳税的影响 / 新品定价 25 美元的市场接受度"></textarea>
      <button id="sc-analyze" style="${_btn}margin-top:10px;">分析话题</button>
      <div id="sc-analysis" style="margin-top:12px;"></div>
    </div>

    <div id="sc-scope-box" style="${_box}display:none;">
      <label style="font-size:13px;color:#94a3b8;">② 角度</label>
      <div id="sc-angles" style="display:flex;flex-wrap:wrap;gap:10px;margin:8px 0;"></div>
      <label style="font-size:13px;color:#94a3b8;">③ 人群边缘分布（population 角度用；可编辑 JSON）</label>
      <textarea id="sc-marginals" rows="6" style="width:100%;margin-top:6px;background:#0d1117;color:#e5e7eb;border:1px solid #2a2f3a;border-radius:8px;padding:10px;font-family:monospace;font-size:12px;"></textarea>
      <div style="margin-top:10px;">
        <button id="sc-build" style="${_btn}">生成圈定方案</button>
        <button id="sc-panel" style="${_btn}background:#8b5cf6;margin-left:8px;">跑部门多维分析</button>
        <button id="sc-sim" style="${_btn}background:#a855f7;margin-left:8px;">部门群体模拟(3人/部门)</button>
        <button id="sc-sim-stream" style="${_btn}background:#7c3aed;margin-left:8px;">流式模拟(看过程)</button>
        <button id="sc-run" style="${_btn}background:#10b981;margin-left:8px;">构建人群并跑调研</button>
        <span id="sc-status" style="margin-left:10px;color:#94a3b8;font-size:13px;"></span>
      </div>
      <div id="sc-scope" style="margin-top:12px;"></div>
      <div id="sc-org-edit" style="margin-top:6px;"></div>
      <div id="sc-panel-out" style="margin-top:12px;"></div>
    </div>

    <div id="sc-results-box" style="${_box}display:none;">
      <label style="font-size:13px;color:#94a3b8;">④ 调研结果（加权分布 / 均值）</label>
      <div id="sc-results" style="margin-top:8px;"></div>
    </div>
  `;

  const $ = (id) => el.querySelector(id);
  const topicEl = $('#sc-topic');
  const marginalsEl = $('#sc-marginals');
  marginalsEl.value = JSON.stringify(SAMPLE_MARGINALS, null, 2);
  let angle = 'population';
  let poll = null;          // topic-appropriate {question, options} from analyze
  let orgTree = null;
  const orgEdits = { remove: [], add: [] };   // user edits to the org tree

  // angle chips
  const anglesWrap = $('#sc-angles');
  ANGLES.forEach(([val, label]) => {
    const b = document.createElement('button');
    b.textContent = label;
    b.dataset.angle = val;
    b.style.cssText = 'padding:8px 12px;border-radius:8px;border:1px solid #2a2f3a;background:#0d1117;color:#cbd5e1;cursor:pointer;font-size:13px;';
    b.addEventListener('click', () => {
      angle = val;
      anglesWrap.querySelectorAll('button').forEach(x =>
        x.style.borderColor = x.dataset.angle === val ? '#3b82f6' : '#2a2f3a');
    });
    anglesWrap.appendChild(b);
  });
  const highlightAngle = () => anglesWrap.querySelectorAll('button').forEach(x =>
    x.style.borderColor = x.dataset.angle === angle ? '#3b82f6' : '#2a2f3a');

  const status = (msg) => { $('#sc-status').textContent = msg || ''; };

  // ① analyze — the SINGLE source of the population's marginals + poll question.
  // Everything is topic-derived here; nothing about the question/options is
  // hard-coded per scenario (no canned 支持/中立/反对 anywhere).
  async function runAnalyze() {
    const topic = topicEl.value.trim();
    if (!topic) throw new Error('empty topic');
    const r = await authFetchJson('/api/scoping/analyze', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic }),
    });
    const a = r.data || {};
    angle = a.suggested_angle || 'population';
    if (a.marginals && Object.keys(a.marginals).length) {
      marginalsEl.value = JSON.stringify(a.marginals, null, 2);
    }
    poll = (a.poll && Array.isArray(a.poll.options) && a.poll.options.length >= 2) ? a.poll : null;
    const pollLine = poll ? `\n调研问题：${poll.question}\n选项：${poll.options.join(' / ')}` : '';
    $('#sc-analysis').innerHTML =
      `<div style="${_pre}">建议角度：<b style="color:#60a5fa;">${angle}</b>　规模：${a.scale || '-'}　领域：${(a.domains || []).join('、')}\n${a.summary || ''}${pollLine}</div>`;
    $('#sc-scope-box').style.display = 'block';
    highlightAngle();
    return a;
  }

  $('#sc-analyze').addEventListener('click', async () => {
    if (!topicEl.value.trim()) return;
    $('#sc-analyze').textContent = '分析中…';
    status('');
    try { await runAnalyze(); }
    catch (e) { $('#sc-analysis').innerHTML = `<span style="color:#f87171;">分析失败：${e}</span>`; }
    finally { $('#sc-analyze').textContent = '分析话题'; }
  });

  // ② build scope (angle + org tree)
  $('#sc-build').addEventListener('click', async () => {
    status('生成中…');
    try {
      const r = await authFetchJson('/api/scoping/build', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicEl.value.trim(), angle }),
      });
      const s = r.data || {};
      orgTree = s.org_tree || null;
      orgEdits.remove = []; orgEdits.add = [];
      $('#sc-scope').innerHTML =
        `<div style="${_pre}">角度：${s.angle}　引擎：${s.engine}　附加人群：${s.attach_population}</div>`;
      renderOrgEditor();
      status('');
    } catch (e) {
      $('#sc-scope').innerHTML = `<span style="color:#f87171;">生成失败：${e}</span>`;
      status('');
    }
  });

  // ②b org-panel: each department analyzes from its mandate → multi-angle report
  $('#sc-panel').addEventListener('click', async () => {
    if (angle === 'population') {
      $('#sc-panel-out').innerHTML =
        '<span style="color:#f59e0b;">部门多维分析需要"组织"角度（政府/公司/机构），当前是人群角度。</span>';
      return;
    }
    status('部门分析中（每个部门一次 LLM，稍候）…');
    try {
      const r = await authFetchJson('/api/panel/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicEl.value.trim(), angle, org_user_edits: hasOrgEdits() ? orgEdits : undefined }),
      });
      renderPanel(r.data || {});
      status('');
    } catch (e) {
      status('');
      $('#sc-panel-out').innerHTML =
        `<span style="color:#f87171;">分析失败：${e}（后端需 LLM_API_KEY）</span>`;
    }
  });

  function renderPanel(d, target) {
    // The professional analysis report card (same as the Benchmark page).
    (target || $('#sc-panel-out')).innerHTML = panelReportCard(d || {}, { title: 'LokaWorld' });
  }

  // ②c run simulation (non-streaming): each department analyzes from its
  // mandate → chief-analyst synthesis → professional report.
  $('#sc-sim').addEventListener('click', async () => {
    if (angle === 'population') {
      $('#sc-panel-out').innerHTML =
        '<span style="color:#f59e0b;">部门分析需要"组织"角度（政府/公司/机构）。</span>';
      return;
    }
    status('运行模拟中（各部门按职责分析，稍候）…');
    try {
      const r = await authFetchJson('/api/panel/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicEl.value.trim(), angle, org_user_edits: hasOrgEdits() ? orgEdits : undefined }),
      });
      renderPanel(r.data || {});
      status('');
    } catch (e) {
      status('');
      $('#sc-panel-out').innerHTML =
        `<span style="color:#f87171;">模拟失败：${e}（后端需 LLM_API_KEY）</span>`;
    }
  });

  function currentDepts() {
    if (!orgTree) return [];
    const removed = new Set(orgEdits.remove);
    const root = orgTree.nodes.find(n => n.kind === 'angle_root');
    const base = orgTree.nodes.filter(n => root ? n.parent_id === root.node_id : n.level === 1);
    return base.filter(n => !removed.has(n.node_id)).concat(orgEdits.add);
  }

  function renderOrgEditor() {
    const box = $('#sc-org-edit');
    if (!orgTree) { box.innerHTML = ''; return; }
    const chips = currentDepts().map(n =>
      `<span style="display:inline-flex;align-items:center;gap:6px;background:#0d1117;border:1px solid #2a2f3a;border-radius:8px;padding:4px 8px;margin:3px;font-size:12px;color:#cbd5e1;">
         ${n.name}${n.source === 'user' ? ' <span style="color:#a78bfa;">(新增)</span>' : ''}
         <button data-remove="${n.node_id}" title="删除" style="background:none;border:none;color:#f87171;cursor:pointer;font-size:14px;line-height:1;">×</button>
       </span>`).join('');
    box.innerHTML =
      `<div style="color:#94a3b8;font-size:12px;margin-bottom:4px;">组织架构（可增删部门，模拟时生效）：</div>
       <div>${chips}</div>
       <div style="margin-top:8px;">
         <input id="sc-org-add" placeholder="新增部门名，如 旅游部" style="background:#0d1117;color:#e5e7eb;border:1px solid #2a2f3a;border-radius:6px;padding:6px 8px;font-size:12px;width:180px;">
         <button id="sc-org-add-btn" style="${_btn}padding:6px 12px;font-size:12px;margin-left:4px;">添加部门</button>
       </div>`;
    box.querySelectorAll('[data-remove]').forEach(b => b.addEventListener('click', () => {
      const id = b.dataset.remove;
      const ai = orgEdits.add.findIndex(x => x.node_id === id);
      if (ai >= 0) orgEdits.add.splice(ai, 1);
      else if (!orgEdits.remove.includes(id)) orgEdits.remove.push(id);
      renderOrgEditor();
    }));
    $('#sc-org-add-btn').addEventListener('click', () => {
      const inp = $('#sc-org-add'); const name = (inp.value || '').trim();
      if (!name) return;
      const root = orgTree.nodes.find(n => n.kind === 'angle_root');
      orgEdits.add.push({ node_id: 'u_' + Date.now(), name, level: 1, kind: 'department',
                          parent_id: root ? root.node_id : 'root', source: 'user' });
      inp.value = ''; renderOrgEditor();
    });
  }

  function hasOrgEdits() { return orgEdits.remove.length || orgEdits.add.length; }


  // ②d streaming org-simulation — show the process live via SSE
  $('#sc-sim-stream').addEventListener('click', () => {
    if (angle === 'population') {
      $('#sc-panel-out').innerHTML = '<span style="color:#f59e0b;">流式模拟需要"组织"角度。</span>';
      return;
    }
    const topic = topicEl.value.trim();
    if (!topic) return;
    const params = new URLSearchParams({ topic, angle, n: '3' });
    if (hasOrgEdits()) params.set('org_user_edits', JSON.stringify(orgEdits));
    $('#sc-panel-out').innerHTML =
      `<div style="${_box}background:#160f26;">
         <div id="sc-stream-log" style="font-family:monospace;font-size:12px;color:#cbd5e1;white-space:pre-wrap;max-height:260px;overflow:auto;"></div>
         <div id="sc-stream-final" style="margin-top:10px;"></div>
       </div>`;
    const logEl = $('#sc-stream-log');
    const line = (t) => { logEl.textContent += t + '\n'; logEl.scrollTop = logEl.scrollHeight; };
    status('运行模拟中（实时过程）…');
    const es = new EventSource('/api/panel/simulate/stream?' + params.toString());
    es.onmessage = (e) => {
      let ev; try { ev = JSON.parse(e.data); } catch { return; }
      if (ev.type === 'start') line(`▸ 开始分析 ${ev.departments} 个部门（各按职责范围）…`);
      else if (ev.type === 'analysis') {
        const p = ev.perspective ? '：' + ev.perspective : '';
        line(`  ✓ ${ev.department}${p}`);
      } else if (ev.type === 'synthesis') line('⚑ 首席分析师综合中…');
      else if (ev.type === 'done') {
        line('✅ 完成，生成报告');
        status('');
        es.close();
        renderPanel(ev.report, $('#sc-stream-final'));   // professional report card
      } else if (ev.type === 'error') {
        line('❌ 失败：' + ev.error + '（后端需 LLM_API_KEY）');
        status(''); es.close();
      }
    };
    es.onerror = () => { line('❌ 连接中断（检查后端/EventSource 支持）'); status(''); es.close(); };
  });

  // ③ build population + run survey (population path) — STREAMING, shows process.
  // The poll question/options are ALWAYS topic-derived (from analyze); if the
  // user hasn't analyzed yet we analyze first. No hard-coded stance options.
  $('#sc-run').addEventListener('click', async () => {
    const topic = topicEl.value.trim();
    if (!topic) { status('先填写话题'); return; }
    if (!poll) {
      status('先分析话题以得到人群与调研问题…');
      try { await runAnalyze(); } catch (e) { status(`分析失败：${e}`); return; }
    }
    if (!poll) { status('未能从话题得到调研问题，请重试"分析话题"'); return; }
    let marginals;
    try { marginals = JSON.parse(marginalsEl.value); }
    catch (e) { status('人口分布 JSON 格式错误'); return; }
    const q = poll;

    const params = new URLSearchParams({
      topic, marginals: JSON.stringify(marginals),
      question: q.question, options: JSON.stringify(q.options), size: '300',
    });
    $('#sc-results-box').style.display = 'block';
    $('#sc-results').innerHTML =
      `<div style="${_box}background:#0a0a0c;">
         <div id="sc-pop-log" style="font-family:monospace;font-size:12px;color:#cbd5e1;white-space:pre-wrap;max-height:220px;overflow:auto;"></div>
         <div id="sc-pop-final" style="margin-top:12px;"></div>
       </div>`;
    const logEl = $('#sc-pop-log');
    const line = (t) => { logEl.textContent += t + '\n'; logEl.scrollTop = logEl.scrollHeight; };
    status('运行中（实时过程）…');
    const es = new EventSource('/api/survey/stream?' + params.toString());
    es.onmessage = (e) => {
      let ev; try { ev = JSON.parse(e.data); } catch { return; }
      if (ev.type === 'start') line(`▸ 构建合成人群 ${ev.size} 人…`);
      else if (ev.type === 'built') line(`  ✓ 人群就绪（${ev.n} 人；维度：${(ev.axes || []).join(' / ')}）`);
      else if (ev.type === 'progress') line(`  … 采访中 ${ev.done}/${ev.total}`);
      else if (ev.type === 'done') { line('✅ 完成，汇总结果'); status(''); es.close(); renderPollResult(ev, $('#sc-pop-final')); }
      else if (ev.type === 'error') { line('❌ 失败：' + ev.error + '（后端需 LLM_API_KEY）'); status(''); es.close(); }
    };
    es.onerror = () => { line('❌ 连接中断（检查后端/EventSource）'); status(''); es.close(); };
  });

  function renderPollResult(ev, target) {
    const qq = ((ev.summary || {}).questions || {}).q1 || {};
    const dist = qq.distribution || {};
    const entries = Object.entries(dist).sort((a, b) => b[1] - a[1]);
    const rows = entries.map(([opt, p]) => {
      const pct = Math.round(p * 100);
      return `<div style="display:flex;align-items:center;gap:10px;margin:7px 0;">
        <span style="width:150px;color:#cbd5e1;font-size:13px;">${opt}</span>
        <span style="flex:1;height:10px;background:#161821;border-radius:5px;overflow:hidden;">
          <i style="display:block;height:100%;width:${pct}%;background:#2547f4;"></i></span>
        <span style="width:44px;text-align:right;color:#f4f4f5;font-variant-numeric:tabular-nums;font-size:13px;">${pct}%</span>
      </div>`;
    }).join('');
    (target || $('#sc-pop-final')).innerHTML =
      `<div style="border:1px solid rgba(255,255,255,.1);border-radius:12px;padding:16px;background:#0a0a0c;">
         <div style="font-size:14px;color:#f4f4f5;margin-bottom:12px;">${ev.question}</div>
         ${rows || '<span style="color:#8a8a93;">无结果</span>'}
         <div style="color:#8a8a93;font-size:11px;margin-top:10px;">n=${ev.n} · 合成人群加权分布</div>
       </div>`;
  }

  return el;
}
