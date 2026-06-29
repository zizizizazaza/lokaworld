"""
One-off helper: convert a real project's report (markdown) + knowledge graph
into the shape src/data/use_case_demos.js expects, so a hand-authored demo
case can be replaced with real generated content.

Reads from backend/uploads/projects/<project_id>/:
  - 05b_report.json   (markdown_content = full report)
  - 02b_graph_data.json (nodes/edges for the KG)

Emits a JSON blob to stdout:
  { title, subtitle, abstract, sections:[{num,title,body(HTML)}], kg:{nodes,edges} }

Markdown→HTML is intentionally minimal (headings inside a section, bold,
lists, tables, blockquotes) — matching what _loadDemoReport renders. The
top-level "# Title" line becomes `title`; everything before the first "## "
(if any) becomes the abstract; each "## " block becomes one section.

Usage:
  python scripts/extract_demo_report.py proj_af4927b54218
"""
import json
import os
import re
import sys
import html

PROJECTS_DIR = os.path.join(
    os.path.dirname(__file__), "..", "backend", "uploads", "projects"
)


def md_inline(text):
    """Inline markdown → HTML, on already HTML-escaped text."""
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"`([^`]+?)`", r"<code>\1</code>", text)
    return text


def md_block_to_html(block):
    """Convert a markdown block (one section body) to HTML matching the
    report's existing markup conventions (report-data-table, blockquote, etc)."""
    lines = block.split("\n")
    out = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # blank, or a horizontal-rule (---) — skip both
        if not stripped or re.match(r"^-{3,}$", stripped):
            i += 1
            continue

        # chart placeholder [[chart:xxx]] → keep the inline-chart div so a
        # later pass can hydrate it (same markup the real report uses)
        m = re.match(r"\[\[chart:([a-z_]+)\]\]", stripped)
        if m:
            out.append(f'<div class="inline-chart" data-chart="{m.group(1)}"></div>')
            i += 1
            continue

        # table: a line starting with | ... gather contiguous table rows
        if stripped.startswith("|"):
            tbl = []
            while i < n and lines[i].strip().startswith("|"):
                tbl.append(lines[i].strip())
                i += 1
            html_tbl = render_table(tbl)
            if html_tbl:
                out.append(html_tbl)
            continue

        # sub-heading inside a section (### / ####) → <h4>
        hm = re.match(r"^(#{3,4})\s+(.+)$", stripped)
        if hm:
            out.append(f"<h4>{md_inline(html.escape(hm.group(2)))}</h4>")
            i += 1
            continue

        # blockquote — may carry a [WEB]/[SIM] source marker that the
        # report renders as a "Real-world source" / "Simulation" pill via
        # blockquote[data-source]. Convert the marker to that attribute and
        # strip the literal [WEB]/[SIM] text.
        if stripped.startswith(">"):
            quote = []
            while i < n and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            qtext = " ".join(quote).strip()
            source_attr = ""
            sm = re.match(r"\[(WEB|SIM)\]\s*(.*)", qtext, re.S)
            if sm:
                source_attr = f' data-source="{ "web" if sm.group(1)=="WEB" else "sim" }"'
                qtext = sm.group(2).strip()
            out.append(
                f"<blockquote{source_attr}>{md_inline(html.escape(qtext))}</blockquote>"
            )
            continue

        # unordered list
        if re.match(r"^[-*]\s+", stripped):
            items = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].strip()))
                i += 1
            lis = "".join(f"<li>{md_inline(html.escape(it))}</li>" for it in items)
            out.append(f"<ul>{lis}</ul>")
            continue

        # ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            lis = "".join(f"<li>{md_inline(html.escape(it))}</li>" for it in items)
            out.append(f"<ol>{lis}</ol>")
            continue

        # plain paragraph (gather until blank / structural line)
        para = []
        while i < n:
            s = lines[i].strip()
            if (not s or s.startswith("|") or s.startswith(">")
                    or re.match(r"^-{3,}$", s)
                    or re.match(r"^[-*]\s+", s) or re.match(r"^\d+\.\s+", s)
                    or re.match(r"^#{2,}\s+", s) or s.startswith("[[chart:")):
                break
            para.append(s)
            i += 1
        if para:
            out.append(f"<p>{md_inline(html.escape(' '.join(para)))}</p>")

    return "\n".join(out)


def render_table(rows):
    """rows: list of '| a | b |' strings. Second row is the --- separator."""
    if len(rows) < 2:
        return ""
    def cells(r):
        return [c.strip() for c in r.strip().strip("|").split("|")]
    header = cells(rows[0])
    body_rows = rows[2:]  # skip separator
    thead = "".join(f"<th>{md_inline(html.escape(c))}</th>" for c in header)
    trs = []
    for r in body_rows:
        tds = "".join(f"<td>{md_inline(html.escape(c))}</td>" for c in cells(r))
        trs.append(f"<tr>{tds}</tr>")
    return (f'<div class="report-data-table"><table>'
            f"<thead><tr>{thead}</tr></thead>"
            f"<tbody>{''.join(trs)}</tbody></table></div>")


def build_kg_from_ontology(pdir):
    """Build a {nodes, edges} graph from 00_ontology.json — the real
    per-scenario entity types + relations. Each entity type becomes one node
    carrying a `type` field (so the frontend densifyKG can amplify it into a
    cluster and kg-3d colours by type). Edge types become labelled edges
    between their source/target type nodes.
    """
    opath = os.path.join(pdir, "00_ontology.json")
    if not os.path.exists(opath):
        return {"nodes": [], "edges": []}
    onto = json.load(open(opath, encoding="utf-8"))
    root = onto.get("ontology") if isinstance(onto.get("ontology"), dict) else onto
    ents = root.get("entity_types") or root.get("entities") or []
    edge_defs = (root.get("edge_types") or root.get("edges")
                 or root.get("relations") or [])

    nodes = []
    id_for = {}
    for i, ent in enumerate(ents):
        if not isinstance(ent, dict):
            continue
        name = ent.get("name") or ent.get("type") or f"Type_{i}"
        nid = name  # type name is unique within an ontology
        id_for[name.lower()] = nid
        nodes.append({
            "id": nid,
            "name": name,
            "type": name,  # drives densifyKG amplification + colour
            "summary": (ent.get("description") or "")[:200],
        })

    edges = []
    for ed in edge_defs:
        if not isinstance(ed, dict):
            continue
        label = ed.get("name") or ed.get("label") or "RELATES_TO"
        pairs = ed.get("source_targets")
        if isinstance(pairs, list) and pairs:
            for pair in pairs:
                if not isinstance(pair, dict):
                    continue
                s = id_for.get(str(pair.get("source", "")).lower())
                t = id_for.get(str(pair.get("target", "")).lower())
                if s and t:
                    edges.append({"from": s, "to": t, "label": label})
        else:
            s = id_for.get(str(ed.get("source") or ed.get("from") or "").lower())
            t = id_for.get(str(ed.get("target") or ed.get("to") or "").lower())
            if s and t:
                edges.append({"from": s, "to": t, "label": label})

    return {"nodes": nodes, "edges": edges}


def main():
    pid = sys.argv[1]
    pdir = os.path.join(PROJECTS_DIR, pid)
    report = json.load(open(os.path.join(pdir, "05b_report.json"), encoding="utf-8"))
    md = report["markdown_content"]

    lines = md.split("\n")
    title = lines[0].lstrip("# ").strip()

    # split on '## '
    parts = re.split(r"(?m)^##\s+", md)
    # parts[0] = everything before first '## ' (title line + maybe abstract)
    preamble = parts[0]
    # abstract = preamble minus the title line
    pre_lines = [l for l in preamble.split("\n")[1:] if l.strip()]
    abstract_md = "\n".join(pre_lines).strip()
    abstract = md_block_to_html(abstract_md) if abstract_md else ""

    sections = []
    for idx, block in enumerate(parts[1:], 1):
        blines = block.split("\n")
        sec_title = blines[0].strip()
        sec_body_md = "\n".join(blines[1:])
        sections.append({
            "num": str(idx),
            "title": sec_title,
            "body": md_block_to_html(sec_body_md),
        })

    # knowledge graph — prefer rebuilding from the ontology (00_ontology.json),
    # which holds the real per-scenario entity TYPES + relations. The cached
    # 02b_graph_data.json is often a _synthesized stub left over from another
    # run (e.g. clean-water carrying EvManufacturer nodes), so it's an
    # unreliable theme match. The ontology is always generated for THIS
    # scenario. Falls back to 02b only if the ontology is missing/empty.
    kg = build_kg_from_ontology(pdir)
    if not kg["nodes"]:
        gpath = os.path.join(pdir, "02b_graph_data.json")
        if os.path.exists(gpath):
            g = json.load(open(gpath, encoding="utf-8"))
            kg = {"nodes": g.get("nodes", []), "edges": g.get("edges", [])}

    result = {
        "title": title,
        "subtitle": "",
        "abstract": abstract,
        "sections": sections,
        "kg_node_count": len(kg["nodes"]),
        "kg_edge_count": len(kg["edges"]),
    }
    # print summary to stderr, JSON to stdout
    print(f"TITLE: {title}", file=sys.stderr)
    print(f"SECTIONS: {len(sections)}", file=sys.stderr)
    for s in sections:
        print(f"  [{s['num']}] {s['title'][:55]} (body {len(s['body'])} chars)", file=sys.stderr)
    print(f"ABSTRACT: {len(abstract)} chars", file=sys.stderr)
    print(f"KG: {result['kg_node_count']} nodes / {result['kg_edge_count']} edges", file=sys.stderr)

    # Emit a JS module to src/data/reports/<slug>.js when a slug is given.
    slug = sys.argv[2] if len(sys.argv) > 2 else None
    payload = {
        "title": title,
        "subtitle": result["subtitle"],
        "classification": "CONFIDENTIAL",
        "date": "Generated report",
        "model": "Multi-agent world-model simulation",
        "abstract": abstract,
        "sections": sections,
        "kg": kg,
    }
    if slug:
        out_dir = os.path.join(os.path.dirname(__file__), "..", "src", "data", "reports")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"{slug}.js")
        body = json.dumps(payload, ensure_ascii=False, indent=2)
        js = (
            "// AUTO-GENERATED from a real Loka run "
            f"(project {pid}). Do not hand-edit —\n"
            "// regenerate via scripts/extract_demo_report.py <project_id> "
            f"{slug}\n"
            "// Real report (markdown → sections HTML) + real knowledge graph.\n\n"
            "export default " + body + ";\n"
        )
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(js)
        print(f"\nWrote {os.path.normpath(out_path)}", file=sys.stderr)
    else:
        out_path = os.path.join(os.path.dirname(__file__), f"_demo_{pid}.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print(f"\nWrote {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
