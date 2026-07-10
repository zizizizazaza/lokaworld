// Scoping Wizard screen — the population/organization simulation front door.
// Flow: topic → analyze → pick angle → build scope → (population) build a
// synthetic population, run a quick survey, show weighted results + geo roll-up.
// Talks to the camel-free backend: /api/scoping, /api/population, /api/survey.

import { authFetchJson } from '../lib/api.js';

const SAMPLE_MARGINALS = {
  age: { '18-24': 0.13, '25-34': 0.21, '35-49': 0.28, '50-64': 0.24, '65+': 0.14 },
  gender: { male: 0.49, female: 0.51 },
  region: { '华东': 0.3, '华南': 0.2, '华北': 0.2, '西部': 0.15, '其他': 0.15 },
  education: { '高中及以下': 0.5, '大专本科': 0.4, '研究生': 0.1 },
  income: { low: 0.3, mid: 0.5, high: 0.2 },
};

const ANGLES = [
  ['population', '人群 / 选民 / 消费者'],
  ['government', '政府（部委层级）'],
  ['company', '公司（部门层级）'],
  ['institution', '机构 / NGO / 基金会'],
];

const STANCE_BARS = [['支持', '#10b981'], ['中立', '#64748b'], ['反对', '#ef4444']];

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

  // ① analyze
  $('#sc-analyze').addEventListener('click', async () => {
    const topic = topicEl.value.trim();
    if (!topic) return;
    status('');
    $('#sc-analyze').textContent = '分析中…';
    try {
      const r = await authFetchJson('/api/scoping/analyze', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic }),
      });
      const a = r.data || {};
      angle = a.suggested_angle || 'population';
      $('#sc-analysis').innerHTML =
        `<div style="${_pre}">建议角度：<b style="color:#60a5fa;">${angle}</b>　规模：${a.scale || '-'}　领域：${(a.domains || []).join('、')}\n${a.summary || ''}</div>`;
      $('#sc-scope-box').style.display = 'block';
      highlightAngle();
    } catch (e) {
      $('#sc-analysis').innerHTML = `<span style="color:#f87171;">分析失败：${e}</span>`;
    } finally {
      $('#sc-analyze').textContent = '分析话题';
    }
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

  function renderPanel(d) {
    const h = d.headline || {};
    let html = `<div style="${_box}background:#171326;">`;
    html += `<div style="font-size:15px;margin-bottom:6px;">净研判：<b style="color:#a78bfa;">${h.net_assessment || '-'}</b>`;
    html += `　置信度 ${h.confidence ?? '-'}</div>`;
    html += `<div style="color:#cbd5e1;font-size:13px;margin-bottom:10px;">${h.summary || ''}</div>`;
    (d.dimensions || []).forEach(dim => {
      const imp = (dim.impacts || []).map(i =>
        `　• [${i.direction || '?'}] ${i.aspect || ''}${i.magnitude ? '（' + i.magnitude + '）' : ''}：${i.rationale || ''}`).join('<br>');
      html += `<div style="border-top:1px solid #2a2f3a;padding:8px 0;">
        <b style="color:#c4b5fd;">${dim.department}</b>
        <span style="color:#64748b;font-size:12px;">｜${dim.mandate || ''}</span>
        <div style="color:#e5e7eb;font-size:13px;margin:4px 0;">${dim.perspective || ''}</div>
        <div style="color:#94a3b8;font-size:12px;">${imp}</div>
        ${(dim.risks && dim.risks.length) ? `<div style="color:#fca5a5;font-size:12px;">风险：${dim.risks.join('；')}</div>` : ''}
      </div>`;
    });
    if (d.cross_cutting) html += `<div style="margin-top:8px;color:#cbd5e1;font-size:13px;">跨部门研判：${d.cross_cutting}</div>`;
    html += '</div>';
    $('#sc-panel-out').innerHTML = html;
  }

  // ②c org-simulation: N staff per department simulate → roll up
  $('#sc-sim').addEventListener('click', async () => {
    if (angle === 'population') {
      $('#sc-panel-out').innerHTML =
        '<span style="color:#f59e0b;">部门群体模拟需要"组织"角度（政府/公司/机构）。</span>';
      return;
    }
    status('部门群体模拟中（每部门 3 人，稍候）…');
    try {
      const r = await authFetchJson('/api/panel/simulate', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: topicEl.value.trim(), angle, n: 3, org_user_edits: hasOrgEdits() ? orgEdits : undefined }),
      });
      renderSim(r.data || {});
      status('');
    } catch (e) {
      status('');
      $('#sc-panel-out').innerHTML =
        `<span style="color:#f87171;">模拟失败：${e}（后端需 LLM_API_KEY）</span>`;
    }
  });

  function _bar(dist) {
    return STANCE_BARS.map(([k, c]) => {
      const p = Math.round((dist[k] || 0) * 100);
      return `<span style="display:inline-block;width:${Math.max(2, p)}px;height:12px;background:${c};" title="${k} ${p}%"></span>`;
    }).join('') + ` <span style="color:#94a3b8;font-size:11px;">支${Math.round((dist['支持']||0)*100)}/中${Math.round((dist['中立']||0)*100)}/反${Math.round((dist['反对']||0)*100)}</span>`;
  }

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

  function renderSim(d) { renderSimInto(d, $('#sc-panel-out')); }
  function renderSimInto(d, target) {
    const ov = d.overall || {};
    const h = d.headline || {};
    let html = `<div style="${_box}background:#1a1030;">`;
    html += `<div style="font-size:15px;">总体：<b style="color:#c084fc;">${ov.stance || '-'}</b>（${ov.n_total || 0} 人）　净研判 <b>${h.net_assessment || '-'}</b></div>`;
    html += `<div style="color:#cbd5e1;font-size:13px;margin:4px 0 10px;">${h.summary || ''}</div>`;
    (d.departments || []).forEach(dep => {
      html += `<div style="border-top:1px solid #2a2f3a;padding:7px 0;">
        <b style="color:#d8b4fe;">${dep.department}</b>
        <span style="color:#64748b;font-size:12px;">（${dep.n}人 → ${dep.stance}）</span><br>
        <div style="margin-top:3px;">${_bar(dep.distribution || {})}</div>
      </div>`;
    });
    if (d.cross_cutting) html += `<div style="margin-top:8px;color:#cbd5e1;font-size:13px;">跨部门研判：${d.cross_cutting}</div>`;
    html += '</div>';
    (target || $('#sc-panel-out')).innerHTML = html;
  }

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
    status('模拟中（实时过程）…');
    const es = new EventSource('/api/panel/simulate/stream?' + params.toString());
    es.onmessage = (e) => {
      let ev; try { ev = JSON.parse(e.data); } catch { return; }
      if (ev.type === 'start') line(`▸ 开始：${ev.leaves} 个部门 × ${ev.n_per_leaf} 人`);
      else if (ev.type === 'leaf') line(`  ✓ ${ev.name} → ${ev.stance}   ${JSON.stringify(ev.distribution || {})}`);
      else if (ev.type === 'synthesis') line(`⚑ ${ev.name}（负责人综合）→ ${ev.stance}`);
      else if (ev.type === 'done') {
        line('✅ 完成');
        status('');
        es.close();
        const prev = $('#sc-panel-out'); // renderSim writes into #sc-panel-out; keep the log by rendering into final
        renderSimInto(ev.report, $('#sc-stream-final'));
      } else if (ev.type === 'error') {
        line('❌ 失败：' + ev.error + '（后端需 LLM_API_KEY）');
        status(''); es.close();
      }
    };
    es.onerror = () => { line('❌ 连接中断（检查后端/EventSource 支持）'); status(''); es.close(); };
  });

  // ③ build population + run survey (population path)
  $('#sc-run').addEventListener('click', async () => {
    let marginals;
    try { marginals = JSON.parse(marginalsEl.value); }
    catch (e) { status('边缘分布 JSON 格式错误'); return; }

    const popId = 'wiz-' + Date.now();
    status('构建人群中…');
    try {
      await authFetchJson('/api/population/build', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ marginals, size: 500, population_id: popId }),
      });
      status('跑调研中…');
      const topic = topicEl.value.trim();
      const questions = [{
        qid: 'q1', type: 'single_choice',
        text: `关于「${topic}」，你的立场是？`,
        options: ['支持', '中立', '反对'],
        context: topic,   // ← 把真实话题喂给每个受访者，否则模型只会答"中立"
      }];
      const run = await authFetchJson('/api/survey/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ population_id: popId, questions }),
      });
      const sid = run.data.survey_id;
      const res = await authFetchJson(`/api/survey/${sid}/results`);
      renderResults(res.data);
      status('');
    } catch (e) {
      status('');
      $('#sc-results').innerHTML = `<span style="color:#f87171;">失败：${e}（后端需设置 LLM_API_KEY）</span>`;
      $('#sc-results-box').style.display = 'block';
    }
  });

  function renderResults(data) {
    const q = (data.questions || {}).q1 || {};
    const dist = q.distribution || {};
    let html = '';
    Object.entries(dist).forEach(([opt, p]) => {
      const pct = Math.round(p * 100);
      html += `<div style="margin:6px 0;">
        <span style="display:inline-block;width:60px;">${opt}</span>
        <span style="display:inline-block;height:14px;width:${Math.max(2, pct * 2)}px;background:#3b82f6;border-radius:3px;vertical-align:middle;"></span>
        <span style="margin-left:8px;color:#94a3b8;">${pct}%</span></div>`;
    });
    $('#sc-results').innerHTML = html || '<span style="color:#94a3b8;">无结果</span>';
    $('#sc-results-box').style.display = 'block';
  }

  return el;
}
