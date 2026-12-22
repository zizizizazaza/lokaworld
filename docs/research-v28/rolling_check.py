"""Offline routing and expanding-window two-step test on a saved, eligible V2 annual world."""
import argparse
import json
from pathlib import Path
import runpy
import statistics
import sys


def offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("No network in the offline check")


def run(loka, world):
    sys.addaudithook(offline)
    entry = loka / "backend/scripts/evaluate_v2.py"
    ns = runpy.run_path(str(entry))
    sys.argv = [str(entry)]
    if ns["main"]():
        raise RuntimeError("Routing regression")
    from app.services.v2_public_data import eligible_series
    from app.services.v2_statistics import fit_annual

    selected = eligible_series(json.loads(world.read_text(encoding="utf8")))
    if not selected:
        raise ValueError("Ineligible or stale series. Do not refresh during replay.")
    ind, row, _ = selected
    pts = row["points"]
    if any(b[0] != a[0] + 1 for a, b in zip(pts, pts[1:])):
        raise ValueError("Non-consecutive annual data")
    ahead = 2
    rows = []
    for n in range(11 + ahead, len(pts) - ahead + 1):
        train = [v for _, v in pts[:n]]
        year, actual = pts[n + ahead - 1]
        baseline = round(train[-1], 0 if ind.unit in ("people", "tonnes") else 2)
        pred = fit_annual(ind, train, ahead)
        if pred is None:
            print(year, "abstain")
            continue
        method, forecast, _, _ = pred
        errors = abs(forecast - actual), abs(baseline - actual)
        rows.append(errors)
        print(pts[n-1][0], year, method, *(round(x, 4) for x in (forecast, baseline, actual, *errors)))
    if rows:
        print("scored", len(rows), "strict wins", sum(x < y for x, y in rows),
              "MAE model vs persistence", *(round(statistics.mean(c), 4) for c in zip(*rows)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("world", type=Path)
    parser.add_argument("--loka", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    run(args.loka, args.world)
