// node --test scripts/test_v2_publication.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { comparisonSetup, sandboxRoles, scenarioPlan, slotsToHorizon } from '../src/screens/v2/comparison.js';
import { setActiveRun, getActiveRun } from '../src/lib/participation_state.js';
import { guardArchive, matrixView, buildPublication, completeProse, metricView, metricBasis, publicationFields, reportSources, sensitivityPoints, stripMdHeadingPrefix } from '../src/screens/v2/publication.js';
import { localizeCase } from '../src/screens/v2/v2_data.js';

test('metric basis distinguishes observations, assumptions and unverified metrics', () => {
  const metric = { status: 'scenario' };
  assert.equal(metricBasis(metric, 'zh'), '情景假设');
  assert.equal(metricBasis({ ...metric, basis: 'sample' }, 'zh'), '历史样本');
  assert.equal(metricBasis({ ...metric, basis: 'benchmark' }, 'en'), 'Public benchmarks');
  assert.equal(metricBasis({ ...metric, basis: 'history' }, 'zh'), '历史序列');
  assert.equal(metricBasis({ status: 'insufficient', basis: 'history' }, 'zh'), '');
});

test('preview never borrows roles from example or previous run', () => {
  const active = { insts: [{ name: 'Example' }], cohorts: [{ w: '64%' }] };
  const empty = { insts: [], cohorts: [] };
  assert.deepEqual(sandboxRoles({ active, analyzingTopic: true }), empty);
  assert.deepEqual(sandboxRoles({ active }), empty);
  const customCohorts = [{ name: 'Alumni' }];
  assert.deepEqual(sandboxRoles({ active, customCohorts, analyzedInsts: ['School'] }),
    { insts: ['School'], cohorts: customCohorts });
  assert.deepEqual(sandboxRoles({ resuming: true, customCohorts }, ['old']), empty);
});

test('reconnection persists tier without storing question or plan data', () => {
  const previous = globalThis.localStorage;
  let value;
  try {
    globalThis.localStorage = { setItem: (_, v) => { value = v; }, getItem: () => value };
    setActiveRun('r', { workflow_id: 'w', question: 'private' }, 'fast');
    assert.equal(getActiveRun().v2Tier, 'fast');
    assert.ok(!value.includes('private'));
    assert.equal(getActiveRun().publishPublic, false);
    setActiveRun('r', {}, 'std', true);
    assert.equal(getActiveRun().publishPublic, true);
    setActiveRun('r', {}, 'std', false);
    assert.equal(getActiveRun().publishPublic, false);
    setActiveRun('other', null);
    assert.equal(getActiveRun().v2Tier, undefined);
  } finally {
    globalThis.localStorage = previous;
  }
});

test('guard historical bilingual cards and preserve genuine deltas', () => {
  const card = { title: '留存率−8%', stat: '-2%', en: { stat: '-2%', title: 'Retention rate' } };
  assert.equal(guardArchive(card).en.stat, 'Unrated');
  assert.equal(guardArchive(card).stat, '待验证');
  assert.equal(card.stat, '-2%');
  for (const title of ['Change in survival rate', '存活率同比下降', 'profit']) {
    const delta = { title, stat: '-2%' };
    assert.equal(guardArchive(delta), delta);
  }
});

test('hide uninformative columns and preserve zeroes', () => {
  const m = matrixView([{ name: 'A', w: 'unknown', meta: null, d: 'unknown' },
    { name: 'B', w: '0%', d: '观察', meta: '约束待确认' }], 'zh');
  assert.deepEqual(m.columns, [0, 1, 2]);
  assert.deepEqual(m.rows[0], ['A', '参与方', '行为待确认', '约束待确认']);
});

test('observation periods are never silently rounded to weeks or years', () => {
  assert.equal(slotsToHorizon({ horizon: '18 个月' }), '18m');
  assert.equal(slotsToHorizon('90 days'), '90d');
  assert.equal(slotsToHorizon('12 months'), '12m');
  assert.equal(slotsToHorizon('5 years'), '5y');
  assert.equal(slotsToHorizon('2 小时'), '2h');
  assert.equal(slotsToHorizon('周五17:00至19:00'), '2h');
  assert.equal(slotsToHorizon('半年'), '6m');
  assert.equal(slotsToHorizon('当天'), '1d');
  assert.equal(slotsToHorizon('not specified'), null);
});

test('comparison editor distinguishes ranking, cash flow and unrelated questions', () => {
  const en = comparisonSetup({ event: 'I have $5K', target: 'Micro-SaaS vs templates vs SMB custom', metric: 'win rate' }, 'personal');
  assert.deepEqual(en, { kind: 'rank', currency: 'USD', labels: ['Micro-SaaS', 'templates', 'SMB custom'] });
  const zh = comparisonSetup({ event: '副业', target: 'Micro-SaaS、模板与 SMB 定制', metric: '正现金流概率' }, 'personal');
  assert.deepEqual(zh, { kind: 'positive', currency: '', labels: ['Micro-SaaS', '模板', 'SMB 定制'] });
  assert.equal(comparisonSetup({ target: '骑手与司机', metric: '存活率变化' }, 'world'), null);
  for (const metric of ['净现金流变化', '每月净收益', '正现金流概率提升多少个百分点', '月度胜率', 'change in win rate', 'monthly net cash flow']) {
    assert.equal(comparisonSetup({ event: '副业', target: 'A vs B', metric }, 'personal'), null);
  }
  assert.equal(comparisonSetup({ event: 'Tennis match', target: 'A vs B', metric: 'win rate' }, 'personal'), null);
});

test('zero inputs are explicit, missing assumptions have no synthetic defaults', () => {
  assert.deepEqual(scenarioPlan('A', '', {}), { label: 'A' });
  assert.deepEqual(scenarioPlan('B', 'USD', { base_return: '200', cost: '0', conversion: '1.5', risk: '0' }),
    { label: 'B', currency: 'USD', base_return: 200, cost: 0, conversion: 0.015, risk: 0 });
});

test('article, report markdown and empty bars come from the selected language', () => {
  const en = {
    ...publicationFields({
      article: { title: 'An article', lead: 'A lead.', sections: [{ heading: 'Why', body: 'An example.' }], closing: 'The next step.' },
      report_markdown: '## English report', content_version: 3,
    }),
    bars: [],
  };
  const c = localizeCase({ _isReal: true, title: '报告标题', bars: [{ label: '旧' }], bilingual: { en } }, 'en');
  assert.equal(buildPublication(c, 'en').plain, 'An article\n\nA lead.\n\nWhy\n\nAn example.\n\nThe next step.');
  assert.equal(c.report_markdown, '## English report');
  assert.deepEqual(c.bars, []);
});

test('legacy extracts drop headings, table rows, leaked instructions and partial words', () => {
  assert.equal(stripMdHeadingPrefix('  ## 1. Conclusion  '), '');
  assert.equal(stripMdHeadingPrefix('## 1. Conclusion\nActual content.'), 'Actual content.');
  assert.equal(completeProse('## Heading\n| 11 | 22 |\nFirst sentence.\nshow what simulated customers say\nSecond sentence. Cut on a reviewe'), 'First sentence. Second sentence.');
  assert.equal(completeProse('完整一句。下一句话没有写完'), '完整一句。');
  assert.equal(completeProse('Incomplete (note.'), '');
  assert.equal(completeProse('Too long a sentence.', 8), '');
});

test('archived negative win rates never re-enter the article or the sensitivity preview', () => {
  const c = {
    historical_warning: 'Rerun before citing.', title: 'Options',
    article: { title: 'Old content', sections: [{ body: 'Win rate -26%.' }] },
    report6: { sec5_sensitivity: { points: [{ pct: 0, val: '-26%' }] } },
  };
  const view = buildPublication(c, 'en');
  assert.equal(view.authored, false);
  assert.equal(view.plain, 'Options\n\nRerun before citing.');
  assert.deepEqual(sensitivityPoints(c), []);
});

test('sensitivity uses supplied points without generating intermediate estimates', () => {
  assert.deepEqual(sensitivityPoints({}), []);
  const c = { report6: { sec5_sensitivity: { points: [{ pct: 0, val: '0%' }, { pct: 60, val: '33%' }] } } };
  assert.deepEqual(sensitivityPoints(c).map(p => [p.axis, p.value]), [['0%', '0%'], ['60%', '33%']]);
});

test('conditional ranges use the measured unit and retain the original question separately', () => {
  const metric = {
    tier: 'conditional', label_zh: '回本单量', label_en: 'Orders to break even',
    requested_zh: '胜率', requested_en: 'Win rate', reason_zh: '缺少订单分布。',
  };
  const c = {
    metric, stat: '20–41 单', bars: [{ label: 'A', val: '20–41 单' }],
    article: { title: '回本门槛', sections: [{ body: '在这些条件下，回本需要 20–41 单。' }] },
    report6: { sec5_sensitivity: { points: [{ pct: 0, val: '99%' }] } },
  };
  assert.deepEqual(metricView(c, 'zh'), {
    conditional: true, caption: '条件情景 · 回本单量', label: '回本单量',
    requested: '胜率', reason: '缺少订单分布。', value: '20–41 单',
  });
  assert.deepEqual(sensitivityPoints(c), []);
  assert.equal(buildPublication(c, 'zh').plain, '回本门槛\n\n条件情景 · 回本单量\n\n在这些条件下，回本需要 20–41 单。');
  const en = metricView({ stat: '≥ 24 orders', metric: { ...metric, tier: undefined, status: 'conditional' } }, 'en');
  assert.equal(en.caption, 'Conditional scenario · Orders to break even');
  assert.equal(en.requested, 'Win rate');
  assert.equal(en.value, '≥ 24 orders');
  const direct = metricView({ ...c, metric: { tier: 'direct', label_en: 'Gross sales' }, stat: '$40', bars: [{ label: 'A', val: '$40' }] }, 'en');
  assert.equal(direct.caption, 'A · Gross sales');
  assert.equal(metricView({ metric: { tier: 'qualitative', status: 'insufficient' }, stat: 'Unrated' }, 'en').conditional, false);
});

test('report sources show the actual host and reject invalid, duplicate and credential-bearing links', () => {
  assert.deepEqual(reportSources({ sources: 'unexpected' }), []);
  const links = reportSources({ sources: [
    { title: 'Example', url: 'https://example.com' }, { title: 'Repeat', url: 'https://example.com/' },
    { url: 'https://example.org/doc' }, { url: 'https://author@example.net' },
    { url: 'javascript:alert(1)' }, { url: 'data:text/html,hi' }, { url: 'bad' }, null,
  ] });
  assert.deepEqual(links, [
    { title: 'Example', host: 'example.com', url: 'https://example.com/' },
    { title: 'example.org', host: 'example.org', url: 'https://example.org/doc' },
  ]);
});


test('article copy keeps one clickable reference and separates inputs from background', () => {
  const article = { title: 'Offer', lead: 'A trial.', sections: [{ heading: 'Cost', body: 'Time matters.' }],
    source_note: 'Search snippets only.', sources: [
      { title: 'Pricing', url: 'https://example.org/pricing',
        notes: ['[S1] Calculation input · USD 20', '[S2] Context only · 8%'] },
      { title: 'Skipped', url: 'https://example.org/private?token=secret' },
      { title: 'Local', url: 'https://127.0.0.1/pricing' },
    ] };
  const { evidence, plain } = buildPublication({article}, 'en');
  assert.equal(evidence.sources.length, 1);
  assert.match(plain, /Search snippets only\./);
  assert.match(plain, /\[S1\] Calculation input · USD 20\n\[S2\] Context only · 8%/);
  assert.equal(plain.split('https://example.org/pricing').length, 2);
  assert.doesNotMatch(plain, /secret|127\.0/);
  const noHits = buildPublication({article: {...article, source_note: '检索未找到相关资料。', sources: []}}, 'zh');
  assert.match(noHits.plain, /依据与适用范围\n\n检索未找到相关资料。/);
});
