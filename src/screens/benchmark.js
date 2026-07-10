// Benchmark screen — professional multi-model comparison report.
// Leaderboard (models ranked) + per-case: real outcome vs each model's
// prediction, scored. Arena-style, matches BENCHMARK_MODELS.

import { MODELS, BENCHMARK, LEADERBOARD } from '../data/benchmark.js';

const MODEL_COLOR = {
  'claude-opus-4-6': '#d97757',
  'gpt-5.4': '#10a37f',
  'grok-4.3-fast': '#4b9fef',
};
const C = (id) => MODEL_COLOR[id] || '#94a3b8';

const _card = 'border:1px solid #23293a;border-radius:12px;background:#0f1420;margin:14px 0;overflow:hidden;';

function leaderboardHTML() {
  const rows = LEADERBOARD.map((m, i) => {
    const medal = ['🥇', '🥈', '🥉'][i] || `${i + 1}`;
    return `<tr style="border-top:1px solid #1c2333;">
      <td style="padding:10px 12px;">${medal}</td>
      <td style="padding:10px 12px;">
        <span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${C(m.id)};margin-right:8px;"></span>
        <b style="color:#e5e7eb;">${m.name}</b>
        ${m.kind === 'aegean' ? '<span style="color:#a78bfa;font-size:11px;margin-left:6px;">Aegean/Loka</span>' : ''}
      </td>
      <td style="padding:10px 12px;"><b style="color:#e5e7eb;font-size:16px;">${m.accuracy}%</b>
        <span style="color:#64748b;font-size:11px;"> (${m.correct}/${m.n})</span></td>
      <td style="padding:10px 12px;color:#cbd5e1;">${m.medianErr === null ? '—' : m.medianErr + '%'}</td>
      <td style="padding:10px 12px;color:#cbd5e1;">${m.ciPct === null ? '—' : m.ciPct + '%'}</td>
    </tr>`;
  }).join('');
  return `<div style="${_card}">
    <div style="padding:12px 14px;border-bottom:1px solid #1c2333;font-weight:600;color:#e5e7eb;">
      模型排行榜 <span style="color:#64748b;font-size:12px;font-weight:400;">· 历史真实事件回测</span></div>
    <table style="width:100%;border-collapse:collapse;font-size:13px;">
      <thead><tr style="color:#7c8798;">
        <th style="padding:8px 12px;text-align:left;">#</th>
        <th style="padding:8px 12px;text-align:left;">模型</th>
        <th style="padding:8px 12px;text-align:left;">方向准确率</th>
        <th style="padding:8px 12px;text-align:left;">中位误差</th>
        <th style="padding:8px 12px;text-align:left;">CI 命中</th>
      </tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
}

function modelRow(id, m, c) {
  if (!m) return '';
  const hit = m.correct;
  const badge = hit
    ? '<span style="color:#34d399;">✓ 命中</span>'
    : '<span style="color:#f87171;">✗ 偏离</span>';
  let predTxt, cmp;
  if (c.type === 'match') {
    predTxt = m.choice;
    cmp = hit ? '与真实一致' : `真实为「${c.actual.choice}」`;
  } else {
    const u = c.unit || '';
    predTxt = `${m.pred}${u}${m.ci ? `　CI [${m.ci[0]}, ${m.ci[1]}]` : ''}`;
    cmp = m.errPct === null || m.errPct === undefined ? '' : `误差 ${m.errPct}%${m.within ? ' · 落入CI' : ''}`;
  }
  return `<tr style="border-top:1px solid #171d2b;">
    <td style="padding:9px 12px;white-space:nowrap;">
      <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${C(id)};margin-right:7px;"></span>
      <b style="color:#e5e7eb;">${MODELS.find(x => x.id === id)?.name || id}</b></td>
    <td style="padding:9px 12px;color:#cbd5e1;">${predTxt}</td>
    <td style="padding:9px 12px;white-space:nowrap;">${badge} <span style="color:#64748b;font-size:11px;">${cmp}</span></td>
    <td style="padding:9px 12px;color:#64748b;font-size:11px;">置信 ${m.confidence ?? '—'}</td>
  </tr>`;
}

function caseHTML(c) {
  const models = MODELS.map(mm => modelRow(mm.id, c.models[mm.id], c)).join('');
  return `<div style="${_card}">
    <div style="padding:14px;border-bottom:1px solid #1c2333;">
      <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;">
        <b style="color:#e5e7eb;font-size:15px;">${c.entity}</b>
        <span style="color:#64748b;font-size:12px;">${c.tag} · as of ${c.asOf} · 视界 ${c.horizon}</span>
      </div>
      <div style="color:#94a3b8;font-size:13px;margin-top:6px;">${c.question}</div>
    </div>
    <div style="padding:12px 14px;background:#111a13;border-bottom:1px solid #1c2333;">
      <span style="color:#34d399;font-size:12px;">真实结果</span>
      <b style="color:#e5e7eb;margin-left:8px;">${c.actual.headline}</b>
      <div style="color:#94a3b8;font-size:12px;margin-top:4px;">${c.actual.detail}</div>
      <div style="color:#64748b;font-size:11px;margin-top:3px;">来源：${c.actual.source}</div>
    </div>
    <table style="width:100%;border-collapse:collapse;font-size:13px;"><tbody>${models}</tbody></table>
  </div>`;
}

export function createBenchmark() {
  const el = document.createElement('section');
  el.className = 'screen benchmark-screen';
  el.style.cssText = 'max-width:960px;margin:0 auto;padding:32px 20px;color:#e5e7eb;';
  el.innerHTML = `
    <h1 style="font-size:24px;margin-bottom:4px;">AegeanBench · 多模型历史回测</h1>
    <p style="color:#94a3b8;font-size:14px;margin-bottom:6px;">
      在结果已知<b>之前</b>的时点提问，对多个模型的预测按真实结果打分。跨角度：国家/大型赛事、气候政策、保险市场、主权基金。</p>
    <div style="background:#2a1f0a;border:1px solid #6b5010;border-radius:8px;padding:8px 12px;font-size:12px;color:#e9c46a;margin-bottom:8px;">
      ⚠️ 各模型预测目前为 MOCK_DEMO 占位（真实结果与来源为真）；接入实跑后由 ${MODELS.map(m => m.name).join(' / ')} 现算替换。</div>
    ${leaderboardHTML()}
    <h2 style="font-size:16px;margin:22px 0 4px;">逐案例：真实 vs 各模型预测</h2>
    ${BENCHMARK.map(caseHTML).join('')}
  `;
  return el;
}
