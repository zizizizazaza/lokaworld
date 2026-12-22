"""Server-side report PDF generation (the "paper site" model).

The frontend used to rasterize the on-screen report page-by-page with
html2canvas (~1s per page, 25s+ for a long report). Instead, this module
renders the SAME report payload the /data endpoint serves (markdown-it HTML
via data_adapter.build_report_payload) into a print-styled HTML document and
hands it to WeasyPrint once — producing a real vector PDF (selectable text,
small file) that is cached next to the project's other artifacts as
05d_report.pdf. The workflow's report node pre-generates it at completion;
the download endpoint lazily generates for older projects.

WeasyPrint is an optional dependency: any import or render failure logs and
returns None, and the frontend falls back to its client-side exporter.
"""

import json
import logging
import re
import threading
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

PDF_NAME = "05d_report.pdf"
_MD_NAME = "05c_report.md"

# One generation at a time per process — WeasyPrint layout is CPU-heavy and
# concurrent lazy-download requests for the same project would duplicate work.
_gen_lock = threading.Lock()

# `.inline-chart` placeholders are drawn by a browser-side canvas renderer from
# the run's analytics payload; there is nothing in the HTML to draw from here, so
# they are still dropped, along with a trailing "*caption*" paragraph that only
# makes sense under a visible figure.
_CHART_DIV_RE = re.compile(
    r'<div class="inline-chart"[^>]*>\s*</div>\s*(<p>\s*\*[^<]*</p>)?',
    flags=re.IGNORECASE,
)

# `.inline-exhibit` is a different story and used to be dropped by mistake. Its
# whole dataset is HTML-escaped into the data-exhibit attribute right here in the
# document (see data_adapter._sentinel_to_exhibit_div), so the server can draw it
# without a browser: parse the JSON, emit SVG, let WeasyPrint render it. Vector,
# so it stays sharp when the PDF is printed. Exhibits carry most of a report's
# real figures, which is why the exported PDF contained none.
_EXHIBIT_DIV_RE = re.compile(
    r'<div class="inline-exhibit"[^>]*\sdata-exhibit="([^"]*)"[^>]*>\s*</div>',
    flags=re.IGNORECASE,
)


def _exhibits_to_svg(html: str) -> str:
    """Replace every inline-exhibit placeholder with a rendered SVG figure.

    A spec whose type this build cannot draw returns '' from exhibit_to_svg, and
    the placeholder is removed as before — an unimplemented chart type must not
    leave an empty bordered box in the PDF, and must not fail the export.
    """
    if not html or "inline-exhibit" not in html:
        return html or ""
    from . import exhibit_svg as _ex

    drawn = 0
    dropped = 0

    def _sub(m: "re.Match") -> str:
        nonlocal drawn, dropped
        try:
            spec = json.loads(_unescape(m.group(1)))
        except Exception:
            dropped += 1
            return ""
        svg = _ex.exhibit_to_svg(spec)
        if not svg:
            dropped += 1
            return ""
        drawn += 1
        title = spec.get("title") or ""
        sub = spec.get("subtitle") or ""
        return (
            '<figure class="exhibit">'
            + (f'<figcaption class="exhibit-cap">{_esc(title)}</figcaption>' if title else "")
            + (f'<p class="exhibit-sub">{_esc(sub)}</p>' if sub else "")
            + svg
            + "</figure>"
        )

    out = _EXHIBIT_DIV_RE.sub(_sub, html)
    if drawn or dropped:
        logger.info("report pdf: exhibits drawn=%d dropped=%d", drawn, dropped)
    return out


def _unescape(s: str) -> str:
    """Reverse html.escape(quote=True) on the data-exhibit attribute."""
    import html as _h
    return _h.unescape(s or "")


def _load_json(d: Path, name: str) -> dict:
    p = d / name
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _report_sources(project_dir: Path, lang: str):
    """Legacy runs have only one document. Each new translation has a separate cache."""
    if lang == "en" and (project_dir / "05c_report.en.md").is_file():
        return project_dir / "05c_report.en.md", project_dir / "05d_report.en.pdf"
    return project_dir / _MD_NAME, project_dir / PDF_NAME


def _report_metadata(project_dir: Path, lang: str):
    metadata = _load_json(project_dir, "05b_report.json")
    if lang == "en" and (project_dir / "05c_report.en.md").is_file():
        pack = _load_json(project_dir, "05f_verdict.json").get("en") or {}
        return {"outline": {"title": pack.get("title"), "summary": pack.get("insight")}}
    return metadata


def report_pdf_filename(project_dir: Path, lang: str = "zh") -> str:
    """Human filename for the download (title-based, filesystem-safe)."""
    report_json = _report_metadata(project_dir, lang)
    title = (report_json.get("outline") or {}).get("title") or "Loka Report"
    safe = re.sub(r'[\\/:*?"<>|]+', "", str(title)).strip()[:80]
    return (safe or "Loka Report") + ".pdf"


def _build_html(project_dir: Path, lang: str = "zh") -> Optional[str]:
    """Assemble the print document from the same payload /data serves."""
    from . import data_adapter

    md_path, _ = _report_sources(project_dir, lang)
    if not md_path.exists():
        return None
    report_md = md_path.read_text(encoding="utf-8")
    if not report_md.strip():
        return None
    report_json = _report_metadata(project_dir, lang)
    project_meta = _load_json(project_dir, "01b_project.json")
    workflow_dag = _load_json(project_dir, "01_workflow_dag.json")
    requirement = (
        project_meta.get("simulation_requirement")
        or project_meta.get("requirement")
        or workflow_dag.get("question")
        or ""
    )
    payload = data_adapter.build_report_payload(
        report_md=report_md,
        requirement=requirement,
        meta={"project_id": project_dir.name},
        report_json=report_json,
        collapse_personal_appendix=False,
    )

    def _clean(html: str) -> str:
        # Order matters: draw exhibits BEFORE the canvas-placeholder sweep, so a
        # figure is never removed by the broader rule on its way past.
        return _CHART_DIV_RE.sub("", _exhibits_to_svg(html or ""))

    sections_html = "".join(
        f"""
        <section>
          <h2>{f'<span class="num">{i + 1}</span>' if s.get("num") != "" else ''}{_esc(s.get("title") or "")}
            {f'<span class="role">{_esc(s["role"])}</span>' if s.get("role") else ''}
          </h2>
          <div class="body">{_clean(s.get("body") or "")}</div>
        </section>"""
        for i, s in enumerate(payload.get("sections") or [])
    )
    abstract_html = _clean(payload.get("abstract") or "")

    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<style>
  @page {{
    size: A4;
    margin: 22mm 18mm 20mm;
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: "DejaVu Sans Mono", monospace;
      font-size: 8pt; color: #94a3b8;
    }}
    @bottom-left {{
      content: "Loka Research · LokaWorld multi-agent simulation";
      font-family: "DejaVu Sans Mono", monospace;
      font-size: 8pt; color: #94a3b8;
    }}
  }}
  body {{
    font-family: "Source Serif 4", "Noto Serif CJK SC", "DejaVu Serif", Georgia, serif;
    font-size: 10.5pt; line-height: 1.62; color: #1e293b; margin: 0;
  }}
  .meta {{
    font-family: "DejaVu Sans Mono", monospace; font-size: 8pt;
    letter-spacing: .08em; text-transform: uppercase; color: #a9853f;
    margin: 0 0 10pt;
  }}
  h1 {{ font-size: 22pt; line-height: 1.28; margin: 0 0 8pt; color: #0f172a; }}
  .subtitle {{ font-size: 12pt; font-style: italic; color: #475569; margin: 0 0 16pt; }}
  .abstract {{
    border-left: 3pt solid #c2a15a; background: #faf8f2;
    padding: 8pt 12pt; margin: 0 0 18pt;
  }}
  .abstract .tag {{
    display: block; font-family: "DejaVu Sans Mono", monospace; font-size: 7.5pt;
    letter-spacing: .08em; text-transform: uppercase; color: #a9853f; margin-bottom: 4pt;
  }}
  /* Server-rendered exhibits. `break-inside: avoid` keeps a figure and its
     caption on one page — WeasyPrint will otherwise split an SVG across the
     page boundary and print half a chart. */
  figure.exhibit {{
    margin: 12pt 0 14pt; padding: 0; break-inside: avoid; page-break-inside: avoid;
  }}
  figure.exhibit svg {{ width: 100%; height: auto; display: block; }}
  .exhibit-cap {{
    font-family: "DejaVu Sans Mono", monospace; font-size: 7.5pt;
    letter-spacing: .07em; text-transform: uppercase; color: #64748b;
    margin: 0 0 3pt; padding-bottom: 3pt; border-bottom: .5pt solid #e2e8f0;
  }}
  .exhibit-sub {{ font-size: 8.5pt; color: #94a3b8; margin: 0 0 5pt; font-style: italic; }}
  section {{ margin: 0 0 16pt; }}
  h2 {{
    font-size: 14pt; color: #0f172a; margin: 18pt 0 8pt;
    page-break-after: avoid;
  }}
  h2 .num {{
    font-family: "DejaVu Sans Mono", monospace; font-size: 9pt;
    color: #c2a15a; margin-right: 8pt; letter-spacing: .04em;
  }}
  h2 .role {{
    font-family: "DejaVu Sans Mono", monospace; font-size: 7.5pt;
    color: #94a3b8; text-transform: uppercase; letter-spacing: .06em; margin-left: 8pt;
  }}
  h3, h4 {{ page-break-after: avoid; color: #0f172a; }}
  p {{ margin: 0 0 8pt; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 9pt; margin: 8pt 0; }}
  th, td {{ border: 0.5pt solid #d7dbe3; padding: 4pt 6pt; text-align: left; }}
  th {{ background: #f4f2ec; font-weight: 600; }}
  tr, blockquote {{ page-break-inside: avoid; }}
  blockquote {{ margin: 10pt 0 !important; }}
  ul, ol {{ margin: 8pt 0; }}
  li {{ margin: 0 0 3pt; }}
  a {{ color: #1e293b; text-decoration: none; }}
</style></head>
<body>
  <div class="meta">{_esc(payload.get("classification") or "CONFIDENTIAL")} · {_esc(payload.get("date") or "")} · Project {_esc(project_dir.name)}</div>
  <h1>{_esc(payload.get("title") or "Loka Analysis Report")}</h1>
  {f'<p class="subtitle">{_esc(payload["subtitle"])}</p>' if payload.get("subtitle") else ''}
  {f'<div class="abstract"><span class="tag">Simulation</span>{abstract_html}</div>' if abstract_html else ''}
  {sections_html}
</body></html>"""


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def ensure_report_pdf(project_dir: Path, lang: str = "zh") -> Optional[Path]:
    """Return the cached 05d_report.pdf, generating it if missing/stale.

    Best-effort by design: returns None (never raises) when the report
    markdown is absent, WeasyPrint isn't installed, or rendering fails —
    callers fall back to the client-side exporter.
    """
    try:
        project_dir = Path(project_dir)
        md_path, pdf_path = _report_sources(project_dir, lang)
        if not md_path.exists():
            return None
        # Cache hit: PDF at least as new as the markdown it was built from
        # (a re-generated report invalidates it).
        if pdf_path.exists() and pdf_path.stat().st_mtime >= md_path.stat().st_mtime:
            return pdf_path
        with _gen_lock:
            # Re-check under the lock — a concurrent request may have won.
            if pdf_path.exists() and pdf_path.stat().st_mtime >= md_path.stat().st_mtime:
                return pdf_path
            html = _build_html(project_dir, lang=lang)
            if not html:
                return None
            try:
                from weasyprint import HTML
            except Exception as e:  # noqa: BLE001 — missing native libs raise OSError
                logger.warning("report pdf: WeasyPrint unavailable (%s)", e)
                return None
            tmp = pdf_path.with_suffix(".pdf.tmp")
            HTML(string=html, base_url=str(project_dir)).write_pdf(str(tmp))
            tmp.replace(pdf_path)  # atomic-ish: never serve a half-written file
            logger.info("report pdf generated: %s (%d KB)",
                        pdf_path, pdf_path.stat().st_size // 1024)
            return pdf_path
    except Exception as e:  # noqa: BLE001
        logger.warning("report pdf generation failed for %s: %s", project_dir, e)
        return None
