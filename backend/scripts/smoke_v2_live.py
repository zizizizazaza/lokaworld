"""Run selected live fixtures in an isolated directory. This incurs DeepSeek charges."""
import argparse
import json
import os
from pathlib import Path

from evaluate_v2 import load_engine


CASES = {
    "business": ("我拿出 $5,000 每周兼职 15h 做副业", "Micro-SaaS、模板与 SMB 定制", "净收益排名第一的概率",
                 "12 个月", "12m", "personal", 50, 4,
                 dict(currency="USD", plans=[dict(label=s, currency="USD") for s in ("Micro-SaaS", "模板", "SMB 定制")])),
    "mobility": ("一线城市出租车一夜全换 Robotaxi", "外卖骑手与出租车司机", "12 个月存活率",
                 "12 个月", "12m", "world", 100, 6, {}),
    "sample": ("过去30天历史样本中，120人中有45人通过", "下批学员", "通过率", "30 天", "30d", "personal", 50, 4, {}),
    "national": ("维持当前趋势", "中国", "城镇化率", "12 个月", "12m", "world", 24, 2, {}),
}


def article_md(story):
    lines = ["# " + story["title"], story["lead"]]
    lines.extend("## " + section["heading"] + "\n\n" + section["body"] for section in story["sections"])
    lines.append(story["closing"])
    if story.get("source_note"):
        lines.append(story["source_note"])
    for ref in story.get("sources", []):
        title = ref["title"].replace("[", r"\[").replace("]", r"\]")
        url = ref["url"].replace("(", "%28").replace(")", "%29")
        lines.append("\n".join([f"- [{title}]({url})"] + ["  - " + n for n in ref["notes"]]))
    return "\n\n".join(lines) + "\n"


def run(engine, root, name):
    from app.services import verdict_extractor, v2_publication
    d = root / name
    d.mkdir()
    event, target, metric, horizon, span, scope, agents, rounds, extra = CASES[name]
    slots = dict(event=event, target=target, metric=metric, horizon=horizon, **extra)
    question = f"如果{event}，预测{target}的{metric}在{horizon}后会怎样？"
    world = engine.build_v2_world(question, scope, slots, agent_count=agents, max_rounds=rounds, time_horizon=span)
    quant = engine.run_v2_quant_stage(world, max_rounds=rounds)
    for key, data in [("world", world), ("quant", quant)]:
        (d / (key + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    traj = engine.run_v2_agent_simulation(d, question, scope, world, quant, agents, rounds)
    actions = [json.loads(s) for s in (d / "04e_actions.jsonl").read_text(encoding="utf8").splitlines()]
    output = verdict_extractor.generate_v2_verdict_llm(d, name, world, quant, traj, actions, slots=slots, scope=scope)
    (d / "output.json").write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf8")
    for lang in ("zh", "en"):
        pack = output[lang]
        (d / f"{lang}-report.md").write_text(v2_publication.markdown(pack, lang), encoding="utf8")
        (d / f"{lang}-article.md").write_text(article_md(pack["article"]), encoding="utf8")
    usage = json.loads((d / "05_v2_usage.json").read_text(encoding="utf8"))
    print(name, quant["metric"]["tier"], quant["headline_formatted"], usage["chat"], usage["search_calls"])
    if usage["chat"]["requests"] == 0 or usage["chat"]["failures"]:
        raise RuntimeError("Inspect model configuration and stage usage before treating this as a live run.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True, help="New private directory outside source control")
    parser.add_argument("cases", nargs="+", choices=list(CASES))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    os.environ["LOKA_V2_CACHE_PATH"] = str(args.output.resolve() / "cache.db")
    engine = load_engine()
    for case in dict.fromkeys(args.cases):
        run(engine, args.output, case)
