#!/usr/bin/env python3
"""
backfill_bench_reports.py — enrich src/data/benchmark.js with the FULL
consulting reports the deep runs already produced (no re-simulation).

The deep benchmark runs each wrote a complete 6-section report to
backend/uploads/projects/proj_*/05c_report.md, but the arena collector at the
time only captured a one-line summary. This script:

  1. matches each benchmark case to its project dir (by the anonymized
     question stored in 01_workflow_dag.json),
  2. carves the report into sections,
  3. translates Chinese sections to English via the OpenAI-compatible
     endpoint (LLM_API_KEY / LLM_BASE_URL env — ~6 cheap calls per report;
     already-English sections are left untouched),
  4. patches the lokaworld entry of each case in src/data/benchmark.js
     (report.angles = sections, report.summary = executive summary).

Run ON THE SERVER from the lokaworld repo root:
    export LLM_API_KEY=sk-...          # DeepSeek platform key
    export LLM_BASE_URL=https://api.deepseek.com
    python3 scripts/backfill_bench_reports.py
Then rebuild the frontend and commit src/data/benchmark.js.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "src" / "data" / "benchmark.js"
PROJECTS = ROOT / "backend" / "uploads" / "projects"

LLM_KEY = os.environ.get("LLM_API_KEY", "")
LLM_BASE = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL_NAME", "deepseek-v4-flash")

# case id -> a distinctive substring of its ANONYMIZED question
CASE_MARKERS = {
    "WC-QATAR-2022": "Gulf monarchy",
    "CLIM-BC-CTAX-2008": "revenue-neutral carbon tax",
    "INS-CA-CLIMATE-2023": "home insurers retreat",
    "AD-INV-004": "fuel-distribution retail subsidiary",
}


def _cjk_ratio(t: str) -> float:
    if not t:
        return 0.0
    cjk = sum(1 for ch in t if "一" <= ch <= "鿿")
    return cjk / len(t)


def _translate(text: str) -> str:
    """zh → professional English via the OpenAI-compatible endpoint."""
    if _cjk_ratio(text) < 0.02:
        return text          # already English
    if not LLM_KEY:
        print("  !! LLM_API_KEY not set — keeping Chinese text")
        return text
    payload = {
        "model": LLM_MODEL, "temperature": 0.2,
        "messages": [
            {"role": "system", "content":
                "Translate this consulting-report section into professional "
                "English. Preserve every number, structure and heading; no "
                "commentary; output ONLY the translation."},
            {"role": "user", "content": text},
        ],
    }
    # DeepSeek thinks by default: the CoT pass would void temperature=0.2 and
    # slow a straight translation down for nothing.
    if "deepseek" in LLM_BASE.lower():
        payload["thinking"] = {"type": "disabled"}
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{LLM_BASE}/chat/completions", data=body,
        headers={"Authorization": f"Bearer {LLM_KEY}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            out = json.loads(r.read())
        return out["choices"][0]["message"]["content"].strip() or text
    except Exception as e:  # noqa: BLE001
        print(f"  !! translation failed ({e}) — keeping original")
        return text


def _find_project(marker: str) -> Path | None:
    """Newest completed project whose question contains the marker."""
    hits = []
    for d in PROJECTS.glob("proj_*"):
        dag = d / "01_workflow_dag.json"
        md = d / "05c_report.md"
        if not (dag.is_file() and md.is_file()):
            continue
        try:
            q = json.loads(dag.read_text(encoding="utf-8")).get("question", "")
        except Exception:  # noqa: BLE001
            continue
        if marker.lower() in q.lower():
            hits.append((d.stat().st_mtime, d))
    return max(hits)[1] if hits else None


def _carve_sections(md: str) -> list[dict]:
    sections = []
    for sec in re.split(r"\n(?=##\s)", md):
        m = re.match(r"##\s*(.+)", sec)
        if not m:
            continue
        title = m.group(1).strip()[:90]
        body = sec[m.end():]
        body = re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)
        body = re.sub(r"[#*`>|]+", "", body)
        body = re.sub(r"\n{2,}", "\n\n", body).strip()
        if body:
            sections.append({"name": title, "text": body[:2200]})
    return sections[:8]


def main() -> None:
    src = BENCH.read_text(encoding="utf-8")
    patched = 0
    for case_id, marker in CASE_MARKERS.items():
        proj = _find_project(marker)
        if proj is None:
            print(f"{case_id}: no matching project found — skipped")
            continue
        print(f"{case_id}: {proj.name}")
        sections = _carve_sections((proj / "05c_report.md").read_text(encoding="utf-8"))
        if not sections:
            print("  !! report has no sections — skipped")
            continue
        print(f"  {len(sections)} sections; translating where needed...")
        for a in sections:
            a["name"] = _translate(a["name"])
            a["text"] = _translate(a["text"])
        exec_txt = next((a["text"] for a in sections
                         if "summary" in a["name"].lower()), "")

        # locate this case's single-line entries JSON and patch lokaworld
        chunk_at = src.index(f'id: "{case_id}"')
        m = re.search(r"entries: (\{.*\}),", src[chunk_at:])
        if not m:
            print("  !! entries line not found — skipped")
            continue
        entries = json.loads(m.group(1))
        loka = next((v for k, v in entries.items() if k.startswith("lokaworld")), None)
        if loka is None or "report" not in loka:
            print("  !! lokaworld entry missing — skipped")
            continue
        loka["report"]["angles"] = sections
        if exec_txt:
            loka["report"]["rationale"] = loka["report"].get("summary", "")
            loka["report"]["summary"] = exec_txt
        new_line = "entries: " + json.dumps(entries, ensure_ascii=False) + ","
        src = src[:chunk_at + m.start()] + new_line + src[chunk_at + m.end():]
        patched += 1
        print("  patched ✓")

    if patched:
        BENCH.write_text(src, encoding="utf-8")
        print(f"\n{patched} case(s) enriched → {BENCH}")
        print("Next: rebuild the frontend, then commit src/data/benchmark.js")
    else:
        print("\nnothing patched — check the markers/project dirs above")


if __name__ == "__main__":
    main()
