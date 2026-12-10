"""P2: Executive Timeline Summary & Top-5 High-Conflict Verbatim Agent Quotes.

Distills any multi-round Economic / social scenario simulation into a scannable,
1-click-copyable executive briefing card at the top of the report:

1. **Milestones (3–4 plain-language causal checkpoints)**:
   - Multi-year runs (`world_state` present): `Day 1 / Baseline`, `Year 1`,
     `Year 2–3`, `Year 5` (or final year), citing realized world-state variable
     shifts and concrete triggers — zero consulting jargon.
   - Short-horizon / legacy runs: sequential round milestones derived from
     real simulation actions + ledger headline results.
2. **Top 5 High-Conflict Verbatim Agent Quotes**:
   - Strictly verbatim from the simulation action log (`CREATE_POST`,
     `CREATE_COMMENT`, `QUOTE_POST`), excluding system state anchors.
   - Ranked by conflict intensity (direct disagreement, risk/cost pushback,
     quantitative claims, sharp contrast) with role & stance diversity
     (max 1 quote per agent).
3. **`copy_text`**: Ready-to-share plain-text executive summary for 1-click copy.

Standalone-importable, deterministic, zero LLM latency.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


_SYSTEM_POST_PREFIXES = (
    "[calibrated",
    "[realized world state",
    "[world state",
    "[system",
    "[round ",
    "=== ",
)

_CONFLICT_CUES = re.compile(
    r"\b("
    r"disagree|wrong|illusion|myth|trap|backfire|unsustainable|delusion|naive|"
    r"bankrupt|collapse|hollow|burnout|outage|incident|breach|revolt|strike|"
    r"poach|poaching|exodus|attrition|turnover|bleeding|squeezed|crushed|"
    r"shortage|bottleneck|gridlock|crisis|panic|bubble|fraud|litigation|"
    r"retaliat|boycott|defection|arbitrage|undercut|disrupt|cannibaliz|"
    r"pushback|objection|warning|reckless|shortsighted|false economy|"
    r"actually|however|reality is|in reality|net negative|losing money|"
    r"cannot replace|won't replace|will fail|already failing"
    r")\b|"
    r"反对|荒谬|幻觉|陷阱|反噬|不可持续|崩溃|断层|过载|故障|离职|挖角|失血|挤出|抵制|危机|警告|短视|现实是|事实上",
    re.I,
)

_SUPPORT_CUES = re.compile(
    r"\b("
    r"support|accelerate|approve|savings|efficiency|productivity|margin|"
    r"opportunity|winner|capture|boom|surge|profit|upside|cheaper|faster|"
    r"leaner|competitive advantage|game changer|scale"
    r")\b|"
    r"支持|加速|节省|效率|利好|机会|赢家|红利|降本|增效",
    re.I,
)

_OPPOSE_CUES = re.compile(
    r"\b("
    r"oppose|reject|warn|risk|costly|burnout|outage|defect|hollow|attrition|"
    r"shortage|backfire|unsustainable|illusion|negative|penalty|collapse|loss|"
    r"pain|crisis|cannot|fail|trap|debt"
    r")\b|"
    r"反对|风险|警告|过载|故障|缺陷|断层|离职|反噬|不可持续|负收益|危机|崩溃",
    re.I,
)

_QUANT_RE = re.compile(r"(?:\$|€|£|¥|S\$)?\d+(?:\.\d+)?(?:\s*%|\s*[BMK]\b|x\b|\s*years?\b|\s*months?\b)", re.I)


def _clean_text(s: str) -> str:
    txt = re.sub(r"\s+", " ", str(s or "")).strip()
    return txt


_SYSTEM_POST_SUBSTRINGS = (
    "realized world state update",
    "calibrated 20",
    "shared premise for all participants",
    "the following state shifts have already occurred based on prior decisions",
)

_SYSTEM_POST_RE = re.compile(
    r"^\[(?:year|month|week|day|round)\s+\d+\b",
    re.I,
)


def _is_system_post(text: str, agent_name: str = "") -> bool:
    low = (text or "").strip().lower()
    if any(low.startswith(p) for p in _SYSTEM_POST_PREFIXES):
        return True
    if any(s in low for s in _SYSTEM_POST_SUBSTRINGS):
        return True
    if _SYSTEM_POST_RE.search(low):
        return True
    if "system_state_anchor" in (agent_name or "").lower():
        return True
    return False


def _extract_action_content(action: Dict[str, Any]) -> str:
    if not isinstance(action, dict):
        return ""
    args = action.get("action_args") or {}
    if isinstance(args, dict):
        for k in ("content", "text", "body", "quote_content", "comment", "message"):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return _clean_text(v)
    for k in ("content", "text", "body"):
        v = action.get(k)
        if isinstance(v, str) and v.strip():
            return _clean_text(v)
    return ""


def _build_profile_lookup(profiles: Any) -> Dict[str, Dict[str, str]]:
    """Map agent_id / agent_name -> {role, institution, tier}."""
    lookup: Dict[str, Dict[str, str]] = {}
    items: List[Dict[str, Any]] = []
    if isinstance(profiles, list):
        items = [p for p in profiles if isinstance(p, dict)]
    elif isinstance(profiles, dict):
        for k in ("profiles", "agents", "data"):
            if isinstance(profiles.get(k), list):
                items = [p for p in profiles[k] if isinstance(p, dict)]
                break

    for idx, p in enumerate(items):
        name = str(p.get("name") or p.get("username") or p.get("agent_name") or "").strip()
        role = str(p.get("profession") or p.get("role") or p.get("occupation") or "").strip()
        inst = str(p.get("institution") or p.get("organization") or p.get("department") or "").strip()
        if not inst and "·" in name:
            parts = name.split("·", 1)
            inst = parts[0].strip()
            if not role:
                role = parts[1].strip()
        info = {
            "name": name,
            "role": role[:64],
            "institution": inst[:64],
            "kind": str(p.get("kind") or ""),
        }
        if name:
            lookup[name.lower()] = info
        if p.get("username"):
            lookup[str(p["username"]).strip().lower()] = info
        if p.get("agent_id") is not None:
            lookup[f"id:{p['agent_id']}"] = info
        lookup[f"idx:{idx}"] = info
    return lookup


def _round_to_period(round_num: int, world_state: Optional[Dict[str, Any]]) -> str:
    if isinstance(world_state, dict):
        for row in (world_state.get("schedule") or []):
            if isinstance(row, dict) and int(row.get("round") or 0) == round_num:
                lbl = str(row.get("period_label") or "").strip()
                if lbl:
                    return lbl
    return f"Round {round_num}" if round_num > 0 else "Baseline"


def _classify_stance(text: str) -> str:
    opp = len(_OPPOSE_CUES.findall(text))
    sup = len(_SUPPORT_CUES.findall(text))
    if opp >= sup + 1 and opp >= 1:
        return "Pushback / Risk"
    if sup >= opp + 1 and sup >= 1:
        return "Pro-Action / Bull"
    return "Contested / Trade-off"


def select_conflict_quotes(
    actions: Optional[List[Dict[str, Any]]],
    *,
    profiles: Any = None,
    world_state: Optional[Dict[str, Any]] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """Select Top-K highest-conflict VERBATIM agent quotes with role & stance diversity."""
    if not actions:
        return []
    plookup = _build_profile_lookup(profiles)
    candidates: List[Dict[str, Any]] = []

    for a in actions:
        if not isinstance(a, dict):
            continue
        atype = str(a.get("action_type") or "").upper()
        if atype and atype not in ("CREATE_POST", "CREATE_COMMENT", "QUOTE_POST", "POST", "COMMENT"):
            continue
        content = _extract_action_content(a)
        if len(content) < 40:
            continue
        agent_name = str(a.get("agent_name") or "").strip()
        if _is_system_post(content, agent_name):
            continue

        # Score conflict intensity + concrete specificity
        conflict_hits = len(_CONFLICT_CUES.findall(content))
        quant_hits = len(_QUANT_RE.findall(content))
        stance = _classify_stance(content)
        is_reply = 1.0 if atype in ("CREATE_COMMENT", "QUOTE_POST", "COMMENT") else 0.0
        has_contrast = 1.0 if re.search(r"\b(but|however|yet|while|instead|despite)\b|但是|然而|反而", content, re.I) else 0.0
        has_punct_emphasis = 0.6 if ("!" in content or "?" in content or "—" in content) else 0.0
        length_bonus = 1.2 if 70 <= len(content) <= 320 else (0.5 if len(content) <= 500 else 0.0)

        score = (
            conflict_hits * 3.0
            + min(quant_hits, 3) * 1.8
            + is_reply * 1.1
            + has_contrast * 1.2
            + has_punct_emphasis
            + length_bonus
        )

        # Resolve role & institution
        pinfo = (
            plookup.get(agent_name.lower())
            or (plookup.get(f"id:{a.get('agent_id')}") if a.get("agent_id") is not None else None)
            or {}
        )
        display_name = agent_name or pinfo.get("name") or f"Agent #{a.get('agent_id', '?')}"
        role = pinfo.get("role") or ""
        institution = pinfo.get("institution") or ""
        if not institution and "·" in display_name:
            parts = display_name.split("·", 1)
            institution = parts[0].strip()
            role = role or parts[1].strip()

        rnum = 0
        try:
            rnum = int(a.get("round") or a.get("round_num") or 0)
        except (TypeError, ValueError):
            rnum = 0

        # Trim very long posts cleanly at sentence boundary while keeping exact verbatim prefix
        quote_txt = content
        if len(quote_txt) > 320:
            cut = quote_txt[:320]
            m_end = max(cut.rfind("."), cut.rfind("!"), cut.rfind("?"), cut.rfind("。"))
            if m_end >= 140:
                quote_txt = cut[:m_end + 1]
            else:
                quote_txt = cut.rstrip() + "…"

        candidates.append({
            "agent_name": display_name,
            "role": role or "Simulated Participant",
            "institution": institution,
            "round": rnum,
            "period_label": _round_to_period(rnum, world_state),
            "stance": stance,
            "quote": quote_txt,
            "conflict_score": round(score, 2),
        })

    if not candidates:
        return []

    # Sort descending by conflict score
    candidates.sort(key=lambda x: (-x["conflict_score"], -len(x["quote"])))

    # Select top_k enforcing unique agent and preferring contrasting stances
    selected: List[Dict[str, Any]] = []
    seen_agents = set()
    seen_quotes = set()
    stance_counts: Dict[str, int] = {}

    def _can_pick(c: Dict[str, Any], enforce_stance_balance: bool) -> bool:
        akey = c["agent_name"].lower()
        qkey = c["quote"][:80].lower()
        if akey in seen_agents or qkey in seen_quotes:
            return False
        if enforce_stance_balance and stance_counts.get(c["stance"], 0) >= max(2, top_k - 2):
            return False
        return True

    for enforce_balance in (True, False):
        for c in candidates:
            if len(selected) >= top_k:
                break
            if _can_pick(c, enforce_balance):
                selected.append(c)
                seen_agents.add(c["agent_name"].lower())
                seen_quotes.add(c["quote"][:80].lower())
                stance_counts[c["stance"]] = stance_counts.get(c["stance"], 0) + 1

    # Order selected quotes chronologically by round so the debate arc reads cleanly
    selected.sort(key=lambda x: (x["round"], -x["conflict_score"]))
    return selected


def _build_milestones_from_world_state(
    world_state: Dict[str, Any],
    *,
    requirement: str = "",
    ledger: Optional[Dict[str, Any]] = None,
    lang: str = "en",
) -> List[Dict[str, Any]]:
    """Build 3–4 plain-language causal timeline milestones from stepped world_state."""
    zh = str(lang or "").lower().startswith("zh")
    variables = [v for v in (world_state.get("variables") or []) if isinstance(v, dict)]
    if not variables:
        return []

    # Determine distinct recorded round indices across variable histories
    sample_hist = variables[0].get("history") or []
    if len(sample_hist) < 2:
        return []

    rounds_present = [int(h.get("round", idx)) for idx, h in enumerate(sample_hist)]
    # Pick 4 milestone checkpoints: Day 1 (baseline=0), Early (Year 1), Mid (Year 2-3), Final (Year N)
    max_idx = len(sample_hist) - 1
    if max_idx >= 4:
        pick_indices = [0, 1, max(2, max_idx // 2 + 1), max_idx]
    elif max_idx == 3:
        pick_indices = [0, 1, 2, 3]
    elif max_idx == 2:
        pick_indices = [0, 1, 2]
    else:
        pick_indices = [0, max_idx]
    # Deduplicate preserving order
    pick_indices = list(dict.fromkeys(pick_indices))

    milestones: List[Dict[str, Any]] = []
    for pos, h_idx in enumerate(pick_indices):
        h_entry = sample_hist[h_idx]
        rnum = int(h_entry.get("round", h_idx))
        period = str(h_entry.get("period") or _round_to_period(rnum, world_state))

        if h_idx == 0:
            stage_label = "Day 1 · 基线启动" if zh else f"Day 1 · {period}"
            headline = (
                "冲击正式落地，各方基于当年已校准现实基线入场博弈"
                if zh
                else "Shock initiates from calibrated real-world baseline"
            )
            detail = (
                f"所有关键状态变量从基线指数 100 起步，覆盖内部核心机构与外部生态竞争者。"
                if zh
                else "All tracked world-state variables start at baseline index 100 across both incumbent institutions and external ecosystem challengers."
            )
            milestones.append({
                "period": stage_label,
                "round": 0,
                "headline": headline,
                "detail": detail,
                "metrics": [],
            })
            continue

        # Compute cumulative deltas vs baseline (100) for all variables at h_idx
        deltas: List[Tuple[float, Dict[str, Any], float, float, str]] = []
        for v in variables:
            vh = v.get("history") or []
            if h_idx < len(vh):
                val = float(vh[h_idx].get("value", v.get("current_value", 100.0)))
                init_val = float(v.get("initial_value", 100.0))
                cum = round(val - init_val, 1)
                note = str(vh[h_idx].get("driver") or "")
                deltas.append((abs(cum), v, val, cum, note))
        deltas.sort(key=lambda x: -x[0])

        top_metrics = []
        for _, v, val, cum, _ in deltas[:3]:
            sign = "+" if cum > 0 else ""
            top_metrics.append({
                "label": str(v.get("name") or v.get("id")),
                "value": round(val, 1),
                "delta": f"{sign}{cum:.1f}",
                "direction": "up" if cum > 0.5 else ("down" if cum < -0.5 else "flat"),
            })

        # Craft concise plain-language causal headline & detail
        lead = deltas[0] if deltas else None
        second = deltas[1] if len(deltas) > 1 else None
        if lead:
            _, v1, val1, cum1, note1 = lead
            s1 = "+" if cum1 > 0 else ""
            if pos == len(pick_indices) - 1:
                if zh:
                    headline = f"终局显现：{v1['name']} 累计变动 {s1}{cum1:.1f} 点"
                else:
                    headline = f"End-state equilibrium: {v1['name']} shifts {s1}{cum1:.1f} pts"
            elif pos == 1:
                if zh:
                    headline = f"首轮传导：{v1['name']} 率先偏离基线（{s1}{cum1:.1f}）"
                else:
                    headline = f"First-order impact: {v1['name']} moves {s1}{cum1:.1f} pts from baseline"
            else:
                if zh:
                    headline = f"二阶滞后反噬：{v1['name']} 达 {val1:.1f}（{s1}{cum1:.1f}）"
                else:
                    headline = f"Second-order spillover: {v1['name']} reaches {val1:.1f} ({s1}{cum1:.1f})"

            parts = []
            if note1:
                parts.append(note1)
            if second:
                _, v2, val2, cum2, _ = second
                s2 = "+" if cum2 > 0 else ""
                if zh:
                    parts.append(f"同期 {v2['name']} 累计变动 {s2}{cum2:.1f} 点（当前 {val2:.1f}）")
                else:
                    parts.append(f"Simultaneously, {v2['name']} moves {s2}{cum2:.1f} pts (to {val2:.1f})")
            if pos == len(pick_indices) - 1 and isinstance(ledger, dict) and ledger.get("computed"):
                c_last = ledger["computed"][-1]
                if zh:
                    parts.append(f"账本锁定总览：{c_last['label']} = {c_last['formatted']}")
                else:
                    parts.append(f"Locked ledger total: {c_last['label']} = {c_last['formatted']}")
            detail = "; ".join(p.rstrip(".;。") for p in parts if p) + "."
        else:
            headline = f"{period} milestone"
            detail = "Agents adapt to realized prior-period state shifts."

        milestones.append({
            "period": period,
            "round": rnum,
            "headline": headline,
            "detail": detail,
            "metrics": top_metrics,
        })

    return milestones[:4]


def _build_milestones_fallback(
    actions: Optional[List[Dict[str, Any]]],
    *,
    ledger: Optional[Dict[str, Any]] = None,
    report_md: str = "",
    time_horizon: str = "4w",
    lang: str = "en",
) -> List[Dict[str, Any]]:
    """Fallback 3-milestone timeline for short-horizon / legacy runs without world_state."""
    zh = str(lang or "").lower().startswith("zh")
    rounds: Dict[int, List[str]] = {}
    for a in (actions or []):
        if not isinstance(a, dict):
            continue
        txt = _extract_action_content(a)
        if not txt or _is_system_post(txt, str(a.get("agent_name") or "")):
            continue
        try:
            r = int(a.get("round") or a.get("round_num") or 1)
        except (TypeError, ValueError):
            r = 1
        rounds.setdefault(r, []).append(txt)

    if not rounds and not (isinstance(ledger, dict) and ledger.get("computed")):
        return []

    r_keys = sorted(rounds.keys()) if rounds else [1]
    r_first = r_keys[0]
    r_mid = r_keys[len(r_keys) // 2] if len(r_keys) >= 3 else None
    r_last = r_keys[-1] if len(r_keys) >= 2 else None

    milestones: List[Dict[str, Any]] = []
    # Stage 1
    first_posts = rounds.get(r_first, [])
    milestones.append({
        "period": f"Round {r_first} · 初始冲击" if zh else f"Round {r_first} · Initial Shock",
        "round": r_first,
        "headline": (
            f"首轮触发 {len(first_posts)} 条核心主体表态，博弈立场快速分化"
            if zh else f"{len(first_posts)} initial stakeholder responses surface first-order positions"
        ),
        "detail": (first_posts[0][:160] + ("…" if len(first_posts[0]) > 160 else "")) if first_posts else "",
        "metrics": [],
    })
    # Stage 2 (Mid)
    if r_mid is not None and r_mid != r_first and r_mid != r_last:
        mid_posts = rounds.get(r_mid, [])
        milestones.append({
            "period": f"Round {r_mid} · 二阶扩散" if zh else f"Round {r_mid} · Second-Order Escalation",
            "round": r_mid,
            "headline": (
                f"中段博弈进入反制与外部生态连锁反应（{len(mid_posts)} 条互动）"
                if zh else f"Mid-run friction & external ecosystem pushback ({len(mid_posts)} actions)"
            ),
            "detail": (mid_posts[0][:160] + ("…" if len(mid_posts[0]) > 160 else "")) if mid_posts else "",
            "metrics": [],
        })
    # Stage 3 (Final)
    if r_last is not None and r_last != r_first:
        last_posts = rounds.get(r_last, [])
        metrics = []
        if isinstance(ledger, dict) and ledger.get("computed"):
            for c in ledger["computed"][:2]:
                metrics.append({
                    "label": c["label"],
                    "value": c["mid"],
                    "delta": c["formatted"],
                    "direction": "up" if c["mid"] > 0 else ("down" if c["mid"] < 0 else "flat"),
                })
        milestones.append({
            "period": f"Round {r_last} · 终局收敛 ({time_horizon})" if zh else f"Round {r_last} · Horizon End ({time_horizon})",
            "round": r_last,
            "headline": (
                f"经过 {len(r_keys)} 轮演进，形成终局分布与核心利益再分配"
                if zh else f"After {len(r_keys)} rounds, structural winners, losers, and net trade-offs stabilize"
            ),
            "detail": (last_posts[0][:160] + ("…" if len(last_posts[0]) > 160 else "")) if last_posts else "",
            "metrics": metrics,
        })

    return milestones[:4]


def build_executive_timeline_package(
    *,
    world_state: Optional[Dict[str, Any]] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    profiles: Any = None,
    ledger: Optional[Dict[str, Any]] = None,
    report_md: str = "",
    time_horizon: str = "4w",
    requirement: str = "",
    title: str = "",
    lang: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Build the complete P2 Executive Timeline Summary card payload.

    Returns None only when neither milestones nor quotes can be constructed.
    """
    if not lang:
        cjk = len(re.findall(r"[\u4e00-\u9fff]", (report_md or requirement or "")[:1500]))
        lang = "zh" if cjk >= 20 else "en"
    zh = lang.lower().startswith("zh")

    milestones: List[Dict[str, Any]] = []
    if isinstance(world_state, dict) and world_state.get("variables"):
        milestones = _build_milestones_from_world_state(
            world_state, requirement=requirement, ledger=ledger, lang=lang
        )
    if not milestones:
        milestones = _build_milestones_fallback(
            actions, ledger=ledger, report_md=report_md, time_horizon=time_horizon, lang=lang
        )

    conflict_quotes = select_conflict_quotes(
        actions, profiles=profiles, world_state=world_state, top_k=5
    )

    if not milestones and not conflict_quotes:
        return None

    # Build clean 1-click-copy plain text (ready for X / Slack / executive memo)
    lines: List[str] = []
    header = title or requirement or ("LokaWorld 模拟时间线速览" if zh else "LokaWorld Executive Timeline Summary")
    lines.append(f"=== {header} ({time_horizon}) ===")
    if milestones:
        lines.append("")
        lines.append("【时间线核心因果里程碑】" if zh else "[Causal Timeline Milestones]")
        for m in milestones:
            metric_str = ""
            if m.get("metrics"):
                metric_str = " | " + ", ".join(f"{x['label']}: {x['delta']}" for x in m["metrics"])
            lines.append(f"- {m['period']}: {m['headline']}{metric_str}")
            if m.get("detail"):
                lines.append(f"  {m['detail']}")
    if conflict_quotes:
        lines.append("")
        lines.append("【Top 5 高冲突真实 Agent 原话】" if zh else "[Top 5 High-Conflict Verbatim Agent Quotes]")
        for i, q in enumerate(conflict_quotes, 1):
            who = f"{q['agent_name']} ({q['role']})" if q.get("role") and q["role"] not in q["agent_name"] else q["agent_name"]
            lines.append(f'{i}. [{q["period_label"]} · {who}]: "{q["quote"]}"')

    return {
        "lang": lang,
        "time_horizon": time_horizon,
        "milestones": milestones,
        "conflict_quotes": conflict_quotes,
        "copy_text": "\n".join(lines).strip(),
    }
