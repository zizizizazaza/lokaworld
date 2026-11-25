"""Stability of personal-decision conclusions: the same question, run several
times from scratch (intake → model → engine, real LLM), should reach the same
conclusion. Measures how often the winning option changes between runs and
how far its share of lives moves.

    python backend/scripts/eval_personal_stability.py [--runs 3] [--only a,b] [--parallel 6] [--search]
    LOKA_PERSONAL_ENSEMBLE=1 python ...      # single model per run (the old way)

Writes backend/uploads/personal_stability/<run>/summary.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "app" / "services" / "personal"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_personal_case as v1  # noqa: E402
import decision_model as dm  # noqa: E402
import generic_engine as ge  # noqa: E402
import pipeline_v2 as p2  # noqa: E402

DEFAULT_KEYS = ["house_hz", "car", "house_family", "house_parents", "mba", "abroad_master", "job_offer",
                "side_business", "relocate_en", "kids_now", "marry_now", "pet", "vague", "hk_master"]


INTAKES = {}


def one_run(case, i, search):
    t0 = time.time()
    try:
        if case["key"] in INTAKES:            # the confirmed card: same for every run
            intake = json.loads(json.dumps(INTAKES[case["key"]]))
        else:
            card = dm.analyze(case["q"], v1.make_complete_fn(1800, 0.1))
            intake = p2.resolve_intake(case["q"], card)
        model = dm.build_model(case["q"], intake, None, v1.make_complete_fn(6000, 0.2),
                               v1.make_search_fn() if search else None)
        res = ge.run_model(model, sims=3000, with_flips=False, variants=[])
        lbl = {o["id"]: o["label"] for o in res["options"]}
        ens = res.get("ensemble") or {}
        pb = res["per_option"][res["best"]]["p_best"]
        clear = (ens.get("stable", True)) and pb >= 0.55 and max(
            res["per_option"], key=lambda o: res["per_option"][o]["p_best"]) == res["best"]
        return {"run": i, "ok": True, "best": res["best"], "best_label": lbl[res["best"]],
                "own_share": round(pb, 3), "clear": clear,
                "p_best": {lbl[o]: round(res["per_option"][o]["p_best"], 3) for o in res["per_option"]},
                "options": [o["label"] for o in res["options"]],
                "members": len(ens.get("members") or []) or 1, "agree": ens.get("agree"),
                "stable": ens.get("stable"), "secs": round(time.time() - t0, 1)}
    except Exception as e:  # noqa: BLE001
        return {"run": i, "ok": False, "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-800:]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--only")
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--search", action="store_true")
    ap.add_argument("--fixed-intake", action="store_true",
                    help="read each question once and reuse the card (a confirmed card does not change)")
    a = ap.parse_args()
    v1.load_env(ROOT / ".env")
    cases = {c["key"]: c for c in json.loads((Path(__file__).parent / "personal_eval.json").read_text(encoding="utf-8"))}
    keys = a.only.split(",") if a.only else DEFAULT_KEYS
    jobs = [(cases[k], i) for k in keys for i in range(a.runs)]
    if a.fixed_intake:
        cache = ROOT / "backend" / "uploads" / "personal_stability" / "intakes.json"
        if cache.is_file():
            INTAKES.update(json.loads(cache.read_text(encoding="utf-8")))

        def read(k):
            if k not in INTAKES:
                INTAKES[k] = p2.resolve_intake(cases[k]["q"], dm.analyze(cases[k]["q"], v1.make_complete_fn(1800, 0.1)))
        with ThreadPoolExecutor(max_workers=a.parallel) as pool:
            list(pool.map(read, keys))
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(INTAKES, ensure_ascii=False), encoding="utf-8")
    out_dir = ROOT / "backend" / "uploads" / "personal_stability" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=a.parallel) as pool:
        results = list(pool.map(lambda j: (j[0]["key"], one_run(j[0], j[1], a.search)), jobs))
    by = {}
    for k, r in results:
        by.setdefault(k, []).append(r)
    rows, same, spread_sum, n_ok, contra = [], 0, 0.0, 0, 0
    for k in keys:
        runs = [r for r in by.get(k, []) if r.get("ok")]
        if len(runs) < 2:
            rows.append({"key": k, "runs": by.get(k), "agree": None})
            continue
        n_ok += 1
        # options are named by the LLM each run: compare by the winner's position (o1, o2, …)
        bests = [r["best"] for r in runs]
        agree = len(set(bests)) == 1
        same += agree
        top = max(set(bests), key=bests.count)
        shares = [r["p_best"][dict(zip([f"o{j + 1}" for j in range(len(r["options"]))], r["options"]))[top]]
                  if top in [f"o{j + 1}" for j in range(len(r["options"]))] else 0.0 for r in runs]
        spread = max(shares) - min(shares)
        spread_sum += spread
        # what hurts: two runs that each read as a clear answer, with different winners
        clear_bests = {r["best"] for r in runs if r.get("clear")}
        contradiction = len(clear_bests) > 1
        contra += contradiction
        rows.append({"key": k, "agree": agree, "contradiction": contradiction,
                     "clear": [r.get("clear") for r in runs], "own_share": [r.get("own_share") for r in runs],
                     "bests": [r["best_label"] for r in runs],
                     "top_share": shares, "spread": round(spread, 3),
                     "members": [r.get("members") for r in runs], "member_agree": [r.get("agree") for r in runs]})
        print(f"{k:16s} {'SAME' if agree else 'DIFF'}{' CONTRA' if contradiction else '       '}  "
              f"clear={[int(bool(r.get('clear'))) for r in runs]}  winners={[r['best_label'][:14] for r in runs]}  "
              f"share={[round(s, 2) for s in shares]}  members={[r.get('members') for r in runs]}", flush=True)
    summ = {"questions": len(keys), "runs_each": a.runs, "compared": n_ok, "same_winner": same,
            "same_rate": round(same / n_ok, 3) if n_ok else None,
            "mean_share_spread": round(spread_sum / n_ok, 3) if n_ok else None,
            "contradictions": contra, "fixed_intake": a.fixed_intake,
            "ensemble": os.environ.get("LOKA_PERSONAL_ENSEMBLE", "default"), "rows": rows}
    (out_dir / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + json.dumps({k: v for k, v in summ.items() if k != "rows"}, ensure_ascii=False))
    print(f"→ {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
