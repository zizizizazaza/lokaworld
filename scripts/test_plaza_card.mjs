import test from 'node:test';
import assert from 'node:assert/strict';
import { comparisonView, exampleCard, plazaCard, plazaFeed, plazaMeta } from '../src/screens/v2/plaza_card.js';
import { CASES, localizeCase } from '../src/screens/v2/v2_data.js';

test('bundled demos retain localized comparisons, duration and an explicit example label', () => {
  for (const example of CASES) {
    for (const lang of ['zh', 'en']) {
      const c = localizeCase(example, lang);
      const card = exampleCard(c, lang);
      assert.equal(card.badge, lang === 'en' ? 'Demo' : '示例');
      assert.equal(card.meta, '▶ ' + c.duration);
      assert.equal(card.left, c.compare.left);
      assert.equal(card.right, c.compare.right);
      assert.deepEqual(card.chart, { type: 'split', pct: c.compare.pct });
      assert.equal(plazaCard({ ...c, _isReal: true }, lang).chart, null);
    }
  }
});

function run(id, slots = {}, extra = {}) {
  return { id, projectId: 'project-' + id, scope: 'personal', cats: ['personal'],
    plaza: plazaMeta({ slots: { event: '练习钢琴，每天投入 2 小时', target: '考级', metric: '通过率',
      horizon: '6 个月', ...slots } }), ...extra };
}

test('same inputs group by question, independent of result, keeping all reports reachable', () => {
  const runs = [run('new', {}, { stat: '56%' }), run('other', { target: '比赛' }),
    run('old', { event: '每天投入2h 练习钢琴' }, { stat: '51%' }), run('older')];
  const feed = plazaFeed(runs, [], 'all');
  assert.deepEqual(feed.map(x => [x.item.id, x.others.length]), [['new', 2], ['other', 0]]);
  const { item, others } = feed[0];
  const { rows, common } = comparisonView([item, ...others], 'zh');
  assert.equal(common, false);
  assert.deepEqual(rows.map(row => row.id), ['project-new', 'project-old', 'project-older']);
  assert.equal(rows[0].stat, '56%');
  assert.equal(rows[1].stat, '51%');
  assert.equal(feed.length, 2);
});

test('comparison summarizes identical displayed results only when their metrics agree', () => {
  const metric = { kind: 'probability', label_en: 'Renewal', unit: '%', tier: 'direct' };
  const a = run('a', {}, { metric, stat: '22%' });
  const b = run('b', {}, { metric, stat: '22%' });
  a.plaza = plazaMeta({ created_at: '2026-09-21T14:00:00Z', agents: 17, rounds: 3 });
  const { rows, common } = comparisonView([a, b], 'en');
  assert.equal(common, true);
  assert.match(rows[0].details, /2026/);
  assert.equal(rows[0].differences, '17 agents · 3 rounds');
  assert.equal(rows[1].details, '#b');
  for (const change of [{ unit: 'pt' }, { tier: 'conditional' }, { label_en: 'Churn' }, { horizon: '2y' }]) {
    assert.equal(comparisonView([a, { ...b, metric: { ...metric, ...change } }], 'en').common, false);
  }
  assert.equal(comparisonView([a, { ...b, stat: '23%' }], 'en').common, false);
  assert.equal(comparisonView([a, { ...b, bars: [{ label: 'Plan B', val: '22%' }] }], 'en').common, false);
});

test('shared context appears once; run-specific group sizes and assumptions remain visible', () => {
  const metric = { kind: 'range', tier: 'conditional', label_zh: '每日产量', requested_zh: '按期交货率',
    reason_zh: '缺少订单分布。', unit: '件' };
  const create = (id, cohorts) => {
    const c = run(id, { event: '设备每天运转 6 小时', target: '生产线', metric: '交付概率' },
      { metric, stat: '10–20 件', insight: '假设设备利用率不变。' });
    c.plaza = plazaMeta({ slots: c.plaza.slots, agents: 16, rounds: 5, cohort_count: cohorts, source_count: 2 });
    return c;
  };
  const a = create('a', 5);
  const b = create('b', 8);
  const view = comparisonView([a, b], 'zh');
  assert.deepEqual(view.conditions.map(pair => pair[1]), [
    '设备每天运转 6 小时', '生产线', '按期交货率 · 6 个月', '16 位智能体 · 5 轮讨论 · 2 条引用',
  ]);
  assert.deepEqual(view.rows.map(row => row.differences), ['5 类模拟人群', '8 类模拟人群']);
  assert.equal(view.explanation, a.insight);
  assert.equal(view.reason, metric.reason_zh);
  b.insight = '假设加班。';
  assert.equal(comparisonView([a, b], 'zh').explanation, '');
});

test('different constraints, negative qualifications and incomplete inputs never collapse', () => {
  const items = [run('0'), run('1', { event: '练习钢琴，每天投入3h' }), run('2', { horizon: '8 个月' }),
    run('3', { metric: '得分' }), run('4', { plans: ['甲', '乙'] }), run('5', { currency: 'EUR' }),
    run('6', {}, { scope: 'world' }), run('7', {}, { seed: '不同材料' }), run('8', { event: '每天投入不到2小时练习钢琴' }),
    run('9', { event: 'A pays B $420' }), run('10', { event: 'B pays A $420' }),
    run('11', { event: 'A pays B $240' }), run('12', { target: '' }), run('13', { target: '' })];
  assert.equal(plazaFeed(items, [], 'all').length, items.length);
});

test('a category selects its own representative, then pending runs, then matching demos', () => {
  const pending = run('archive', {}, { bilingual: { en: { historical_warning: 'invalid' } } });
  const unknown = run('unknown', {}, { metric: { status: 'insufficient' } });
  const active = run('current', {}, { metric: { status: 'conditional' } });
  const items = [pending, run('different-tab', {}, { cats: ['cashflow'] }), unknown, active];
  const demos = [run('demo'), run('demo2', {}, { cats: ['cashflow'] })];
  const ids = cat => plazaFeed(items, demos, cat).map(x => x.item.id);
  assert.deepEqual(ids('personal'), ['current', 'archive', 'unknown', 'demo']);
  assert.deepEqual(ids('all'), ['different-tab', 'archive', 'unknown', 'demo', 'demo2']);
  assert.deepEqual(ids('world'), []);
  assert.equal(plazaFeed([], CASES, 'all').length, CASES.length);
});

test('binary outcomes retain extreme values, without visual minimums', () => {
  const metric = { kind: 'probability', label_en: 'Renewal' };
  for (const pct of [0, 0.1, 67.3, 100]) {
    const card = plazaCard({ metric, stat: pct + '%' }, 'en');
    assert.deepEqual(card.chart, { type: 'split', pct });
    assert.equal(card.right, 'Other ' + Number((100 - pct).toFixed(1)) + '%');
  }
  for (const stat of ['-3%', '102%', '≥80%', '12–16%']) {
    assert.equal(plazaCard({ metric, stat }, 'en').chart, null);
  }
  assert.equal(plazaCard({ metric: { kind: 'change_pct' }, stat: '32%' }, 'zh').chart, null);
});

test('ranges have two endpoints relative to zero, with units and no invented median', () => {
  const metric = { kind: 'range', status: 'conditional', unit: 'EUR/month', label_zh: '月收入' };
  const card = plazaCard({ metric, stat: '€600–2,400' }, 'zh');
  assert.equal(card.stat, '€600–2,400/月');
  assert.deepEqual(card.chart, { type: 'interval', from: 25, to: 100 });
  assert.equal(card.right, '情景测算');
  const negative = { kind: 'range', label_en: 'Decline in volume (scenario)' };
  assert.equal(plazaCard({ metric: negative, stat: '2.1–8.4%' }, 'en').tone, 'neg');
  assert.deepEqual(plazaCard({ metric: negative, stat: '−20% to −5%' }, 'en').chart, null);
  assert.deepEqual(plazaCard({ metric: negative, stat: '−20%–−5%' }, 'en').chart,
    { type: 'interval', from: 0, to: 75 });
  for (const stat of ['≥12', '9–1', '$1–€9', '8–8', '3/box']) {
    assert.equal(plazaCard({ metric, stat }, 'zh').chart, null);
  }
});

test('keep solver order and separate denominators for probability, rank and cost comparisons', () => {
  const bars = [46, 39, 15].map((raw_num, i) => ({ label: 'Plan ' + i, raw_num, val: raw_num + '%' }));
  const result = plazaCard({ bars, metric: { kind: 'rank_probability' }, stat: '46%' }, 'en');
  assert.deepEqual(result.chart, { type: 'pair', widths: [46, 39] });
  assert.equal(result.rightValue, '39%');
  const cost = plazaCard({ stat: '£3', metric: { kind: 'amount' },
    bars: [{ label: 'Walk', raw_num: 3, val: '£3' }, { label: 'Bus', raw_num: 12, val: '£12' }] }, 'en');
  assert.equal(cost.left, 'Walk');
  assert.deepEqual(cost.chart.widths, [25, 100]);
});

test('ignore synthesized comparison, timings and counts; use supplied localized metadata', () => {
  const c = { _isReal: true, stat: '3 months', agents: 100, duration: '0:45',
    compare: { left: 'fallback', right: 'example', pct: 62 }, plaza: plazaMeta({}) };
  assert.equal(plazaCard(c, 'en').chart, null);
  assert.equal(plazaCard(c, 'zh').meta, '');
  const compare = { left: 'Fast', right: 'Slow', pct: 3 };
  c.plaza = plazaMeta({ rounds: 7, en: { compare } });
  assert.equal(plazaCard(c, 'en').chart.pct, 3);
  assert.equal(plazaCard(c, 'zh').meta, '7 轮');
  c.videoReady = true;
  assert.equal(plazaCard(c, 'en').meta, '▶ Video');
  c.plaza = plazaMeta({ video_duration_s: 128.3 });
  assert.equal(plazaCard(c, 'en').meta, '▶ 2:08');
});

test('historical cards retain safe questions, suppress comparisons and respect locale', () => {
  const c = { _isReal: true, id: 'ABCD', historical_warning: 'Recheck', metric: {
    kind: 'probability', status: 'insufficient', label_zh: '历史结果待核验', label_en: 'Archived estimate' },
    bilingual: { zh: { title: '历史结果待核验', stat: '待验证' }, en: { title: 'Archived estimate', stat: 'Unrated' } },
    plaza: plazaMeta({ scenario: '新店能存活多久？', compare: { left: 'A', right: 'B', pct: 20 } }) };
  const zh = plazaCard(localizeCase(c, 'zh'), 'zh');
  assert.equal(zh.title, '新店能存活多久？');
  assert.equal(zh.chart, null);
  assert.equal(plazaCard(localizeCase(c, 'en'), 'en').title, 'Archived estimate · #ABCD');
  c.plaza.question = '存活率 -32%';
  assert.doesNotMatch(plazaCard(localizeCase(c, 'zh'), 'zh').title, /-32/);
});
