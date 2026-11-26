"""
model_code.py — a decision model written as CODE against a small, tested toolkit.

Why: a fixed JSON schema can only say what its fields say; every new kind of
question (a mortgage, a follow-up event, exclusive outcomes …) needed a new
field — one patch per question type. Here the LLM writes one function

    def path(life, option):
        led = life.ledger(cash_return=life.p("invest_return"))
        led.cash(life.p("savings"))
        led.monthly(life.p("salary"))
        if option == "o1":
            led.buy("房子", price=life.p("price"), down=life.p("down"),
                    rate=life.p("mortgage_rate"), payment=life.p("mortgage_payment"),
                    growth=life.p("home_growth"))
        else:
            led.monthly(-life.p("rent"))
        t = life.event("job_loss", life.p("p_job_loss"), 1, life.months)
        if t is not None:
            led.monthly(-life.p("salary"), t, t + life.p("months_out"))
        return {"money": led, "stress": 7.5 if option == "o1" else 3.0}

and the toolkit does the arithmetic (compounding, amortisation, timing).
Anything the toolkit does not cover is plain code — no schema change.

Safety: the code is parsed and checked against a whitelist (no imports, no
attribute access except toolkit methods, no while loops, bounded range) and
run with no builtins except a few pure functions.

Common random numbers: every random draw (`event`, `pick`, `uniform`) is a
deterministic function of the life's seed and the draw's key, so every option
— and every what-if or sweep — sees the same luck.
"""

from __future__ import annotations

import ast
import math
import zlib
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

try:
    from .generic_engine import _flow, _fv, loan_schedule
except ImportError:  # standalone
    from generic_engine import _flow, _fv, loan_schedule  # type: ignore

MASK = (1 << 64) - 1
_INF = float("inf")
FUNDING_KINDS = ("spending", "savings_used", "new_borrowing")


class FundingMetric(NamedTuple):
    ledger: Ledger
    kind: str
    start: float
    end: float


class CodeModelError(ValueError):
    """The model code is not acceptable (unsafe, does not compile, fails)."""


# ───────────────────────────────────────────────────────────── randomness ──

def _mix(seed: int, salt: int) -> float:
    """splitmix64(seed, salt) → uniform [0, 1)."""
    z = (seed + (salt + 1) * 0x9E3779B97F4A7C15) & MASK
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
    z ^= z >> 31
    return (z >> 11) * (1.0 / (1 << 53))


_SALTS: Dict[str, int] = {}


def _salt(key: str) -> int:
    s = _SALTS.get(key)
    if s is None:
        s = _SALTS[key] = zlib.crc32(key.encode("utf-8"))
    return s


# ─────────────────────────────────────────────────────────────── ledger ──

def _num(x: Any, what: str) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise CodeModelError(f"{what} must be a number, got {x!r}")
    if not math.isfinite(v):
        raise CodeModelError(f"{what} is not finite")
    return v


class Ledger:
    """Money at the horizon = cash + assets − debts. Cash compounds at the
    yearly cash_return from the month each amount lands."""

    def __init__(self, months: float, cash_return: float = 0.0):
        self.H = float(months)
        r = max(-0.95, min(1.0, _num(cash_return, "cash_return")))
        self.lg = math.log1p(r) / 12.0
        self.c = self.a = self.d = 0.0
        # the books at month 0, at face value: buying, paying off and investing
        # are swaps, so every option should open with the same net worth
        self.c0 = self.a0 = self.d0 = 0.0
        self.ops = 0                      # toolkit calls: a deterministic measure of cost
        self.items: List[Dict[str, Any]] = []
        # cash flows in time order of recording: ("L", amount, month) or
        # ("S", per_month, start, end, growth_log) — for the balance at any month
        self.flows: List[tuple] = []
        self._flow_tags: Dict[int, str] = {}
        self._savings_recorded = False
        self._new_loans: List[Tuple[float, float]] = []

    # flows
    def cash(self, amount, at=0):
        """A one-off amount (negative = a cost) in month `at`."""
        # fast path: month-by-month loops call this hundreds of times per life
        self.ops += 1
        if type(amount) not in (float, int) or amount != amount or amount in (_INF, -_INF):
            amount = _num(amount, "amount")
        if type(at) not in (float, int):
            at = _num(at, "at")
        if at <= self.H:
            self.c += amount * (math.exp(self.lg * (self.H - (at if at > 0 else 0.0))) if self.lg else 1.0)
            self.flows.append(("L", amount, at if at > 0 else 0.0))
            if at <= 0:
                self.c0 += amount
        return self

    def monthly(self, amount, start=0, end=None, growth=0.0):
        """`amount` every month from `start` to `end` (default: the horizon),
        growing by `growth` a year from `start` on (a salary with raises, a
        rent that goes up) — no month-by-month loop needed."""
        self.ops += 1
        end = self.H if end is None else _num(end, "end")
        a, b = max(0.0, _num(start, "start")), min(self.H, end)
        A = _num(amount, "amount")
        g = _num(growth, "growth")
        if b <= a or not A:
            return self
        if not g:
            self.c += _flow(self.lg, self.H, A, a, b)
            self.flows.append(("S", A, a, b, 0.0))
            return self
        # value at H of A·(1+g)^((t−a)/12) paid continuously over [a, b]
        gam = math.log1p(max(-0.95, g)) / 12.0
        self.flows.append(("S", A, a, b, gam))
        k = gam - self.lg
        scale = A * math.exp(self.lg * self.H - gam * a)
        self.c += scale * ((math.exp(k * b) - math.exp(k * a)) / k if abs(k) > 1e-12 else (b - a))
        return self

    def savings(self, amount):
        """Record the original liquid savings once, at month zero."""
        value = _num(amount, "starting savings")
        if self._savings_recorded or value < 0:
            raise CodeModelError("led.savings needs one non-negative opening savings balance")
        self._savings_recorded = True
        self._flow_tags[len(self.flows)] = "savings"
        return self.cash(value)

    # holdings
    def asset(self, label, value, growth=0.0, at=0):
        """Something owned from month `at`, worth `value` then, changing by
        `growth` a year (0.02 = +2%/yr, -0.15 = a car losing value)."""
        at = _num(at, "at")
        if at <= self.H:
            g = max(-0.95, _num(growth, "growth"))
            v0 = max(0.0, _num(value, "value"))
            v = v0 * (1.0 + g) ** ((self.H - max(0.0, at)) / 12.0)
            self.a += v
            if at <= 0:
                self.a0 += v0
            self.items.append({"type": "asset", "label": str(label), "end_value": v})
        return self

    def invest(self, label, amount, growth=0.0, at=0):
        """Move cash into something that grows (a fund, a deposit, a stake):
        cash −amount and an asset worth `amount` then, growing by `growth`."""
        ix = len(self.flows)
        self.cash(-_num(amount, "amount"), at)
        if len(self.flows) > ix:
            self._flow_tags[ix] = "transfer"
        return self.asset(label, amount, growth, at)

    def invest_monthly(self, label, amount, growth=0.0, start=0, end=None):
        """Put `amount` from cash into a fund every month in [start, end):
        the cash is gone (it would have earned cash_return), the fund holds
        every contribution compounded at `growth` a year (regular saving,
        a pension plan, paying into an index fund)."""
        self.ops += 1
        end = self.H if end is None else _num(end, "end")
        a, b = max(0.0, _num(start, "start")), min(self.H, end)
        A = _num(amount, "amount")
        if b <= a or not A:
            return self
        self.c -= _flow(self.lg, self.H, A, a, b)
        self._flow_tags[len(self.flows)] = "transfer"
        self.flows.append(("S", -A, a, b, 0.0))
        gf = math.log1p(max(-0.95, _num(growth, "growth"))) / 12.0
        v = _flow(gf, self.H, A, a, b)
        self.a += v
        self.items.append({"type": "asset", "label": str(label), "end_value": v})
        return self

    def loan(self, label, principal, rate, payment=None, term=None, at=0, cash=False, new=None):
        """Money borrowed in month `at`. The monthly payment (or the one
        implied by `term` months) is charged from cash until it is repaid;
        what is still owed at the horizon is a debt. cash=True when the
        borrowed money is handed over as cash (not paid to a seller)."""
        at = max(0.0, _num(at, "at"))
        if at > self.H:
            return self
        P = max(0.0, _num(principal, "principal"))
        pay = None if payment is None else _num(payment, "payment")
        n = None if term is None else _num(term, "term")
        if P > 0 and (pay is None or pay <= 0) and not n:
            raise CodeModelError(f"loan '{label}' needs a payment or a term")
        pay, paid, bal = loan_schedule(P, max(0.0, _num(rate, "rate")), pay, n, self.H - at)
        self.c -= _flow(self.lg, self.H, pay, at, at + paid)
        if paid > 0:
            self.flows.append(("S", -pay, at, at + paid, 0.0))
        if cash:
            self.c += P * _fv(self.lg, self.H, at)
            self._flow_tags[len(self.flows)] = "loan"
            self.flows.append(("L", P, at))
        if P and (cash if new is None else new):
            self._new_loans.append((at, P))
        self.d += bal
        if at <= 0:
            self.d0 += P
            if cash:
                self.c0 += P
        self.items.append({"type": "loan", "label": str(label), "end_balance": bal, "payment": pay})
        return self

    def buy(self, label, price, down, rate=0.0, payment=None, term=None, growth=0.0, at=0):
        """Buy something with a down payment and a loan for the rest:
        cash −down, an asset at the full price, a loan of price − down."""
        price, down = _num(price, "price"), _num(down, "down")
        self.cash(-down, at)
        self.asset(label, price, growth, at)
        if price - down > 0:
            self.loan(f"{label}·loan", price - down, rate, payment, term, at, new=True)
        return self

    # cash over time
    def _cash_at(self, t: float) -> float:
        lg, v = self.lg, 0.0
        for f in self.flows:
            if f[0] == "L":
                if f[2] <= t:
                    v += f[1] * (math.exp(lg * (t - f[2])) if lg else 1.0)
            else:
                _, A, a, b, gam = f
                hi = min(b, t)
                if hi > a:
                    if not lg and not gam:
                        v += A * (hi - a)
                        continue
                    k = gam - lg
                    if abs(k) < 1e-12:
                        v += A * math.exp(lg * t - gam * a) * math.exp(k * a) * (hi - a)
                    else:
                        v += A * math.exp(lg * t - gam * a) * (math.exp(k * hi) - math.exp(k * a)) / k
        return v

    def cash_at(self, month):
        """Cash in hand at `month` from everything recorded so far (it can be
        negative: the money has run out)."""
        self.ops += 1 + len(self.flows) // 8
        return self._cash_at(min(self.H, max(0.0, _num(month, "month"))))

    def runway(self, spend, start=0, end=None):
        """If `spend` more per month left the cash from `start` on, the first
        month the cash would run out (be below 0) — or None if it lasts until
        `end` (default: the horizon). Use it BEFORE recording that spending:
        out = led.runway(burn, 0, 18); stop = 18 if out is None else out."""
        S = _num(spend, "spend")
        a = max(0.0, _num(start, "start"))
        b = self.H if end is None else min(self.H, _num(end, "end"))
        lg = self.lg
        t = a
        while t <= b + 1e-9:
            self.ops += 1 + len(self.flows) // 8
            spent = S * ((math.exp(lg * (t - a)) - 1.0) / lg if lg else (t - a))
            if self._cash_at(t) - spent < 0:
                return t
            t += 1.0
        return None

    def cash_shortfall(self) -> float:
        """Lowest material shortfall observed at checks three months apart."""
        tolerance = max(1.0, 0.1 * abs(self.c0))
        previous = self.c0
        low = 0.0
        for month in range(3, int(self.H) + 1, 3):
            current = self.c if month == self.H else self._cash_at(month)
            if max(previous, current) < -tolerance:
                low = min(low, previous, current)
            previous = current
        if self.H % 3 and self.H >= 3:
            # Check the final full three-month window when the horizon does
            # not land on the regular sampling grid.
            previous = self._cash_at(self.H - 3)
            if max(previous, self.c) < -tolerance:
                low = min(low, previous, self.c)
        return low

    def cash_status(self, months):
        """Settle recorded obligations at flow dates and month ends.

        Unpaid amounts stay outstanding until later cash covers them. A later
        receipt can clear the balance without undoing a missed payment.
        """
        finish = max(months)
        dates = set(months) | set(range(int(finish) + 1))
        dates.update(t for flow in self.flows for t in (flow[2:3] if flow[0] == "L" else flow[2:4]) if t <= finish)
        # Use the booked balance only to recover this interval's net cash flow.
        # Outstanding obligations do not earn or pay the account's cash return.
        cash = owed = previous_book = previous_time = 0.0
        lowest_cash = math.inf
        zero_month = first_missed = first_gap = None
        result = {}
        for t in sorted(dates):
            book = self._cash_at(t)
            growth = math.exp(self.lg * (t - previous_time))
            available = (cash - previous_book) * growth + book - owed
            if abs(available) < 1e-7:
                available = 0.0
            cash, owed = max(0.0, available), max(0.0, -available)
            lowest_cash = min(lowest_cash, cash)
            if owed > 0 and first_missed is None:
                first_missed = math.ceil(t)
                first_gap = round(owed, 2)
            if not cash and float(t).is_integer() and zero_month is None:
                zero_month = int(t)
            if t in months:
                result[str(t)] = {"cash_zero_month": zero_month, "cash_first_missed": first_missed,
                                  "cash_first_gap": first_gap,
                                  "cash_unpaid": round(owed, 2), "cash_can_pay": first_missed is None,
                                  "cash_min": round(lowest_cash, 2),
                                  "cash_end": round(cash, 2)}
            previous_time, previous_book = t, book
        return result

    def funding(self, kind, start=0, end=None):
        """A metric request. The engine evaluates it after all flows are written."""
        if kind not in FUNDING_KINDS:
            raise CodeModelError("led.funding needs spending, savings_used or new_borrowing")
        a = max(0.0, _num(start, "funding start"))
        b = self.H if end is None else min(self.H, _num(end, "funding end"))
        if a > b:
            raise CodeModelError("led.funding end must be at or after start")
        return FundingMetric(self, kind, a, b)

    def funding_totals(self, start: float, end: float) -> Dict[str, float]:
        """Nominal cash outflows and original principal used in the given window.

        Settle between posted flow dates. Within an interval, use other cash
        receipts first, then original savings, then loan proceeds. Portfolio
        transfers consume available cash without counting as spending.
        """
        # Columns: other receipts, original savings, loan proceeds, payments,
        # and cash transferred into investments.
        lumps: Dict[float, List[float]] = {}
        streams = []
        dates = {0.0, start, end, *range(1, int(end) + 1)}
        for i, flow in enumerate(self.flows):
            tag = self._flow_tags.get(i)
            amount = flow[1]
            col = {"savings": 1, "loan": 2}.get(tag, 0 if amount >= 0 else 4 if tag == "transfer" else 3)
            at = flow[2]
            if at > end:
                continue
            dates.add(at)
            if flow[0] == "L":
                lumps.setdefault(at, [0.0] * 5)[col] += abs(amount)
            else:
                stop = min(end, flow[3])
                if stop > at:
                    dates.add(stop)
                    streams.append((col, abs(amount), at, stop, flow[4]))
        balances = [0.0, 0.0, 0.0]
        spending = savings_used = unpaid = 0.0

        def debit(amount):
            taken_from_savings = 0.0
            for i in range(3):
                used = min(amount, balances[i])
                balances[i] -= used
                amount -= used
                if i == 1:
                    taken_from_savings = used
            return taken_from_savings, amount

        def settle(flows, include):
            nonlocal spending, savings_used, unpaid
            for i in range(3):
                balances[i] += flows[i]
            if unpaid:
                _, unpaid = debit(unpaid)
            used, short = debit(flows[3])
            unpaid += short
            _, short = debit(flows[4])
            unpaid += short
            if include:
                spending += flows[3]
                savings_used += used

        last = 0.0
        for t in sorted(dates):
            if t > last:
                flows = [0.0] * 5
                for col, amount, at, stop, growth in streams:
                    if at <= last < stop:
                        duration = t - last
                        factor = math.exp(growth * (last - at)) * math.expm1(growth * duration) / growth if growth else duration
                        flows[col] += amount * factor
                settle(flows, last >= start)
            if t in lumps:
                settle(lumps[t], start <= t <= end)
            last = t
        return {"spending": spending, "savings_used": savings_used,
                "new_borrowing": sum(amount for t, amount in self._new_loans if start <= t <= end)}

    def net(self) -> float:
        return self.c + self.a - self.d

    def parts(self) -> Dict[str, float]:
        return {"cash": self.c, "assets": self.a, "debts": self.d}

    def opening(self) -> Dict[str, float]:
        return {"net": self.c0 + self.a0 - self.d0, "assets": self.a0, "debts": self.d0}


# ───────────────────────────────────────────────────────────────── life ──

class Life:
    """What the model code sees: this life's parameter draws and luck."""

    def __init__(self, draws: Dict[str, float], seed: int, months: float, option: str,
                 known_params: Optional[set] = None, fx: Optional[Dict[str, str]] = None,
                 zero_cash_return: bool = False):
        self._draws = draws
        self._fx = fx or {}             # money param in another currency → its exchange-rate param
        self._seed = seed
        self.months = float(months)
        self.option = option
        self._known = known_params
        self._zero_cash_return = zero_cash_return
        self._hits: Dict[str, Optional[float]] = {}     # event key → month (None = checked, did not happen)
        self._ledgers: List[Ledger] = []

    def p(self, pid):
        """A parameter's value in this life."""
        if pid not in self._draws:
            raise CodeModelError(f"unknown parameter '{pid}'")
        fx = self._fx.get(pid)
        if fx:                          # stated in another currency: in the ledger's currency at this life's rate
            return self._draws[pid] * self._draws[fx]
        return self._draws[pid]

    def event(self, key, prob, start=0, end=None):
        """Does `key` happen (probability `prob`) and when (uniform in
        [start, end] months)? → the month, or None. Follow-ups: call it only
        when the trigger happened and use the trigger's month as `start`."""
        key = str(key)
        p = max(0.0, min(1.0, _num(prob, f"probability of {key}")))
        end = self.months if end is None else _num(end, "end")
        start = _num(start, "start")
        if _mix(self._seed, _salt(key)) < p:
            t = start + _mix(self._seed, _salt(key + "@t")) * max(0.0, end - start)
            self._hits[key] = t
            return t
        self._hits.setdefault(key, None)
        return None

    def pick(self, key, outcomes, at=0):
        """Exactly one of exclusive outcomes {name: probability}; → the name.
        Probabilities are scaled to add up to 1."""
        key = str(key)
        if not isinstance(outcomes, dict) or not outcomes:
            raise CodeModelError(f"pick '{key}' needs a dict of outcomes")
        ps = {str(k): max(0.0, _num(v, f"probability of {key}.{k}")) for k, v in outcomes.items()}
        tot = sum(ps.values())
        if tot <= 0:
            raise CodeModelError(f"pick '{key}': probabilities add up to 0")
        u = _mix(self._seed, _salt(key)) * tot
        acc, name = 0.0, list(ps)[-1]
        for k, v in ps.items():
            acc += v
            if u < acc:
                name = k
                break
        at = _num(at, "at")
        for k in ps:
            if k == name:
                self._hits[f"{key}:{k}"] = at
            else:
                self._hits.setdefault(f"{key}:{k}", None)
        return name

    def uniform(self, key, low, high):
        """A continuous random number, the same for every option."""
        lo, hi = _num(low, "low"), _num(high, "high")
        return lo + _mix(self._seed, _salt(str(key) + "@u")) * (hi - lo)

    def ledger(self, cash_return=0.0):
        led = Ledger(self.months, 0.0 if self._zero_cash_return else cash_return)
        self._ledgers.append(led)
        return led


# ──────────────────────────────────────────────────── safety: the whitelist ──

LIFE_METHODS = {"p", "event", "pick", "uniform", "ledger"}
LIFE_ATTRS = {"months", "option"}
LEDGER_METHODS = {"cash", "monthly", "invest", "invest_monthly", "asset", "loan", "buy", "net", "parts",
                  "cash_at", "runway", "savings", "funding"}
def _math(fn, name):
    def f(*a):
        try:
            return fn(*a)
        except (ValueError, OverflowError) as e:
            raise CodeModelError(f"{name}{a}: {e}")
    return f


SAFE_BUILTINS = {"min": min, "max": max, "abs": abs, "round": round, "float": float, "int": int,
                 "bool": bool, "len": len, "sum": sum, "sorted": sorted, "any": any, "all": all,
                 "log": _math(math.log, "log"), "exp": _math(math.exp, "exp"), "sqrt": _math(math.sqrt, "sqrt")}
MAX_RANGE = 1200


def _range(*args):
    r = range(*[int(a) for a in args])
    if len(r) > MAX_RANGE:
        raise CodeModelError(f"range too long ({len(r)} > {MAX_RANGE})")
    return r


_ALLOWED = (
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign, ast.AugAssign,
    ast.AnnAssign, ast.If, ast.For, ast.Break, ast.Continue, ast.Pass, ast.Expr, ast.Call, ast.keyword,
    ast.Name, ast.Load, ast.Store, ast.Constant, ast.Attribute, ast.Dict, ast.List, ast.Tuple,
    ast.Subscript, ast.Slice, ast.IfExp, ast.Compare, ast.BoolOp, ast.BinOp, ast.UnaryOp,
    ast.And, ast.Or, ast.Not, ast.USub, ast.UAdd, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
    ast.Mod, ast.Pow, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn,
    ast.Is, ast.IsNot, ast.ListComp, ast.comprehension, ast.JoinedStr, ast.FormattedValue,
)


def check_code(code: str) -> Tuple[ast.Module, Dict[str, List[str]]]:
    """Parse and whitelist the model code. → (tree, {"params": [...],
    "events": [...], "pick_groups": [...]}) — the parameter IDs, event keys
    and mutually exclusive event groups visible in the code."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise CodeModelError(f"syntax error line {e.lineno}: {e.msg}")
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if len(tree.body) != 1 or len(fns) != 1 or fns[0].name != "path":
        raise CodeModelError("the code must be exactly one function: def path(life, option)")
    fn = fns[0]
    if [a.arg for a in fn.args.args] != ["life", "option"] or fn.args.vararg or fn.args.kwarg:
        raise CodeModelError("the function must be def path(life, option)")
    used: Dict[str, List[str]] = {"params": [], "events": [], "pick_groups": []}
    depth = {"for": 0}

    def walk(node, for_depth=0):
        if not isinstance(node, _ALLOWED):
            raise CodeModelError(f"not allowed: {type(node).__name__} (line {getattr(node, 'lineno', '?')})")
        if isinstance(node, ast.FunctionDef) and node is not fn:
            raise CodeModelError("no nested functions")
        if isinstance(node, ast.Name) and node.id.startswith("__"):
            raise CodeModelError(f"name not allowed: {node.id}")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                raise CodeModelError(f"attribute not allowed: {node.attr}")
            if node.attr not in LIFE_METHODS | LIFE_ATTRS | LEDGER_METHODS:
                raise CodeModelError(f"unknown method or attribute: .{node.attr} (line {node.lineno})")
        if isinstance(node, ast.For):
            it = node.iter
            if not (isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range"):
                raise CodeModelError("for loops may only run over range(...)")
            if for_depth >= 2:
                raise CodeModelError("at most two nested loops")
            for_depth += 1
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                if f.id not in SAFE_BUILTINS and f.id != "range":
                    raise CodeModelError(f"function not allowed: {f.id}() (line {node.lineno})")
            elif isinstance(f, ast.Attribute):
                if (isinstance(f.value, ast.Name) and f.value.id == "life" and f.attr in ("p", "event", "pick", "uniform")):
                    if not node.args or not (isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                        raise CodeModelError(f"life.{f.attr}() needs a quoted name as its first argument (line {node.lineno})")
                    key = node.args[0].value
                    if f.attr != "uniform":
                        used["params" if f.attr == "p" else "events"].append(key)
                    if f.attr == "pick":
                        used["pick_groups"].append(key)
                    if f.attr == "pick" and len(node.args) > 1 and isinstance(node.args[1], ast.Dict):
                        for k in node.args[1].keys:
                            if isinstance(k, ast.Constant):
                                used["events"].append(f"{key}:{k.value}")
            else:
                raise CodeModelError(f"call not allowed (line {node.lineno})")
        for ch in ast.iter_child_nodes(node):
            walk(ch, for_depth)

    walk(tree)
    used = {k: list(dict.fromkeys(v)) for k, v in used.items()}
    return tree, used


def _safe_pow(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise CodeModelError("** works on numbers only")
    if abs(b) > 1000 or (abs(a) > 1e6 and abs(b) > 10):
        raise CodeModelError("** exponent too large")
    return float(a) ** float(b)


def _safe_mul(a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        raise CodeModelError("* works on numbers only (no repeating lists or text)")
    return a * b


class _Guard(ast.NodeTransformer):
    """a ** b → _safe_pow(a, b), a * b → _safe_mul(a, b): no 10**10**10, no [0]*10**9."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        fn = {ast.Pow: "_safe_pow", ast.Mult: "_safe_mul"}.get(type(node.op))
        if not fn:
            return node
        return ast.copy_location(ast.Call(func=ast.Name(id=fn, ctx=ast.Load()), args=[node.left, node.right],
                                          keywords=[]), node)

    def visit_AugAssign(self, node):
        self.generic_visit(node)
        fn = {ast.Pow: "_safe_pow", ast.Mult: "_safe_mul"}.get(type(node.op))
        if not fn:
            return node
        tgt = node.target
        load = ast.Name(id=tgt.id, ctx=ast.Load()) if isinstance(tgt, ast.Name) else None
        if load is None:
            raise CodeModelError("*= and **= only on plain variables")
        call = ast.Call(func=ast.Name(id=fn, ctx=ast.Load()), args=[load, node.value], keywords=[])
        return ast.copy_location(ast.Assign(targets=[tgt], value=call), node)


def compile_path(code: str) -> Tuple[Callable, Dict[str, List[str]]]:
    tree, used = check_code(code)
    tree = ast.fix_missing_locations(_Guard().visit(tree))
    ns: Dict[str, Any] = {"__builtins__": {**SAFE_BUILTINS, "range": _range},
                          "_safe_pow": _safe_pow, "_safe_mul": _safe_mul}
    exec(compile(tree, "<model>", "exec"), ns)  # noqa: S102 — whitelisted AST, no builtins
    return ns["path"], used


# ─────────────────────────────────────────────────────────── one outcome ──

def run_path(fn: Callable, model: Dict[str, Any], oid: str, draws: Dict[str, float],
             seed: int, probe: bool = False, collect_funding: bool = True) -> Dict[str, Any]:
    """One option in one life → {dim: value, "_parts": {...}, "_hits": {...},
    "_metrics": {...}}. probe=True also checks for a persistent cash shortfall."""
    life = Life(draws, seed, model["horizon_months"], oid, fx=model.get("fx_links"),
                zero_cash_return=bool(model.get("zero_cash_return")))
    try:
        out = fn(life, oid)
    except CodeModelError:
        raise
    except Exception as e:  # noqa: BLE001 — the model's own bug, reported back to it
        raise CodeModelError(f"{type(e).__name__} on option {oid}: {e}")
    if not isinstance(out, dict):
        raise CodeModelError(f"path() must return a dict of dimension values, got {type(out).__name__}")
    res: Dict[str, Any] = {}
    first_money = next((d["id"] for d in model["dimensions"] if d["kind"] == "money"), None)
    for d in model["dimensions"]:
        if d["id"] not in out:
            raise CodeModelError(f"path() did not return dimension '{d['id']}' for option {oid}")
        v = out[d["id"]]
        if isinstance(v, Ledger):
            if d["kind"] == "measure":
                raise CodeModelError(f"dimension '{d['id']}' must return a numeric value in its own unit")
            if d["id"] == first_money:
                res["_parts"] = v.parts()
                res["_open"] = v.opening()
            v = v.net()
        v = _num(v, f"dimension '{d['id']}'")
        res[d["id"]] = v
    money_led = out.get(first_money) if first_money and isinstance(out.get(first_money), Ledger) else None
    if first_money and "_parts" not in res:
        led = life._ledgers[-1] if life._ledgers else None
        if led is not None and abs(led.net() - res[first_money]) < 1e-6 * max(1.0, abs(res[first_money])):
            res["_parts"] = led.parts()
            res["_open"] = led.opening()
            money_led = led
    # numbers the model computes to answer the person's questions ("savings
    # burned", "months until the money runs out"): declared in "answers"
    mets = {}
    funding_cache = {}
    funding_details = {}
    funding = model.get("funding_metrics") or {}
    measures = {d["id"] for d in model["dimensions"] if d["kind"] == "measure"}
    for mid in model.get("metrics") or []:
        if mid in measures:
            mets[mid] = res[mid]
        elif mid in out and mid not in res:
            v = out[mid]
            kind = funding.get(mid)
            if v is not None and kind:
                if not isinstance(v, FundingMetric) or v.kind != kind or v.ledger is not money_led:
                    raise CodeModelError(f"metric '{mid}' must be led.funding('{kind}', ...) on the money ledger")
                if kind == "savings_used" and not v.ledger._savings_recorded:
                    raise CodeModelError(f"metric '{mid}' requires led.savings(...) for the opening balance")
                duration = (model.get("funding_durations") or {}).get(mid)
                if duration:
                    factor = 12 if model["params"][duration]["kind"] == "years" else 1
                    if v.end - v.start > factor * draws[duration] + 1e-6:
                        raise CodeModelError(f"metric '{mid}' extends past the stated duration '{duration}'; "
                                             "use the actual end, earlier when the path stops")
                if not collect_funding:
                    continue
                key = (v.start, v.end)
                if key not in funding_cache:
                    funding_cache[key] = v.ledger.funding_totals(*key)
                funding_details[mid] = funding_cache[key]
                v = funding_cache[key][kind]
            if isinstance(v, FundingMetric):
                raise CodeModelError(f"metric '{mid}' must declare its 'funding' kind in answers")
            v = v.net() if isinstance(v, Ledger) else v
            if v is not None:
                mets[mid] = _num(v, f"metric '{mid}'")
    res["_metrics"] = mets
    if funding_details:
        res["_funding"] = funding_details
    if probe and money_led is not None:
        res["_cash_shortfall"] = money_led.cash_shortfall()
    if collect_funding and money_led is not None:
        horizon = model["horizon_months"]
        cash_months = {a.get("month", horizon) for a in model.get("answers") or []
                       if a["how"] == "cash" and oid in a.get("options", (oid,))}
        if model.get("cash_overview") and money_led._savings_recorded:
            cash_months.add(horizon)
        cash_months = {int(m) for m in cash_months if 0 <= m <= horizon}
        if cash_months:
            res["_cash"] = money_led.cash_status(cash_months)
    res["_hits"] = life._hits
    res["_ops"] = sum(l.ops for l in life._ledgers) + len(life._hits)
    return res


TOOLKIT_DOC = """\
def path(life, option):        # option is the option id ("o1", "o2", …)
    ...
    return {"<dimension id>": <number or a ledger>, ...}   # one value per dimension

life.p("param_id")             # this life's value of a declared parameter. A money param declared in
                               # another currency comes back ALREADY CONVERTED into the main currency at
                               # this life's exchange rate — never multiply by a rate, never use fx params
life.months                    # the horizon in months
life.event("key", prob, start=0, end=None)
                               # does it happen (probability prob) and when (uniform in [start, end] months)?
                               # → the month, or None. A follow-up only happens after its trigger:
                               #   t = life.event("job_loss", life.p("p_loss"))
                               #   if t is not None: t2 = life.event("rehire", life.p("p_rehire"), t + 2, t + 9)
life.pick("key", {"a": p_a, "b": p_b, ...}, at=0)
                               # exactly ONE of exclusive outcomes → its name (job found / not found)
life.uniform("key", low, high) # a continuous random number
led = life.ledger(cash_return=life.p("return_rate"))
                               # money: net worth at the horizon = cash + assets - debts;
                               # cash compounds at the yearly cash_return from the month it lands
led.cash(amount, at=0)         # one-off amount (negative = cost) in month `at`
led.savings(amount)            # ORIGINAL liquid savings at month 0; use once INSTEAD OF led.cash for this balance
led.monthly(amount, start=0, end=None, growth=0.0)
                               # every month in [start, end) (negative = cost), growing by `growth` a year
                               # (a salary with raises, a rent that goes up) — do NOT loop month by month
led.invest("label", amount, growth=0.0, at=0)    # cash -amount → an asset worth amount, growing yearly (a fund, a deposit)
led.invest_monthly("label", amount, growth=0.0, start=0, end=None)
                               # every month cash -amount into a fund growing yearly (regular saving / investing);
                               # the amount must come OUT of the money the person has — never add it as income
led.asset("label", value, growth=0.0, at=0)      # something owned WITHOUT paying for it here (already owned,
                               # inherited, given); growth per year (0.02, -0.15 for a car). Bought with money?
                               # → led.invest (cash) or led.buy (down payment + loan), never led.asset alone
led.loan("label", principal, rate, payment=None, term=None, at=0, cash=False, new=None)
                               # cash=True records a new loan deposited in cash; new=True marks new financing paid directly
led.buy("label", price, down, rate, payment=None, term=None, growth=0.0, at=0)
                               # = cash -down + asset at full price + loan of price - down
A debt the person ALREADY has (an existing mortgage) is led.loan(..., at=0) with its current balance and
remaining term (cash=False: that money was spent long ago); paying part of it off now = led.cash(-amount)
and a loan with the smaller balance (keep the payment → it ends sooner, or keep the term → a lower payment).
Paying a loan faster = ONE loan with a bigger payment (normal + extra). Each debt appears once per path.
Never write loan or annuity formulas by hand — the ledger does them.
led.cash_at(month)             # cash in hand at that month from everything recorded so far (< 0 = run out)
led.runway(spend, start=0, end=None)
                               # with `spend` more leaving each month from `start`, the month the cash runs
                               # out — or None. Ask BEFORE recording that spending, then act on it:
                               #   out = led.runway(burn, 0, 18)
                               #   stop = 18 if out is None else max(0, out - 1)
                               #   led.monthly(-burn, 0, stop)
Money runs out in real life: a path that lives off savings must say what happens then (stop and take a
job, borrow with led.loan(..., cash=True), cut costs). A bridge loan must put cash into the ledger and leave
enough to cover the shortfall and scheduled payments. A loan paid directly to a seller cannot fund living costs.
For spending, original savings used, or new borrowing, return led.funding(kind, start, end) next to the
dimensions and declare the same funding kind in the metric answer. The system calculates it from the money
ledger after path() finishes. Use the actual end of the activity, earlier if the path stops. For example:
    return {"money": led, "used": led.funding("savings_used", 0, stop)}
Kinds: "spending" for cash payments (excluding investment transfers), "savings_used" for original principal
put toward those payments, "new_borrowing" for new nominal principal. Explicitly record the initial balance
with led.savings before returning savings_used. Other requested numbers such as salary forgone can be
numeric path metrics. Leave a metric out on a path where it does not apply.
Return the ledger itself for a money dimension. Score dimensions: return the typical 0-10
level on this path in this life (the engine adds person-to-person variation and clips 0-10).
Allowed: if / for over range() / arithmetic / min max abs round log exp sqrt. No imports, no other functions,
no while loops.
"""


def fx_links(params: Dict[str, Dict[str, Any]], base: str,
             only: Optional[set] = None) -> Tuple[Dict[str, str], List[str]]:
    """Money params stated in another currency → the fx param that converts
    them into the ledger's currency (`base`). `only` = the params that take
    part (used by the code, or the person's inputs). → (links, problems)."""
    rate = {}
    for pid, p in params.items():
        if p.get("kind") == "fx" and p.get("currency"):
            rate.setdefault(p["currency"], pid)
    links, problems = {}, []
    for pid, p in params.items():
        cur = p.get("currency")
        if p.get("kind") != "money" or not cur or cur == base or (only is not None and pid not in only):
            continue
        if cur in rate:
            links[pid] = rate[cur]
        else:
            problems.append(f"'{pid}' is in {cur}: declare an exchange-rate param {{\"id\": \"fx_{cur.lower()}\", "
                            f"\"kind\": \"fx\", \"currency\": \"{cur}\", \"value\": <{base} per 1 {cur}>, \"low\": .., \"high\": ..}}")
    for pid, p in params.items():
        if p.get("kind") == "fx" and not p.get("currency"):
            problems.append(f"exchange-rate param '{pid}' needs \"currency\" (the currency it converts from)")
    return links, problems
