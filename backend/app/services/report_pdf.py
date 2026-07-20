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

# Inline-chart placeholders render onto a <canvas> in the browser; in a
# static PDF they are just empty boxes. Drop the host div plus a trailing
# "*caption*" paragraph that only makes sense under a visible chart.
_CHART_DIV_RE = re.compile(
    r'<div class="inline-chart"[^>]*>\s*</div>\s*(<p>\s*\*[^<]*</p>)?',
    flags=re.IGNORECASE,
)


def _load_json(d: Path, name: str) -> dict:
    p = d / name
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def report_pdf_filename(project_dir: Path) -> str:
    """Human filename for the download (title-based, filesystem-safe)."""
    report_json = _load_json(project_dir, "05b_report.json")
    title = (report_json.get("outline") or {}).get("title") or "Loka Report"
    safe = re.sub(r'[\\/:*?"<>|]+', "", str(title)).strip()[:80]
    return (safe or "Loka Report") + ".pdf"


def _build_html(project_dir: Path) -> Optional[str]:
    """Assemble the print document from the same payload /data serves."""
    from . import data_adapter

    md_path = project_dir / _MD_NAME
    if not md_path.exists():
        return None
    report_md = md_path.read_text(encoding="utf-8")
    if not report_md.strip():
        return None
    report_json = _load_json(project_dir, "05b_report.json")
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
    )

    def _clean(html: str) -> str:
        return _CHART_DIV_RE.sub("", html or "")

    sections_html = "".join(
        f"""
        <section>
          <h2><span class="num">{i + 1}</span>{_esc(s.get("title") or "")}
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


def ensure_report_pdf(project_dir: Path) -> Optional[Path]:
    """Return the cached 05d_report.pdf, generating it if missing/stale.

    Best-effort by design: returns None (never raises) when the report
    markdown is absent, WeasyPrint isn't installed, or rendering fails —
    callers fall back to the client-side exporter.
    """
    try:
        project_dir = Path(project_dir)
        md_path = project_dir / _MD_NAME
        pdf_path = project_dir / PDF_NAME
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
            html = _build_html(project_dir)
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
