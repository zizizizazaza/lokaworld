"""Evaluation set for the personal decision model builder (real LLM).

Every question in personal_eval.json: intake → model (code first, JSON
fallback) → engine → report without LLM → report lint. No agents, no
narrative — this measures the part that kept needing patches: can a model be
built for ANY question, does it run, what do the behaviour tests still find.

    python backend/scripts/eval_personal_models.py [--only a,b] [--parallel 4] [--sims 3000]

Writes backend/uploads/personal_eval/<run>/<key>.json and summary.json and
prints one line per question plus the totals. Compare runs before/after a
change instead of testing one question at a time.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "app" / "services" / "personal"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_personal_case as v1  # noqa: E402
import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402
import pipeline_v2 as p2  # noqa: E402
import report_v2 as rv  # noqa: E402
import report_lint as rl  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("data_adapter", ROOT / "backend" / "app" / "services" / "data_adapter.py")
_da = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_da)


SEARCH = False


def one(case, out_dir: Path, sims: int):
    t0 = time.perf_counter()
    rec = {"key": case["key"], "cat": case.get("cat"), "q": case["q"]}
    elapsed = rec["phase_secs"] = {}
    request_secs = []
    try:
        card = dm.analyze(case["q"], v1.make_complete_fn(1800, 0.1))
        start = time.perf_counter()
        elapsed["intake"] = round(start - t0, 2)
        if card.get("kind") == "safety":
            rec.update(status="safety")
            return rec
        intake = p2.resolve_intake(case["q"], card)
        rec["template"] = intake["template"]
        if intake["template"] != "generic":
            rec.update(status="startup_template", secs=round(time.perf_counter() - t0, 1))
            return rec
        complete = v1.make_complete_fn(6000, 0.2)

        def timed_complete(system, user):
            t = time.perf_counter()
            try:
                return complete(system, user)
            finally:
                request_secs.append(time.perf_counter() - t)

        model = dm.build_model(case["q"], intake, None, timed_complete if complete else None,
                               v1.make_search_fn() if SEARCH else None)
        elapsed["build"] = round(time.perf_counter() - start, 2)
        rec["build_requests"] = {"count": len(request_secs),
                                 "combined_secs": round(sum(request_secs), 2),
                                 "max_secs": round(max(request_secs, default=0), 2)}
        rec["sources"] = len(model.get("sources") or [])
        rec["cited_params"] = sum(1 for p in model["params"].values() if p.get("source_kind") == "web")
        rec["kind"] = "code" if model.get("code") else "json"
        rec["fallback"] = model.get("code_fallback")
        rec["trace"] = model.get("build_trace")
        rec["open"] = [i.get("code") for i in model.get("open_problem_items") or []]
        start = time.perf_counter()
        res = ge.run_model(model, sims=sims)
        elapsed["engine"] = round(time.perf_counter() - start, 2)
        ol = {o["id"]: o["label"] for o in res["options"]}
        mid = next((d["id"] for d in model["dimensions"] if d["kind"] == "money"), None)
        rec["result"] = {ol[o]: {"p_best": round(po["p_best"], 3),
                                 **({"money_p50": round(po["dims"][mid]["p50"]), "money_p10": round(po["dims"][mid]["p10"]),
                                     "money_p90": round(po["dims"][mid]["p90"])} if mid else {}),
                                 **({"parts": {k: round(v) for k, v in po["money_parts"].items()}}
                                    if po.get("money_parts") else {})}
                         for o, po in res["per_option"].items()}
        start = time.perf_counter()
        rep = rv.build_any_report(case["q"], intake, {"summary": "", "nodes": [], "edges": []},
                                  {"template": "generic", "model": model, "params": model["params"]},
                                  None, res, complete_fn=None, use_llm=False)
        rec["lint"] = [i["code"] for i in rl.lint_report(rep["markdown"], model, intake.get("lang") or "en",
                                                         renderer=_da.md_body_to_html)]
        elapsed["report"] = round(time.perf_counter() - start, 2)
        rec["status"] = "ok"
        (out_dir / f"{case['key']}.model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        rec.update(status="error", error=f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-1500:])
    rec["secs"] = round(time.perf_counter() - t0, 1)
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--sims", type=int, default=3000)
    ap.add_argument("--search", action="store_true", help="web search (DeepSeek Search API, then Exa, then Tavily)")
    a = ap.parse_args()
    global SEARCH
    SEARCH = a.search
    v1.load_env(ROOT / ".env")
    cases = json.loads((Path(__file__).parent / "personal_eval.json").read_text(encoding="utf-8"))
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c["key"] in keep]
    out_dir = ROOT / "backend" / "uploads" / "personal_eval" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    with ThreadPoolExecutor(max_workers=a.parallel) as pool:
        futures = [pool.submit(one, c, out_dir, a.sims) for c in cases]
        for future in as_completed(futures):
            rec = future.result()
            results.append(rec)
            (out_dir / f"{rec['key']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
            best = ""
            if rec.get("result"):
                b = max(rec["result"].items(), key=lambda kv: kv[1]["p_best"])
                best = f"best={b[0]} {b[1]['p_best']:.0%}"
            print(f"{rec['key']:22s} {rec['status']:8s} {rec.get('kind', ''):4s} {rec.get('secs', 0):6.1f}s "
                  f"open={rec.get('open')} lint={rec.get('lint')} src={rec.get('sources')}/{rec.get('cited_params')} {best} {rec.get('error', '')[:120]}", flush=True)
    gen = [r for r in results if r.get("template") == "generic"]
    summ = {"cases": len(results), "generic": len(gen),
            "ok": sum(r["status"] == "ok" for r in gen),
            "code": sum(r.get("kind") == "code" for r in gen),
            "json_fallback": sum(r.get("kind") == "json" for r in gen),
            "errors": sum(r["status"] == "error" for r in gen),
            "clean": sum(r["status"] == "ok" and not r.get("open") for r in gen),
            "lint_clean": sum(r["status"] == "ok" and not r.get("lint") for r in gen),
            "open_codes": {}}
    for r in gen:
        for c in r.get("open") or []:
            summ["open_codes"][c] = summ["open_codes"].get(c, 0) + 1
    (out_dir / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + json.dumps(summ, ensure_ascii=False))
    print(f"→ {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
