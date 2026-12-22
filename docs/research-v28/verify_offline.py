"""Offline checks for the reviewed snapshots. No pip, services, remote calls or module imports from upstream."""
import argparse
import ast
import hashlib
import json
import math
import re
import textwrap
from pathlib import Path
from urllib.parse import quote

import pandas as pd


def reviewed(path, digest, names, **bindings):
    """Check whole-file digest before compiling only the inspected function bodies."""
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Snapshot differs from review: {path}")
    # This file also uses Python 3.14 syntax outside the inspected definitions.
    source = textwrap.dedent("\n".join(raw.decode().splitlines()[497:506])) if path.name == "polymarket.py" else raw
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.FunctionDef) and n.name in names]
    if sorted(names) != sorted(n.name for n in nodes):
        raise ValueError("Missing or duplicated function")
    for node in nodes:
        node.decorator_list = []
    import __future__
    code = compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec",
                   flags=__future__.annotations.compiler_flag)
    exec(code, bindings)
    return bindings


def check(condition, result):
    if not condition:
        raise AssertionError(result)
    print("PASS", result)


def run(root, loka):
    fb = root / "forecastbench/src"
    score = reviewed(fb / "leaderboard/main.py",
                     "7665b53f89cb9cc17ccc9d467c1c1166003833dfc723ac3954fe934bb0124b71",
                     ["brier_score", "brier_skill_score"],
                     BASELINE_ORG_NAIVE_MODEL={"organization": "demo", "model": "naive"})
    df = pd.DataFrame({"question_pk": ["a", "b"] * 2, "forecast": [.8, .3, .5, .5],
                       "resolved_to": [1, 0] * 2, "organization": ["demo"] * 4,
                       "model": ["trial"] * 2 + ["naive"] * 2})
    scored = score["brier_skill_score"](score["brier_score"](df))
    trial = scored[scored.model == "trial"]
    check(math.isclose(trial.brier_score.mean(), .065) and
          math.isclose(trial.brier_skill_score.mean(), .185), "Brier 0.065; absolute gain 0.185")
    dupe = pd.concat([df, df.iloc[[2]].assign(forecast=.99)], ignore_index=True)
    gains = [score["brier_skill_score"](score["brier_score"](d)).query("model == 'trial' and question_pk == 'a'").brier_skill_score.iloc[0]
             for d in (dupe, dupe.iloc[::-1])]
    check(not math.isclose(*gains), "reproduced duplicate baseline row-order effect: %.4f vs %.4f" % tuple(gains))
    pm = reviewed(fb / "sources/polymarket.py",
                  "f895bcef8a7c860db89a671c608389c239100ee9914c0d5cf137c92c929bb891",
                  ["_is_market_binary", "_get_yes_index"], json=json)
    rev = {"outcomes": '["No","Yes"]', "outcomePrices": '["0.8","0.2"]'}
    check(pm["_is_market_binary"](rev) and pm["_get_yes_index"](rev) == 1, "ForecastBench reversed Yes index = 1")
    check(pm["_is_market_binary"]({"outcomes": '["No","Yes","Yes"]'}),
          "reproduced duplicate labels accepted by ForecastBench binary helper")
    data = [{"slug": "mock", "title": "Offline", "markets": [rev,
             {"outcomes": ["Yes", "No"], "outcomePrices": [1.2, -.2]}]}]
    loka_ns = reviewed(loka / "backend/app/services/url_extractor.py",
                       "fbacf4b74872766b3473fc21269af2df9f22b24c75b4e1c7e4de924779f6aa5c",
                       ["_collapse_ws", "_parse_json_list", "_format_money", "_extract_polymarket"],
                       json=json, quote=quote, re=re, MAX_TEXT_CHARS=15000,
                       _safe_fetch=lambda *args, **kw: ("", json.dumps(data).encode(), "application/json"),
                       _decode_bytes=lambda raw, typ: raw.decode())
    text = loka_ns["_extract_polymarket"]("mock", "mock")["text"]
    check("No: 80.0%, Yes: 20.0%" in text, "Loka reversed prices aligned")
    check("Yes: 120.0%, No: -20.0%" in text, "reproduced Loka out-of-range display")
    # Counterexample, not a run of Ergo or Loka's Monte Carlo solver.
    patterns = [[(0, 0), (1, 1)], [(0, 0), (0, 1), (1, 0), (1, 1)], [(0, 1), (1, 0)]]
    check(all(sum(column) * 2 == len(path) for path in patterns for column in zip(*path)) and
          [path.count((0, 0)) / len(path) for path in patterns] == [.5, .25, 0],
          "same 50% marginal rates; joint failure 50%, 25%, 0%")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("source_dir", type=Path, help="parent of forecastbench checkout")
    cli.add_argument("--loka", type=Path, default=Path(__file__).resolve().parents[2])
    args = cli.parse_args()
    run(args.source_dir, args.loka)
