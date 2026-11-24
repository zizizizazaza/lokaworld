"""
Run one personal-decision case end to end with the v2 pipeline (any question,
agent layer) WITHOUT Flask, Postgres or Docker — same functions the workflow
handlers call, real DeepSeek from .env.

    python backend/scripts/run_personal_case_v2.py                    # leader's case
    python backend/scripts/run_personal_case_v2.py --question "..." [--agents 10 --rounds 6 --storylines 3]
    python backend/scripts/run_personal_case_v2.py --card card.json   # a confirmed card

Writes 00_decision_intake.json, 00_self_world.json, 02_decision_assumptions.json,
07_life_agents.json, 06_decision.json, 05c_report.md, report_payload.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "app" / "services" / "personal"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_personal_case as v1  # noqa: E402  (env, LLM + search helpers)
import pipeline  # noqa: E402
import pipeline_v2 as p2  # noqa: E402
import decision_model as dm  # noqa: E402
import self_world  # noqa: E402
import report_v2  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=v1.ACCEPTANCE_QUESTION)
    ap.add_argument("--card", help="JSON file with a confirmed card (skips analyze)")
    ap.add_argument("--out")
    ap.add_argument("--sims", type=int, default=10_000)
    ap.add_argument("--agents", type=int)
    ap.add_argument("--rounds", type=int)
    ap.add_argument("--storylines", type=int)
    ap.add_argument("--no-search", action="store_true")
    a = ap.parse_args()

    v1.load_env(ROOT / ".env")
    out = Path(a.out) if a.out else ROOT / "backend" / "uploads" / "personal_cases" / \
        ("v2_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)

    def save(name, obj):
        (out / name).write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2),
                                encoding="utf-8")

    llm_intake = v1.make_complete_fn(1800, 0.1)
    llm_world = v1.make_complete_fn(2500, 0.3)
    llm_model = v1.make_complete_fn(4000, 0.2)
    llm_agent = v1.make_complete_fn(400, 0.7)
    llm_cast = v1.make_complete_fn(4000, 0.4)
    llm_report = v1.make_complete_fn(3000, 0.5)
    search = None if a.no_search else v1.make_search_fn()
    if llm_intake is None:
        print("no LLM_API_KEY in .env")
        return 1
    t0 = time.time()
    lap = lambda: f"[{time.time() - t0:6.1f}s]"  # noqa: E731

    card = json.loads(Path(a.card).read_text(encoding="utf-8")) if a.card else None
    if card is None:
        card = dm.analyze(a.question, llm_intake)
        save("00_analyze.json", card)
        if card.get("kind") == "safety":
            print(f"{lap()} SAFETY: {card.get('message')}")
            return 0
        print(f"{lap()} analyze: template={card['template']} options={[o['label'] for o in card.get('options') or []]}")
        print("         inputs: " + "; ".join(f"{i['label']}={i['value']}" for i in card.get("inputs") or []))
        print("         dims:   " + "; ".join(f"{d['label']}({d['kind']},w{d['weight']})" for d in card.get("dimensions") or []))
    sim = dict(card.get("sim") or {})
    for k in ("agents", "rounds", "storylines"):
        if getattr(a, k):
            sim[k] = getattr(a, k)
    card["sim"] = sim
    try:
        intake = p2.resolve_intake(a.question, card)
    except (p2.SafetyStop, pipeline.MissingProfileError) as e:
        print(f"{lap()} STOP before the run: {e}")
        save("00_stop.json", {"stop": str(e), "card": card})
        return 0
    save(p2.F_INTAKE, intake)

    world = self_world.build_self_world(a.question, p2.world_profile(intake), llm_world)
    save(pipeline.F_WORLD, world)
    print(f"{lap()} world: {len(world['nodes'])} nodes{' (fallback)' if world.get('fallback') else ''}")

    assm = p2.build_inputs(a.question, intake, world, llm_model if intake["template"] == "generic" else
                           v1.make_complete_fn(3000, 0.2), search)
    print(f"{lap()} inputs ({intake['template']}): {len(assm['params'])} params"
          + (f", {len(assm['model']['events'])} events, horizon {assm['model']['horizon_months']}m"
             if intake["template"] == "generic" else ""))

    n = {"spawned": 0, "actions": 0}

    def emit(kind, data):
        if kind == "agent_spawned":
            n["spawned"] += 1
        elif kind == "round_action":
            n["actions"] += 1
        elif kind == "round_progress":
            print(f"{lap()}   round {data['round']}/{data['total']} · {n['actions']} actions so far")

    llm_group = v1.make_complete_fn(2500, 0.7)
    llm_members = v1.make_complete_fn(3000, 0.8)

    def agent_fn(s, u):
        if "You cast the AGENTS" in s:
            return llm_cast(s, u)
        if "You create the individual MEMBERS" in s:
            return llm_members(s, u)
        if "You play the MEMBERS" in s:
            return llm_group(s, u)
        return llm_agent(s, u)

    rec = p2.run_agent_layer(a.question, intake, world, assm, agent_fn, emit=emit)
    save(p2.F_AGENTS, rec)
    save(pipeline.F_ASSUMPTIONS, assm)
    print(f"{lap()} agents: {n['spawned']} spawned, {rec['stats']['calls']} calls ({rec['stats']['failed']} failed), "
          f"cast_fallback={rec['cast_fallback']}")
    for pid, c in rec["calibration"].items():
        print(f"         calibrate {pid}: {c['before']:.4g} → {c['after']:.4g}  (signal {c['signal']:+.2f}, n={c['n']})")

    res = p2.run_any_engine(intake, assm, sims=a.sims)
    save(pipeline.F_DECISION, res)
    if intake["template"] == "generic":
        ol = {o["id"]: o["label"] for o in res["options"]}
        print(f"{lap()} engine: best={ol[res['best']]} p_best=" +
              ", ".join(f"{ol[o]} {res['per_option'][o]['p_best']:.3f}" for o in ol))
        for fl in res["flips"][:3]:
            print(f"         flip {fl['label']}: at {fl['flip_at']} ({fl['flip_direction']})")
        for o, c in res["check"].items():
            print(f"         check {ol[o]}: mc={c['money_mean_mc']} analytic={c['money_mean_analytic']}")
    else:
        h = res["headline"]
        print(f"{lap()} engine: p_success={h['p_success_mc']:.4f} (analytic {h['p_success_analytic']:.4f}) "
              f"ev_gap={h['ev_gap']:,.0f} stop_after={res['stop_after']}")

    rep = report_v2.build_any_report(a.question, intake, world, assm, rec, res, llm_report)
    save(p2.F_AGENTS, rec)   # now with storyline narratives
    save("05c_report.md", rep["markdown"])
    print(f"{lap()} report: {len(rep['markdown'])} chars · audit {rep['narrative_audit']}")
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("data_adapter", ROOT / "backend" / "app" / "services" / "data_adapter.py")
        da = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(da)
        payload = da.build_report_payload(report_md=rep["markdown"], requirement=a.question,
                                          report_json={"outline": {"title": rep["title"], "summary": rep["summary"]}})
        save("report_payload.json", payload)
        n_ex = sum(s["body"].count('class="inline-exhibit"') for s in payload["sections"])
        print(f"         frontend payload: {len(payload['sections'])} sections, {n_ex} exhibits")
        import report_lint
        issues = report_lint.lint_report(rep["markdown"], assm.get("model"), intake.get("lang") or "en",
                                         renderer=da.md_body_to_html)
        save("report_lint.json", issues)
        print(f"         report lint: {report_lint.summary(issues)}")
    except Exception as e:  # noqa: BLE001
        print(f"         (payload check skipped: {type(e).__name__}: {e})")
    print(f"done in {time.time() - t0:.1f}s → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
