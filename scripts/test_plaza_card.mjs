import test from 'node:test';
import assert from 'node:assert/strict';
import { exampleCard, plazaCard, plazaMeta } from '../src/screens/v2/plaza_card.js';
import { CASES, localizeCase } from '../src/screens/v2/v2_data.js';

test('bundled demos retain localized comparisons, duration and an explicit example label', () => {
  for (const example of CASES) {
    for (const lang of ['zh', 'en']) {
      const c = localizeCase(example, lang);
      const card = exampleCard(c, lang);
      assert.equal(card.meta, (lang === 'en' ? 'Demo' : '示例') + ' · ▶ ' + c.duration);
      assert.equal(card.left, c.compare.left);
      assert.equal(card.right, c.compare.right);
      assert.deepEqual(card.chart, { type: 'split', pct: c.compare.pct });
      assert.equal(plazaCard({ ...c, _isReal: true }, lang).chart, null);
    }
  }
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
