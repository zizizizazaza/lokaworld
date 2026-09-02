#!/usr/bin/env python3
"""Check one finished run against the 2026-09 report-quality fixes.

    python scripts/check_report_run.py proj_xxxxxxxx

Prints a pass/fail line per fix from docs/report-quality-issues-2026-09.md, so a
verification round is one command instead of a dozen greps. Read-only.

What each check is really asking:
  #1  did the report inherit the run's country, or did it drift to whatever
      dominates the literature (for DRG that is US Medicare)
  #2  are the audit's findings distinct, locatable, and actually fixed
  #3  did the word budget bind
  #4  is there any Chinese anywhere in what a reader sees
  #5  did the audit summary reach the frontend payload
"""
from __future__ import annotations

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECTS = os.path.join(ROOT, "backend", "uploads", "projects")
REPORTS = os.path.join(ROOT, "backend", "uploads", "reports")

EXHIBIT_RE = re.compile(r"\[\[exhibit\]\].*?\[\[/exhibit\]\]", re.S | re.I)
CHART_RE = re.compile(r"\[\[chart:[a-z_]+\]\]", re.I)
WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")
CJK_RE = re.compile(r"[一-鿿]")

PASS, FAIL, WARN, INFO = "PASS", "FAIL", "WARN", "  · "
_verdicts: list = []


def say(kind: str, label: str, detail: str = "") -> None:
    if kind in (PASS, FAIL, WARN):
        _verdicts.append(kind)
        mark = {PASS: "  [PASS] ", FAIL: "  [FAIL] ", WARN: "  [WARN] "}[kind]
        print(f"{mark}{label}" + (f"   {detail}" if detail else ""))
    else:
        print(f"{INFO}{label}" + (f"   {detail}" if detail else ""))


def load(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def _load_report_agent():
    """Import report_agent with its heavyweight deps stubbed."""
    sys.path.insert(0, os.path.join(ROOT, "backend"))
    os.environ.setdefault("LLM_API_KEY", "test")
    import types

    class _Stub(types.ModuleType):
        def __getattr__(self, n):
            if n.startswith("__"):
                raise AttributeError(n)
            return type(n, (Exception,), {})

    for _n in ("openai", "zep_cloud", "zep_cloud.client",
               "zep_cloud.external_clients",
               "zep_cloud.external_clients.ontology",
               "zep_cloud.core", "zep_cloud.core.api_error"):
        sys.modules.setdefault(_n, _Stub(_n))
    from app.services import report_agent
    return report_agent


# Caps come from the code, never from a copy. This function used to duplicate
# them and silently went stale the moment the caps were recalibrated — it kept
# reporting OVER/ok against 550/1000/1100 after the code had moved to
# 450/1000/900/1000, so a passing run looked like a failing one.
try:
    word_cap = _load_report_agent()._section_word_cap
except Exception:  # noqa: BLE001
    def word_cap(title: str, index: int) -> int:
        print("  !! could not import _section_word_cap; caps below are a guess")
        return 550 if index == 0 else 1000


def prose_words(text: str) -> int:
    return len(WORD_RE.findall(CHART_RE.sub(" ", EXHIBIT_RE.sub(" ", text))))


def main(project_id: str) -> int:
    pdir = os.path.join(PROJECTS, project_id)
    if not os.path.isdir(pdir):
        print(f"no such project dir: {pdir}")
        return 2

    dag = load(os.path.join(pdir, "01_workflow_dag.json")) or {}
    world = load(os.path.join(pdir, "00_world.json")) or {}
    report_json = load(os.path.join(pdir, "05b_report.json")) or {}
    md = read(os.path.join(pdir, "05c_report.md"))
    graph = load(os.path.join(pdir, "02b_graph_data.json")) or {}

    print(f"\n=== {project_id} ===")
    print((dag.get("question") or "")[:200].replace("\n", " "))
    print(f"config: {dag.get('agent_count')} agents / {dag.get('max_rounds')} rounds"
          f" / {dag.get('scenario_mode')}\n")

    # ── #1 geography ────────────────────────────────────────────────────
    print("#1  geography")
    ta_c = ((dag.get("topic_analysis") or {}).get("countries")) or []
    w_c = world.get("countries") or []
    say(PASS if ta_c else FAIL, "countries rides the DAG", f"{ta_c or 'MISSING'}")
    say(PASS if w_c else FAIL, "world names a country", f"{w_c or 'MISSING'}")
    if ta_c and w_c and set(ta_c) != set(w_c):
        say(INFO, "world refined step-0's guess", f"{ta_c} -> {w_c}")

    local = [str(c) for c in w_c]
    us_terms = len(re.findall(r"\bCMS\b|\bMedicare\b|\bMedicaid\b|MS-DRG|"
                              r"Federal Register|\bAHA\b", md))
    say(INFO, "US-institution mentions in the report", str(us_terms))
    if local and not any(re.search(r"united states|\bu\.?s\.?a?\b", c, re.I)
                         for c in local):
        # Non-US run: US anchors are only acceptable when labelled as proxies.
        say(WARN if us_terms > 3 else PASS,
            "non-US run keeps US anchors in check",
            f"{us_terms} mention(s) — every one must read as a labelled proxy")
        # Does the report actually live in this run's world?
        #
        # Not "does it say the country name" — a report about Jakarta and West
        # Java never writes "Indonesia" and is none the worse for it; a
        # hardcoded alias table flagged exactly that as a failure. Ask the run
        # itself instead: the world's own institutions and the fact sheet's own
        # currency are the markers, so this works for any country with no list
        # to maintain.
        _fs_early = load(os.path.join(
            REPORTS, report_json.get("report_id") or "", "fact_sheet.json")) or {}
        # No sheet means no locked numbers, no cross-section digests and no
        # autofix baseline — every chapter free to invent its own figures.
        # It happened on 26 of 158 shipped reports and the only trace was one
        # WARNING line, so say it here where it cannot be missed.
        say(PASS if _fs_early else FAIL, "the run locked a fact sheet",
            f"{len(_fs_early.get('metrics') or [])} metrics" if _fs_early
            else "NO fact_sheet.json — this report has no numeric locking at all")
        markers = {c.split()[-1] for c in local}
        markers |= {re.sub(r"\s*\(.*?\)", "", str(n.get("name") or "")).strip()
                    for n in (world.get("nodes") or [])
                    if isinstance(n, dict) and n.get("kind") == "institution"}
        # Acronyms the world spelled out, e.g. "BPJS Kesehatan (BPJS)".
        for n in (world.get("nodes") or []):
            markers |= set(re.findall(r"\(([A-Z][A-Za-z-]{1,12})\)",
                                      str(n.get("name") or "")))
        # A run whose fact sheet never built has no currency at all — and that
        # is itself worth saying rather than crashing on an empty split().
        _cur_parts = str(_fs_early.get("currency_unit") or "").split()
        if _cur_parts:
            markers.add(_cur_parts[0])
        markers = {m for m in markers if len(m) > 2}
        hits = {m: len(re.findall(re.escape(m), md, re.I)) for m in markers}
        found = {m: n for m, n in hits.items() if n}
        say(PASS if found else FAIL,
            f"the report lives in the {local[0]} world",
            ", ".join(f"{m}x{n}" for m, n in
                      sorted(found.items(), key=lambda x: -x[1])[:5])
            or "no local institution or currency mentioned")

    # Agent seats: are the simulated people staffed with titles that belong to
    # their institution, or with generic org-chart filler? 88% filler across 10
    # runs is what this check exists to catch.
    pop = load(os.path.join(pdir, "00_population.json")) or []
    pop_rows = pop if isinstance(pop, list) else (pop.get("records") or [])
    if pop_rows:
        try:
            from app.services.population_from_world import generic_role_share
            share = generic_role_share(pop_rows)
            say(PASS if share <= 0.25 else FAIL,
                "agents have institution-specific job titles",
                f"{share:.0%} generic org-chart filler ({len(pop_rows)} agents)")
            import collections as _c
            worst = _c.Counter(str(a.get("role") or "") for a in pop_rows
                               if isinstance(a, dict)).most_common(4)
            say(INFO, "most common seats",
                ", ".join(f"{r}x{n}" for r, n in worst if r))
        except Exception as e:  # noqa: BLE001
            say(WARN, "seat check skipped", f"{type(e).__name__}: {e}")

    rid = report_json.get("report_id") or ""
    fs = load(os.path.join(REPORTS, rid, "fact_sheet.json")) or {}
    bfs = fs.get("baseline_facts") or []
    if bfs:
        tagged = sum(1 for b in bfs if b.get("jurisdiction"))
        proxies = sum(1 for b in bfs if b.get("is_proxy"))
        say(PASS if tagged == len(bfs) else FAIL,
            "every baseline_fact carries a jurisdiction", f"{tagged}/{len(bfs)}")
        say(INFO, "declared proxies", f"{proxies}/{len(bfs)}")
    else:
        say(WARN, "no baseline_facts on the sheet")

    try:
        sys.path.insert(0, os.path.join(ROOT, "backend"))
        os.environ.setdefault("LLM_API_KEY", "test")
        import types

        class _Stub(types.ModuleType):
            def __getattr__(self, n):
                if n.startswith("__"):
                    raise AttributeError(n)
                return type(n, (Exception,), {})

        for _n in ("openai", "zep_cloud", "zep_cloud.client",
                   "zep_cloud.external_clients",
                   "zep_cloud.external_clients.ontology",
                   "zep_cloud.core", "zep_cloud.core.api_error"):
            sys.modules.setdefault(_n, _Stub(_n))
        from app.services.report_agent import _cross_currency_calibration_errors
        from app.services.report_fact_sheet import (
            dimensional_errors, exhibit_contradictions,
        )
        ccy = _cross_currency_calibration_errors(md)
        say(PASS if not ccy else FAIL, "no cross-currency zero-deviation rows",
            ccy[0][:110] if ccy else "")
        ex = exhibit_contradictions(md)
        say(PASS if not ex else FAIL, "no contradicting exhibits",
            ex[0]["problem"][:110] if ex else "")
        # Unit rate x count vs the stated total. A shipped Abu Dhabi sheet
        # locked AED 8,500/case, 5,000 cases and AED 350-500M of revenue —
        # 10x apart, and every other validator passed it.
        dim = dimensional_errors(fs) if fs else []
        say(PASS if not dim else FAIL,
            "locked figures survive their own arithmetic",
            dim[0][:150] if dim else "")
    except Exception as e:  # noqa: BLE001
        say(WARN, "deterministic guards not run", f"{type(e).__name__}: {e}")

    # ── #3 length ───────────────────────────────────────────────────────
    print("\n#3  length budget")
    parts = re.split(r"^## ", md, flags=re.M)[1:]
    total, over = 0, 0
    for i, p in enumerate(parts):
        title = p.split("\n")[0]
        w, cap = prose_words(p), word_cap(title, i)
        total += w
        over += w > cap
        say(INFO, f"{title[:44]:<46}", f"{w:>5} / {cap}" + ("  OVER" if w > cap else ""))
    say(PASS if total <= 6000 else FAIL, "narrative total within the 6,000 ceiling",
        f"{total} words (target 4,500-5,500)")
    say(PASS if over == 0 else WARN, "sections within their own cap",
        f"{len(parts) - over}/{len(parts)}")

    # ── #4 / #5.2 language ──────────────────────────────────────────────
    print("\n#4  language")
    n_md = len(CJK_RE.findall(md))
    n_graph = len(CJK_RE.findall(json.dumps(graph, ensure_ascii=False)))
    say(PASS if n_md == 0 else FAIL, "no Chinese in the report", f"{n_md} char(s)")
    say(PASS if n_graph == 0 else FAIL, "no Chinese in the causal graph",
        f"{n_graph} char(s)")

    # ── #2 / #5 audit ───────────────────────────────────────────────────
    print("\n#2/#5  numeric audit")
    qa = report_json.get("quality_audit")
    say(PASS if qa else FAIL, "quality_audit reaches the report payload",
        json.dumps(qa, ensure_ascii=False) if qa else
        "null — check ReportManager.get_report passes the field through")
    audit = load(os.path.join(REPORTS, rid, "consistency_audit.json")) or {}
    issues = audit.get("issues") or []
    if issues:
        distinct = len({(str(i.get("quote"))[:200], str(i.get("problem"))[:200])
                        for i in issues})
        anchored = sum(1 for i in issues if i.get("anchored") is True)
        applied = sum(1 for i in issues if i.get("autofix") == "applied")
        noise = sum(1 for i in issues
                    if re.match(r"^\s*(no\s+\w+|none|n/?a|ok)\s*[.!]?\s*$",
                                str(i.get("suggestion") or ""), re.I))
        say(PASS if distinct == len(issues) else FAIL,
            "findings are distinct", f"{distinct}/{len(issues)}")
        say(PASS if noise == 0 else FAIL,
            "no 'No issue.' non-findings counted", f"{noise} slipped through")
        say(PASS if anchored >= len(issues) * 0.7 else WARN,
            "findings quote real report text", f"{anchored}/{len(issues)} anchored")
        say(INFO, "auto-fixed", f"{applied}/{len(issues)}")
    else:
        say(WARN, "audit produced no findings (or did not run)")

    # ── salvage / gate telemetry ────────────────────────────────────────
    print("\nlog telemetry")
    log = read(os.path.join(REPORTS, rid, "console_log.txt"))
    if log:
        forced = len(re.findall(r"reached max iterations", log))
        applied_s = re.findall(r"salvage applied \((\d+) -> (\d+) words", log)
        no_diff = len(re.findall(r"salvage made no material difference", log))
        say(INFO, "sections that hit max iterations", str(forced))
        for a, b in applied_s:
            pct = (int(a) - int(b)) / max(int(a), 1) * 100
            say(PASS if pct >= 5 else FAIL, "salvage condensed a section",
                f"{a} -> {b} words ({pct:.0f}%)")
        say(PASS if no_diff == 0 else WARN, "no salvage was a no-op",
            f"{no_diff} made no difference")
        kept = re.findall(r"English repair kept (\d+)/(\d+) chunk", log)
        say(PASS if not kept else WARN, "English repair translated every chunk",
            str(kept) if kept else "")
    else:
        say(WARN, "no console_log.txt for this report")

    n_fail = _verdicts.count(FAIL)
    n_warn = _verdicts.count(WARN)
    print(f"\n{'=' * 58}\n{_verdicts.count(PASS)} pass · {n_warn} warn · {n_fail} fail")
    return 1 if n_fail else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1].strip()))
