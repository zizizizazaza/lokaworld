"""
life_agents.py — the agent layer of a personal-decision run.

Agents act, the engine counts.

1. cast      One LLM call turns the person-centred world into ROLES: the
             protagonist plus 5-12 people / organisations / groups around
             them. Every role gets 2-4 TYPED choices, and every choice says in
             advance which model parameters it pushes up or down (-1..+1).
             Nothing an agent "says" changes a number; only its choice does.
2. members   The requested agent count is spread over the roles. A collective
             role (recruiters, customers, colleagues, the market) is expanded
             into distinct individuals with their own background; an
             individual role (the spouse, a parent) stays one person. Members
             share their role's choices but decide for themselves.
3. rounds    For each storyline (a life the engine drew — the agents do not
             know how it ends) and each round, the round's facts are
             revealed, every member picks one of its role's choices with
             probabilities and one line of speech (members of a role are
             played in batches of up to 12 per call), then the protagonist
             decides.
4. calibrate Each parameter moves toward its high or low end by the push of
             the actions agents actually chose. A role's push is the MEAN over
             its members, and roles are weighted by their influence in the
             world — so 30 recruiters do not outvote one spouse just by being
             30. How far it moves grows with the evidence: the number of agent
             decisions behind it (more agents, rounds, storylines → closer to
             the full push). Never outside [low, high].

The timeline gets the same event shapes the economic simulation uses
(agent_spawned, round_progress, round_action with CREATE_POST /
CREATE_COMMENT), so the Agents and Discussion views render agents and their
exchanges without a separate UI.
"""

from __future__ import annotations

import json
import math
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional

try:
    from .scenario_record import ScenarioRecord, saved_record
except ImportError:  # standalone
    from scenario_record import ScenarioRecord, saved_record  # type: ignore

CompleteFn = Callable[[str, str], str]
EmitFn = Callable[[str, Dict[str, Any]], None]

MAX_MOVE = 0.9             # all roles agreeing, with ample evidence: 90% of the way to the bound
EVIDENCE_SCALE = 150.0     # agent decisions for ~63% confidence (see evidence_confidence)
BATCH = 12                 # members of one role played per call
_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)
_ID_RE = re.compile(r"[^a-z0-9_]+")
KINDS = ("person", "organization", "market", "channel")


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

def _cast_sys(lang: str, explore: bool = False) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    action_fields = (', "verify": "one real-world question for the user to ask, or empty"'
                     if explore else ', "effects": {"<param id>": -1..1}')
    action_rules = (
        "- Include choices that expose a real decision branch this role can control. For a "
        "consequential choice, verify names who to ask and what concrete condition to confirm "
        "before relying on it, e.g. Ask your manager whether an early release can be agreed in writing. "
        "Use an empty verify string for neutral actions. Treat confirmed facts and requirements "
        "as fixed. Use no invented figures, personal facts, or predictions.\n"
        if explore else
        "- effects: which PARAMETERS (ids from the list given) the choice pushes up (+) "
        "or down (-) if this role does it, -1..1 (1 = strong push). Only parameters this "
        "role really influences. A parameter with low == high is a fixed fact and cannot "
        "be pushed — never use it.\n"
    )
    return (
        "You cast the AGENTS of a simulation of one person's decision. The world "
        "around the person is given. Define the ROLES whose behaviour will most "
        "change how this decision turns out, and give each a small set of concrete "
        "choices it can make while the person lives with the decision.\n"
        "Return ONLY this JSON object:\n"
        "{\n"
        '  "protagonist": {"name": "short role name for the person", "persona": "2 sentences",\n'
        '                  "choices": [ {"id": "snake_case", "label": "..."' + action_fields + '} ]},\n'
        '  "roles": [ {"id": "snake_case", "name": "role name, e.g. Spouse / Recruiters / Target customers (SMB owners)",\n'
        '              "node": "<world node id it stands for>", "kind": "person|organization|market|channel",\n'
        '              "collective": true | false,   // true = a group of many different people (recruiters, customers, colleagues, classmates, the market)\n'
        '              "influence": 1-5,             // how much this role can change the outcome\n'
        '              "persona": "2 sentences: who they are, what they want",\n'
        '              "choices": [ {"id": "snake_case", "label": "..."' + action_fields + '} ]} ]\n'
        "}\n"
        "RULES:\n"
        "- 5-12 roles (not counting the protagonist). Individuals (a spouse, a parent, "
        "the current boss) are collective=false; groups the person deals with as many "
        "different people (employers hiring, customers, investors, peers) are "
        "collective=true.\n"
        "- 2-4 choices per role, things this role would actually do in a few months "
        "(invest / pass / ask for more traction; support / push back; renew the offer / "
        "withdraw it …). Include a neutral choice.\n"
        "- REALISM & MARKET FRICTION: choices must reflect realistic staged human and market "
        "reactions with switching costs and inertia — NOT cartoonish instant extremes. For "
        "example, in a tight job market dissatisfied employees more often quiet-quit, cut "
        "discretionary effort, push back on scope, or job-hunt passively before resigning; "
        "customers churn gradually or downgrade rather than vanishing overnight; investors "
        "and counterparties hedge or delay before pulling out completely.\n"
        + action_rules +
        "- Protagonist choices: in each storyline the person is ALREADY on one of the "
        "options; the choices are how they act on that path each round (push harder, "
        "cut costs, ask for help, network, consider giving up …) — NOT which option to "
        "pick.\n"
        "- No real names of private people; role names only.\n"
        f"- Write names, personas and labels in {language}.\n"
        "No prose."
    )


def _clean_choices(raw: Any, movable: set, lang: str, explore: bool = False) -> List[Dict[str, Any]]:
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
        choice = {"id": cid, "label": str(c.get("label") or cid)[:60], "effects": eff}
        if explore and isinstance(c.get("verify"), str):
            verify = " ".join(c["verify"].split())
            if 0 < len(verify) <= 160 and not any(ch.isdecimal() for ch in verify):
                choice["verify"] = verify
        out.append(choice)
    if not any(not c["effects"] and not c.get("verify") for c in out):
        out.append({"id": "wait", "label": _t(lang, "先观望", "Wait and see"), "effects": {}})
    return out[:5]


def _fallback_cast(world: Dict[str, Any], lang: str) -> Dict[str, Any]:
    nodes = [n for n in (world.get("nodes") or []) if n.get("kind") != "self"]
    nodes.sort(key=lambda n: -(n.get("influence") or 0))
    roles = []
    for i, n in enumerate(nodes[:12]):
        kind = n.get("kind") if n.get("kind") in KINDS else "person"
        roles.append({"id": _sid(n.get("id"), f"r{i + 1}"), "name": n.get("name") or f"role {i + 1}",
                      "node": n.get("id"), "kind": kind, "collective": kind in ("market", "organization"),
                      "influence": int(n.get("influence") or 3), "persona": n.get("role") or "",
                      "choices": [{"id": "support", "label": _t(lang, "支持", "Support"), "effects": {}},
                                  {"id": "wait", "label": _t(lang, "先观望", "Wait and see"), "effects": {}},
                                  {"id": "oppose", "label": _t(lang, "反对", "Push back"), "effects": {}}]})
    return {"protagonist": {"name": _t(lang, "当事人", "The person"), "persona": "",
                            "choices": [{"id": "continue", "label": _t(lang, "继续", "Keep going"), "effects": {}},
                                        {"id": "wait", "label": _t(lang, "先观望", "Wait and see"), "effects": {}}]},
            "roles": roles, "fallback": True}


def cast_roles(question: str, summary: str, lang: str, world: Dict[str, Any],
               options: List[Dict[str, Any]], params: Dict[str, Dict[str, Any]],
               complete_fn: Optional[CompleteFn], *, explore: bool = False) -> Dict[str, Any]:
    movable = set() if explore else {k for k, p in params.items() if p["high"] > p["low"]}
    if complete_fn is not None:
        ptab = [{"id": k, "label": p["label"], "value": p["value"], "low": p["low"], "high": p["high"],
                 "source": p.get("source_kind"), "movable": k in movable,
                 **({"currency": p["currency"]} if p.get("currency") else {})}
                for k, p in params.items()]
        user = (f"Decision: {summary or question}\n\nQuestion:\n{question}\n\n"
                f"Options: {json.dumps([o.get('label') for o in options], ensure_ascii=False)}\n\n"
                f"World nodes:\n{json.dumps([{k: n.get(k) for k in ('id', 'name', 'kind', 'role', 'influence')} for n in world.get('nodes') or []], ensure_ascii=False)}\n\n"
                f"PARAMETERS the simulation runs on:\n{json.dumps(ptab, ensure_ascii=False)}\n\n"
                "Output the JSON object.")
        for _ in range(2):
            try:
                obj = _parse(complete_fn(_cast_sys(lang, explore), user))
            except Exception:  # noqa: BLE001
                obj = None
            raw_roles = (obj or {}).get("roles") or (obj or {}).get("agents")
            if not isinstance(raw_roles, list):
                continue
            roles, seen = [], {"protagonist"}
            for i, a in enumerate(raw_roles):
                if not isinstance(a, dict):
                    continue
                rid = _sid(a.get("id") or a.get("name"), f"r{i + 1}")
                while rid in seen:
                    rid = f"{rid}_{i + 1}"
                seen.add(rid)
                kind = str(a.get("kind") or "person").lower()
                kind = kind if kind in KINDS else "person"
                infl = _f(a.get("influence"))
                roles.append({"id": rid, "name": str(a.get("name") or rid)[:40],
                              "node": str(a.get("node") or ""), "kind": kind,
                              "collective": bool(a.get("collective")),
                              "influence": int(max(1, min(5, round(infl)))) if infl is not None else 3,
                              "persona": str(a.get("persona") or "")[:300],
                              "choices": _clean_choices(a.get("choices"), movable, lang, explore)})
            if len(roles) < 2:
                continue
            pr = obj.get("protagonist") if isinstance(obj.get("protagonist"), dict) else {}
            protagonist = {"name": str(pr.get("name") or _t(lang, "当事人", "The person"))[:40],
                           "persona": str(pr.get("persona") or "")[:300],
                           "choices": _clean_choices(pr.get("choices"), movable, lang, explore)}
            return {"protagonist": protagonist, "roles": roles[:12], "fallback": False}
    return _fallback_cast(world, lang)


def allocate(roles: List[Dict[str, Any]], total: int) -> Dict[str, int]:
    """How many members each role gets for `total` world agents. Fewer agents
    than roles → the most influential roles, one each. More → every role one,
    the rest to collective roles in proportion to influence (largest
    remainder); without collective roles, to organisations and markets."""
    order = sorted(roles, key=lambda r: -r["influence"])
    if total <= len(order):
        return {r["id"]: 1 for r in order[:max(1, total)]}
    out = {r["id"]: 1 for r in order}
    # extra agents only go to groups of PEOPLE; an abstract force (interest
    # rates, cost of living — kind "channel") stays one voice however many
    # agents are requested
    people = [r for r in order if r["kind"] != "channel"]
    pool = [r for r in people if r["collective"]] or \
        [r for r in people if r["kind"] in ("organization", "market")] or people or order
    rest = total - len(order)
    tw = sum(r["influence"] for r in pool) or 1
    shares = [(r["id"], rest * r["influence"] / tw) for r in pool]
    for rid, s in shares:
        out[rid] += int(math.floor(s))
    left = rest - sum(int(math.floor(s)) for _, s in shares)
    for rid, s in sorted(shares, key=lambda t: -(t[1] - math.floor(t[1])))[:left]:
        out[rid] += 1
    return out


def _members_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You create the individual MEMBERS of one group in a simulation of a "
        "person's decision. Each member is a different realistic individual of that "
        "group — different background, situation and leaning — so the group does not "
        "speak with one voice.\n"
        "Return ONLY this JSON object:\n"
        '{"members": [ {"name": "short descriptive label, no real name (e.g. Foreign-firm HR lead, Startup CTO)", '
        '"persona": "one sentence: who they are and what they tend to do"} ]}\n'
        f"Write in {language}. No prose."
    )


def expand_members(role: Dict[str, Any], n: int, lang: str,
                   complete_fn: Optional[CompleteFn]) -> List[Dict[str, Any]]:
    if n <= 1:
        return [{"id": role["id"], "name": role["name"], "persona": role["persona"]}]
    got: List[Dict[str, Any]] = []
    if complete_fn is not None:
        for start in range(0, n, 25):
            k = min(25, n - start)
            try:
                obj = _parse(complete_fn(_members_sys(lang),
                                         f"Group: {role['name']} — {role['persona']}\n"
                                         f"Create {k} members"
                                         + (f" (different from: {', '.join(m['name'] for m in got[-10:])})" if got else "")
                                         + ".\nOutput the JSON object.")) or {}
            except Exception:  # noqa: BLE001
                obj = {}
            for m in obj.get("members") or []:
                if isinstance(m, dict) and str(m.get("name") or "").strip():
                    got.append({"name": str(m["name"]).strip()[:40], "persona": str(m.get("persona") or "")[:240]})
    out, names = [], set()
    for i in range(n):
        m = got[i] if i < len(got) else {"name": f"{role['name']} {i + 1}", "persona": role["persona"]}
        name = m["name"]
        if name in names:
            name = f"{name} {i + 1}"
        names.add(name)
        out.append({"id": f"{role['id']}__{i + 1}", "name": name, "persona": m["persona"]})
    return out


def build_cast(question: str, summary: str, lang: str, world: Dict[str, Any],
               options: List[Dict[str, Any]], params: Dict[str, Dict[str, Any]],
               n_agents: int, cast_fn: Optional[CompleteFn],
               member_fn: Optional[CompleteFn], *, explore: bool = False) -> Dict[str, Any]:
    cast = cast_roles(question, summary, lang, world, options, params, cast_fn, explore=explore)
    alloc = allocate(cast["roles"], max(1, n_agents - 1))
    cast["roles"] = [r for r in cast["roles"] if r["id"] in alloc]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {r["id"]: pool.submit(expand_members, r, alloc[r["id"]], lang, member_fn) for r in cast["roles"]}
        for r in cast["roles"]:
            r["members"] = futs[r["id"]].result()
    return cast


# ───────────────────────────────────────────────────────────────── rounds ──

def _group_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You play the MEMBERS of one group in a simulation of a person's decision. "
        "Each member acts the way THAT individual realistically would — with their own "
        "interests and background, not as an advisor and not to be nice. Members of a "
        "group may disagree. They only know what has happened so far.\n"
        "REALISM & MARKET FRICTION: Real people and markets face switching costs, income "
        "anxiety, contract lock-in, and behavioral inertia. In a tight/cold job market, "
        "dissatisfied employees typically respond first with quiet quitting, lower quality "
        "or discretionary effort, scope pushback, or passive job searching rather than "
        "instant mass resignation; customers churn gradually when switching has friction. "
        "Weight your probabilities and choices toward realistic staged reactions unless "
        "the round facts explicitly show an extreme breaking point.\n"
        "Return ONLY this JSON object:\n"
        '{"members": [ {"id": "<member id>", "choice": "<one choice id>", '
        '"probs": {"<choice id>": probability, ...}, "say": "one sentence, first person"} ]}\n'
        "One entry per member listed, in any order. probs: how likely THIS member is to "
        "make each choice (sum 1).\n"
        f"Write \"say\" in {language}, at most 50 characters/35 words. No numbers you were "
        "not given. No prose outside the JSON."
    )


def _agent_sys(lang: str) -> str:
    language = "Simplified Chinese" if lang == "zh" else "English"
    return (
        "You play ONE role in a simulation of a person's decision. Act the way this "
        "role realistically would — with its own interests, not as an advisor and "
        "not to be nice. You only know what has happened so far.\n"
        "REALISM & MARKET FRICTION: Account for real-world switching costs, budget/income "
        "constraints, and gradual adaptation. Avoid cartoonish instant extremes (such as "
        "immediate mass walkouts in a weak job market or overnight 100% customer defection); "
        "prefer realistic staged responses (quiet disengagement, hedging, renegotiation, "
        "gradual attrition) unless the round facts show a severe tipping point.\n"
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
        neutral = next((c["id"] for c in choices if not c["effects"] and not c.get("verify")), ids[0])
        choice = neutral
    say = str((raw or {}).get("say") or "").strip().replace("\n", " ")[:160]
    return {"choice": choice, "probs": probs, "say": say, "ok": raw is not None}


def _brief_facts(rounds_so_far: List[Dict[str, Any]], lang: str) -> str:
    lines = []
    for r in rounds_so_far:
        lines.append(f"{r['label']}: " + ("; ".join(r["facts"]) if r["facts"] else _t(lang, "无大事", "nothing major")))
    return "\n".join(lines)


def _round_digest(prev: Optional[Dict[str, Any]], roles: List[Dict[str, Any]], prot_name: str) -> str:
    """Last round in this storyline, per role: how the members split + two voices."""
    if not prev:
        return ""
    lines = []
    for r in roles:
        rs = [x for x in prev["responses"] if x.get("role_id") == r["id"]]
        if not rs:
            continue
        counts: Dict[str, int] = {}
        for x in rs:
            counts[x["choice_label"]] = counts.get(x["choice_label"], 0) + 1
        split = ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
        voices = " / ".join(x["say"] for x in rs if x["say"])[:160]
        lines.append(f"- {r['name']} ({split}): {voices}")
    if prev.get("decision"):
        lines.append(f"- {prot_name}: {prev['decision']['say']}")
    return "\n".join(lines)[:2500]


def run_rounds(question: str, summary: str, lang: str, cast: Dict[str, Any],
               storylines: List[Dict[str, Any]], complete_fn: Optional[CompleteFn], *,
               emit: Optional[EmitFn] = None, cancel_check=None, max_workers: int = 16) -> Dict[str, Any]:
    """storylines: [{key, label, premise, weight, rounds: [{label, facts: [str]}]}]"""
    prot = cast["protagonist"]
    roles = cast["roles"]
    n_rounds = max((len(s["rounds"]) for s in storylines), default=0)
    record = ScenarioRecord()
    lock = threading.Lock()
    stats = {"calls": 0, "failed": 0, "members_missing": 0}

    def call(sys_p: str, user_p: str) -> Optional[Dict[str, Any]]:
        if complete_fn is None:
            return None
        try:
            obj = _parse(complete_fn(sys_p, user_p))
        except Exception:  # noqa: BLE001
            obj = None
        with lock:
            stats["calls"] += 1
            if obj is None:
                stats["failed"] += 1
        return obj

    def publish(rec, name, department, timestamp, parent=None):
        rec.update(agent_name=name, department=department, timestamp=timestamp)
        if parent:
            rec["action_args"].update(post_author_name=prot["name"], post_content=parent["action_args"]["content"][:60])
        if emit:
            emit("round_action", {"round": rec["round_num"], "agent_name": rec["agent_name"],
                                  "id": rec["id"], "agent_id": rec["agent_id"], "scenario_id": rec["scenario_id"],
                                  "reply_to": rec.get("reply_to"), "source": rec["source"],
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
        return f"r{r:02d}-s{si}-{seq[0]:05d}"

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for r in range(n_rounds):
            if cancel_check:
                cancel_check()
            # 1) the protagonist posts the round's facts (deterministic, no LLM)
            live = [(si, s) for si, s in enumerate(storylines) if r < len(s["rounds"])]
            post_of = {}
            for si, s in live:
                rd = s["rounds"][r]
                content = f"【{s['label']}】{rd['label']}：" + (
                    "；".join(rd["facts"]) if rd["facts"] else _t(lang, "这一阶段没有大事发生。", "Nothing major happened."))
                post_of[si] = record.post(s["key"], r + 1, "protagonist", content, "simulation")
                publish(post_of[si], prot["name"], "self", ts(r, si))
            # 2) every role's members react, in batches, all storylines in parallel
            jobs = []
            for si, s in live:
                rd = s["rounds"][r]
                history = _brief_facts(s["rounds"][:r + 1], lang)
                prev = _round_digest(s["log"][-1] if s["log"] else None, roles, prot["name"])
                for role in roles:
                    mem = role["members"]
                    for b in range(0, len(mem), BATCH):
                        chunk = mem[b:b + BATCH]
                        user = (f"Group: {role['name']}. {role['persona']}\n"
                                f"The person: {prot['name']}. Decision: {summary or question}\n"
                                + (f"In this storyline the person has chosen: {s['path']}.\n" if s.get("path") else "")
                                + f"Story so far ({s['premise']}):\n{history}\n"
                                + (f"Last round:\n{prev}\n" if prev else "")
                                + f"Now: {rd['label']}.\nChoices: "
                                + json.dumps([{"id": c["id"], "label": c["label"]} for c in role["choices"]], ensure_ascii=False)
                                + "\nMembers:\n" + "\n".join(f"- {m['id']}: {m['name']} — {m['persona']}" for m in chunk)
                                + "\nOutput the JSON object.")
                        jobs.append((si, role, chunk, pool.submit(call, _group_sys(lang), user)))
            per_story: Dict[int, List[Dict[str, Any]]] = {si: [] for si, _ in live}
            for si, role, chunk, fut in jobs:
                obj = fut.result() or {}
                by_id = {}
                for m in obj.get("members") or []:
                    if isinstance(m, dict):
                        by_id[str(m.get("id") or "")] = m
                if len(chunk) == 1 and not by_id and obj.get("choice"):
                    by_id[chunk[0]["id"]] = obj           # a single-member answer in the flat shape
                for m in chunk:
                    raw = by_id.get(m["id"])
                    if raw is None:
                        with lock:
                            stats["members_missing"] += 1
                    pick = _choose(raw, role["choices"])
                    lab = next((c["label"] for c in role["choices"] if c["id"] == pick["choice"]), pick["choice"])
                    per_story[si].append({"agent_id": m["id"], "role_id": role["id"], "name": m["name"],
                                          "choice": pick["choice"], "choice_label": lab, "probs": pick["probs"],
                                          "say": pick["say"], "ok": pick["ok"]})
            for si, s in live:
                for x in per_story[si]:
                    txt = f"〔{x['choice_label']}〕{x['say']}" if x["say"] else f"〔{x['choice_label']}〕"
                    parent = post_of[si]
                    reply = record.reply(parent, r + 1, x["agent_id"], txt, "ai" if x["ok"] else "rule")
                    role_name = next((ro["name"] for ro in roles if ro["id"] == x["role_id"]), "")
                    publish(reply, x["name"], role_name, ts(r, si), parent)
            # 3) the protagonist decides, per storyline
            pjobs = []
            for si, s in live:
                rd = s["rounds"][r]
                cur = {"responses": per_story[si]}
                reacts = _round_digest(cur, roles, prot["name"])
                user = (f"You are: {prot['name']}. {prot['persona']}\n"
                        f"Your decision: {summary or question}\n"
                        + (f"In this storyline you chose \"{s['path']}\" at the start; the facts below are what "
                           f"happens on that path. Decide how you act on it now — you may think about giving up, "
                           f"but you cannot undo the choice by saying so.\n" if s.get("path") else "")
                        + f"Story so far ({s['premise']}):\n{_brief_facts(s['rounds'][:r + 1], lang)}\n"
                        f"What the people around you did this round:\n{reacts}\n"
                        f"Now: {rd['label']}. Your choices: "
                        + json.dumps([{"id": c["id"], "label": c["label"]} for c in prot["choices"]], ensure_ascii=False)
                        + "\nOutput the JSON object.")
                pjobs.append((si, s, pool.submit(call, _agent_sys(lang), user)))
            for si, s, fut in pjobs:
                pick = _choose(fut.result(), prot["choices"])
                lab = next((c["label"] for c in prot["choices"] if c["id"] == pick["choice"]), pick["choice"])
                dec = {"agent_id": "protagonist", "role_id": "protagonist", "name": prot["name"],
                       "choice": pick["choice"], "choice_label": lab, "probs": pick["probs"],
                       "say": pick["say"], "ok": pick["ok"]}
                s["log"].append({"round": r + 1, "label": s["rounds"][r]["label"],
                                 "facts": s["rounds"][r]["facts"], "responses": per_story[si], "decision": dec})
                parent = post_of[si]
                reply = record.reply(parent, r + 1, "protagonist", f"〔{lab}〕{pick['say']}",
                                     "ai" if pick["ok"] else "rule")
                publish(reply, prot["name"], "self", ts(r, si), parent)
            if emit:
                emit("round_progress", {"round": r + 1, "total": n_rounds})
    record.actions.sort(key=lambda a: a["timestamp"])
    return {"actions": record.actions, "stats": stats}


# ──────────────────────────────────────────────────────────── calibrate ──

def evidence_confidence(n: int, scale: float = None) -> float:
    """How far the agents may move an assumption, 0-1, from how many agent
    decisions bear on it: more agents, rounds and storylines = more evidence.
    ~0.3 with 10 agents, ~0.9 with 50, ~1 with 200 on a typical parameter."""
    return 1.0 - math.exp(-max(0, n) / (scale or EVIDENCE_SCALE))


def calibrate(params: Dict[str, Dict[str, Any]], cast: Dict[str, Any],
              storylines: List[Dict[str, Any]], max_move: float = None,
              abstain: bool = True) -> Dict[str, Any]:
    """→ {pid: {before, after, signal, confidence, n, drivers}} for every
    parameter some choice touches.

    A member's push is the effect of the action it actually CHOSE. Per
    storyline and round a ROLE's push is the mean over its members who took a
    position on this assumption (abstain=True: "wait and see" carries no
    information and is left out rather than counted as zero); roles are
    weighted by their influence (the protagonist by 5), storylines by
    `weight` — so headcount never buys a role more say. The parameter then
    moves toward its high or low end by signal × confidence × max_move, where
    confidence grows with the number of agent decisions behind it."""
    max_move = MAX_MOVE if max_move is None else max_move
    roles = {r["id"]: r for r in cast["roles"]}
    role_eff = {rid: {c["id"]: c["effects"] for c in r["choices"]} for rid, r in roles.items()}
    role_eff["protagonist"] = {c["id"]: c["effects"] for c in cast["protagonist"]["choices"]}
    role_w = {rid: float(r.get("influence") or 3) for rid, r in roles.items()}
    role_w["protagonist"] = 5.0
    role_name = {rid: r["name"] for rid, r in roles.items()}
    role_name["protagonist"] = cast["protagonist"]["name"]
    acc: Dict[str, Dict[str, Any]] = {}
    for s in storylines:
        sw = float(s.get("weight") or 1.0)
        for rd in s.get("log") or []:
            entries = rd["responses"] + ([rd["decision"]] if rd.get("decision") else [])
            by_role: Dict[str, List[Dict[str, Any]]] = {}
            for x in entries:
                by_role.setdefault(x.get("role_id") or x["agent_id"], []).append(x)
            for rid, xs in by_role.items():
                effs = role_eff.get(rid, {})
                touched = set()
                for eff in effs.values():
                    touched.update(eff.keys())
                for pid in touched:
                    sigs = [effs.get(x["choice"], {}).get(pid, 0.0) for x in xs]
                    if abstain:
                        # "wait and see" says nothing about this assumption —
                        # it must not dilute the members who did act on it
                        sigs = [v for v in sigs if v != 0.0]
                        if not sigs:
                            continue
                    sig = sum(sigs) / len(sigs)
                    w = sw * role_w.get(rid, 3.0)
                    a = acc.setdefault(pid, {"wsum": 0.0, "w": 0.0, "n": 0, "drivers": []})
                    a["wsum"] += w * sig
                    a["w"] += w
                    a["n"] += len(sigs)
                    if abs(sig) > 0.05:
                        top = max(xs, key=lambda x: abs(effs.get(x["choice"], {}).get(pid, 0.0)))
                        agree = sum(1 for x in xs if x["choice"] == top["choice"])
                        who = role_name.get(rid, top["name"])
                        if len(xs) > 1:
                            cjk = any("一" <= ch <= "鿿" for ch in who)
                            who = f"{who}（{agree}/{len(xs)}）" if cjk else f"{who} ({agree}/{len(xs)})"
                        a["drivers"].append({"agent": who, "storyline": s["label"], "round": rd["label"],
                                             "choice": top["choice_label"], "say": top["say"],
                                             "push": round(w * sig, 4)})
    out = {}
    for pid, a in acc.items():
        p = params.get(pid)
        if not p or p["high"] <= p["low"] or a["w"] <= 0:
            continue
        s = max(-1.0, min(1.0, a["wsum"] / a["w"]))
        conf = evidence_confidence(a["n"])
        v = p["value"]
        new = v + max_move * conf * s * ((p["high"] - v) if s > 0 else (v - p["low"]))
        new = max(p["low"], min(p["high"], new))
        drivers = sorted(a["drivers"], key=lambda d: -abs(d["push"]))[:12]
        out[pid] = {"label": p["label"], "before": v, "after": new, "signal": s, "confidence": conf,
                    "n": a["n"], "low": p["low"], "high": p["high"], "drivers": drivers}
    return out


# ─────────────────────────────────────────────────────────────── driver ──

def _verification_checks(cast, storylines):
    choices = {(r["id"], c["id"]): (r, c) for r in cast["roles"] for c in r["choices"] if c.get("verify")}
    checks = []
    seen = set()
    for s in storylines:
        for stage in s["log"]:
            for response in stage["responses"]:
                r, c = choices.get((response["role_id"], response["choice"]), ({}, {}))
                check = c.get("verify")
                if response["ok"] and check and check.casefold() not in seen:
                    seen.add(check.casefold())
                    checks.append({"role": r["name"], "choice": c["label"], "path": s.get("path"), "check": check})
    return checks[:2]


def run_agents(question: str, summary: str, lang: str, world: Dict[str, Any],
               options: List[Dict[str, Any]], params: Dict[str, Dict[str, Any]],
               storylines: List[Dict[str, Any]], sim_cfg: Dict[str, int],
               complete_fn: Optional[CompleteFn] = None, *,
               emit: Optional[EmitFn] = None, cancel_check=None, explore: bool = False) -> Dict[str, Any]:
    if complete_fn is None:
        try:
            from ..llm_adapter import complete as _c  # type: ignore
            complete_fn = lambda s, u: _c(s, u, temperature=0.7, max_tokens=2500)  # noqa: E731
            cast_fn = lambda s, u: _c(s, u, temperature=0.4, max_tokens=4000)  # noqa: E731
        except ImportError:
            complete_fn = cast_fn = None
    else:
        cast_fn = complete_fn
    cast = build_cast(question, summary, lang, world, options, params, sim_cfg["agents"], cast_fn, cast_fn,
                      explore=explore)
    self_label = _t(lang, "本人", "The person")
    roster = [{"id": "protagonist", "name": cast["protagonist"]["name"], "type": "Protagonist",
               "department": self_label, "persona": cast["protagonist"]["persona"],
               "summary": cast["protagonist"]["persona"][:200], "profession": self_label,
               "is_core": True, "role_id": "protagonist", "node_id": "self",
               "interests": [c["label"] for c in cast["protagonist"]["choices"]][:4]}]
    for r in cast["roles"]:
        for m in r["members"]:
            roster.append({"id": m["id"], "name": m["name"], "type": r["kind"].capitalize(),
                           "department": r["name"], "persona": m["persona"] or r["persona"],
                           "summary": (m["persona"] or r["persona"])[:200], "profession": r["name"],
                           "is_core": False, "role_id": r["id"], "node_id": str(r.get("node") or ""),
                           "choices": [c["label"] for c in r["choices"]],
                           "interests": [c["label"] for c in r["choices"]][:4]})
    for member in roster:
        member.update(role=member["persona"], group=member["department"], record_profile={})
    if emit:
        emit("agents_total", {"target": len(roster), "actual": len(roster)})
        for x in roster:
            emit("agent_spawned", x)
    rr = run_rounds(question, summary, lang, cast, storylines, complete_fn, emit=emit, cancel_check=cancel_check)
    cal = {} if explore else calibrate(params, cast, storylines)
    stories = [{k: s.get(k) for k in ("key", "label", "premise", "path", "weight", "outcome", "log")}
               for s in storylines]
    return {
        "config": dict(sim_cfg), "cast_fallback": bool(cast.get("fallback")),
        "protagonist": cast["protagonist"],
        "roles": [{k: r.get(k) for k in ("id", "name", "kind", "node", "collective", "influence", "persona", "choices")}
                  | {"members": len(r["members"])} for r in cast["roles"]],
        **saved_record(roster, stories, rr["actions"]),
        "calibration": cal, "stats": rr["stats"],
        **({"exploration": True, "verification": _verification_checks(cast, storylines)} if explore else {}),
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
    H = float(model["horizon_months"])
    out = []
    for j, pk in enumerate(picks):
        q = pk["quantile"]
        premise = (_t(lang, "较不利的情景", "a rough run") if q < 0.5 else
                   _t(lang, "较有利的情景", "a good run") if q > 0.5 else
                   _t(lang, "居中的情景", "a middling run"))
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
        label = _t(lang, f"故事线 {key}（{premise}）", f"Storyline {key} ({premise})")
        out.append({"key": key, "label": label, "premise": premise, "weight": 1.0,
                    "path": opt_lbl.get(pk["option"], ""), "rounds": rounds, "outcome": pk.get("outcome")})
    return out


def startup_storylines(res: Dict[str, Any], profile: Dict[str, Any], lang: str,
                       n_rounds: int, k: int, path: str = "") -> List[Dict[str, Any]]:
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
                    "premise": kind_name.get(kind, kind or ""), "path": path,
                    "weight": max(1e-3, float(mix.get(mix_key.get(kind, ""), 0.0) or 0.0)),
                    "rounds": rounds, "outcome": {"kind": kind}})
    return out
