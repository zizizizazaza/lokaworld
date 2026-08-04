# Rebuild a demo report module from a production payload.
#
#   python rebuild_case.py <payload.json> <module.js>
#
# Carries `kg` over from the existing module (a live run's graphData is a 500+
# node agent graph; the module stores the small type-level graph the demo screen
# densifies at runtime). Drops `analytics`: the case page's block is
# hand-curated exhibit data with keys the API never emits (scenarios / sectors /
# fiscal) and a different shape for the ones they share (sentiment is
# {timeline:[...]} in the payload, a bare [{round,score}] here — which crashes
# _exSentiment). Adds `composition`, derived from the run's own agent graph.
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if len(sys.argv) < 3:
    sys.exit(
        'usage: python scripts/rebuild_case.py <payload.json> <module.js>\n\n'
        '  payload.json  saved from  '
        'https://world.loka.inc/api/project/<proj_id>/data?share=<token>\n'
        '  module.js     e.g. src/data/reports/world-cup-2026.js '
        '(repo-relative or absolute)\n\n'
        'See docs/case_production.md for the full runbook.'
    )

PAY, MODREL = sys.argv[1], sys.argv[2]
MOD = MODREL if os.path.isabs(MODREL) else os.path.join(REPO, MODREL)

old = open(MOD, encoding='utf-8').read()


def grab(src, key):
    """Raw JS text of src[key]'s object/array, brace-matched."""
    i = src.find('"%s":' % key)
    if i < 0:
        return None
    j = i
    while src[j] not in '{[':
        j += 1
    open_c = src[j]
    close_c = '}' if open_c == '{' else ']'
    depth, k, instr, esc = 0, j, False, False
    bslash = chr(92)
    while k < len(src):
        c = src[k]
        if instr:
            if esc:
                esc = False
            elif c == bslash:
                esc = True
            elif c == '"':
                instr = False
        elif c == '"':
            instr = True
        elif c == open_c:
            depth += 1
        elif c == close_c:
            depth -= 1
            if depth == 0:
                return src[j:k + 1]
        k += 1
    return None


# Ordered: the first bucket whose marks appear in a group's labels wins, so
# more specific marks must come first. Public precedes Government because a
# group can carry both (e.g. Market/Public consumer segments), and Financial
# precedes Institution so banks land under businesses rather than government —
# a "Financial/Group" bank group otherwise fell through to Other.
CATS = [
    ('public', 'Residents & visitors', ('Public',)),
    ('market', 'Businesses & property', ('Market', 'Financial')),
    ('government', 'Government & institutions', ('Government', 'Academic', 'Institution')),
    ('external', 'External & competing', ('International',)),
]


def build_composition(payload):
    """Who the run instantiated, grouped by stakeholder category.

    The payload's own `agentCategories` slot is the designed home for this but
    comes back empty on the current pipeline (build_agent_categories reads
    02_entities.json, which entity_extraction no longer writes — the "lite
    path"). The graph carries the same facts: type-level group nodes labelled
    Government / Market / Public / International, plus one node per agent named
    "<group>·<role>", so the join is exact rather than a keyword guess.
    """
    nodes = ((payload.get('agents') or {}).get('graphData') or {}).get('nodes') or []
    groups = {}
    for n in nodes:
        labels = [L for L in (n.get('labels') or []) if L != 'Agent']
        if labels:
            groups[n.get('name')] = labels

    def cat_of(labels):
        for key, label, marks in CATS:
            if any(m in labels for m in marks):
                return key, label
        return 'other', 'Other stakeholders'

    tally, unmatched = {}, 0
    for n in nodes:
        if [L for L in (n.get('labels') or []) if L != 'Agent']:
            continue
        name = n.get('name') or ''
        group = name.split('·')[0].strip() if '·' in name else None
        if not group or group not in groups:
            unmatched += 1
            continue
        key, label = cat_of(groups[group])
        row = tally.setdefault(key, {'key': key, 'label': label, 'count': 0, 'groups': []})
        row['count'] += 1
        found = next((g for g in row['groups'] if g['name'] == group), None)
        if found:
            found['count'] += 1
        else:
            row['groups'].append({'name': group, 'count': 1})
    cats = sorted(tally.values(), key=lambda r: -r['count'])
    for r in cats:
        r['groups'].sort(key=lambda g: -g['count'])
    return {
        'total': sum(r['count'] for r in cats),
        'unclassified': unmatched,
        # What the generator actually instantiated, which overshoots the
        # requested agent_count slightly (500 asked → 501/505 built, 480 → 481).
        # Kept alongside so the panel total can be checked against the run's own
        # count instead of the number that was requested.
        'profileCount': payload.get('profileCount'),
        'requested': (payload.get('config') or {}).get('agent_count'),
        'categories': cats,
        # Counts are an even allocation per group (how much modelling attention
        # each got), NOT a population weight — said out loud because "213 of
        # 501 are residents and visitors" invites exactly that misreading.
        'note': ('Agent counts show how much modelling coverage each stakeholder '
                 'group received, not their share of the real population.'),
    }


kg_raw = grab(old, 'kg')
assert kg_raw, 'kg block not found in %s — refusing to write a module without it' % MOD

d = json.load(open(PAY, encoding='utf-8'))['data']
r, cfg = d['report'], d.get('config', {})

sections = [{
    'num': str(s.get('num') or i),
    'title': s.get('title') or '',
    'body': s.get('body') or s.get('content') or '',
} for i, s in enumerate(r.get('sections', []), 1)]

out = {
    'title': r.get('title') or '',
    'subtitle': r.get('subtitle') or '',
    'classification': r.get('classification') or 'CONFIDENTIAL',
    'date': r.get('date') or '',
    'model': r.get('model') or '',
    'abstract': r.get('abstract') or '',
    'sections': sections,
}

composition = build_composition(d)
body = json.dumps(out, ensure_ascii=False, indent=2).rstrip()
assert body.endswith('}')
body = body[:-1].rstrip().rstrip(',')
tail = (',\n  "composition": %s' % json.dumps(composition, ensure_ascii=False)
        + ',\n  "kg": %s\n}' % kg_raw)

header = (
    '// AUTO-GENERATED from a real Loka run (project %s). Do not hand-edit —\n'
    '// regenerate from the live /api/project/<id>/data payload.\n'
    '// Run telemetry: %s agents / %s rounds, scenario_mode=%s, horizon=%s.\n'
    '// Perspective: %s\n'
    '// `kg` is carried over from the previous module: a live run\'s graphData is\n'
    '// a 500+ node agent graph, while the demo screen expects the small\n'
    '// type-level graph it densifies at runtime. `analytics` is intentionally\n'
    '// absent — the page\'s block was hand-curated for an earlier run and the\n'
    '// payload\'s has a different shape; this report carries its own exhibits.\n'
    '// `composition` is derived from this run\'s own agent graph.\n\n'
    'export default '
) % (d.get('project_id'), cfg.get('agent_count'), cfg.get('max_rounds'),
     cfg.get('scenario_mode'), cfg.get('time_horizon'),
     (cfg.get('perspective') or 'n/a').split('—')[0].strip()[:70])

open(MOD, 'w', encoding='utf-8', newline='\n').write(header + body + tail + ';\n')

print('%-34s sections=%d  agents=%s/%s  comp=%d (unclassified %d)' % (
    os.path.basename(MOD), len(sections), cfg.get('agent_count'),
    cfg.get('max_rounds'), composition['total'], composition['unclassified']))
for c in composition['categories']:
    print('    %-26s %4d' % (c['label'], c['count']))
