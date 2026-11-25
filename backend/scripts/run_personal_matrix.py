"""Run the personal-decision acceptance matrix (personal_matrix.json) with the
v2 runner, a few cases at a time, and print one summary line per case.

    python backend/scripts/run_personal_matrix.py [--only 03_mba_zh,07_breakup_zh] [--parallel 4]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "backend" / "uploads" / "personal_cases" / "matrix"


SEARCH = False


def run(case):
    out = OUT / case["key"]
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, str(HERE / "run_personal_case_v2.py")] + ([] if SEARCH else ["--no-search"])
                       + ["--question", case["q"], "--out", str(out)],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=1200)
    (out / "run.log").write_text(p.stdout + "\n" + p.stderr, encoding="utf-8")
    return case["key"], p.returncode, p.stdout.strip().splitlines()[-1:] + p.stderr.strip().splitlines()[-2:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--search", action="store_true", help="web search, as in production")
    a = ap.parse_args()
    global SEARCH
    SEARCH = a.search
    cases = json.loads((HERE / "personal_matrix.json").read_text(encoding="utf-8"))
    if a.only:
        keep = set(a.only.split(","))
        cases = [c for c in cases if c["key"] in keep]
    with ThreadPoolExecutor(max_workers=a.parallel) as pool:
        for key, rc, tail in pool.map(run, cases):
            print(f"{key}: rc={rc} {' | '.join(tail)}", flush=True)


if __name__ == "__main__":
    main()
