"""
life_agents.py — the agent layer of a personal-decision run.

Agents act, the engine counts.

1. cast      One LLM call turns the person-centred world into agents: the
             protagonist plus the people / organisations around them. Every
             agent gets 2-4 TYPED choices, and every choice says in advance
             which model parameters it pushes up or down (-1..+1). Nothing an
             agent "says" changes a number; only its choice does, through
             these pre-declared effects.
2. rounds    For each storyline (a life the engine drew — the agents do not
             know how it ends) and each round, the round's facts are
             revealed, every world agent picks one of its choices with
             probabilities and one line of speech, then the protagonist
             decides. Calls in a round run in parallel.
3. calibrate Each parameter moves toward its high or low end by the
             probability-weighted push of the choices that touch it,
             averaged over storylines (weighted by how likely each
             storyline is) and damped — never outside [low, high]. Every
             move keeps the agents/rounds that drove it.

The timeline gets the same event shapes the economic simulation uses
(agent_spawned, round_progress, round_action with CREATE_POST /
CREATE_COMMENT), so the Population and Discussion views render agents and
their exchanges without a separate UI.
"""

from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional

CompleteFn = Callable[[str, str], str]
EmitFn = Callable[[str, Dict[str, Any]], None]

DAMP = 0.5                 # an all-agents-agree push moves a parameter half way to its bound
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)
_ID_RE = re.compile(r"[^a-z0-9_]+")
GROUP_LABELS = {
    "zh": {"self": "本人", "person": "身边的人", "organization": "机构", "market": "市场", "channel": "外部环境"},
    "en": {"self": "The person", "person": "People around them", "organization": "Organisations",
           "market": "Market", "channel": "Environment"},
}


def _parse(raw: str) -> Optional[Dict[str, Any]]:
    m = _JSON_RE.search(raw or "")
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        try:
            obj = json.loads(re.sub(r",\s*([}\]])", r"\1", m.group(0)))
        except json.JSONDecodeError:
            return None
    return obj if isinstance(obj, dict) else None


def _sid(v: Any, fb: str) -> str:
    s = _ID_RE.sub("_", str(v or "").lower()).strip("_")[:32]
    return s or fb


def _f(v: Any) -> Optional[float]:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def _t(lang: str, zh: str, en: str) -> str:
    return zh if lang == "zh" else en


# ─────────────────────────────────────────────────────────────────── cast ──

def _cast_sys(lang: str, n_world: int) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You cast the AGENTS of a simulation of one person's decision. The world "
        "around the person is given. Pick the people and organisations whose "
        "behaviour will most change how this decision turns out, and give each "
        "one a small set of concrete choices it can make while the person lives "
        "with the decision.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "protagonist": {"name": "short role name for the person", "persona": "2 sentences",\n'
        '                  "choices": [ {"id": "snake_case", "label": "...", "effects": {"<param id>": -1..1}} ]},\n'
        '  "agents": [ {"id": "snake_case", "name": "role name, e.g. Spouse / Angel investor / Target customer (SMB owner)",\n'
        '               "node": "<world node id it stands for>", "kind": "person|organization|market|channel",\n'
        '               "persona": "2 sentences: who they are, what they want",\n'
        '               "choices": [ {"id": "snake_case", "label": "...", "effects": {"<param id>": -1..1}} ]} ]\n'
        "}\n"
        "RULES:\n"
        f"- Exactly {n_world} agents (not counting the protagonist). Several agents may "
        "stand for one world node when it is a group (e.g. two different customers).\n"
        "- 2-4 choices per agent, things this role would actually do in a few months "
        "(invest / pass / ask for more traction; support / push back; renew the offer / "
        "withdraw it …). At least one neutral choice with empty effects.\n"
        "- effects: which PARAMETERS (ids from the list given) the choice pushes up (+) "
        "or down (-) if this role does it, -1..1 (1 = strong push). Only parameters this "
        "role really influences. A parameter with low == high is a fixed fact and cannot "
        "be pushed — never use it.\n"
        "- Protagonist choices: how the person can act each round (keep going, adjust, "
        "change course …), with effects on parameters the person controls.\n"
        "- No real names of private people; role names only.\n"
        f"- Write names, personas and labels in {language}.\n"
        "No prose."
    )


def _clean_choices(raw: Any, movable: set, lang: str) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for i, c in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(c, dict):
            continue
        cid = _sid(c.get("id") or c.get("label"), f"c{i + 1}")
        if cid in seen:
            continue
        seen.add(cid)
        eff = {}
        for k, v in (c.get("effects") or {}).items() if isinstance(c.get("effects"), dict) else []:
            x = _f(v)
            if k in movable and x is not None and x != 0:
                eff[k] = max(-1.0, min(1.0, x))
        out.append({"id": cid, "label": str(c.get("label") or cid)[:60], "effects": eff})
    if not any(not c["effects"] for c in out):
        out.append({"id": "wait", "label": _t(lang, "先观望", "Wait and see"), "effects": {}})
    return out[:5]


def _fallback_cast(world: Dict[str, Any], lang: str, n_world: int) -> Dict[str, Any]:
    nodes = [n for n in (world.get("nodes") or []) if n.get("kind") != "self"]
    nodes.sort(key=lambda n: -(n.get("influence") or 0))
    agents = []
    for i, n in enumerate(nodes[:n_world]):
        agents.append({"id": _sid(n.get("id"), f"a{i + 1}"), "name": n.get("name") or f"agent {i + 1}",
                       "node": n.get("id"), "kind": n.get("kind") or "person",
                       "persona": n.get("role") or "",
                       "choices": [{"id": "support", "label": _t(lang, "支持", "Support"), "effects": {}},
                                   {"id": "wait", "label": _t(lang, "先观望", "Wait and see"), "effects": {}},
                                   {"id": "oppose", "label": _t(lang, "反对", "Push back"), "effects": {}}]})
    return {"protagonist": {"name": _t(lang, "当事人", "The person"), "persona": "",
                            "choices": [{"id": "continue", "label": _t(lang, "继续", "Keep going"), "effects": {}},
                                        {"id": "wait", "label": _t(lang, "先观望", "Wait and see"), "effects": {}}]},
            "agents": agents, "fallback": True}


def cast_agents(question: str, summary: str, lang: str, world: Dict[str, Any],
                options: List[Dict[str, Any]], params: Dict[str, Dict[str, Any]],
                n_agents: int, complete_fn: Optional[CompleteFn]) -> Dict[str, Any]:
    n_world = max(2, n_agents - 1)
    movable = {k for k, p in params.items() if p["high"] > p["low"]}
    if complete_fn is not None:
        ptab = [{"id": k, "label": p["label"], "value": p["value"], "low": p["low"], "high": p["high"],
                 "movable": k in movable} for k, p in params.items()]
        user = (f"Decision: {summary or question}\n\nQuestion:\n{question}\n\n"
                f"Options: {json.dumps([o.get('label') for o in options], ensure_ascii=False)}\n\n"
                f"World nodes:\n{json.dumps([{k: n.get(k) for k in ('id', 'name', 'kind', 'role', 'influence')} for n in world.get('nodes') or []], ensure_ascii=False)}\n\n"
                f"PARAMETERS the simulation runs on:\n{json.dumps(ptab, ensure_ascii=False)}\n\n"
                "Output the JSON object.")
        for _ in range(2):
            try:
                obj = _parse(complete_fn(_cast_sys(lang, n_world), user))
            except Exception:  # noqa: BLE001
                obj = None
            if not obj or not isinstance(obj.get("agents"), list):
                continue
            agents, seen = [], {"protagonist"}
            for i, a in enumerate(obj["agents"]):
                if not isinstance(a, dict):
                    continue
                aid = _sid(a.get("id") or a.get("name"), f"a{i + 1}")
                while aid in seen:
                    aid = f"{aid}_{i + 1}"
                seen.add(aid)
                kind = str(a.get("kind") or "person").lower()
                agents.append({"id": aid, "name": str(a.get("name") or aid)[:40],
                               "node": str(a.get("node") or ""), "kind": kind if kind in GROUP_LABELS["en"] else "person",
                               "persona": str(a.get("persona") or "")[:300],
                               "choices": _clean_choices(a.get("choices"), movable, lang)})
            if len(agents) < 2:
                continue
            pr = obj.get("protagonist") if isinstance(obj.get("protagonist"), dict) else {}
            protagonist = {"name": str(pr.get("name") or _t(lang, "当事人", "The person"))[:40],
                           "persona": str(pr.get("persona") or "")[:300],
                           "choices": _clean_choices(pr.get("choices"), movable, lang)}
            return {"protagonist": protagonist, "agents": agents[:n_world], "fallback": False}
    return _fallback_cast(world, lang, n_world)


# ───────────────────────────────────────────────────────────────── rounds ──

def _agent_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You play ONE role in a simulation of a person's decision. Act the way this "
        "role realistically would — with its own interests, not as an advisor and "
        "not to be nice. You only know what has happened so far.\n"
        "Return ONLY this JSON object:\n"
        '{"choice": "<one choice id>", "probs": {"<choice id>": probability, ...}, '
        '"say": "one or two sentences, first person, what you say or do"}\n'
        "probs: how likely this role is to make each choice in this situation (sum 1).\n"
        f"Write \"say\" in {language}, at most 60 characters/40 words. No numbers you "
        "were not given. No prose outside the JSON."
    )


def _choose(raw: Optional[Dict[str, Any]], choices: List[Dict[str, Any]]) -> Dict[str, Any]:
    ids = [c["id"] for c in choices]
    probs = {}
    if raw and isinstance(raw.get("probs"), dict):
        for k, v in raw["probs"].items():
            k2 = _sid(k, "")
            x = _f(v)
            if k2 in ids and x is not None and x > 0:
                probs[k2] = x
    choice = _sid((raw or {}).get("choice"), "")
    if choice not in ids:
        choice = max(probs, key=probs.get) if probs else None
    if not probs:
        probs = {choice: 1.0} if choice else {c: 1.0 / len(ids) for c in ids}
    tot = sum(probs.values())
    probs = {k: v / tot for k, v in probs.items()}
    if choice is None:
        neutral = next((c["id"] for c in choices if not c["effects"]), ids[0])
        choice = neutral
    say = str((raw or {}).get("say") or "").strip().replace("\n", " ")[:160]
    return {"choice": choice, "probs": probs, "say": say, "ok": raw is not None}


def _brief_facts(rounds_so_far: List[Dict[str, Any]], lang: str) -> str:
    lines = []
    for r in rounds_so_far:
        lines.append(f"{r['label']}: " + ("; ".join(r["facts"]) if r["facts"] else _t(lang, "无大事", "nothing major")))
    return "\n".join(lines)


def run_rounds(question: str, summary: str, lang: str, cast: Dict[str, Any],
               storylines: List[Dict[str, Any]], complete_fn: Optional[CompleteFn], *,
               emit: Optional[EmitFn] = None, cancel_check=None, max_workers: int = 12) -> Dict[str, Any]:
    """storylines: [{key, label, premise, weight, rounds: [{label, facts: [str]}]}]"""
    prot = cast["protagonist"]
    agents = cast["agents"]
    n_rounds = max((len(s["rounds"]) for s in storylines), default=0)
    actions: List[Dict[str, Any]] = []
    lock = threading.Lock()
    stats = {"calls": 0, "failed": 0}

    def call(sys_p: str, user_p: str) -> Optional[Dict[str, Any]]:
        if complete_fn is None:
            return None
        try:
            raw = complete_fn(sys_p, user_p)
            obj = _parse(raw)
        except Exception:  # noqa: BLE001
            obj = None
        with lock:
            stats["calls"] += 1
            if obj is None:
                stats["failed"] += 1
        return obj

    def act(rec: Dict[str, Any]):
        with lock:
            actions.append(rec)
        if emit:
            emit("round_action", {"round": rec["round_num"], "agent_name": rec["agent_name"],
                                  "action_type": rec["action_type"],
                                  "content": rec["action_args"].get("content", ""),
                                  "target_name": rec["action_args"].get("post_author_name", ""),
                                  "post_content": rec["action_args"].get("post_content", ""),
                                  "department": rec.get("department", ""), "timestamp": rec["timestamp"]})

    for s in storylines:
        s["log"] = []
    seq = [0]

    def ts(r: int, si: int) -> str:
        seq[0] += 1
        return f"r{r:02d}-s{si}-{seq[0]:04d}"

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for r in range(n_rounds):
            if cancel_check:
                cancel_check()
            # 1) protagonist posts the round's facts (deterministic, no LLM)
            live = [(si, s) for si, s in enumerate(storylines) if r < len(s["rounds"])]
            post_of: Dict[int, str] = {}
            for si, s in live:
                rd = s["rounds"][r]
                content = f"【{s['label']}】{rd['label']}：" + (
                    "；".join(rd["facts"]) if rd["facts"] else _t(lang, "这一阶段没有大事发生。", "Nothing major happened."))
                post_of[si] = content[:60]
                act({"round_num": r + 1, "agent_name": prot["name"], "action_type": "CREATE_POST",
                     "action_args": {"content": content}, "timestamp": ts(r, si), "department": "self"})
            # 2) world agents react, all storylines in parallel
            jobs = []
            for si, s in live:
                rd = s["rounds"][r]
                history = _brief_facts(s["rounds"][:r + 1], lang)
                prev = s["log"][-1] if s["log"] else None
                prev_lines = ""
                if prev:
                    prev_lines = "\n".join(f"- {x['name']}: {x['say']}" for x in prev["responses"] if x["say"])[:1500]
                    if prev.get("decision"):
                        prev_lines += f"\n- {prot['name']}: {prev['decision']['say']}"
                for a in agents:
                    user = (f"You are: {a['name']}. {a['persona']}\n"
                            f"The person: {prot['name']}. Decision: {summary or question}\n"
                            f"Story so far ({s['premise']}):\n{history}\n"
                            + (f"Last round:\n{prev_lines}\n" if prev_lines else "")
                            + f"Now: {rd['label']}.\nYour choices: "
                            + json.dumps([{"id": c["id"], "label": c["label"]} for c in a["choices"]], ensure_ascii=False)
                            + "\nOutput the JSON object.")
                    jobs.append((si, a, pool.submit(call, _agent_sys(lang), user)))
            per_story: Dict[int, List[Dict[str, Any]]] = {si: [] for si, _ in live}
            for si, a, fut in jobs:
                pick = _choose(fut.result(), a["choices"])
                lab = next((c["label"] for c in a["choices"] if c["id"] == pick["choice"]), pick["choice"])
                per_story[si].append({"agent_id": a["id"], "name": a["name"], "choice": pick["choice"],
                                      "choice_label": lab, "probs": pick["probs"], "say": pick["say"],
                                      "ok": pick["ok"]})
            for si, s in live:
                for x in per_story[si]:
                    txt = f"〔{x['choice_label']}〕{x['say']}" if x["say"] else f"〔{x['choice_label']}〕"
                    act({"round_num": r + 1, "agent_name": x["name"], "action_type": "CREATE_COMMENT",
                         "action_args": {"content": txt, "post_author_name": prot["name"],
                                         "post_content": post_of[si]},
                         "timestamp": ts(r, si), "department": next((a["kind"] for a in agents if a["id"] == x["agent_id"]), "")})
            # 3) the protagonist decides, per storyline
            pjobs = []
            for si, s in live:
                rd = s["rounds"][r]
                reacts = "\n".join(f"- {x['name']}〔{x['choice_label']}〕{x['say']}" for x in per_story[si])[:2500]
                user = (f"You are: {prot['name']}. {prot['persona']}\n"
                        f"Your decision: {summary or question}\n"
                        f"Story so far ({s['premise']}):\n{_brief_facts(s['rounds'][:r + 1], lang)}\n"
                        f"What the people around you did this round:\n{reacts}\n"
                        f"Now: {rd['label']}. Your choices: "
                        + json.dumps([{"id": c["id"], "label": c["label"]} for c in prot["choices"]], ensure_ascii=False)
                        + "\nOutput the JSON object.")
                pjobs.append((si, s, pool.submit(call, _agent_sys(lang), user)))
            for si, s, fut in pjobs:
                pick = _choose(fut.result(), prot["choices"])
                lab = next((c["label"] for c in prot["choices"] if c["id"] == pick["choice"]), pick["choice"])
                dec = {"agent_id": "protagonist", "name": prot["name"], "choice": pick["choice"],
                       "choice_label": lab, "probs": pick["probs"], "say": pick["say"], "ok": pick["ok"]}
                s["log"].append({"round": r + 1, "label": s["rounds"][r]["label"],
                                 "facts": s["rounds"][r]["facts"], "responses": per_story[si], "decision": dec})
                act({"round_num": r + 1, "agent_name": prot["name"], "action_type": "CREATE_COMMENT",
                     "action_args": {"content": f"〔{lab}〕{pick['say']}", "post_author_name": prot["name"],
                                     "post_content": post_of[si]},
                     "timestamp": ts(r, si), "department": "self"})
            if emit:
                emit("round_progress", {"round": r + 1, "total": n_rounds})
    actions.sort(key=lambda a: a["timestamp"])
    return {"actions": actions, "stats": stats}


# ──────────────────────────────────────────────────────────── calibrate ──

def calibrate(params: Dict[str, Dict[str, Any]], cast: Dict[str, Any],
              storylines: List[Dict[str, Any]], damp: float = DAMP) -> Dict[str, Any]:
    """→ {pid: {before, after, signal, n, drivers}} for every parameter some
    choice touches. Weighted mean of Σ_choice p(choice)·effect over all
    responses, storylines weighted by `weight`."""
    choice_eff: Dict[str, Dict[str, Dict[str, float]]] = {}
    for a in cast["agents"]:
        choice_eff[a["id"]] = {c["id"]: c["effects"] for c in a["choices"]}
    choice_eff["protagonist"] = {c["id"]: c["effects"] for c in cast["protagonist"]["choices"]}
    acc: Dict[str, Dict[str, Any]] = {}
    for s in storylines:
        w = float(s.get("weight") or 1.0)
        for rd in s.get("log") or []:
            for x in rd["responses"] + ([rd["decision"]] if rd.get("decision") else []):
                effs = choice_eff.get(x["agent_id"], {})
                touched = set()
                for eff in effs.values():
                    touched.update(eff.keys())
                for pid in touched:
                    sig = sum(p * effs.get(c, {}).get(pid, 0.0) for c, p in x["probs"].items())
                    a = acc.setdefault(pid, {"wsum": 0.0, "w": 0.0, "n": 0, "drivers": []})
                    a["wsum"] += w * sig
                    a["w"] += w
                    a["n"] += 1
                    if abs(sig) > 0.05:
                        a["drivers"].append({"agent": x["name"], "storyline": s["label"], "round": rd["label"],
                                             "choice": x["choice_label"], "say": x["say"],
                                             "push": round(w * sig, 4)})
    out = {}
    for pid, a in acc.items():
        p = params.get(pid)
        if not p or p["high"] <= p["low"] or a["w"] <= 0:
            continue
        s = max(-1.0, min(1.0, a["wsum"] / a["w"]))
        v = p["value"]
        new = v + damp * s * ((p["high"] - v) if s > 0 else (v - p["low"]))
        new = max(p["low"], min(p["high"], new))
        drivers = sorted(a["drivers"], key=lambda d: -abs(d["push"]))[:3]
        out[pid] = {"label": p["label"], "before": v, "after": new, "signal": s, "n": a["n"],
                    "low": p["low"], "high": p["high"], "drivers": drivers}
    return out


# ─────────────────────────────────────────────────────────────── driver ──

def run_agents(question: str, summary: str, lang: str, world: Dict[str, Any],
               options: List[Dict[str, Any]], params: Dict[str, Dict[str, Any]],
               storylines: List[Dict[str, Any]], sim_cfg: Dict[str, int],
               complete_fn: Optional[CompleteFn] = None, *,
               emit: Optional[EmitFn] = None, cancel_check=None) -> Dict[str, Any]:
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.7, max_tokens=400)  # noqa: E731
            cast_fn = lambda s, u: _c(s, u, temperature=0.4, max_tokens=4000)  # noqa: E731
        except ImportError:
            complete_fn = cast_fn = None
    else:
        cast_fn = complete_fn
    cast = cast_agents(question, summary, lang, world, options, params, sim_cfg["agents"], cast_fn)
    groups = GROUP_LABELS["zh" if lang == "zh" else "en"]
    roster = [{"id": "protagonist", "name": cast["protagonist"]["name"], "type": "Protagonist",
               "department": groups["self"], "persona": cast["protagonist"]["persona"],
               "summary": cast["protagonist"]["persona"][:200], "profession": groups["self"],
               "is_core": True, "interests": [c["label"] for c in cast["protagonist"]["choices"]][:4]}]
    for a in cast["agents"]:
        roster.append({"id": a["id"], "name": a["name"], "type": a["kind"].capitalize(),
                       "department": groups.get(a["kind"], a["kind"]), "persona": a["persona"],
                       "summary": a["persona"][:200], "profession": a["name"], "is_core": False,
                       "choices": [c["label"] for c in a["choices"]],
                       "interests": [c["label"] for c in a["choices"]][:4]})
    if emit:
        emit("agents_total", {"target": len(roster), "actual": len(roster)})
        for r in roster:
            emit("agent_spawned", r)
    rr = run_rounds(question, summary, lang, cast, storylines, complete_fn, emit=emit, cancel_check=cancel_check)
    cal = calibrate(params, cast, storylines)
    return {
        "config": dict(sim_cfg), "cast_fallback": bool(cast.get("fallback")),
        "protagonist": cast["protagonist"], "agents": cast["agents"], "roster": roster,
        "storylines": [{k: s.get(k) for k in ("key", "label", "premise", "weight", "outcome", "log")}
                       for s in storylines],
        "calibration": cal, "actions": rr["actions"], "stats": rr["stats"],
    }


# ─────────────────────────────────────────────────────── storyline facts ──

def _round_windows(total_months: float, n: int) -> List[tuple]:
    step = total_months / n
    return [(i * step, (i + 1) * step) for i in range(n)]


def _mlabel(lang: str, a: float, b: float, i: int) -> str:
    a1, b1 = int(round(a)) + 1, int(round(b))
    return _t(lang, f"第 {i + 1} 阶段（第 {a1}–{b1} 个月）", f"Stage {i + 1} (months {a1}-{b1})")


def generic_storylines(model: Dict[str, Any], picks: List[Dict[str, Any]], n_rounds: int) -> List[Dict[str, Any]]:
    """Engine lives (generic_engine.pick_storylines) → rounds of facts."""
    lang = model.get("lang") or "en"
    opt_lbl = {o["id"]: o["label"] for o in model["options"]}
    names = {0: _t(lang, "偏差的一遍", "a rough run"), 1: _t(lang, "中间的一遍", "a middling run"),
             2: _t(lang, "偏好的一遍", "a good run")}
    if len(picks) == 1:
        names = {0: _t(lang, "中间的一遍", "a middling run")}
    H = float(model["horizon_months"])
    out = []
    for j, pk in enumerate(picks):
        rounds = []
        for i, (a, b) in enumerate(_round_windows(H, n_rounds)):
            facts = []
            if i == 0:
                facts.append(_t(lang, f"选择了「{opt_lbl[pk['option']]}」", f"chose \"{opt_lbl[pk['option']]}\""))
            for ev in pk["timeline"]:
                if a <= ev["month"] < b or (i == n_rounds - 1 and ev["month"] >= b):
                    m = int(ev["month"]) + 1
                    if ev.get("switch_to") and pk.get("switched") == ev["event"]:
                        facts.append(_t(lang, f"第 {m} 个月：{ev['label']}，转向「{opt_lbl.get(ev['switch_to'], '')}」",
                                        f"month {m}: {ev['label']} — switched to \"{opt_lbl.get(ev['switch_to'], '')}\""))
                    else:
                        facts.append(_t(lang, f"第 {m} 个月：{ev['label']}", f"month {m}: {ev['label']}"))
            rounds.append({"label": _mlabel(lang, a, b, i), "facts": facts})
        key = "ABCD"[j] if j < 4 else str(j + 1)
        label = _t(lang, f"故事线 {key}（{names.get(j, '')}）", f"Storyline {key} ({names.get(j, '')})")
        out.append({"key": key, "label": label, "premise": names.get(j, ""), "weight": 1.0,
                    "rounds": rounds, "outcome": pk.get("outcome")})
    return out


def startup_storylines(res: Dict[str, Any], profile: Dict[str, Any], lang: str,
                       n_rounds: int, k: int) -> List[Dict[str, Any]]:
    """Representative lives of the startup engine (one per outcome kind) →
    rounds over the attempt. Weighted by how often each outcome happens."""
    reps = res.get("representatives") or []
    mix = res.get("outcome_mix") or {}
    kind_name = {"success": _t(lang, "做成的那一遍", "the run where it works"),
                 "ran_out": _t(lang, "钱先烧完的那一遍", "the run where the money runs out"),
                 "failed": _t(lang, "做满没成的那一遍", "the run that goes full term and fails")}
    mix_key = {"success": "success", "ran_out": "ran_out", "failed": "failed_full_term"}
    regime_name = {"cold": _t(lang, "偏冷", "cold"), "normal": _t(lang, "正常", "normal"), "hot": _t(lang, "偏热", "hot")}
    L = float(profile.get("attempt_months") or 18)
    out = []
    for j, rp in enumerate(reps[:k]):
        kind = rp.get("outcome")
        rounds = []
        path = rp.get("path_quarterly") or []
        stop_m = rp.get("months_in_attempt")
        succ_m = rp.get("success_month")
        for i, (a, b) in enumerate(_round_windows(L, n_rounds)):
            facts = []
            if i == 0:
                facts.append(_t(lang, f"开始做第 {int(profile.get('prior_failures', 0)) + 1} 个产品，市场{regime_name.get(rp.get('regime'), rp.get('regime') or '')}",
                                f"started attempt {int(profile.get('prior_failures', 0)) + 1}; the market is {regime_name.get(rp.get('regime'), rp.get('regime') or '')}"))
            if succ_m is not None and a <= succ_m < b:
                facts.append(_t(lang, f"第 {int(succ_m) + 1} 个月：产品开始稳定赚钱", f"month {int(succ_m) + 1}: the product starts paying"))
            if kind == "ran_out" and stop_m is not None and a <= stop_m < b:
                facts.append(_t(lang, f"第 {int(stop_m) + 1} 个月：存款见底，被迫停下", f"month {int(stop_m) + 1}: savings hit zero; forced to stop"))
            if kind == "failed" and i == n_rounds - 1:
                facts.append(_t(lang, "做满了计划的时间，产品没有起来", "the planned time is up and the product has not taken off"))
            qi = int(b // 3)
            on_attempt = kind == "success" or stop_m is None or stop_m >= b
            if path and qi < len(path) and on_attempt and path[qi] is not None:
                sav = path[qi]
                facts.append(_t(lang, f"阶段末存款约 {sav / 1e4:.1f} 万", f"savings at stage end ≈ {sav:,.0f}"))
            if kind != "success" and stop_m is not None and b > stop_m and not (a <= stop_m < b):
                facts.append(_t(lang, "已经停止这次尝试，在找工作或已回去上班", "no longer on the attempt; job hunting or back at work"))
            rounds.append({"label": _mlabel(lang, a, b, i), "facts": facts})
        key = "ABCD"[j] if j < 4 else str(j + 1)
        out.append({"key": key, "label": _t(lang, f"故事线 {key}（{kind_name.get(kind, kind)}）",
                                             f"Storyline {key} ({kind_name.get(kind, kind)})"),
                    "premise": kind_name.get(kind, kind or ""),
                    "weight": max(1e-3, float(mix.get(mix_key.get(kind, ""), 0.0) or 0.0)),
                    "rounds": rounds, "outcome": {"kind": kind}})
    return out
