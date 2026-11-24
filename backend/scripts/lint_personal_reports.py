"""Re-render every saved personal case with the CURRENT report code and check
what a reader would see (report_lint). No LLM, no network, a few seconds.

    python backend/scripts/lint_personal_reports.py              # all saved cases
    python backend/scripts/lint_personal_reports.py --verbose    # every issue, not just counts
    python backend/scripts/lint_personal_reports.py --saved      # lint the stored 05c_report.md as-is

Cases are the folders under backend/uploads/personal_cases that hold
00_decision_intake.json + 06_decision.json (the matrix runs write them).
Exit code 1 when any report has an issue, so it can gate a commit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import importlib.util

BACKEND = Path(__file__).resolve().parents[1]
# Standalone imports (like run_personal_case_v2): importing the `app` package
# pulls in Flask + the OpenAI client, which this check does not need.
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

import report_v2 as rv  # noqa: E402
import report_lint as rl  # noqa: E402

_spec = importlib.util.spec_from_file_location("data_adapter", BACKEND / "app" / "services" / "data_adapter.py")
_da = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_da)
RENDER = _da.md_body_to_html

CASES = BACKEND / "uploads" / "personal_cases"


def _load(d: Path, name: str):
    p = d / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def rebuild(d: Path):
    intake = _load(d, "00_decision_intake.json")
    world = _load(d, "00_self_world.json") or {}
    assm = _load(d, "02_decision_assumptions.json")
    agents = _load(d, "07_life_agents.json")
    res = _load(d, "06_decision.json")
    rep = rv.build_any_report(intake.get("summary") or "", intake, world, assm, agents, res,
                              complete_fn=None, use_llm=False)
    model = assm.get("model") if intake.get("template") == "generic" else None
    return rep["markdown"], model, intake.get("lang") or "en"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", "-v", action="store_true")
    ap.add_argument("--saved", action="store_true", help="lint the stored report instead of re-rendering")
    ap.add_argument("--root", default=str(CASES))
    a = ap.parse_args()
    dirs = sorted(p.parent for p in Path(a.root).rglob("00_decision_intake.json")
                  if (p.parent / "06_decision.json").exists())
    if not dirs:
        print(f"no saved cases under {a.root}")
        return 0
    bad = 0
    for d in dirs:
        name = d.relative_to(a.root).as_posix()
        try:
            if a.saved:
                md = (d / "05c_report.md").read_text(encoding="utf-8")
                intake = _load(d, "00_decision_intake.json")
                assm = _load(d, "02_decision_assumptions.json")
                model, lang = (assm or {}).get("model"), intake.get("lang") or "en"
            else:
                md, model, lang = rebuild(d)
        except Exception as e:  # noqa: BLE001 — a crash is the loudest issue of all
            bad += 1
            print(f"✗ {name}: CRASH {type(e).__name__}: {e}")
            continue
        issues = rl.lint_report(md, model, lang, renderer=RENDER)
        bad += bool(issues)
        print(f"{'✗' if issues else '✓'} {name}: {rl.summary(issues)}")
        if a.verbose:
            for i in issues:
                print(f"    [{i['code']}] {i['section']}: {i['msg']}")
    print(f"\n{len(dirs) - bad}/{len(dirs)} clean")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
