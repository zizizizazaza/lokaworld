// Benchmark page — results first, reports on demand. LokaWorld (live
// multi-agent simulation) vs raw frontier models on real historical cases,
// scored against what actually happened.
//
// Three levels of depth, each a click away:
//   1. the page      — leaderboard + per-case RESULTS (who called it, how close)
//   2. the report    — click a competitor row → full professional report (modal)
//   3. the process   — inside the modal, "Simulation process" replays how the
//                      departments reached the answer (LokaWorld only).
//
// Styled to the MAIN app's light Notion system (style.css tokens: warm white,
// Inter, brown-black text, blue #2383E2 / orange #fb7c4d accents) — the shared
// .lwr report cards flip light via the CSS variables they already read.
//
// createBenchmark({ onHome, onStart })

import { COMPETITORS, BENCHMARK, LEADERBOARD, SCORECARD_COVERAGE } from '../data/benchmark.js';
import { fullReportHTML, processReplayHTML, verdictChip, fmtVal, fmtCI, dimLabel } from './report-view.js';
import { renderInlineChart, hasChartData } from '../components/inline-charts.js';

const winnerId = (LEADERBOARD[0] || {}).id;

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

const isFailed = (entry) => {
  const r = entry.report || {};
  return (!r.angles || !r.angles.length) && /^\(failed/.test(r.summary || '');
};

function leaderboardHTML() {
  // Once a run has scored the four-dimension rubric (composite present), show
  // it — that's the philosophy-aligned view where single-shot models can't win
  // by recall (Fidelity is ~0 for them). Before that, fall back to the
  // memorization-adjusted view so the page still works pre-rerun.
  const hasRubric = LEADERBOARD.some(m => m.composite != null);
  if (hasRubric) {
    const cell = (v, suffix = '') => v == null ? '—' : v + suffix;
    const rows = LEADERBOARD.map((m, i) => `
      <div class="bm-lb-row${m.id === winnerId ? ' is-win' : ''}">
        <span class="bm-lb-rank">${String(i + 1).padStart(2, '0')}</span>
        <span class="bm-lb-name">${m.name}${m.kind === 'agent'
          ? '<span class="bm-badge">Agent</span>'
          : '<span class="bm-kind">model</span>'}</span>
        <span class="bm-lb-score" title="四维加权总分 = 模拟保真度 40% + 预测准确 30% + 推理 20% + 可解释 10%">${cell(m.composite)}</span>
        <span class="bm-lb-cell bm-lb-cov" title="模拟保真度：相关方覆盖、角色多样性、核心↔生态互动、观点演化。单次模型没有模拟 → 接近 0，这是它们结构上拿不到的 40 分。">${cell(m.fidelity)}</span>
        <span class="bm-lb-cell" title="预测准确：数值误差 + 方向">${cell(m.prediction)}</span>
        <span class="bm-lb-cell" title="推理质量：证据 / 因果链 / 一致性（评委判）">${cell(m.reasoning)}</span>
        <span class="bm-lb-cell" title="可解释：结论能否追溯到具体角色 / 互动 / 事件（评委判）">${cell(m.explainability)}</span>
      </div>`).join('');
    return `
      <section class="bm-lb bm-lb--rubric">
        <div class="bm-lb-row bm-lb-row--head">
          <span class="bm-lb-rank">#</span>
          <span class="bm-lb-name">Competitor</span>
          <span class="bm-lb-score">总分</span>
          <span class="bm-lb-cell">模拟保真·40</span>
          <span class="bm-lb-cell">预测·30</span>
          <span class="bm-lb-cell">推理·20</span>
          <span class="bm-lb-cell">可解释·10</span>
        </div>
        ${rows}
      </section>`;
  }
  const rows = LEADERBOARD.map((m, i) => `
    <div class="bm-lb-row${m.id === winnerId ? ' is-win' : ''}">
      <span class="bm-lb-rank">${String(i + 1).padStart(2, '0')}</span>
      <span class="bm-lb-name">${m.name}${m.kind === 'agent'
        ? '<span class="bm-badge">Agent</span>'
        : '<span class="bm-kind">model</span>'}</span>
      <span class="bm-lb-score" title="Memorization-adjusted score = accuracy discounted by the memorization gap. Being right only because you recognized the real event doesn't count.">${m.genScore == null ? '—' : m.genScore}</span>
      <span class="bm-lb-acc">${m.accuracy}<i>%</i><span class="bm-lb-frac">${m.correct}/${m.n}</span></span>
      <span class="bm-lb-cell">${m.medianErr === null ? '—' : m.medianErr + '%'}</span>
      <span class="bm-lb-cell">${m.ciPct === null ? '—' : m.ciPct + '%'}</span>
      <span class="bm-lb-cell" title="Avg memorization gap vs anonymized twins — near 0 = genuine reasoning, high = reciting training data">${m.memGap == null ? '—' : m.memGap}</span>
      <span class="bm-lb-cell bm-lb-cov" title="每个案例的结果计分卡里，该竞争者真正答对的维度占比(加权)。模型只答对头条数字，模拟能覆盖二阶与分布式效应。">${m.coverage == null ? '—' : m.coverage + '%'}</span>
    </div>`).join('');
  return `
    <section class="bm-lb">
      <div class="bm-lb-row bm-lb-row--head">
        <span class="bm-lb-rank">#</span>
        <span class="bm-lb-name">Competitor</span>
        <span class="bm-lb-score">Score</span>
        <span class="bm-lb-acc">Accuracy</span>
        <span class="bm-lb-cell">Median error</span>
        <span class="bm-lb-cell">Within 80% CI</span>
        <span class="bm-lb-cell">Mem. gap</span>
        <span class="bm-lb-cell">Coverage</span>
      </div>
      ${rows}
    </section>`;
}

function resultRowHTML(comp, entry, c) {
  if (isFailed(entry)) {
    const why = (entry.report.summary || '').replace(/^\(failed:\s*/, '').replace(/\)$/, '');
    return `
      <div class="bm-res-row is-failed">
        <span class="bm-res-name">${esc(comp.name)}<span class="bm-kind">model</span></span>
        <span class="bm-res-fc">—</span>
        <span class="bm-res-conf">—</span>
        <span class="lwr-verdict is-miss"><i>–</i>Did not complete</span>
        <span class="bm-res-why" title="${esc(why)}">endpoint error</span>
      </div>`;
  }
  let fc;
  if (c.type === 'match') {
    const opt = entry.choice
      ? (c.options || []).find(o => String(o).toLowerCase().includes(String(entry.choice).toLowerCase()))
      : null;
    fc = `<b>${esc(opt || entry.choice || '—')}</b><span class="bm-res-ci">options: ${(c.options || []).map(esc).join(' / ')}</span>`;
  } else {
    fc = `<b>${fmtVal(entry.pred, c.unit)}</b><span class="bm-res-ci">${fmtCI(entry.ci, c.unit)}</span>`;
  }
  const badge = comp.kind === 'agent'
    ? '<span class="bm-badge">Agent</span>'
    : '<span class="bm-kind">model</span>';
  const proc = comp.kind === 'agent' && (entry.report?.angles?.length || 0) > 0
    ? `<button class="bm-res-btn bm-res-btn--proc" data-open="process" data-comp="${comp.id}">⦿ Process</button>` : '';
  return `
    <div class="bm-res-row${comp.kind === 'agent' ? ' is-agent' : ''}" data-open="report" data-comp="${comp.id}" role="button" tabindex="0">
      <span class="bm-res-name">${esc(comp.name)}${badge}</span>
      <span class="bm-res-fc">${fc}</span>
      <span class="bm-res-conf" title="${entry.calConf != null ? `它自报的把握 ${Math.round(entry.confidence * 100)}%；这一把握档位历史上真正命中 ${Math.round(entry.calConf * 100)}%` : '它自报的把握'}">${entry.confidence != null ? Math.round(entry.confidence * 100) + '%' : '—'}</span>
      <span class="bm-verd">${verdictChip(entry, c)}${entry.gapLevel ? `<i class="bm-gap bm-gap--${entry.gapLevel}" title="Memorization check: same question with names scrubbed. gap ${entry.memGap} — low = genuine reasoning, high = likely recall of the real event.">mem·${entry.gapLevel}</i>` : ''}${(c.type === 'range' && entry.errPct === 0) ? `<i class="bm-gap bm-gap--high" title="This forecast matches the RECORDED outcome exactly (0% error). On a world-famous historical event this pattern is consistent with training-data recall rather than forward reasoning — even under an anonymized prompt, famous events remain identifiable from their constraints. Flag applies to every competitor equally.">⚠ exact-recall pattern</i>` : ''}${(() => { const cov = (SCORECARD_COVERAGE[c.id] || {})[comp.id]; return (cov && c.dimensions && c.dimensions.length) ? `<i class="bm-cov bm-cov--${comp.kind === 'agent' ? 'hi' : 'lo'}" title="在这道题的结果计分卡上，只答对了 ${cov.coveredDims.length}/${c.dimensions.length} 个维度（加权 ${cov.coverage}%）。">覆盖 ${cov.coveredDims.length}/${c.dimensions.length}</i>` : ''; })()}</span>
      <span class="bm-res-acts">
        ${proc}
        <button class="bm-res-btn" data-open="report" data-comp="${comp.id}">Report →</button>
      </span>
    </div>`;
}

function caseHTML(c) {
  const rows = COMPETITORS.filter(x => c.entries[x.id])
    .map(x => resultRowHTML(x, c.entries[x.id], c)).join('');
  return `
    <article class="bm-case" data-case="${c.id}">
      <div class="bm-case-top">
        <span class="bm-eyebrow">${c.tag}${c.anonymized ? ' <span class="bm-anon" title="Competitors received an anonymized prompt: identifying names scrubbed, every number and constraint preserved — so a memorized outcome cannot simply be recited.">🛡 anonymized prompt</span>' : ''}</span>
        <span class="bm-when">as of ${c.asOf} · horizon ${c.horizon}</span>
      </div>
      <h3 class="bm-case-title">${c.entity}</h3>
      <p class="bm-case-q">${esc(c.question)}</p>

      <div class="bm-reality">
        <span class="bm-reality-lbl">What actually happened</span>
        <p class="bm-reality-h">${esc(c.actual.headline)}</p>
        <p class="bm-reality-detail">${esc(c.actual.detail)}</p>
        <span class="bm-reality-src">${esc(c.actual.source)}</span>
      </div>
      ${(c.dimensions && c.dimensions.length) ? `
      <div class="bm-scorecard">
        <span class="bm-reality-lbl">完整结果计分卡 · ${c.dimensions.length} 个维度（不止一个数字）</span>
        ${c.dimensions.map(d => `
          <div class="bm-sc-row">
            <span class="bm-sc-dim bm-sc-dim--${d.dim}" title="${d.weight > 1 ? '衍生/分布影响 · 记分权重 ×1.5（这是单看头条数字答不出、要靠系统推演的部分）' : '直接影响'}">${esc(dimLabel(d.dim))}${d.weight > 1 ? ' ×1.5' : ''}</span>
            <span class="bm-sc-q">${esc(d.q)}</span>
            <span class="bm-sc-actual">${esc(d.actual.value)}<i class="bm-sc-conf bm-sc-conf--${d.actual.confidence}" title="来源置信度：${d.actual.confidence}"></i></span>
            <a class="bm-sc-src" href="${esc(d.actual.url)}" target="_blank" rel="noopener" title="${esc(d.actual.source)}${d.actual.note ? ' — ' + esc(d.actual.note) : ''}">↗</a>
          </div>`).join('')}
      </div>` : ''}

      <div class="bm-res">
        <div class="bm-res-row bm-res-row--head">
          <span>Competitor</span><span>Forecast${c.type === 'match' ? ' · pick one' : c.unit === 'k' ? ' · thousands' : c.unit ? ` · ${c.unit} change` : ''}</span><span>把握</span><span>Verdict</span><span></span>
        </div>
        ${rows}
      </div>
    </article>`;
}

export function createBenchmark({ onHome, onStart } = {}) {
  const el = document.createElement('div');
  el.className = 'screen bm-screen';
  el.id = 'screen-benchmark';
  el.innerHTML = `
    <style>
      .bm-screen {
        background: var(--bg-primary, #FFFFFF); color: var(--text-primary, #37352F);
        min-height: 100vh; font-family: 'Inter', 'Inter Tight', system-ui, sans-serif;
      }
      .bm-mono { font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; letter-spacing: 0.07em; text-transform: uppercase; color: #787774; }
      .bm-page { padding: 96px 0 96px; }
      .bm-narrow { max-width: 1020px; margin: 0 auto; padding: 0 4vw; }

      /* top bar — matches the main app's light flow nav */
      .bm-nav {
        position: sticky; top: 0; z-index: 50; display: flex; align-items: center;
        justify-content: space-between; padding: 14px 4vw;
        background: rgba(255,255,255,0.92); backdrop-filter: blur(8px);
        border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-logo { font-weight: 700; font-size: 15px; color: #37352F; background: none; border: none; cursor: pointer; font-family: inherit; }
      .bm-nav-right { display: flex; gap: 10px; align-items: center; }
      .bm-link { background: none; border: none; color: #787774; font-size: 13px; cursor: pointer; font-family: inherit; }
      .bm-link:hover { color: #37352F; }
      .bm-cta {
        background: linear-gradient(135deg, #fb7c4d, #ea6a3c); color: #fff; border: none;
        padding: 8px 16px; border-radius: 999px; font-size: 13px; font-weight: 600;
        cursor: pointer; font-family: inherit;
      }
      .bm-cta:hover { filter: brightness(1.05); }

      /* hero */
      .bm-hero { max-width: 720px; margin-top: 40px; }
      .bm-hero .bm-mono { display: block; margin-bottom: 14px; }
      .bm-title { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(2rem, 4.5vw, 3rem); line-height: 1.15; margin: 0 0 16px; color: #37352F; }
      .bm-title em { font-style: italic; color: #fb7c4d; }
      .bm-sub { color: #787774; font-size: 0.95rem; line-height: 1.7; max-width: 620px; }
      .bm-note {
        margin-top: 18px; padding: 10px 14px; border-left: 3px solid #E9B44C;
        background: #FDF6E3; color: #8a6d1a; font-size: 0.78rem; line-height: 1.55;
        border-radius: 0 6px 6px 0; max-width: 680px;
      }

      /* leaderboard */
      .bm-lb { margin: 56px 0 0; border-top: 1px solid rgba(0,0,0,0.08); }
      .bm-lb-row {
        display: grid; grid-template-columns: 3rem 1fr 5rem 6rem 6rem 6rem 6rem 6rem; align-items: baseline;
        gap: 1rem; padding: 18px 8px; border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-lb--rubric .bm-lb-row {
        grid-template-columns: 3rem 1fr 6rem 6.5rem 6rem 6rem 6.5rem;
      }
      .bm-lb-row--head { padding: 12px 8px; }
      .bm-lb-row--head span { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: #9B9A97; }
      .bm-lb-row.is-win { background: linear-gradient(90deg, rgba(35,131,226,0.06), transparent 60%); border-radius: 8px; }
      .bm-lb-rank { font-family: 'JetBrains Mono', monospace; font-size: 0.82rem; color: #9B9A97; }
      .bm-lb-name { font-size: 1rem; font-weight: 600; display: flex; align-items: baseline; gap: 0.6rem; }
      .bm-badge { font-family: 'JetBrains Mono', monospace; font-size: 0.56rem; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; color: #fff; background: #2383E2; padding: 2px 6px; border-radius: 3px; }
      .bm-kind { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.06em; color: #9B9A97; }
      /* Score = memorization-adjusted ranking basis → the headline metric. */
      .bm-lb-score { font-size: clamp(1.4rem, 2.6vw, 1.9rem); font-weight: 700; letter-spacing: -0.02em; color: #37352F; font-feature-settings: 'tnum' 1; }
      .bm-lb-row.is-win .bm-lb-score { color: #2383E2; }
      /* Accuracy demoted to a secondary read now that Score leads. */
      .bm-lb-acc { font-size: 1.05rem; font-weight: 600; letter-spacing: -0.01em; display: flex; align-items: baseline; gap: 0.4rem; font-feature-settings: 'tnum' 1; color: #57534E; }
      .bm-lb-row.is-win .bm-lb-acc { color: #37352F; }
      .bm-lb-acc i { font-style: normal; font-size: 0.85rem; font-weight: 500; color: #9B9A97; }
      .bm-lb-frac { font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; color: #9B9A97; }
      .bm-lb-cell { font-size: 0.9rem; color: #57534E; font-feature-settings: 'tnum' 1; }

      /* cases */
      .bm-sec { margin: 72px 0 0; }
      .bm-sec h2 { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(1.5rem, 3vw, 2.1rem); margin: 8px 0 0; }
      .bm-sec p { color: #787774; font-size: 0.9rem; margin: 8px 0 0; max-width: 560px; }

      .bm-case { padding: 48px 0; border-bottom: 1px solid rgba(0,0,0,0.07); }
      .bm-case-top { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
      .bm-eyebrow { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.08em; color: #2383E2; }
      .bm-when { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.05em; color: #9B9A97; }
      .bm-anon {
        font-family: 'JetBrains Mono', monospace; font-size: 0.58rem; letter-spacing: 0.05em;
        text-transform: uppercase; color: #0F7B6C; background: rgba(15,123,108,0.10);
        padding: 2px 7px; border-radius: 4px; margin-left: 8px; cursor: help;
      }
      .bm-case-title { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(1.4rem, 2.8vw, 2rem); margin: 8px 0 0; }
      .bm-case-q { color: #57534E; font-size: 0.98rem; line-height: 1.65; font-style: italic; max-width: 740px; margin: 10px 0 0; }

      .bm-reality { margin: 24px 0; padding: 14px 18px; border-left: 3px solid #2383E2; background: #F3F9FE; border-radius: 0 8px 8px 0; }
      .bm-reality-lbl { display: block; font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.08em; color: #2383E2; margin-bottom: 6px; }
      .bm-reality-h { font-family: 'Source Serif 4', Georgia, serif; font-size: 1.25rem; margin: 0; }
      .bm-reality-detail { color: #57534E; font-size: 0.88rem; line-height: 1.6; margin: 6px 0 4px; max-width: 700px; }
      .bm-reality-src { font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; text-transform: uppercase; letter-spacing: 0.05em; color: #9B9A97; }

      /* multi-dimensional outcome scorecard */
      .bm-scorecard { margin: 14px 0 4px; padding: 12px 16px; border: 1px solid rgba(0,0,0,0.08); border-radius: 10px; background: #fff; }
      .bm-scorecard .bm-reality-lbl { color: #7a5f28; }
      .bm-sc-row { display: grid; grid-template-columns: 8.5rem 1fr auto 1.4rem; align-items: baseline; gap: 10px; padding: 6px 0; border-top: 1px solid rgba(0,0,0,0.05); }
      .bm-sc-row:first-of-type { border-top: none; }
      .bm-sc-dim { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.04em; color: #57534E; background: #f4f1ea; border-radius: 4px; padding: 2px 6px; white-space: nowrap; align-self: center; }
      .bm-sc-dim--second_order, .bm-sc-dim--distributional { color: #b45309; background: rgba(180,83,9,0.10); font-weight: 600; }
      .bm-sc-q { font-size: 0.86rem; color: #37352F; line-height: 1.5; }
      .bm-sc-actual { font-family: 'Source Serif 4', Georgia, serif; font-size: 0.95rem; font-weight: 600; color: #0f172a; white-space: nowrap; }
      .bm-sc-conf { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-left: 6px; vertical-align: middle; }
      .bm-sc-conf--high { background: #16a34a; }
      .bm-sc-conf--medium { background: #d4b872; }
      .bm-sc-conf--low { background: #cbd5e1; }
      .bm-sc-src { text-decoration: none; color: #2383E2; font-size: 0.9rem; }
      .bm-sc-src:hover { color: #1a6fc4; }

      /* per-competitor scorecard coverage chip */
      .bm-cov { font-style: normal; font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; padding: 1px 6px; border-radius: 99px; margin-left: 6px; white-space: nowrap; }
      .bm-cov--hi { color: #0F7B6C; background: rgba(15,123,108,0.12); font-weight: 600; }
      .bm-cov--lo { color: #b45309; background: rgba(180,83,9,0.10); }
      .bm-lb-cov { color: #0F7B6C; font-weight: 600; }

      /* results table (level 1) */
      .bm-res { margin-top: 18px; border: 1px solid rgba(0,0,0,0.08); border-radius: 10px; overflow: hidden; background: #fff; }
      .bm-res-row {
        display: grid; grid-template-columns: minmax(10rem, 1.2fr) minmax(9rem, 1fr) 4.5rem minmax(9rem, 1fr) auto;
        gap: 1rem; align-items: center; padding: 13px 16px;
        border-bottom: 1px solid rgba(0,0,0,0.06);
      }
      .bm-res-row:last-child { border-bottom: none; }
      .bm-res-row[data-open] { cursor: pointer; transition: background 0.15s ease-out; }
      .bm-res-row[data-open]:hover { background: #FAF9F7; }
      .bm-res-row.is-agent { background: linear-gradient(90deg, rgba(35,131,226,0.05), transparent 55%); box-shadow: inset 3px 0 0 #2383E2; }
      .bm-res-row.is-agent:hover { background: linear-gradient(90deg, rgba(35,131,226,0.09), transparent 55%); }
      .bm-res-row.is-failed { opacity: 0.45; }
      .bm-res-row--head { padding: 9px 16px; cursor: default; background: #F7F6F3; }
      .bm-res-row--head span { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; text-transform: uppercase; letter-spacing: 0.08em; color: #9B9A97; }
      .bm-res-name { font-size: 0.92rem; font-weight: 600; display: flex; align-items: baseline; gap: 0.5rem; }
      .bm-res-fc { font-feature-settings: 'tnum' 1; }
      .bm-res-fc b { font-size: 1.05rem; font-weight: 700; color: #1a6fc4; }
      .bm-res-ci { display: block; font-family: 'JetBrains Mono', monospace; font-size: 0.62rem; color: #9B9A97; margin-top: 2px; }
      .bm-res-conf { font-family: 'JetBrains Mono', monospace; font-size: 0.76rem; color: #57534E; font-feature-settings: 'tnum' 1; }
      .bm-res-cal { font-style: normal; font-size: 0.62rem; color: #2383E2; margin-left: 3px; }
      .bm-res-why { font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; color: #9B9A97; }
      .bm-verd { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
      .bm-gap {
        font-style: normal; font-family: 'JetBrains Mono', monospace; font-size: 0.56rem;
        letter-spacing: 0.05em; text-transform: uppercase; padding: 2px 6px; border-radius: 4px;
      }
      .bm-gap--low { color: #0F7B6C; background: rgba(15,123,108,0.10); }
      .bm-gap--medium { color: #B45309; background: rgba(180,83,9,0.10); }
      .bm-gap--high { color: #DC2626; background: rgba(220,38,38,0.10); }
      .bm-res-acts { display: flex; gap: 6px; justify-content: flex-end; }
      .bm-res-btn {
        font-family: 'JetBrains Mono', monospace; font-size: 0.6rem; letter-spacing: 0.05em; text-transform: uppercase;
        color: #57534E; background: #fff; border: 1px solid rgba(0,0,0,0.14);
        padding: 6px 11px; border-radius: 6px; cursor: pointer; transition: all 0.15s ease-out; white-space: nowrap;
      }
      .bm-res-btn:hover { border-color: rgba(0,0,0,0.3); color: #37352F; }
      .bm-res-btn--proc { color: #2383E2; border-color: rgba(35,131,226,0.4); }
      .bm-res-btn--proc:hover { border-color: #2383E2; background: rgba(35,131,226,0.06); }

      /* drill-down modal (levels 2 & 3) */
      .bm-modal { position: fixed; inset: 0; z-index: 300; display: none; }
      .bm-modal.is-open { display: block; }
      .bm-modal-bg { position: absolute; inset: 0; background: rgba(15, 23, 42, 0.35); backdrop-filter: blur(4px); }
      .bm-modal-panel {
        position: absolute; inset: 4vh 0 0 0; margin: 0 auto; max-width: 900px; width: min(94vw, 900px);
        background: #fff; border: 1px solid rgba(0,0,0,0.10); border-bottom: none;
        border-radius: 14px 14px 0 0; box-shadow: 0 -8px 40px rgba(15,23,42,0.12);
        display: flex; flex-direction: column; max-height: 96vh;
        animation: bmUp 0.35s cubic-bezier(0.16, 1, 0.3, 1);
      }
      @keyframes bmUp { from { transform: translateY(4vh); opacity: 0; } to { transform: none; opacity: 1; } }
      .bm-modal-top {
        display: flex; align-items: center; justify-content: space-between; gap: 1rem;
        padding: 16px 26px; border-bottom: 1px solid rgba(0,0,0,0.07); flex-wrap: wrap;
      }
      .bm-modal-case { font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; text-transform: uppercase; letter-spacing: 0.06em; color: #787774; }
      .bm-modal-case b { color: #37352F; font-weight: 700; }
      .bm-modal-x {
        background: #fff; border: 1px solid rgba(0,0,0,0.14); color: #787774; border-radius: 6px;
        font-size: 0.8rem; line-height: 1; padding: 7px 11px; cursor: pointer; font-family: inherit;
      }
      .bm-modal-x:hover { color: #37352F; border-color: rgba(0,0,0,0.3); }
      .bm-modal-tabs { display: flex; gap: 0; padding: 0 26px; border-bottom: 1px solid rgba(0,0,0,0.07); }
      .bm-modal-tab {
        font-family: 'JetBrains Mono', monospace; font-size: 0.64rem; letter-spacing: 0.08em; text-transform: uppercase;
        color: #9B9A97; background: none; border: none; border-bottom: 2px solid transparent;
        padding: 12px 0; margin-right: 26px; cursor: pointer;
      }
      .bm-modal-tab:hover { color: #37352F; }
      .bm-modal-tab.is-on { color: #37352F; border-bottom-color: #fb7c4d; }
      .bm-modal-body { overflow-y: auto; padding: 26px; overscroll-behavior: contain; }

      /* flip the shared .lwr report cards + process replay to LIGHT via the
         CSS variables report.css already reads, plus its hardcoded greys */
      .bm-modal-body, .bm-screen .lwr-card {
        --bg-surface: #ffffff; --border-light: rgba(0,0,0,0.08); --border-med: rgba(0,0,0,0.16);
        --text-main: #37352F; --text-muted: #787774;
        --font-sans: 'Inter', system-ui, sans-serif; --font-mono: 'JetBrains Mono', monospace;
      }
      .bm-screen .lwr-card { --lwr-accent: #2383E2; --lwr-accent-lt: #1a6fc4; }
      .bm-modal-body .lwr-angle-body p { color: #44403C; }
      .bm-modal-body .lwr-subhead { color: #37352F !important; }
      .bm-modal-body .lwr-angle p, .bm-modal-body .lwr-impacts li,
      .bm-modal-body .lwr-proc-b p { color: #57534E; }
      .bm-modal-body .lwr-assess, .bm-modal-body .lwr-kf li { color: #44403C; }
      .bm-modal-body .lwr-persp { color: #78716C !important; }
      .bm-modal-body .lwr-summary, .bm-modal-body .lwr-exec p { color: #37352F; }
      .bm-modal-body .lwr-angle-name { color: #1a6fc4; }
      .bm-modal-body .lwr-mag { color: #9B9A97; }
      .bm-modal-body .lwr-risk { color: #B45309; }
      .bm-modal-body .lwr-cross { border-left-color: #2383E2; }
      .bm-modal-body .lwr-cross p { color: #1a6fc4; }
      .bm-modal-body .lwr-forecast-v b { color: #1a6fc4; }
      .bm-modal-body .lwr-facts pre, .bm-modal-body .lwr-facts-pre {
        background: #F7F6F3; color: #57534E; border-color: rgba(0,0,0,0.08);
      }
      .bm-screen .lwr-verdict.is-hit { color: #0F7B6C; }
      .bm-screen .lwr-verdict.is-miss { color: #DC2626; }
      .bm-modal-body .lwr-tag--agent { color: #2383E2; }
      .bm-modal-body .lwr-rank { background: #2383E2; }
      .bm-modal-body .lwr-proc-t { color: #37352F; }

      .bm-foot { text-align: center; padding: 72px 0 0; }
      .bm-foot h2 { font-family: 'Source Serif 4', Georgia, serif; font-size: clamp(1.6rem, 3.5vw, 2.4rem); margin: 0 0 18px; }

      @media (max-width: 760px) {
        .bm-lb-row { grid-template-columns: 2rem 1fr 5rem; }
        .bm-lb-row .bm-lb-cell, .bm-lb-row .bm-lb-acc { display: none; }
        .bm-res-row { grid-template-columns: 1fr auto; row-gap: 6px; }
        .bm-res-row--head, .bm-res-conf { display: none; }
        .bm-modal-panel { inset: 2vh 0 0 0; width: 100vw; border-radius: 12px 12px 0 0; }
      }
    </style>

    <nav class="bm-nav">
      <button class="bm-logo" data-go="home">LokaWorld</button>
      <div class="bm-nav-right">
        <button class="bm-link" data-section="uc">Use Cases</button>
        <button class="bm-cta" data-act="start">Start simulation →</button>
      </div>
    </nav>

    <main class="bm-page">
      <div class="bm-narrow">
        <header class="bm-hero">
          <span class="bm-mono">Benchmark · predicted before, proven after</span>
          <h1 class="bm-title">LokaWorld <em>vs.</em> frontier models</h1>
          <p class="bm-sub">We ask real historical questions <em>before the outcome was known</em> and have every competitor commit to a number. LokaWorld runs a live multi-agent simulation across stakeholders; the raw models answer in a single shot. Every forecast is laid beside reality and scored — open any row for the full report and the simulation that produced it. <strong>Rank is by memorization-adjusted score</strong>: accuracy discounted by how much a competitor's edge vanishes once the names are scrubbed, so genuine forward reasoning beats reciting a known outcome.</p>
          <div class="bm-note"><b>Anonymized prompts.</b> Every competitor answers a de-identified version of each question — names that would let a model recite the known outcome are scrubbed, while every number and constraint is preserved. Predictions come from live runs (LokaWorld via multi-agent simulation, raw models single-shot); real outcomes and sources are the historical record. Forecasts that hit the recorded outcome <b>exactly</b> (0% error) are flagged: on famous events that pattern indicates training-data recall, not forward reasoning.</div>
        </header>

        ${leaderboardHTML()}

        <div class="bm-sec">
          <span class="bm-mono">Case results</span>
          <h2>Every forecast, scored against reality.</h2>
          <p>Reality first, then each competitor's call. Open a row to read the full report — and for LokaWorld, to replay the simulation behind it.</p>
        </div>

        ${BENCHMARK.map(caseHTML).join('')}

        <div class="bm-foot">
          <h2>Run your own scenario.</h2>
          <button class="bm-cta" data-act="start">Start simulation →</button>
        </div>
      </div>
    </main>

    <div class="bm-modal" aria-modal="true" role="dialog">
      <div class="bm-modal-bg" data-close></div>
      <div class="bm-modal-panel">
        <div class="bm-modal-top">
          <span class="bm-modal-case"></span>
          <button class="bm-modal-x" data-close>✕ Close</button>
        </div>
        <div class="bm-modal-tabs"></div>
        <div class="bm-modal-body"></div>
      </div>
    </div>
  `;

  // ── modal wiring ────────────────────────────────────────────────────────
  const modal = el.querySelector('.bm-modal');
  const mCase = modal.querySelector('.bm-modal-case');
  const mTabs = modal.querySelector('.bm-modal-tabs');
  const mBody = modal.querySelector('.bm-modal-body');
  let mCtx = null;

  const renderTab = (tab) => {
    if (!mCtx) return;
    mTabs.querySelectorAll('.bm-modal-tab').forEach(t =>
      t.classList.toggle('is-on', t.dataset.tab === tab));
    const covered = ((SCORECARD_COVERAGE[mCtx.c.id] || {})[mCtx.comp.id] || {}).coveredDims
      || mCtx.entry.coveredDims || [];
    mBody.innerHTML = tab === 'process'
      ? processReplayHTML(mCtx)
      : fullReportHTML({ ...mCtx, win: mCtx.comp.id === winnerId, covered });
    mBody.scrollTop = 0;
    // Hydrate the report's simulation-data charts from the captured analytics
    // (same pattern as the main report). No-op when there's no analytics.
    if (tab !== 'process') {
      const analytics = mCtx.entry.report?.sim?.analytics;
      if (analytics) {
        mBody.querySelectorAll('.inline-chart[data-chart]').forEach((host) => {
          const chartId = host.getAttribute('data-chart');
          if (!chartId || !hasChartData(chartId, analytics)) { host.style.display = 'none'; return; }
          host.innerHTML = '<canvas class="inline-chart__canvas"></canvas>';
          const canvas = host.querySelector('canvas');
          requestAnimationFrame(() => {
            try { renderInlineChart(chartId, canvas, analytics); }
            catch (e) { console.warn('benchmark chart render failed', chartId, e); }
          });
        });
      }
    }
  };

  const openModal = (caseId, compId, tab) => {
    const c = BENCHMARK.find(x => x.id === caseId);
    const comp = COMPETITORS.find(x => x.id === compId);
    const entry = c && comp ? c.entries[comp.id] : null;
    if (!entry || isFailed(entry)) return;
    mCtx = { c, comp, entry };
    mCase.innerHTML = `<b>${esc(comp.name)}</b> · ${esc(c.entity)} · as of ${esc(c.asOf)}`;
    const hasProcess = comp.kind === 'agent' && (entry.report?.angles?.length || 0) > 0;
    mTabs.innerHTML = `
      <button class="bm-modal-tab" data-tab="report">Report</button>
      ${hasProcess ? '<button class="bm-modal-tab" data-tab="process">Simulation process</button>' : ''}`;
    mTabs.querySelectorAll('.bm-modal-tab').forEach(t =>
      t.addEventListener('click', () => renderTab(t.dataset.tab)));
    renderTab(tab === 'process' && hasProcess ? 'process' : 'report');
    modal.classList.add('is-open');
    document.documentElement.style.overflow = 'hidden';
  };

  const closeModal = () => {
    modal.classList.remove('is-open');
    document.documentElement.style.overflow = '';
    mCtx = null;
  };

  modal.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', closeModal));
  const onKey = (e) => { if (e.key === 'Escape' && modal.classList.contains('is-open')) closeModal(); };

  el.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-open]');
    if (!trigger || !el.contains(trigger)) return;
    const row = trigger.closest('.bm-res-row');
    const art = trigger.closest('.bm-case');
    if (!row || !art) return;
    e.stopPropagation();
    openModal(art.dataset.case, (trigger.dataset.comp || row.dataset.comp), trigger.dataset.open);
  });

  el.querySelectorAll('[data-go="home"]').forEach(b => b.addEventListener('click', () => onHome && onHome()));
  el.querySelectorAll('[data-act="start"]').forEach(b => b.addEventListener('click', () => onStart && onStart()));
  el.querySelectorAll('[data-section]').forEach(b => b.addEventListener('click', () => window.dispatchEvent(new CustomEvent('loka:go-section', { detail: { section: b.dataset.section } }))));

  el._onActivate = () => {
    window.scrollTo(0, 0);
    document.addEventListener('keydown', onKey);
  };
  el._onDeactivate = () => {
    document.removeEventListener('keydown', onKey);
    closeModal();
  };

  return el;
}
