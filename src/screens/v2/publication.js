// Presentation only. All numbers, including sensitivity values, come from the run.
// Older servers can return unscreened bilingual cards during a rolling deployment.
export function guardArchive(item) {
  if (item.content_version >= 3 || item.historical_warning) return item;
  const invalid = [item, item.zh, item.en].some(pack => {
    const match = String(pack?.stat || '').match(/^\s*([+−-]?\s*\d+(?:\.\d+)?)\s*[%％]\s*$/);
    if (!match) return false;
    const n = Number(match[1].replace('−', '-').replace(/\s/g, ''));
    if (n >= 0 && n <= 100) return false;
    return [pack.title, pack.slots?.metric, pack.report6?.sec1_summary?.assumptions?.metric].some(s =>
      /胜率|成功率|存活率|生存率|概率|留存率|通过率|转化率|probability|(?:win|survival|pass|retention|conversion)[ -]rate/i.test(s)
      && !/变动|变化|降幅|涨跌|增幅|下降|上升|提高|降低|同比|环比|relative|change|shift|delta|decline|drop|increase|decrease|falls?/i.test(s));
  });
  if (!invalid) return item;
  const metric = { kind: 'probability', status: 'insufficient', unit: '%',
    label_zh: '历史结果待核验', label_en: 'Archived estimate' };
  function clean(pack, en) {
    const warning = en ? 'Rerun before citing this out-of-range probability.' : '历史报告的概率超出范围，请重新推演后再引用。';
    return { ...pack, metric, title: en ? metric.label_en : metric.label_zh,
      stat: en ? 'Unrated' : '待验证', historical_warning: warning, insight: warning, sub: warning,
      tone: 'muted', neg: false, bars: [], compare: null, article: null, quotes: [], copy: {}, scenes: [] };
  }
  return { ...clean(item, false), zh: item.zh && clean(item.zh, false), en: item.en && clean(item.en, true) };
}

export function matrixView(entries, lang) {
  const missing = lang === 'en'
    ? ['', 'Participant', 'Behavior unconfirmed', 'Constraints unconfirmed']
    : ['', '参与方', '行为待确认', '约束待确认'];
  const rows = entries.map(r => [r.name, r.w, r.d, r.meta].map((value, i) => {
    const text = String(value ?? '').trim();
    return !text || /^(unknown|none|undefined|null|n\/?a|tbd|[-–—]+|未知|待定|不详|暂无)$/i.test(text)
      ? missing[i] : text;
  })).filter(row => row[0]);
  const columns = [0, 1, 2, 3].filter(i => i === 0 || rows.some(row => row[i] !== missing[i]));
  return { rows, columns };
}

export function publicationFields(source, fallback = {}) {
  return {
    content_version: source.content_version ?? fallback.content_version,
    metric: typeof source.metric === 'object' && source.metric ? source.metric : fallback.metric,
    historical_warning: source.historical_warning || fallback.historical_warning || '',
    // Do not populate one language with the other language's editorial copy.
    article: source.article ?? null,
    report_markdown: source.report_markdown || '',
  };
}

// Do not parse a scenario range as a single value or attach it to the
// probability the user originally requested. Preserve the solver's formatting.
export function isConditional(metric) {
  return metric?.tier === 'conditional' || metric?.status === 'conditional';
}

export function metricBasis(metric, lang) {
  if (metric?.status !== 'scenario') return '';
  const en = lang === 'en';
  switch (metric.basis) {
    case 'sample': return en ? 'Historical sample' : '历史样本';
    case 'history': return en ? 'Historical series' : '历史序列';
    case 'benchmark': return en ? 'Public benchmarks' : '公开基准';
    default: return en ? 'Assumptions' : '情景假设';
  }
}

export function metricView(c, lang) {
  const m = c.metric;
  const en = lang === 'en';
  const conditional = isConditional(m);
  const label = m?.['label_' + lang] || (en ? 'Result' : '推演结果');
  const requested = m?.['requested_' + lang] || c.slots?.metric || '';
  const reason = m?.['reason_' + lang] || '';
  const heading = en ? 'Conditional scenario' : '条件情景';
  const leaders = m && m.status !== 'insufficient' && !conditional
    ? (c.bars || []).filter(b => b.val === c.stat).map(b => b.label) : [];
  const caption = conditional ? [heading, label].join(' · ') : [...leaders, label].join(' · ');
  const value = String(c.stat ?? '');
  return { conditional, caption, label, requested, reason, value };
}

export function reportSources(section) {
  const seen = new Set();
  const links = [];
  for (const source of Array.isArray(section?.sources) ? section.sources : []) {
    if (typeof source?.url !== 'string') continue;
    let url;
    try { url = new URL(source.url); } catch { continue; }
    if (url.protocol !== 'https:' || url.username || url.password || url.port || seen.has(url.href)) continue;
    if (!url.hostname.includes('.') || /(?:\.(?:internal|local|localhost)\.?$|^[\d.]+$)/i.test(url.hostname)) continue;
    const privateField = /token|session|auth|secret|password|signature|credential|access[_-]?key|api[_-]?key|^key$|^sig$/i;
    if ([...url.searchParams.keys(), url.hash].some(key => privateField.test(key))) continue;
    seen.add(url.href);
    const notes = Array.isArray(source.notes) ? source.notes.filter(s => typeof s === 'string' && s.trim()) : [];
    links.push({ url: url.href, host: url.host, title: String(source.title || '').trim() || url.host,
      ...(notes.length ? { notes } : {}) });
  }
  return links;
}

export function evidenceView(section, lang) {
  const sources = reportSources(section);
  const notice = typeof section?.source_note === 'string' ? section.source_note.trim() : '';
  const heading = lang === 'en' ? 'Sources and scope' : '依据与适用范围';
  const plain = notice || sources.length
    ? [heading, notice, ...sources.map(s => [s.title, s.url, ...(s.notes || [])].join('\n'))]
        .filter(Boolean).join('\n\n')
    : '';
  return { heading, notice, sources, plain };
}

export function stripMdHeadingPrefix(text) {
  return String(text || '').trim()
    .replace(/^#{1,6}\s*(?:\d+\.?\s*)?(?:Conclusion|Executive Summary|Summary|结论|核心结论)\s*[:：-]?\s*/i, '')
    .replace(/^#{1,6}\s+/gm, '').trim();
}

// Legacy reports sometimes contain a prompt, a partial last word or a raw
// Markdown table in a paragraph. Keep only whole sentences from prose.
export function completeProse(text, limit = 520) {
  const lines = String(text || '').split(/\r?\n/).map(line => line.trim())
    .filter(line => !/^(?:#{1,6} |[|]|show what simulated|system prompt|instructions?:|请(?:输出|生成|展示))/i.test(line)
        && !/\|.*\||show what simulated customers say/i.test(line));
  const prose = lines.join(' ').replace(/\s+/g, ' ').trim();
  let result = '';
  for (const { segment } of new Intl.Segmenter(undefined, { granularity: 'sentence' }).segment(prose)) {
    const sentence = segment.trim();
    if (!/[。！？.!?]["”’）)]?$/.test(sentence) || /\.{3}$/.test(sentence)) continue;
    if ((sentence.match(/[(（]/g) || []).length !== (sentence.match(/[)）]/g) || []).length) continue;
    if ((result + ' ' + sentence).trim().length > limit) break;
    result = (result + ' ' + sentence).trim();
  }
  return result;
}

export function htmlToPlainExcerpt(html) {
  const template = document.createElement('template');
  template.innerHTML = String(html || '');
  const fragment = template.content;
  fragment.querySelectorAll('table,pre,code,h1,h2,h3,h4,h5,h6,script,style,svg,figure,template')
    .forEach(el => el.replaceWith('\n'));
  fragment.querySelectorAll('br').forEach(el => el.replaceWith('\n'));
  const paragraphs = [...fragment.querySelectorAll('p,li')].map(el => el.textContent);
  if (!paragraphs.length) paragraphs.push(fragment.textContent);
  return paragraphs.map(text => completeProse(text)).find(Boolean) || '';
}

export function buildPublication(c, lang) {
  const en = lang === 'en';
  const article = c.article;
  const sections = Array.isArray(article?.sections)
    ? article.sections.filter(s => typeof s?.body === 'string' && s.body.trim())
    : [];
  const authored = !c.historical_warning && article?.title && sections.length;
  const title = stripMdHeadingPrefix(authored ? article.title : c.title);
  let lead = '';
  let closing = '';
  let label;
  if (authored) {
    label = article.source === 'brief' ? (en ? 'BRIEF' : '简报') : (en ? 'ARTICLE' : '文章');
    lead = article.lead || '';
    closing = article.closing || '';
  } else {
    label = en ? 'REPORT EXCERPT' : '报告摘录';
    sections.length = 0;
    if (c.historical_warning) {
      lead = c.historical_warning;
    } else {
      const seen = new Set();
      const add = (heading, body) => {
        if (!body || seen.has(body)) return;
        seen.add(body);
        sections.push({ heading: stripMdHeadingPrefix(heading), body });
      };
      if (c.report6 && !c.report6.is_legacy_fallback && c.report6.sec1_summary?.lead !== c.report6.sec2_metrics?.lead) {
        for (const section of Object.values(c.report6)) {
          if (section?.lead) add(section.title, completeProse(section.lead));
        }
      }
      if (!sections.length && c.rawReport?.sections?.length) {
        for (const section of c.rawReport.sections) {
          add(section.title, htmlToPlainExcerpt(section.body));
        }
      }
      if (!sections.length && !c._isReal) {
        for (const section of c.report || []) add(section.t, completeProse(section.b));
      }
      lead = sections.shift()?.body || completeProse(c.insight) ||
        (en ? 'No complete excerpt is available. See the full report.' : '暂无完整摘录，请查看原报告。');
    }
  }
  const view = metricView(c, lang);
  const qualifier = view.conditional ? view.caption : '';
  const evidence = evidenceView(authored && (article.sources || article.source_note)
    ? article : c.historical_warning ? null : c.report6?.sec2_metrics, lang);
  const plain = [title, qualifier, lead, ...sections.flatMap(s => [s.heading, s.body]), closing, evidence.plain].filter(Boolean).join('\n\n');
  return { title, label, qualifier, lead, sections, closing, plain, evidence, authored: Boolean(authored) };
}

export function sensitivityPoints(c) {
  if (c.historical_warning || isConditional(c.metric) || c.metric?.status === 'insufficient') return [];
  const points = c.report6?.sec5_sensitivity?.points;
  if (!Array.isArray(points)) return [];
  return points.map(p => ({
    axis: p.axis_value ?? p.axis ?? (p.pct != null ? String(p.pct) + '%' : p.label),
    value: p.val ?? p.formatted_val ?? p.formatted ?? p.value,
    note: p.note || '',
  })).filter(p => p.axis != null && p.value != null && p.value !== '');
}
