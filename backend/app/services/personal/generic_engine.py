"""
generic_engine.py — Monte Carlo for any decision model (decision_model.py).

One "life" = one draw of every uncertain parameter (triangular on
[low, value, high]) and of every event (happens or not, and when). The same
draws are used for every option (common random numbers), so differences
between options come from the options, not from sampling noise.

For each option and each dimension the engine records:
  money  — net worth at the horizon = cash + assets − debts (money_parts).
           Cash: upfront + monthly flows + event one-offs and monthly changes
           from the month they happen, each compounding at cash_return from
           the month it lands; an event with switch_to moves the person onto
           the other option's baseline from that month on. Assets and loans
           are "holdings": value × (1+growth)^years, and what a loan still
           owes (its payments come out of cash)
  score  — the 0-10 level at the horizon: the path's level (or the switched-to
           path's level) plus every event shift, clipped to 0-10

Options are compared per dimension and on a weighted composite (each
dimension standardised over all lives and options, weighted by the user's
weights). Then:
  flips    — sweep an uncertain parameter and find where the two compared
             options' average scores cross, recording the participating models
  variants — the same person with one input changed
  check    — closed-form expected money per option when no switch events are
             involved, to show the simulation adds up

Pure stdlib; deterministic for a given seed.
"""

from __future__ import annotations

import math
import random
import re
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_SIMS = 10_000
DEFAULT_SEED = 20261124
# People differ in how they experience the same path: each life gets its own
# offset on every 0-10 score (per option), on top of parameter uncertainty.
# Without it two paths with fixed levels 7 vs 4 compare 100% / 0%.
SCORE_NOISE_SD = 1.0
SWEEP_SIMS = 1_500
SWEEP_POINTS = 7


# ───────────────────────────────────────────────────────────── sampling ──

def _tri(rng: random.Random, lo: float, mode: float, hi: float) -> float:
    if hi <= lo:
        return mode
    return rng.triangular(lo, hi, min(max(mode, lo), hi))


def _tri_mean(p: Dict[str, Any]) -> float:
    lo, v, hi = p["low"], p["value"], p["high"]
    return (lo + v + hi) / 3.0 if hi > lo else v


def _val(ref: Any, draws: Dict[str, float]) -> float:
    if ref is None:
        return 0.0
    if isinstance(ref, list):              # several terms: rent + living costs …
        return sum(_val(r, draws) for r in ref)
    if isinstance(ref, str):
        if ref.startswith("-"):
            return -draws.get(ref[1:], 0.0)
        return draws.get(ref, 0.0)
    return float(ref)


def _draw_life(model: Dict[str, Any], rng: random.Random,
               fixed: Optional[Dict[str, float]] = None) -> Tuple[Dict[str, float], Dict[str, Tuple[bool, float]]]:
    params = model["params"]
    draws = {}
    for pid, p in params.items():
        # always draw, then override: skipping the draw for a fixed parameter
        # shifted every later random number, so a what-if or a sweep no longer
        # ran on the same lives as the base case (two different what-ifs once
        # came out identical because they shifted the stream the same way)
        x = _tri(rng, p["low"], p["value"], p["high"])
        draws[pid] = fixed[pid] if fixed and pid in fixed else x
    if not model.get("code"):
        # JSON models read draws directly: amounts in another currency are
        # converted here (code models convert in life.p, so draws stay native)
        for pid, fx in (model.get("fx_links") or {}).items():
            if pid in draws and fx in draws:
                draws[pid] *= draws[fx]
    ev = {}
    if model.get("code"):
        # code models draw their luck from a per-life seed (model_code.Life)
        ev["__seed__"] = (True, float(rng.getrandbits(52)))
    groups: Dict[str, List[float]] = {}         # group → [shared draw, probability used so far]
    for e in ([] if model.get("code") else model["events"]):
        p = max(0.0, min(1.0, _val(e["prob"], draws)))
        u, v = rng.random(), rng.random()
        w0, w1 = e["window"]
        g = e.get("group")
        if g:
            # mutually exclusive outcomes (job found / not found): one draw per
            # group, each outcome owns its own slice of it — never both, and
            # never neither when the slices add up to 1
            st = groups.setdefault(g, [u, 0.0])
            lo = st[1]
            st[1] = min(1.0, lo + p)
            u = 2.0 if st[0] >= st[1] or st[0] < lo else -1.0   # → hit iff the draw is in [lo, lo+p)
        parent = e.get("after")
        if parent and parent in ev:
            # a follow-up (a new job after losing one): only if the parent
            # happened, its window counted from the parent's month
            hit_p, t_p = ev[parent]
            ev[e["id"]] = (hit_p and u < p, t_p + w0 + v * (w1 - w0))
        else:
            ev[e["id"]] = (u < p, w0 + v * (w1 - w0))
    for o in model["options"]:
        for d in model["dimensions"]:
            if d["kind"] == "score":
                draws[f"~{o['id']}~{d['id']}"] = rng.gauss(0.0, SCORE_NOISE_SD)
    return draws, ev


# ─────────────────────────────────────────────────── money: a small ledger ──
#
# Money at the horizon = cash + assets − debts.
#   cash    every flow (shared, the option's own, events, loan payments), each
#           growing at the model's cash_return from the month it lands — money
#           kept is money invested
#   assets  holdings of type "asset": value at acquisition × (1+growth)^years
#   debts   holdings of type "loan": what is still owed at the horizon, from
#           principal, yearly rate and the monthly payment (or the term)
# The model only supplies numbers; the arithmetic is here.

def _growth(model: Dict[str, Any], draws: Dict[str, float]) -> float:
    """Monthly log growth of cash (0 = cash earns nothing)."""
    if model.get("zero_cash_return"):
        return 0.0
    r = _val(model.get("cash_return"), draws) if model.get("cash_return") is not None else 0.0
    return math.log1p(max(-0.95, min(1.0, r))) / 12.0


def _fv(lg: float, H: float, t: float) -> float:
    return math.exp(lg * (H - t)) if lg else 1.0


def _flow(lg: float, H: float, m: float, a: float, b: float) -> float:
    """Value at H of m per month paid from month a to month b."""
    a, b = max(0.0, a), min(H, b)
    if b <= a or not m:
        return 0.0
    if abs(lg) < 1e-12:
        return m * (b - a)
    return m * (math.exp(lg * (H - a)) - math.exp(lg * (H - b))) / lg


def loan_schedule(principal: float, rate: float, payment: Optional[float], term: Optional[float],
                  months: float) -> Tuple[float, float, float]:
    """→ (monthly payment, months actually paid within `months`, balance left).
    The payment is the stated one, else the annuity for the term."""
    P = max(0.0, principal)
    i = max(0.0, rate) / 12.0
    if payment is None or payment <= 0:
        n = max(1.0, term or 360.0)
        payment = P / n if i == 0 else P * i / (1.0 - (1.0 + i) ** -n)
    if P <= 0:
        return payment, 0.0, 0.0
    if i == 0:
        n_off = P / payment
    elif payment > P * i:
        n_off = -math.log(1.0 - P * i / payment) / math.log1p(i)
    else:
        n_off = math.inf                       # payment does not even cover interest
    paid = min(months, n_off)
    if paid >= n_off:
        return payment, n_off, 0.0
    bal = P * (1 + i) ** paid - (payment * ((1 + i) ** paid - 1) / i if i else payment * paid)
    return payment, paid, max(0.0, bal)


def money_parts(model: Dict[str, Any], oid: str, did: str, draws: Dict[str, float],
                active: List[Tuple[Dict[str, Any], float, float]],
                t_sw: Optional[float] = None, sw_to: Optional[str] = None) -> Dict[str, float]:
    """{cash, assets, debts} at the horizon on option `oid` for money dimension
    `did`. `active` = (event, month, weight); weight < 1 gives expectations."""
    H = float(model["horizon_months"])
    lg = _growth(model, draws)
    base = model["baseline"]
    b = base[oid].get(did) or {}
    sh = model.get("shared") or {}
    cash = (_val(b.get("upfront"), draws) + _val(sh.get("upfront"), draws)) * _fv(lg, H, 0.0)
    cash += _flow(lg, H, _val(sh.get("monthly"), draws), 0.0, H)
    # the path's own monthly level: the baseline, replaced from the month of
    # each "monthly_to" event (a new salary, a new rent…), until the person
    # switches to another option's baseline
    end = t_sw if t_sw is not None else H
    steps = sorted((t, _val(ef["monthly_to"], draws)) for e, t, _ in active for ef in e["effects"]
                   if ef["dimension"] == did and ef.get("monthly_to") is not None and t < end)
    level, t_prev = _val(b.get("monthly"), draws), 0.0
    for t, new_level in steps:
        cash += _flow(lg, H, level, t_prev, t)
        level, t_prev = new_level, t
    cash += _flow(lg, H, level, t_prev, end)
    if t_sw is not None:
        bt = base[sw_to].get(did) or {}
        cash += _flow(lg, H, _val(bt.get("monthly"), draws), t_sw, H)
    for e, t, w in active:
        for ef in e["effects"]:
            if ef["dimension"] != did:
                continue
            cash += w * (_val(ef.get("once"), draws) * _fv(lg, H, t)
                         + _flow(lg, H, _val(ef.get("monthly"), draws), t, H))
    assets = debts = 0.0
    for h in model.get("holdings") or []:
        if h["option"] not in (oid, "all") or h.get("dimension", did) != did:
            continue
        s = float(h.get("start_month") or 0.0)
        if s > H:
            continue
        if h["type"] == "asset":
            g = max(-0.95, _val(h.get("growth"), draws))
            assets += max(0.0, _val(h.get("value"), draws)) * (1.0 + g) ** ((H - s) / 12.0)
        else:
            P = _val(h.get("principal"), draws)
            pay = _val(h.get("payment"), draws) if h.get("payment") is not None else None
            term = _val(h.get("term_months"), draws) if h.get("term_months") is not None else None
            pay, paid, bal = loan_schedule(P, _val(h.get("rate"), draws), pay, term, H - s)
            cash -= _flow(lg, H, pay, s, s + paid)
            if h.get("cash"):
                cash += P * _fv(lg, H, s)          # the borrowed money arrives as cash
            debts += bal
    return {"cash": cash, "assets": assets, "debts": debts}


def _option_outcome(model: Dict[str, Any], oid: str, draws: Dict[str, float],
                    ev: Dict[str, Tuple[bool, float]]) -> Dict[str, Any]:
    H = float(model["horizon_months"])
    dims = model["dimensions"]
    base = model["baseline"]
    # earliest switch on this option's own path
    t_sw, sw_to, sw_id = None, None, None
    for e in model["events"]:
        if e["option"] == oid and e.get("switch_to"):
            hit, t = ev[e["id"]]
            if hit and t < H and (t_sw is None or t < t_sw):
                t_sw, sw_to, sw_id = t, e["switch_to"], e["id"]
    active = []
    for e in model["events"]:
        if e["option"] not in (oid, "all"):
            continue
        hit, t = ev[e["id"]]
        if not hit or t > H:
            # an event AT the horizon still counts (it used to be dropped with
            # `t >= H`, which silently erased every "value at the end" one-off)
            continue
        if e["option"] == oid and t_sw is not None and t > t_sw:
            continue              # left this path before it could happen
        active.append((e, t))
    out: Dict[str, Any] = {"events": [e["id"] for e, _ in active], "switched": sw_id, "t_switch": t_sw}
    first_money = next((d["id"] for d in dims if d["kind"] == "money"), None)
    for d in dims:
        did = d["id"]
        if d["kind"] == "money":
            parts = money_parts(model, oid, did, draws, [(e, t, 1.0) for e, t in active], t_sw, sw_to)
            out[did] = parts["cash"] + parts["assets"] - parts["debts"]
            if did == first_money:
                out["_parts"] = parts
        else:
            path = sw_to if t_sw is not None else oid
            src = base[path]
            lvl = _val((src.get(did) or {}).get("level"), draws) + draws.get(f"~{path}~{did}", 0.0)
            if not d.get("fixed"):
                for e, t in active:
                    for ef in e["effects"]:
                        if ef["dimension"] == did:
                            lvl += _val(ef.get("shift"), draws)
            out[did] = max(0.0, min(10.0, lvl)) if d["kind"] == "score" else lvl
    return out


# ───────────────────────────────────────────────────────────── analysis ──

def _pct(sorted_xs: List[float], q: float) -> float:
    if not sorted_xs:
        return 0.0
    i = min(len(sorted_xs) - 1, max(0, int(round(q * (len(sorted_xs) - 1)))))
    return sorted_xs[i]


def _hist(xs: List[float], bins: int = 12) -> Dict[str, Any]:
    if not xs:
        return {"edges": [], "counts": []}
    lo, hi = min(xs), max(xs)
    if hi <= lo:
        return {"edges": [lo, hi], "counts": [len(xs)]}
    w = (hi - lo) / bins
    counts = [0] * bins
    for x in xs:
        counts[min(bins - 1, int((x - lo) / w))] += 1
    return {"edges": [lo + i * w for i in range(bins + 1)], "counts": counts}


_COMPILED: Dict[str, Any] = {}


def compiled(model: Dict[str, Any]):
    """The model's path() function, compiled once per code text."""
    code = model["code"]
    fn = _COMPILED.get(code)
    if fn is None:
        try:
            from . import model_code as mc
        except ImportError:
            import model_code as mc  # type: ignore
        fn = _COMPILED[code] = mc.compile_path(code)[0]
        if len(_COMPILED) > 200:
            _COMPILED.pop(next(iter(_COMPILED)))
    return fn


def _code_runner(model: Dict[str, Any], collect_funding: bool):
    try:
        from . import model_code as mc
    except ImportError:
        import model_code as mc  # type: ignore
    fn = compiled(model)
    scores = [d["id"] for d in model["dimensions"] if d["kind"] == "score"]
    noise_keys = {o["id"]: [(d, f"~{o['id']}~{d}") for d in scores] for o in model["options"]}

    def outcome(model, oid, draws, ev):
        r = mc.run_path(fn, model, oid, draws, int(ev["__seed__"][1]), collect_funding=collect_funding)
        for d, key in noise_keys[oid]:
            r[d] = max(0.0, min(10.0, r[d] + draws[key]))
        r["events"] = [k for k, t in r["_hits"].items() if t is not None]
        r["switched"], r["t_switch"] = None, None
        return r

    return outcome


def _simulate(model: Dict[str, Any], sims: int, seed: int,
              fixed: Optional[Dict[str, float]] = None, keep: bool = False,
              cancel_check=None, collect_funding: bool = False) -> Dict[str, Any]:
    rng = random.Random(seed)
    opts = [o["id"] for o in model["options"]]
    outcome = _code_runner(model, collect_funding) if model.get("code") else _option_outcome
    lives = []
    for i in range(sims):
        if cancel_check and i % 2000 == 0:
            cancel_check()
        draws, ev = _draw_life(model, rng, fixed)
        row = {o: outcome(model, o, draws, ev) for o in opts}
        if keep:
            row["_draws"] = draws
            row["_ev"] = ev
        lives.append(row)
    return {"lives": lives, "options": opts}


def _norm_consts(model: Dict[str, Any], lives: List[Dict[str, Any]]) -> Dict[str, Tuple[float, float]]:
    consts = {}
    opts = [o["id"] for o in model["options"]]
    for d in model["dimensions"]:
        xs = [l[o][d["id"]] for l in lives for o in opts]
        m = sum(xs) / len(xs)
        sd = math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))
        if d["kind"] == "score":
            sd = max(sd, 1.0)                 # a 1-point score gap is meaningful
        else:
            sd = max(sd, abs(m) * 0.05, 1.0)
        consts[d["id"]] = (m, sd)
    return consts


def _utility(model: Dict[str, Any], out: Dict[str, Any], consts: Dict[str, Tuple[float, float]]) -> float:
    if model.get("comparison_mode") == "priority":
        primary = next(d for d in model["dimensions"] if d.get("priority_q"))
        return out[primary["id"]] * (-1 if primary.get("better") == "lower" else 1)
    tw = sum(d["weight"] for d in model["dimensions"]) or 1
    u = 0.0
    for d in model["dimensions"]:
        m, sd = consts[d["id"]]
        sign = -1.0 if d.get("better") == "lower" else 1.0
        u += sign * d["weight"] * (out[d["id"]] - m) / sd
    return u / tw


def _summarise(model: Dict[str, Any], sim: Dict[str, Any],
               consts: Dict[str, Tuple[float, float]]) -> Dict[str, Any]:
    opts = sim["options"]
    lives = sim["lives"]
    n = len(lives)
    per: Dict[str, Any] = {}
    utils = {o: [] for o in opts}
    best_count = {o: 0 for o in opts}
    dim_win = {d["id"]: {o: 0 for o in opts} for d in model["dimensions"]}
    for l in lives:
        us = {o: _utility(model, l[o], consts) for o in opts}
        for o in opts:
            utils[o].append(us[o])
        if model.get("comparison_mode") in ("priority", "measure") or model.get("fixed_cash_schedule"):
            top = max(us.values())
            leaders = [o for o in opts if math.isclose(us[o], top, rel_tol=1e-9, abs_tol=1e-9)]
            for o in leaders:
                best_count[o] += 1.0 / len(leaders)
        else:
            best_count[max(opts, key=lambda o: us[o])] += 1
        for d in model["dimensions"]:
            did = d["id"]
            pick = min if d.get("better") == "lower" else max
            top = pick(l[o][did] for o in opts)
            winners = [o for o in opts if l[o][did] == top]
            for o in winners:
                dim_win[did][o] += 1.0 / len(winners)
    for o in opts:
        dd = {}
        for d in model["dimensions"]:
            xs = sorted(l[o][d["id"]] for l in lives)
            dd[d["id"]] = {"mean": sum(xs) / n, "p10": _pct(xs, 0.1), "p50": _pct(xs, 0.5),
                           "p90": _pct(xs, 0.9), "p_best": dim_win[d["id"]][o] / n,
                           "hist": _hist(xs)}
            if d.get("fixed"):
                dd[d["id"]]["constant"] = math.isclose(xs[0], xs[-1], rel_tol=1e-9, abs_tol=1e-9)
        ev_rate = {}
        if model.get("code"):
            # code: an event "belongs" to an option when that path checks it
            checked = []
            for l in lives[:500]:
                checked += [k for k in l[o]["_hits"] if k not in checked]
            for k in checked:
                ev_rate[k] = sum(1 for l in lives if l[o]["_hits"].get(k) is not None) / n
        else:
            for e in model["events"]:
                if e["option"] in (o, "all"):
                    ev_rate[e["id"]] = sum(1 for l in lives if e["id"] in l[o]["events"]) / n
        per[o] = {"dims": dd, "utility_mean": sum(utils[o]) / n, "p_best": best_count[o] / n,
                  "switch_rate": sum(1 for l in lives if l[o]["switched"]) / n,
                  "event_rates": ev_rate}
        if lives and all("_parts" in l[o] for l in lives):
            # what the money at the horizon is made of (means add up to the mean)
            per[o]["money_parts"] = {k: sum(l[o]["_parts"][k] for l in lives) / n
                                     for k in ("cash", "assets", "debts")}
    ranked = sorted(opts, key=lambda o: per[o]["utility_mean"], reverse=True)
    return {"per_option": per, "ranking": ranked, "best": ranked[0],
            "runner_up": ranked[1] if len(ranked) > 1 else None,
            "gap": per[ranked[0]]["utility_mean"] - (per[ranked[1]]["utility_mean"] if len(ranked) > 1 else 0.0)}


def _comparison(model, summary):
    mode = model.get("comparison_mode", "weighted")
    if any(i["code"] == "confirmed_condition" for i in model.get("open_problem_items") or []):
        return {"mode": "unverified", "criteria": []}
    invalid = [d["id"] for d in model["dimensions"] if d.get("fixed") and any(
        not row["dims"][d["id"]]["constant"] for row in summary["per_option"].values())]
    if mode == "weighted" and not invalid:
        return None
    if mode == "weighted":
        mode = "criteria"
    criteria = []
    for d in model["dimensions"]:
        if mode == "priority" and not d.get("priority_q"):
            continue
        if d["id"] in invalid:
            criteria.append({"dimension": d, "status": "inconsistent"})
            continue
        stats = {o: row["dims"][d["id"]] for o, row in summary["per_option"].items()}
        values = {o: s["mean"] for o, s in stats.items()}
        best = (min if d.get("better") == "lower" else max)(values.values())
        leaders = [o for o, value in values.items() if math.isclose(value, best, rel_tol=1e-9, abs_tol=1e-9)]
        criteria.append({"dimension": d, "values": values, "leaders": leaders, "exact": bool(d.get("fixed"))})
    return {"mode": mode, "criteria": criteria, "invalid_dimensions": invalid}


def _gap_between(model, sim, consts, a: str, b: str) -> float:
    n = len(sim["lives"])
    return sum(_utility(model, l[a], consts) - _utility(model, l[b], consts) for l in sim["lives"]) / n


def _shared_parameter(primary, member, pid):
    p, q = primary["params"][pid], member["params"].get(pid)
    if not q or not q.get("used") or q.get("no_effect") or q["high"] <= q["low"]:
        return False
    # Model-generated IDs alone do not establish that two inputs mean the same thing.
    return (p["label"].strip().casefold() == q["label"].strip().casefold()
            and _threshold_units({}, p, primary.get("currency"))
            == _threshold_units({}, q, member.get("currency")))


def flip_points(model: Dict[str, Any], consts, best: str, runner: str, *,
                sims: int = SWEEP_SIMS, seed: int = DEFAULT_SEED, points: int = SWEEP_POINTS,
                max_full: int = 8, screen_sims: int = 600, cancel_check=None) -> List[Dict[str, Any]]:
    """Sweep each uncertain parameter across [low, high] (others still drawn)
    and report the gap best − runner-up at each end and where it crosses 0.

    Two passes to bound the cost: every parameter at its two ends with a
    small sample, then a full sweep for the ones that move the gap most."""
    members = model.get("members") or []

    def measure(cohort, pid, x, budget):
        n = max(1, budget // len(cohort))
        diffs = []
        for m in cohort:
            sim = _simulate(m, n, seed, fixed={pid: x}, cancel_check=cancel_check)
            diffs.extend(_utility(model, life[best], consts) - _utility(model, life[runner], consts)
                         for life in sim["lives"])
        return sum(diffs) / len(diffs), sum(d > 0 for d in diffs) / len(diffs)

    screen = []
    for pid, p in model["params"].items():
        if not p.get("used") or p.get("no_effect") or p["high"] <= p["low"]:
            continue
        cohort, lo, hi = [model], p["low"], p["high"]
        if members and all(_shared_parameter(model, m, pid) for m in members):
            common_lo = max(lo, *(m["params"][pid]["low"] for m in members))
            common_hi = min(hi, *(m["params"][pid]["high"] for m in members))
            if common_lo < common_hi:
                cohort, lo, hi = [model, *members], common_lo, common_hi
        g0, g1 = (measure(cohort, pid, x, screen_sims)[0] for x in (lo, hi))
        screen.append((abs(g1 - g0), pid, p, cohort, lo, hi))
    screen.sort(key=lambda t: -t[0])
    out = []
    for _, pid, p, cohort, lo, hi in screen[:max_full]:
        xs = [lo + (hi - lo) * i / (points - 1) for i in range(points)]
        gaps, shares = zip(*(measure(cohort, pid, x, sims) for x in xs))
        flip_at, direction = None, None
        for i in range(1, len(xs)):
            g0, g1 = gaps[i - 1], gaps[i]
            if (g0 > 0) != (g1 > 0) and g0 != g1:
                flip_at = xs[i - 1] + (xs[i] - xs[i - 1]) * (g0 / (g0 - g1))
                direction = "above" if g1 < g0 else "below"
                break
        out.append({"param": pid, "label": p["label"], "kind": p["kind"],
                    "value": p["value"], "low": lo, "high": hi, "models": len(cohort),
                    "gap_low": gaps[0], "gap_high": gaps[-1], "swing": abs(gaps[-1] - gaps[0]),
                    "share_low": shares[0], "share_high": shares[-1],
                    "flip_at": flip_at, "flip_direction": direction,
                    "source_kind": p.get("source_kind"), "currency": p.get("currency")})
    out.sort(key=lambda r: (r["flip_at"] is None, -r["swing"]))
    return out


def auto_variants(model: Dict[str, Any], consts, best: str, runner: str, *,
                  seed: int = DEFAULT_SEED, k: int = 2, n: int = 800) -> List[Dict[str, Any]]:
    """When the person asked for no what-if: the k numbers (theirs first, then
    estimated money / odds / durations — not subjective scores) whose change
    of 30% (probabilities: 15 points) moves the outcome most, each in the
    direction that helps the runner-up."""
    zh = model.get("lang") == "zh"
    base_gap = _gap_between(model, _simulate(model, n, seed), consts, best, runner)
    cands = []
    for pid, p in model["params"].items():
        if not p.get("used") or p["kind"] in ("score",) or not p.get("value"):
            continue
        v = float(p["value"])
        if p["kind"] == "prob":
            alts = [(min(1.0, v + 0.15), "+"), (max(0.0, v - 0.15), "-")]
        else:
            alts = [(v * 1.3, "+"), (v * 0.7, "-")]
        best_alt = None
        for x, sign in alts:
            if x == v:
                continue
            g = _gap_between(model, _simulate(model, n, seed, fixed={pid: x}), consts, best, runner)
            if best_alt is None or g < best_alt[1]:
                best_alt = (x, g, sign)
        if best_alt is None:
            continue
        mine = p.get("source_kind") == "user" or p.get("estimated_input")
        cands.append((abs(base_gap - best_alt[1]) * (1.5 if mine else 1.0), pid, p, best_alt))
    cands.sort(key=lambda t: -t[0])
    out = []
    for _, pid, p, (x, _, sign) in cands[:k]:
        if p["kind"] == "prob":
            lab = (f"「{p['label']}」{'高' if sign == '+' else '低'} 15 个百分点" if zh
                   else f"\"{p['label']}\" {'+' if sign == '+' else '-'}15 points")
        else:
            lab = (f"「{p['label']}」{'高' if sign == '+' else '低'} 30%" if zh
                   else f"\"{p['label']}\" {'+' if sign == '+' else '-'}30%")
        out.append({"key": f"auto_{pid}", "label": lab, "change": {pid: x}, "auto": True})
    return out


def analytic_money(model: Dict[str, Any], oid: str) -> Optional[float]:
    """Closed-form E[money] for an option whose path has no switch events and
    whose event probabilities and effects are independent params."""
    dims = [d for d in model["dimensions"] if d["kind"] == "money"]
    if not dims or model.get("code"):
        return None                     # code models have no closed form to check against
    if any(e["option"] == oid and e.get("switch_to") for e in model["events"]):
        return None
    if any(e["option"] in (oid, "all") and any(ef.get("monthly_to") is not None for ef in e["effects"])
           for e in model["events"]):
        return None                     # level changes interact; no simple closed form
    did = dims[0]["id"]
    # every parameter at its mean, every event weighted by its probability at
    # the middle of its window, through the same ledger (exact when cash earns
    # nothing and there are no holdings; close otherwise — growth is convex)
    means = {k: _tri_mean(p) for k, p in model["params"].items()}
    H = float(model["horizon_months"])
    active = []
    eff: Dict[str, Tuple[float, float]] = {}          # event → (probability, expected month)
    used: Dict[str, float] = {}                        # group → probability already taken
    for e in model["events"]:
        w0, w1 = e["window"]
        p = max(0.0, min(1.0, _val(e["prob"], means)))
        if e.get("group"):
            taken = used.get(e["group"], 0.0)
            p = max(0.0, min(p, 1.0 - taken))
            used[e["group"]] = taken + p
        par = eff.get(e.get("after") or "")
        p, t = (par[0] * p, par[1] + (w0 + w1) / 2.0) if par else (p, (w0 + w1) / 2.0)
        eff[e["id"]] = (p, t)
        if e["option"] not in (oid, "all") or t > H:
            continue
        active.append((e, t, p))
    parts = money_parts(model, oid, did, means, active)
    return parts["cash"] + parts["assets"] - parts["debts"]


_EVENT_CODE = re.compile(
    r"(?<![a-z0-9_])(?:[a-z][a-z0-9]*_[a-z0-9_]+|[a-z][a-z0-9_-]*:[a-z0-9_-]+)(?![a-z0-9_])", re.I)


def event_display_label(key: str, label: Optional[str]) -> Optional[str]:
    """Return a display label only when it supplies reader-facing text."""
    if not label:
        return None
    label = " ".join(label.split()).strip("`")
    if not label or label.casefold() in (key.casefold(), "未命名的模拟事件", "unnamed simulated event"):
        return None
    if _EVENT_CODE.search(label):
        return None
    if ":" in key:
        if label.casefold() == key.split(":", 1)[1].casefold():
            return None
        if re.sub(r"[\s_:·]+", "", label).casefold() == re.sub(r"[\s_:·]+", "", key).casefold():
            return None
    return label


def pick_storylines(model: Dict[str, Any], sim: Dict[str, Any], consts, oid: str,
                    k: int = 3) -> List[Dict[str, Any]]:
    """k lives on option `oid` at evenly spaced utility quantiles (worse →
    better), with their draws and event timeline, for the agent layer."""
    lives = [l for l in sim["lives"] if "_draws" in l]
    if not lives:
        return []
    order = sorted(range(len(lives)), key=lambda i: _utility(model, lives[i][oid], consts))
    qs = [0.5] if k == 1 else [0.15 + 0.7 * i / (k - 1) for i in range(k)]
    out = []
    labels = {e["id"]: event_display_label(e["id"], e["label"]) for e in model["events"]}
    for j, q in enumerate(qs):
        l = lives[order[int(q * (len(order) - 1))]]
        o = l[oid]
        timeline = []
        if model.get("code"):
            for k, t in (o.get("_hits") or {}).items():
                label = labels.get(k)
                if t is not None and label:
                    timeline.append({"event": k, "label": label, "month": round(t, 1),
                                     "option": oid, "switch_to": None})
        for e in ([] if model.get("code") else model["events"]):
            hit, t = l["_ev"][e["id"]]
            label = labels[e["id"]]
            if label and (e["id"] in o["events"] or e["id"] == o.get("switched")):
                timeline.append({"event": e["id"], "label": label, "month": round(t, 1),
                                 "option": e["option"], "switch_to": e.get("switch_to")})
        timeline.sort(key=lambda x: x["month"])
        out.append({"key": "abc"[j] if j < 3 else f"s{j + 1}", "quantile": round(q, 2), "option": oid,
                    "outcome": {d["id"]: o[d["id"]] for d in model["dimensions"]},
                    "switched": o.get("switched"), "t_switch": o.get("t_switch"),
                    "timeline": timeline,
                    "draws": {pid: l["_draws"][pid] for pid in model["params"] if pid in l["_draws"]}})
    return out


def prepare_storylines(model: Dict[str, Any], k: int = 3, *, sims: int = 2000,
                       seed: int = DEFAULT_SEED, option: Optional[str] = None) -> List[Dict[str, Any]]:
    """Give each option a representative path before adding more paths."""
    if model.get("fixed_cash_schedule"):
        sims = 1
        k = min(k, 1 if option else len(model["options"]))
    sim = _simulate(model, sims, seed, keep=True)
    consts = _norm_consts(model, sim["lives"])
    if k <= 0:
        return []
    if option or len(model["options"]) == 1:
        return pick_storylines(model, sim, consts, option or model["options"][0]["id"], k)
    opts = [o["id"] for o in model["options"][:k]]
    picks = [pick_storylines(model, sim, consts, oid, 1)[0] for oid in opts]
    if k > len(opts):
        extras = pick_storylines(model, sim, consts, opts[0], k - len(opts) + 1)
        extra_picks = sorted(extras, key=lambda p: abs(p["quantile"] - 0.5), reverse=True)
        picks.extend(extra_picks[:k - len(opts)])
    return picks


def _budget(model: Dict[str, Any], lives: List[Dict[str, Any]], sims: int) -> Dict[str, int]:
    ops = 0.0
    if model.get("code") and lives:
        sample = lives[:500]
        ops = sum(l[o]["_ops"] for l in sample for o in l if not o.startswith("_")) / len(sample)
    if ops <= 80:
        tier = {"sweep": SWEEP_SIMS, "screen": 600, "probe": 800, "variant": sims}
    elif ops <= 400:
        tier = {"sweep": 800, "screen": 400, "probe": 500, "variant": min(sims, 6000)}
    else:
        tier = {"sweep": 400, "screen": 200, "probe": 300, "variant": min(sims, 3000)}
    return {**tier, "ops_per_life": round(ops)}


def _pooled(model: Dict[str, Any], sims_list: List[Dict[str, Any]], consts) -> Dict[str, Any]:
    """One summary over every member's lives (same options and dimensions):
    each member weighs the same. Event rates belong to the first (primary)
    member — other members name their events differently."""
    pooled = {"lives": [l for s in sims_list for l in s["lives"]], "options": sims_list[0]["options"]}
    summ = _summarise(model, pooled, consts)
    own = _summarise(model, sims_list[0], consts)
    for o in summ["per_option"]:
        summ["per_option"][o]["event_rates"] = own["per_option"][o]["event_rates"]
    return summ


def ensemble_preview(models: List[Dict[str, Any]], sims: int = 800, seed: int = DEFAULT_SEED) -> Dict[str, Any]:
    """Quick pooled run of independently built models → the pooled winner and
    each member's own winner and share (used to pick the primary)."""
    runs = [_simulate(m, sims, seed) for m in models]
    consts = _norm_consts(models[0], [l for r in runs for l in r["lives"]])
    own = [_summarise(m, r, consts) for m, r in zip(models, runs)]
    pooled = _pooled(models[0], runs, consts)
    best = pooled["best"]
    return {"best": best, "share": pooled["per_option"][best]["p_best"],
            "member_best": [s["best"] for s in own],
            "member_share": [s["per_option"][best]["p_best"] for s in own]}


def _ensemble_record(models, own, pooled) -> Dict[str, Any]:
    mid = next((d["id"] for d in models[0]["dimensions"] if d["kind"] == "money"), None)
    members = []
    for i, (m, s) in enumerate(zip(models, own)):
        members.append({"primary": i == 0, "best": s["best"],
                        "p_best": {o: s["per_option"][o]["p_best"] for o in s["per_option"]},
                        "money_p50": ({o: s["per_option"][o]["dims"][mid]["p50"] for o in s["per_option"]}
                                      if mid else None),
                        "params": len(m["params"]), "events": len(m.get("events") or [])})
    agree = sum(1 for x in members if x["best"] == pooled["best"])
    return {"n": len(models), "members": members, "agree": agree, "stable": agree == len(models)}


def _same_request(left, right) -> bool:
    return bool(left.get("request")) and (
        left["request"], left.get("request_kind"), left.get("q")
    ) == (
        right.get("request"), right.get("request_kind"), right.get("q")
    )


def _member_answer(model, answer, how):
    return next((a for a in model.get("answers") or []
                 if a.get("how") == how and _same_request(answer, a)), None)


def _selected_answers(models):
    """Keep one answer per original question, taking a member's answer if needed."""
    selected = [(0, a) for a in models[0].get("answers") or []]
    for i, m in enumerate(models[1:], 1):
        for a in m.get("answers") or []:
            if not a.get("request"):
                continue
            slot = next((j for j, (_, old) in enumerate(selected) if _same_request(a, old)), None)
            if slot is None:
                selected.append((i, a))
            elif selected[slot][1]["how"] == "cannot" and a["how"] != "cannot":
                selected[slot] = (i, a)
    return selected


def _merge_variants(variants):
    by_change = {}
    for v in variants:
        change = tuple(sorted((v.get("change") or {}).items()))
        identity = change or (v.get("key"), v.get("request"))
        item = by_change.setdefault(identity, {**v, "keys": [], "requests": []})
        for field in ("key", "request"):
            if v.get(field) and v[field] not in item[field + "s"]:
                item[field + "s"].append(v[field])
        if v.get("confirmed") and not item.get("confirmed"):
            item["confirmed"] = True
            item["label"] = v["label"]
    return list(by_change.values())


def _cash_answer(answer, runs, horizon):
    month = answer.get("month", horizon)
    kind = "cash_first_gap" if answer.get("at_first_miss") else answer["request_kind"]
    opts = answer.get("options") or []
    per = {}
    contributing_runs = set()
    for oid in opts:
        observations = []
        count = 0
        for run in runs:
            rows = [life[oid].get("_cash", {}).get(str(month)) for life in run["lives"]]
            rows = [row[kind] for row in rows if row is not None]
            if rows:
                observations.extend(rows)
                contributing_runs.add(id(run))
                count += 1
        if not observations:
            continue
        xs = sorted(x for x in observations if x is not None)
        values = {"models": count, "share": len(xs) / len(observations)}
        if kind == "cash_can_pay":
            values["probability"] = sum(xs) / len(xs)
        elif xs:
            values.update(p10=_pct(xs, 0.1), p50=_pct(xs, 0.5), p90=_pct(xs, 0.9),
                          exact=xs[0] == xs[-1])
        per[oid] = values
    return {"values": per, "models": len(contributing_runs), "month": month}


def _cash_overview(model, runs):
    if not model.get("cash_overview"):
        return {}
    return {kind: _cash_answer({"request_kind": kind, "options": [o["id"] for o in model["options"]]},
                               runs, model["horizon_months"]) for kind in
            ("cash_end", "cash_first_missed", "cash_first_gap")}


def _run_variants(models, runs, res, consts, answers, variants, with_flips, cancel_check):
    primary = models[0]
    seed = res["seed"]
    selected = {a["request"]: (i, a) for i, a in answers if a["how"] == "what_if" and a.get("request")}
    vlist = list(variants if variants is not None else primary.get("variants") or [])
    if variants is None:
        listed = {v.get("request") for v in vlist}
        vlist.extend({"key": req, "request": req, "label": a["label"], "change": a["change"]}
                     for req, (_, a) in selected.items() if req not in listed)
        if not vlist and with_flips and res["runner_up"] and not primary.get("fixed_cash_schedule") and not any(
                a.get("request_kind") == "what_if" for _, a in answers):
            vlist = auto_variants(primary, consts, res["best"], res["runner_up"], seed=seed, n=res["budget"]["probe"])
            res["variants_auto"] = bool(vlist)

    nv = res["budget"]["variant"]
    out = []
    for v in _merge_variants(vlist):
        request = next((selected[k] for k in v["requests"] if k in selected), None) if variants is None else None
        if v["requests"] and variants is None and request is None and not v.get("confirmed"):
            continue
        owner, original = request or (0, None)
        if v.get("confirmed"):
            owner, original = 0, None
        sims_v, variant_models, baseline = [], [], []
        change = original["change"] if original else v.get("change") or {}
        cash = {a["request"]: a for _, a in answers if a["how"] == "cash"
                and a.get("variant_key") in v["keys"] and not a.get("scenario_missing")}
        metrics = {a["request"]: a for _, a in answers if a["how"] == "metric"
                   and a.get("variant_key") in v["keys"] and not a.get("scenario_missing")}
        for m, r in zip(models, runs):
            candidate = _member_answer(m, original, "what_if") if original else None
            if original and candidate is None:
                continue
            changes = candidate["change"] if candidate else change
            ch = {k: float(x) for k, x in changes.items()
                  if k in m["params"] and not m["params"][k].get("no_effect")
                  and (not v.get("auto") or m is primary or _shared_parameter(primary, m, k))
                  and (not v.get("confirmed") or m["params"][k].get("used", True))}
            if not ch or ((candidate or v.get("confirmed")) and len(ch) != len(changes)):
                continue
            sims_v.append(_simulate(m, nv, seed, fixed=ch, cancel_check=cancel_check,
                                    collect_funding=bool(cash or metrics or primary.get("cash_overview"))))
            variant_models.append(m)
            baseline.extend(r["lives"][:nv])
        if not sims_v:
            continue
        opts = sims_v[0]["options"]
        lives_v = [l for s in sims_v for l in s["lives"]]
        s = _summarise(primary, {"lives": lives_v, "options": opts}, consts)
        before = (res if len(baseline) == res["sims_total"] else
                  _summarise(primary, {"lives": baseline, "options": opts}, consts))
        params = models[owner]["params"]
        shown_change = {k: x for k, x in change.items() if k in params}
        out.append({"key": v.get("key"), "label": v.get("label"), "change": shown_change,
                    "change_params": {k: params[k] for k in shown_change}, "auto": bool(v.get("auto")),
                    "request": v.get("request"), "requests": v["requests"], "keys": v["keys"],
                    "models_changed": len(sims_v),
                     "comparison": _comparison(primary, s),
                     "cash_overview": _cash_overview(primary, sims_v),
                     "metric_answers": {k: _metric_answer(a, variant_models, sims_v, opts) for k, a in metrics.items()},
                    **({"cash_answers": {k: _cash_answer(a, sims_v, res["horizon_months"]) for k, a in cash.items()}}
                       if cash else {}),
                    "base_best": before["best"],
                    "base_shares": {o: before["per_option"][o]["p_best"] for o in opts},
                    "base_medians": {o: {d: stats["p50"] for d, stats in before["per_option"][o]["dims"].items()}
                                     for o in opts},
                    "best": s["best"], "runner_up": s["runner_up"], "gap": s["gap"],
                    "per_option": {o: {"utility_mean": s["per_option"][o]["utility_mean"],
                                       "p_best": s["per_option"][o]["p_best"],
                                       "dims": {d: {k: s["per_option"][o]["dims"][d][k]
                                                    for k in ("mean", "p10", "p50", "p90", "p_best")}
                                                for d in s["per_option"][o]["dims"]}}
                                   for o in opts}})
    return out


def _option_event_month(model: Dict[str, Any], life: Dict[str, Any], oid: str, eid: str) -> Optional[float]:
    if model.get("code"):
        t = (life[oid].get("_hits") or {}).get(eid)
        return float(t) if t is not None else None
    if eid in life[oid].get("events", ()):
        hit_t = (life.get("_ev") or {}).get(eid)
        if hit_t and hit_t[0]:
            return float(hit_t[1])
    return None


def _phase_buckets(horizon_months: int) -> List[Tuple[int, int, str, str]]:
    h = max(3, int(horizon_months))
    if h <= 12:
        return [
            (1, 3, "M1–3", "M1–3"),
            (4, 6, "M4–6", "M4–6"),
            (7, h, f"M7–{h}", f"M7–{h}"),
        ]
    if h <= 24:
        return [
            (1, 3, "M1–3", "M1–3"),
            (4, 6, "M4–6", "M4–6"),
            (7, 12, "M7–12", "M7–12"),
            (13, h, f"M13–{h}", f"M13–{h}"),
        ]
    if h <= 48:
        return [
            (1, 6, "M1–6", "M1–6"),
            (7, 12, "M7–12", "M7–12"),
            (13, 24, "M13–24", "M13–24"),
            (25, h, f"M25–{h}", f"M25–{h}"),
        ]
    return [
        (1, 12, "第 1 年 (M1–12)", "Year 1 (M1–12)"),
        (13, 24, "第 2 年 (M13–24)", "Year 2 (M13–24)"),
        (25, 36, "第 3 年 (M25–36)", "Year 3 (M25–36)"),
        (37, h, f"第 4 年+ (M37–{h})", f"Year 4+ (M37–{h})"),
    ]


def _compute_attribution(model: Dict[str, Any], sim: Dict[str, Any],
                         consts: Dict[str, Tuple[float, float]],
                         summ: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Winners vs. Losers path attribution directly from the simulated lives.

    Zero extra LLM calls: partitions the N simulated lives per option into
    Winners vs. Losers and quantifies Top 3 success factors, Top 3 failure
    drivers, and 1-2 key watershed variables (quartile win-rate jumps).
    """
    lives = sim.get("lives") or []
    if model.get("fixed_cash_schedule") or len(lives) < 20:
        return None
    opts = sim["options"]
    n = len(lives)
    utils_by_opt = {o: [_utility(model, l[o], consts) for l in lives] for o in opts}

    ev_labels: Dict[str, str] = {}
    for e in model.get("events") or []:
        lbl = event_display_label(e["id"], e.get("label"))
        if lbl:
            ev_labels[e["id"]] = lbl

    uncertain_params = [
        (pid, p) for pid, p in (model.get("params") or {}).items()
        if p.get("used") is not False and not p.get("no_effect")
        and p.get("high", 0) > p.get("low", 0)
        and any("_draws" in l and pid in l["_draws"] for l in lives[:20])
    ]

    per_option: Dict[str, Any] = {}
    for oid in opts:
        u_own = utils_by_opt[oid]
        if len(opts) >= 2:
            other_opts = [o for o in opts if o != oid]
            win_flags = [u_own[i] >= max(utils_by_opt[o][i] for o in other_opts) for i in range(n)]
            win_share = sum(win_flags) / n
        else:
            win_flags = [False] * n
            win_share = 0.0

        if len(opts) >= 2 and 0.08 <= win_share <= 0.92:
            split_basis = "beats_alternatives"
            win_idx = [i for i, w in enumerate(win_flags) if w]
            lose_idx = [i for i, w in enumerate(win_flags) if not w]
            target_flags = win_flags
        else:
            split_basis = "quartile"
            order = sorted(range(n), key=lambda i: u_own[i])
            q = max(5, n // 4)
            lose_idx = order[:q]
            win_idx = order[-q:]
            win_set = set(win_idx)
            target_flags = [i in win_set for i in range(n)]

        if not win_idx or not lose_idx:
            continue

        # ── Event attribution ──
        ev_items = []
        event_rates_opt = (summ.get("per_option") or {}).get(oid, {}).get("event_rates") or {}
        candidate_eids = [eid for eid in ev_labels if eid in event_rates_opt or not model.get("code")]
        for eid in candidate_eids:
            hits = [_option_event_month(model, lives[i], oid, eid) is not None for i in range(n)]
            n_hit = sum(hits)
            if n_hit < 5 or n_hit > n - 5:
                continue
            rate_win = sum(hits[i] for i in win_idx) / len(win_idx)
            rate_lose = sum(hits[i] for i in lose_idx) / len(lose_idx)
            diff_pp = rate_win - rate_lose
            win_if_hit = sum(target_flags[i] for i in range(n) if hits[i]) / n_hit
            win_if_miss = sum(target_flags[i] for i in range(n) if not hits[i]) / (n - n_hit)
            win_lift = win_if_hit - win_if_miss
            ev_items.append({
                "kind": "event",
                "id": eid,
                "label": ev_labels[eid],
                "rate_win": round(rate_win, 4),
                "rate_lose": round(rate_lose, 4),
                "diff_pp": round(diff_pp, 4),
                "win_if_hit": round(win_if_hit, 4),
                "win_if_miss": round(win_if_miss, 4),
                "win_lift": round(win_lift, 4),
                "strength": abs(diff_pp) + abs(win_lift) * 0.5,
            })

        # ── Parameter attribution & quartile watershed ──
        param_items = []
        watersheds = []
        for pid, p in uncertain_params:
            vals = [lives[i]["_draws"][pid] for i in range(n) if "_draws" in lives[i] and pid in lives[i]["_draws"]]
            if len(vals) != n:
                continue
            mean_all = sum(vals) / n
            var_all = sum((v - mean_all) ** 2 for v in vals) / n
            sd_all = math.sqrt(var_all)
            if sd_all <= 1e-12:
                continue
            mean_win = sum(vals[i] for i in win_idx) / len(win_idx)
            mean_lose = sum(vals[i] for i in lose_idx) / len(lose_idx)
            effect_size = (mean_win - mean_lose) / sd_all
            order_p = sorted(range(n), key=lambda i: vals[i])
            q = max(5, n // 4)
            bot_q, top_q = order_p[:q], order_p[-q:]
            wr_low = sum(target_flags[i] for i in bot_q) / q
            wr_high = sum(target_flags[i] for i in top_q) / q
            jump = wr_high - wr_low
            q25_val = vals[order_p[q - 1]]
            q75_val = vals[order_p[-q]]
            param_items.append({
                "kind": "param",
                "id": pid,
                "label": p.get("label") or pid,
                "param_kind": p.get("kind") or "number",
                "currency": p.get("currency"),
                "mean_win": round(mean_win, 6),
                "mean_lose": round(mean_lose, 6),
                "effect_size": round(effect_size, 4),
                "win_rate_low": round(wr_low, 4),
                "win_rate_high": round(wr_high, 4),
                "jump": round(jump, 4),
                "q25": round(q25_val, 6),
                "q75": round(q75_val, 6),
                "strength": abs(effect_size) * 0.35 + abs(jump),
            })
            if abs(jump) >= 0.05:
                watersheds.append({
                    "kind": "param",
                    "id": pid,
                    "label": p.get("label") or pid,
                    "param_kind": p.get("kind") or "number",
                    "currency": p.get("currency"),
                    "favorable_direction": "higher" if jump > 0 else "lower",
                    "from_val": round(q25_val if jump > 0 else q75_val, 6),
                    "to_val": round(q75_val if jump > 0 else q25_val, 6),
                    "win_rate_from": round(wr_low if jump > 0 else wr_high, 4),
                    "win_rate_to": round(wr_high if jump > 0 else wr_low, 4),
                    "jump": round(abs(jump), 4),
                })

        for ev in ev_items:
            if abs(ev["win_lift"]) >= 0.08:
                favorable = ev["win_lift"] > 0
                watersheds.append({
                    "kind": "event",
                    "id": ev["id"],
                    "label": ev["label"],
                    "favorable_direction": "occurs" if favorable else "avoided",
                    "win_rate_from": ev["win_if_miss"] if favorable else ev["win_if_hit"],
                    "win_rate_to": ev["win_if_hit"] if favorable else ev["win_if_miss"],
                    "jump": round(abs(ev["win_lift"]), 4),
                })

        watersheds.sort(key=lambda w: -w["jump"])

        # Top 3 Success Factors (strictly disjoint from Failure Drivers)
        succ_events = [e for e in ev_items if e["diff_pp"] >= 0.02]
        fail_events = [e for e in ev_items if e["diff_pp"] <= -0.02]
        pos_params = [
            {**p, "direction": "higher"}
            for p in param_items if p["effect_size"] >= 0.12 or p["jump"] >= 0.05
        ]
        neg_params = [
            {**p, "direction": "higher"}
            for p in param_items if p["effect_size"] <= -0.12 or p["jump"] <= -0.05
        ]

        success_factors = sorted(succ_events, key=lambda x: -x["strength"])[:3]
        used_succ_ids = {x["id"] for x in success_factors}
        if len(success_factors) < 3:
            for p in sorted(pos_params, key=lambda x: -x["strength"]):
                if p["id"] not in used_succ_ids:
                    used_succ_ids.add(p["id"])
                    success_factors.append(p)
                if len(success_factors) >= 3:
                    break

        failure_drivers = sorted(fail_events, key=lambda x: -x["strength"])[:3]
        used_fail_ids = {x["id"] for x in failure_drivers}
        if len(failure_drivers) < 3:
            for p in sorted(neg_params, key=lambda x: -x["strength"]):
                if p["id"] not in used_fail_ids and p["id"] not in used_succ_ids:
                    used_fail_ids.add(p["id"])
                    failure_drivers.append(p)
                if len(failure_drivers) >= 3:
                    break

        per_option[oid] = {
            "split_basis": split_basis,
            "n_total": n,
            "n_winners": len(win_idx),
            "n_losers": len(lose_idx),
            "winner_share": round(len(win_idx) / n, 4),
            "loser_share": round(len(lose_idx) / n, 4),
            "success_factors": success_factors[:3],
            "failure_drivers": failure_drivers[:3],
            "watersheds": watersheds[:2],
            "events": sorted(ev_items, key=lambda x: -x["strength"])[:6],
        }

    if not per_option:
        return None
    # Focus on the most informative option (prefer beats_alternatives split, then best)
    focus = next(
        (o for o in [summ["best"], summ.get("runner_up"), *opts]
         if o and o in per_option and per_option[o]["split_basis"] == "beats_alternatives"),
        summ["best"] if summ["best"] in per_option else next(iter(per_option)),
    )
    return {"focus_option": focus, "per_option": per_option}


def _compute_failure_timeline(model: Dict[str, Any], sim: Dict[str, Any],
                              consts: Dict[str, Tuple[float, float]],
                              summ: Dict[str, Any],
                              attribution: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Decompose failure / cash-shortfall / early-exit timing by phase (Death Valley Timeline)."""
    lives = sim.get("lives") or []
    if model.get("fixed_cash_schedule") or len(lives) < 20:
        return None
    opts = sim["options"]
    n = len(lives)
    h = int(model.get("horizon_months") or 12)
    h_key = str(h)
    buckets = _phase_buckets(h)
    ev_labels = {
        e["id"]: event_display_label(e["id"], e.get("label"))
        for e in model.get("events") or []
    }
    utils_by_opt = {o: [_utility(model, l[o], consts) for l in lives] for o in opts}

    per_option: Dict[str, Any] = {}
    for oid in opts:
        # Identify statistically adverse events & positive milestone events for this option
        adverse_eids = set()
        positive_milestones: List[Tuple[str, float]] = []
        if attribution and oid in (attribution.get("per_option") or {}):
            for ev in attribution["per_option"][oid].get("events") or []:
                if ev.get("diff_pp", 0.0) <= -0.02:
                    adverse_eids.add(ev["id"])
                elif ev.get("diff_pp", 0.0) >= 0.03:
                    # Estimate milestone window deadline from winners' hit months
                    hit_months = [
                        t for t in (_option_event_month(model, l, oid, ev["id"]) for l in lives[:2000])
                        if t is not None and 0 <= t <= h
                    ]
                    if hit_months:
                        hit_months.sort()
                        # 75th percentile of when winners hit this milestone = natural deadline
                        deadline_m = hit_months[min(len(hit_months) - 1, int(len(hit_months) * 0.75))]
                        positive_milestones.append((ev["id"], float(deadline_m)))

        u_own = utils_by_opt[oid]
        if len(opts) >= 2:
            other_opts = [o for o in opts if o != oid]
            loser_flags = [u_own[i] < max(utils_by_opt[o][i] for o in other_opts) for i in range(n)]
            if sum(loser_flags) < max(5, int(n * 0.05)):
                q_cut = sorted(u_own)[max(0, n // 4)]
                loser_flags = [u <= q_cut for u in u_own]
        else:
            q_cut = sorted(u_own)[max(0, n // 4)]
            loser_flags = [u <= q_cut for u in u_own]

        phase_counts = [0] * len(buckets)
        phase_causes: List[Dict[Tuple[str, str], int]] = [{} for _ in buckets]
        total_failed = 0

        for i, life in enumerate(lives):
            out = life[oid]
            triggers: List[Tuple[float, str, str]] = []

            # 1. Cash shortfall / depletion month from ledger
            cash_row = (out.get("_cash") or {}).get(h_key) or {}
            t_cash = cash_row.get("cash_first_missed")
            if t_cash is None:
                t_cash = cash_row.get("cash_zero_month")
            if t_cash is not None and 0 <= float(t_cash) <= h:
                triggers.append((float(t_cash), "现金断流/付款缺口", "Cash shortfall / depletion"))

            # 2. Mid-way abandonment / switch
            t_sw = out.get("t_switch")
            if t_sw is not None and 0 <= float(t_sw) <= h:
                sw_id = out.get("switched") or ""
                sw_lbl = ev_labels.get(sw_id)
                triggers.append((
                    float(t_sw),
                    sw_lbl or "中途放弃/转向备选方案",
                    sw_lbl or "Early exit / switch to fallback",
                ))

            # 3. Adverse events on losing paths
            if loser_flags[i]:
                for eid in adverse_eids:
                    t_ev = _option_event_month(model, life, oid, eid)
                    if t_ev is not None and 0 <= t_ev <= h:
                        lbl = ev_labels.get(eid)
                        if lbl:
                            triggers.append((t_ev, lbl, lbl))
                # 4. Fallback: when a losing path had no explicit shock/shortfall,
                # record missed critical positive milestones at their natural window deadline.
                if not triggers and positive_milestones:
                    for eid, deadline_m in positive_milestones:
                        if _option_event_month(model, life, oid, eid) is None:
                            lbl = ev_labels.get(eid)
                            if lbl:
                                triggers.append((
                                    deadline_m,
                                    f"窗口期内未达成「{lbl}」",
                                    f'Missed "{lbl}" within window',
                                ))

            if not triggers:
                continue
            triggers.sort(key=lambda item: item[0])
            t_fail, c_zh, c_en = triggers[0]
            m_fail = max(1, min(h, int(math.ceil(t_fail)) if t_fail > 0 else 1))
            for b_idx, (lo, hi, _, _) in enumerate(buckets):
                if lo <= m_fail <= hi:
                    phase_counts[b_idx] += 1
                    phase_causes[b_idx][(c_zh, c_en)] = phase_causes[b_idx].get((c_zh, c_en), 0) + 1
                    total_failed += 1
                    break

        if total_failed < max(5, int(n * 0.02)):
            continue

        phases = []
        for b_idx, (lo, hi, l_zh, l_en) in enumerate(buckets):
            cnt = phase_counts[b_idx]
            ranked_causes = sorted(phase_causes[b_idx].items(), key=lambda kv: -kv[1])[:3]
            phases.append({
                "start_month": lo,
                "end_month": hi,
                "label_zh": l_zh,
                "label_en": l_en,
                "count": cnt,
                "share_of_all": round(cnt / n, 4),
                "share_of_fails": round(cnt / total_failed, 4) if total_failed else 0.0,
                "top_causes": [
                    {
                        "label_zh": c_zh,
                        "label_en": c_en,
                        "share_in_phase": round(c_cnt / cnt, 4) if cnt else 0.0,
                        "share_of_all": round(c_cnt / n, 4),
                    }
                    for (c_zh, c_en), c_cnt in ranked_causes
                ],
            })
        per_option[oid] = {
            "horizon_months": h,
            "n_total": n,
            "n_failed": total_failed,
            "total_fail_rate": round(total_failed / n, 4),
            "phases": phases,
        }

    if not per_option:
        return None
    focus_attr = (attribution or {}).get("focus_option")
    if focus_attr in per_option:
        focus = focus_attr
    else:
        focus = max(per_option, key=lambda o: per_option[o]["total_fail_rate"])
    return {"focus_option": focus, "per_option": per_option}


def run_model(model: Dict[str, Any], *, sims: int = DEFAULT_SIMS, seed: int = DEFAULT_SEED,
              variants: Optional[List[Dict[str, Any]]] = None, with_flips: bool = True,
              cancel_check=None) -> Dict[str, Any]:
    """One model, or an ensemble: model["members"] are other independently
    built models of the same question. The headline pools every member's
    lives. A requested result pools the members that can answer it."""
    if model.get("fixed_cash_schedule"):
        sims = 1
    models = [model] + list(model.get("members") or [])
    runs = [
        _simulate(m, sims, seed, keep=(idx == 0), cancel_check=cancel_check, collect_funding=True)
        for idx, m in enumerate(models)
    ]
    base = runs[0]
    consts = _norm_consts(model, [l for r in runs for l in r["lives"]])
    summ = _pooled(model, runs, consts) if len(models) > 1 else _summarise(model, base, consts)
    res: Dict[str, Any] = {
        "template": "generic", "sims": sims, "seed": seed, "sims_total": sims * len(models),
        "horizon_months": model["horizon_months"], "currency": model.get("currency"),
        "options": model["options"], "dimensions": model["dimensions"],
        "norm": {k: list(v) for k, v in consts.items()},
        **({"fixed_cash_schedule": True} if model.get("fixed_cash_schedule") else {}),
        **summ,
    }
    if len(models) > 1:
        res["ensemble"] = _ensemble_record(models, [_summarise(m, r, consts) for m, r in zip(models, runs)], summ)
    res["comparison"] = _comparison(model, summ)
    res["cash_overview"] = _cash_overview(model, runs)
    attribution = _compute_attribution(model, base, consts, summ)
    if attribution:
        res["attribution"] = attribution
    failure_timeline = _compute_failure_timeline(model, base, consts, summ, attribution)
    if failure_timeline:
        res["failure_timeline"] = failure_timeline
    mid = next((d["id"] for d in model["dimensions"] if d["kind"] == "money"), None)
    res["check"] = {o["id"]: {"money_mean_mc": (summ["per_option"][o["id"]]["dims"].get(mid) or {}).get("mean"),
                              "money_mean_analytic": analytic_money(model, o["id"])}
                    for o in model["options"]}
    # Code models can be heavier (month-by-month loops): the follow-up runs
    # are sized by how many toolkit calls a life makes — deterministic, so the
    # same model always gets the same numbers on any machine.
    budget = _budget(model, base["lives"], sims)
    res["budget"] = budget
    comparison = res["comparison"] or {}
    with_flips = with_flips and comparison.get("mode") not in ("criteria", "unverified") and not comparison.get("invalid_dimensions")
    if with_flips and summ["runner_up"]:
        res["flips"] = flip_points(model, consts, summ["best"], summ["runner_up"], seed=seed,
                                   sims=budget["sweep"], screen_sims=budget["screen"], cancel_check=cancel_check)
    else:
        res["flips"] = []
    answers = _selected_answers(models)
    res["variants"] = _run_variants(models, runs, res, consts, answers, variants, with_flips, cancel_check)
    if answers:
        res["answers"] = _answers(models, runs, consts, res, answers, budget, seed, cancel_check)
    return res


def _has_event(m: Dict[str, Any], ev: str) -> bool:
    return any(e["id"] == ev for e in m.get("events") or [])


def _metric_answer(a, models, runs, opts):
    mid = a["metric"]
    funding = a.get("funding")
    matching = []
    for m, run in zip(models, runs):
        key = mid
        if a.get("request"):
            other = _member_answer(m, a, "metric")
            if not other or any(other.get(field) != a.get(field)
                                for field in ("unit", "funding", "duration_input")):
                continue
            key = other["metric"]
        if key in (m.get("metrics") or []) and (m.get("funding_metrics") or {}).get(key) == funding:
            matching.append((run, key))
    per = {}
    breakdown = {}
    contributing_runs = set()
    for o in a.get("options") or opts:
        rows = []
        eligible = 0
        count = 0
        for run, key in matching:
            present = [(l[o], key) for l in run["lives"] if key in (l[o].get("_metrics") or {})]
            if present:
                rows.extend(present)
                eligible += len(run["lives"])
                count += 1
                contributing_runs.add(id(run))
        xs = sorted(row["_metrics"][key] for row, key in rows)
        if xs:
            exact = math.isclose(xs[0], xs[-1], rel_tol=1e-9, abs_tol=1e-9)
            if a.get("fixed") and not exact:
                return {"values": {}, "models": len(contributing_runs), "status": "inconsistent"}
            per[o] = {"mean": sum(xs) / len(xs), "p10": _pct(xs, 0.1), "p50": _pct(xs, 0.5),
                      "p90": _pct(xs, 0.9), "share": len(xs) / eligible, "models": count,
                      "exact": exact}
        if funding == "savings_used" and rows:
            details = [row["_funding"][key] for row, key in rows]
            breakdown[o] = {k: _pct(sorted(x[k] for x in details), 0.5) for k in ("spending", "new_borrowing")}
    result = {"values": per, "models": len(contributing_runs)}
    if breakdown:
        result["funding_breakdown"] = breakdown
    return result


def _answers(models, runs, consts, res, answers, budget, seed, cancel_check=None) -> List[Dict[str, Any]]:
    """Compute each question with the members that have a compatible answer."""
    primary = models[0]
    opts = [o["id"] for o in primary["options"]]
    out = []
    for owner, a in answers:
        r = dict(a)
        if a["how"] == "compare":
            r["best"] = res["best"]
            r["shares"] = {o: res["per_option"][o]["p_best"] for o in opts}
        elif a["how"] == "event":
            ev = a["event"]
            label = next((e["label"] for e in models[owner].get("events") or [] if e["id"] == ev), None)
            r["event_label"] = event_display_label(ev, label)
            if any(e["id"].startswith(ev + ":") for e in models[owner].get("events") or []):
                r["how"] = "cannot"
                r["why"] = ("模型未指定互斥事件的具体结果。" if primary.get("lang") == "zh"
                            else "The model did not specify which exclusive outcome to count.")
            else:
                matching = []
                for m, run in zip(models, runs):
                    other = _member_answer(m, a, "event") if a.get("request") else a
                    if other and _has_event(m, other["event"]) and not any(
                            e["id"].startswith(other["event"] + ":") for e in m.get("events") or []):
                        matching.append((run, other["event"]))
                total = sum(len(run["lives"]) for run, _ in matching)
                r["models"] = len(matching)
                r["applies_to"] = [o for o in opts if any(key in l[o].get("_hits", {})
                                   for run, key in matching for l in run["lives"])]
                r["rate"] = {o: sum(l[o].get("_hits", {}).get(key) is not None
                                   for run, key in matching for l in run["lives"]) / total
                             for o in opts} if total else {}
        elif a["how"] == "risks":
            labels = {e["id"]: event_display_label(e["id"], e["label"]) for e in models[owner].get("events") or []}
            r["risks"] = []
            for key in a["events"]:
                if not labels.get(key):
                    continue
                rates = {}
                for o in opts:
                    if owner == 0:
                        ev_rates = res["per_option"][o]["event_rates"]
                        if key in ev_rates:
                            rates[o] = ev_rates[key]
                    else:
                        hits = [l[o].get("_hits", {}) for l in runs[owner]["lives"]]
                        if any(key in h for h in hits):
                            rates[o] = sum(h.get(key) is not None for h in hits) / len(hits)
                if rates:
                    r["risks"].append({"label": labels[key], "rate": rates})
            r["models"] = 1
        elif a["how"] == "money_difference":
            mid = next((d["id"] for d in primary["dimensions"] if d["kind"] == "money"), None)
            option, against = a["option"], a["against"]
            matching = [run for model, run in zip(models, runs)
                        if model["horizon_months"] == res["horizon_months"]]
            values = sorted(l[option][mid] - l[against][mid] for run in matching for l in run["lives"]) if mid else []
            if values:
                r["values"] = {f"p{p}": _pct(values, p / 100) for p in (10, 50, 90)}
                r["models"] = len(matching)
        elif a["how"] == "metric":
            if not a.get("scenario_missing"):
                if a.get("variant_key"):
                    v = next((v for v in res.get("variants") or [] if a["variant_key"] in v["keys"]), None)
                    if v:
                        r.update(v.get("metric_answers", {}).get(a["request"], {}), scenario_label=v["label"])
                else:
                    r.update(_metric_answer(a, models, runs, opts))
        elif a["how"] == "threshold":
            comparison = res.get("comparison") or {}
            if comparison.get("mode") == "criteria" or comparison.get("invalid_dimensions"):
                r.update(how="cannot", why=("要计算选择反转的临界值，需先明确以哪项指标判断，或确认各项权重。"
                                             if primary.get("lang") == "zh" else
                                             "A decision threshold requires a comparison criterion or confirmed weights."))
            else:
                r.update(_threshold(models, consts, a, budget, seed, cancel_check, owner=owner))
        elif a["how"] == "cash":
            if not a.get("scenario_missing"):
                if a.get("variant_key"):
                    v = next((v for v in res.get("variants") or [] if a["variant_key"] in v["keys"]), None)
                    if v:
                        r.update(v.get("cash_answers", {}).get(a["request"], {}), scenario_label=v["label"])
                else:
                    r.update(_cash_answer(a, runs, res["horizon_months"]))
        elif a["how"] == "what_if":
            v = next((v for v in res.get("variants") or [] if
                      (a["request"] in v["requests"] if a.get("request") else v.get("change") == a["change"])), None)
            if v is None:
                v = next((v for v in res.get("variants") or [] if not v.get("request")
                          and v.get("change") == a["change"]), None)
            if v:
                r["variant"] = v["key"]
                r["best"] = v["best"]
                r["shares"] = {o: v["per_option"][o]["p_best"] for o in opts}
                r["base_shares"] = v["base_shares"]
                r["models_changed"] = v["models_changed"]
                r["matched_baseline"] = True
                r["base_medians"] = v["base_medians"]
                r["comparison"] = v.get("comparison")
                r["cash_overview"] = v.get("cash_overview")
                r["medians"] = {o: {d: stats["p50"] for d, stats in v["per_option"][o]["dims"].items()}
                                for o in opts}
        out.append(r)
    return out


def _threshold_units(answer, param, currency):
    if answer.get("axis_unit") == "days":
        return ("days",)
    if answer.get("request_kind") == "ordinal_threshold":
        return ("ordinal",)
    return (param["kind"], (param.get("currency") or currency) if param["kind"] in ("money", "fx") else None,
            param.get("per") or "none")


def _threshold(models, consts, a, budget, seed, cancel_check=None, owner=0) -> Dict[str, Any]:
    """Sweep one param over [low, high] in every member that has it: the
    winner at each point and where it changes."""
    pid, lo, hi = a["param"], float(a["low"]), float(a["high"])
    param = models[owner]["params"][pid]
    kind = param["kind"]
    units = _threshold_units(a, param, models[owner].get("currency"))
    ordinal = a.get("request_kind") == "ordinal_threshold"
    integer = ordinal or kind == "count" or a.get("axis_unit") == "days"
    ms = []
    for i in [owner, *(i for i in range(len(models)) if i != owner)]:
        m = models[i]
        key, offset = pid, 0
        if a.get("request"):
            other = _member_answer(m, a, "threshold")
            if not other:
                continue
            key = other["param"]
            p = m["params"].get(key)
            if not p or p.get("no_effect") or units != _threshold_units(other, p, m.get("currency")):
                continue
            offset = int(a.get("count_basis") == "previous") - int(other.get("count_basis") == "previous")
            if other["low"] - offset > lo or other["high"] - offset < hi:
                continue
        if key in m["params"] and not m["params"][key].get("no_effect"):
            ms.append((m, key, offset))
    if not ms:
        return {"points": [], "switch": None, "models": 0}
    if integer:
        left, right = math.ceil(lo), math.floor(hi)
        if left >= right:
            return {"points": [], "switch": None, "models": 0}
        if ordinal or right - left < SWEEP_POINTS:
            xs = list(range(left, right + 1))
        else:
            xs = [left + round((right - left) * i / (SWEEP_POINTS - 1)) for i in range(SWEEP_POINTS)]
    elif not a.get("request") and kind in ("months", "years") and hi - lo <= 12 and lo.is_integer():
        xs = [lo + i for i in range(int(hi - lo) + 1)]
    else:
        xs = [lo + (hi - lo) * i / (SWEEP_POINTS - 1) for i in range(SWEEP_POINTS)]
    n = max(200, budget["sweep"] // max(1, len(ms)))
    pts = []
    for x in xs:
        util = {o["id"]: 0.0 for o in models[0]["options"]}
        wins = dict.fromkeys(util, 0)
        total = n * len(ms)
        for m, key, offset in ms:
            sim = _simulate(m, n, seed, fixed={key: x + offset}, cancel_check=cancel_check)
            for life in sim["lives"]:
                scores = {o: _utility(models[0], life[o], consts) for o in util}
                wins[max(scores, key=scores.get)] += 1
                for o, score in scores.items():
                    util[o] += score
        pts.append({"x": x, "best": max(util, key=util.get),
                    "shares": {o: wins[o] / total for o in wins},
                    "util": {o: util[o] / total for o in util}})
    switch = None
    for p0, p1 in zip(pts, pts[1:]):
        if p0["best"] != p1["best"]:
            b0, b1 = p0["best"], p1["best"]
            g0 = p0["util"][b0] - p0["util"][b1]
            g1 = p1["util"][b0] - p1["util"][b1]
            at = p0["x"] + (p1["x"] - p0["x"]) * (g0 / (g0 - g1) if g0 != g1 else 0.5)
            switch = {"at": at, "from": b0, "to": b1, "between": [p0["x"], p1["x"]]}
            break
    return {"points": [{k: v for k, v in pt.items() if k != "util"} for pt in pts], "switch": switch,
            "models": len(ms), "sweep_param": {k: param[k] for k in ("kind", "label", "currency", "per") if k in param}}
