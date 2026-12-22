"""Exercise the public-data path without any LLM or search API. Inputs are a JSON array of slots."""
import argparse
import json
import os
from pathlib import Path

from evaluate_v2 import load_engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, help="Dedicated public-data verification cache")
    parser.add_argument("--live", action="store_true", required=True,
                        help="Permit downloads from fixed statistical providers")
    args = parser.parse_args()
    items = json.loads(args.cases.read_text(encoding="utf-8-sig"))
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        parser.error("Supply between 1 and 50 cases")
    args.output.mkdir(parents=True, exist_ok=False)
    os.environ["LOKA_V2_CACHE_PATH"] = str(args.cache or args.output / "public.db")
    os.environ["LOKA_V2_SEARCH_LIMIT"] = "0"
    engine = load_engine()
    from app.services import v2_public_data, v2_publication, v2_forecast, v2_scoring
    runs, checks = [], []
    for idx, case in enumerate(items, 1):
        slots = {k: case[k] for k in ("event", "target", "metric") if k in case}
        scope, horizon = case.get("scope", "world"), case.get("time_horizon")
        question = case.get("question") or " ".join(slots.values())
        if not question.strip():
            parser.error("Each case needs a question or explicit fields")
        world = engine.build_v2_world(question, scope, slots, time_horizon=horizon, llm_fn=lambda *_: "{}",
                                      public_get=v2_public_data._download)
        q = engine.run_v2_quant_stage(world)
        bundle = world["baseline_anchors"]
        public = bundle.get("public", {})
        commercial = world.get("commerce", {})
        commerce_usage = {k:commercial.get(k) for k in ("cache","calls","errors")} if commercial else {}
        if bundle.get("calls", {}).get("search", 0):
            raise RuntimeError("Unexpected paid search")
        path = args.output / f"{idx:02}"
        path.mkdir()
        for lang in ("zh", "en"):
            metric, stat, _, _ = v2_publication._facts(world, q, lang)
            if metric["tier"] != q["metric"]["tier"] or (
                    metric["tier"] == "direct" and stat != q["headline_formatted"]):
                raise ValueError(f"Publication mismatch in case {idx}")
        refs, note, _ = v2_publication._reference_data(world, q, "zh")
        usage = dict(chat=dict(requests=0, prompt_tokens=0, cached_prompt_tokens=0, completion_tokens=0),
                     search_calls=0, public=public, commerce=commerce_usage)
        row = v2_forecast.freeze(world, q, usage)
        v2_forecast.archive(path, row)
        checks.append(dict(**case, tier=metric["tier"], value=q["headline_formatted"],
                           models=q["models_used"], used=q["used_anchor_ids"],
                           requests={**public.get("calls", {}), **commercial.get("calls", {})},
                           commerce_test=q.get("commerce_test"), scenario=q.get("scenario", {}).get("zh"),
                           discovery=world.get("parameter_plan"), parameters=q.get("parameter_audit"),
                           errors=public.get("errors", []) + commercial.get("errors", []), references=refs, source_note=note,
                           reason=q["metric"].get("reason_zh"), stats=q.get("statistics")))
        runs.append(row)
    evaluation = v2_scoring.evaluate(runs)
    for name, data in (("checks", checks), ("evaluation", evaluation)):
        (args.output / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
                                                   encoding="utf8")
    print(json.dumps(dict(requests=sum(sum(c["requests"].values()) for c in checks),
                          summary=evaluation["summary"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
