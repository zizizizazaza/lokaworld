"""Same question, same decision model, different agent counts: how much do
the agents move the assumptions and the conclusion?

    python backend/scripts/compare_agent_counts.py [--counts 10,50,200] [--question "..."]

Builds the intake, world and decision model ONCE, then runs the agent layer
and the engine for each count on a fresh copy of that model.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "app" / "services" / "personal"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_personal_case as v1  # noqa: E402
import pipeline_v2 as p2  # noqa: E402
import decision_model as dm  # noqa: E402
import self_world  # noqa: E402

Q = ("我 29 岁，在上海做产品经理，月薪 3.5 万，存款 60 万。拿到了一个全日制两年 MBA 的录取，学费加生活费大概 80 万。"
     "纠结要不要辞职去读，还是继续工作、争取明年升职。我比较看重长期收入和职业天花板，也担心两年没收入的压力。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=Q)
    ap.add_argument("--counts", default="10,50,200")
    a = ap.parse_args()
    v1.load_env(ROOT / ".env")
    fn = {k: v1.make_complete_fn(*v) for k, v in {
        "intake": (1800, 0.1), "world": (2500, 0.3), "model": (4000, 0.2), "cast": (4000, 0.4),
        "members": (3000, 0.8), "group": (2500, 0.7), "turn": (400, 0.7)}.items()}

    def agent_fn(s, u):
        if "You cast the AGENTS" in s:
            return fn["cast"](s, u)
        if "You create the individual MEMBERS" in s:
            return fn["members"](s, u)
        if "You play the MEMBERS" in s:
            return fn["group"](s, u)
        return fn["turn"](s, u)

    t0 = time.time()
    card = dm.analyze(a.question, fn["intake"])
    intake = p2.resolve_intake(a.question, card)
    world = self_world.build_self_world(a.question, p2.world_profile(intake), fn["world"])
    base = p2.build_inputs(a.question, intake, world, fn["model"], None)
    print(f"[{time.time() - t0:5.0f}s] model built once: {len(base['model']['params'])} params, "
          f"{len(base['model']['events'])} events, horizon {base['model']['horizon_months']}m", flush=True)
    res0 = p2.run_any_engine(intake, copy.deepcopy(base))
    ol = {o["id"]: o["label"] for o in res0["options"]}
    show = lambda r: ", ".join(f"{ol[o]} {r['per_option'][o]['p_best'] * 100:.1f}%" for o in ol)  # noqa: E731
    print(f"         no agents      → best {ol[res0['best']]} | {show(res0)}", flush=True)
    out = {"no_agents": {"best": res0["best"], "p_best": {o: res0["per_option"][o]["p_best"] for o in ol}}}
    for n in [int(x) for x in a.counts.split(",")]:
        t1 = time.time()
        assm = copy.deepcopy(base)
        it = dict(intake, sim={"agents": n, "rounds": 6, "storylines": 3})
        rec = p2.run_agent_layer(a.question, it, world, assm, agent_fn)
        res = p2.run_any_engine(it, assm)
        # the same agent decisions, counted the old way ("wait" as zero)
        import life_agents as la
        old_cal = la.calibrate(base["model"]["params"], {"roles": rec["roles"], "protagonist": rec["protagonist"]},
                               rec["storylines"], abstain=False)
        assm_old = copy.deepcopy(base)
        for pid, c in old_cal.items():
            assm_old["model"]["params"][pid]["value"] = c["after"]
        res_old = p2.run_any_engine(it, assm_old)
        print(f"         {n:3d} agents, abstainers counted as zero → {show(res_old)}", flush=True)
        moves = sorted(rec["calibration"].values(),
                       key=lambda c: -abs(c["after"] - c["before"]) / max(1e-9, c["high"] - c["low"]))
        print(f"[{time.time() - t0:5.0f}s] {n:3d} agents ({time.time() - t1:4.0f}s, {rec['stats']['calls']} calls) "
              f"→ best {ol[res['best']]} | {show(res)}", flush=True)
        for c in moves[:4]:
            share = abs(c["after"] - c["before"]) / max(1e-9, c["high"] - c["low"]) * 100
            print(f"           {c['label']}: {c['before']:.4g} → {c['after']:.4g}  "
                  f"(lean {c['signal']:+.2f}, evidence {c['confidence'] * 100:.0f}%, moved {share:.0f}% of range)", flush=True)
        out[str(n)] = {"best": res["best"], "p_best": {o: res["per_option"][o]["p_best"] for o in ol},
                       "moves": [{k: c[k] for k in ("label", "before", "after", "signal", "confidence", "n")} for c in moves]}
    (ROOT / "backend" / "uploads" / "personal_cases" / "agent_counts.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
