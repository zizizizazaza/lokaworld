"""Unit & integration tests for Batch A Economic credibility upgrades:

1. P0-2: Multi-year horizon options (`3y`, `5y`, `10y`) across planner, API snapping,
   chart aggregator, and stepped multi-year World State Machine (`world_state_machine.py`).
2. P1-1: Pre-simulation real-world Baseline RAG & composite capability sub-dimension
   decomposition (`baseline_rag.py`).
3. P0-1: Deterministic Calculation Ledger (`economic_ledger.py`) with safe AST
   evaluation, exact corner-point interval propagation, consistency audit, and
   collapsible `#### How it's calculated` HTML rendering in `data_adapter.py`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
SERVICES_DIR = BACKEND_DIR / "app" / "services"


def _load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, str(file_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

horizon_utils = _load_module("horizon_utils", SERVICES_DIR / "horizon_utils.py")
baseline_rag = _load_module("baseline_rag", SERVICES_DIR / "baseline_rag.py")
world_state_machine = _load_module("world_state_machine", SERVICES_DIR / "world_state_machine.py")
economic_ledger = _load_module("economic_ledger", SERVICES_DIR / "economic_ledger.py")

# Load chart_aggregator & data_adapter via package stub to avoid heavy Flask/Zep init
import types as _types
if "app" not in sys.modules:
    _app_pkg = _types.ModuleType("app")
    _app_pkg.__path__ = [str(BACKEND_DIR / "app")]
    sys.modules["app"] = _app_pkg
if "app.services" not in sys.modules:
    _svc_pkg = _types.ModuleType("app.services")
    _svc_pkg.__path__ = [str(SERVICES_DIR)]
    sys.modules["app.services"] = _svc_pkg

from app.services import chart_aggregator  # noqa: E402
from app.services import data_adapter  # noqa: E402


# ─────────────────────────────────────────── 1. P0-2 Multi-Year Horizons ──

class TestMultiYearHorizons:
    def test_chart_aggregator_horizon_units(self):
        assert chart_aggregator._horizon_to_unit("3y") == ("Year", 3)
        assert chart_aggregator._horizon_to_unit("5y") == ("Year", 5)
        assert chart_aggregator._horizon_to_unit("10y") == ("Year", 10)
        assert chart_aggregator._horizon_to_unit("20y") == ("Year", 20)
        assert chart_aggregator._horizon_to_unit("18m") == ("Month", 18)
        assert chart_aggregator._horizon_to_unit("3d") == ("Day", 3)
        assert chart_aggregator._horizon_to_unit("4w") == ("Week", 4)
        assert chart_aggregator._horizon_to_unit("52w") == ("Month", 12)

    def test_dynamic_horizon_parsing_and_bounds(self):
        assert horizon_utils.normalize_horizon("7y", strict=True) == "7y"
        assert horizon_utils.normalize_horizon("20 years", strict=True) == "20y"
        assert horizon_utils.normalize_horizon("18 months", strict=True) == "18m"
        assert horizon_utils.normalize_horizon("3 days", strict=True) == "3d"
        assert horizon_utils.normalize_horizon("999y", strict=True) is None
        assert horizon_utils.normalize_horizon("invalid", strict=True) is None

        assert horizon_utils.horizon_from_weeks(104) == "2y"
        assert horizon_utils.horizon_from_weeks(260) == "5y"
        assert horizon_utils.horizon_from_weeks(364) == "7y"
        assert horizon_utils.horizon_from_weeks(1040) == "20y"
        assert horizon_utils.horizon_from_weeks(78) == "18m"
        assert horizon_utils.horizon_from_weeks(52) == "52w"

        # World state machine dynamically maps 20-year horizon across 5 rounds
        sched20 = world_state_machine.build_round_schedule("20y", 5, start_year=2026)
        assert len(sched20) == 5
        assert "Year 1 (2026" in sched20[0]["period_label"]
        assert "Year 20 (2045" in sched20[-1]["period_label"]

    def test_studio_js_exposes_multi_year_horizons(self):
        studio_src = (ROOT / "src" / "screens" / "studio.js").read_text(encoding="utf-8")
        assert "['3y'" in studio_src
        assert "['5y'" in studio_src
        assert "['10y'" in studio_src
        assert "CUSTOM_HORIZON_RE" in studio_src
        assert "__custom__" in studio_src

    def test_workflow_api_accepts_dynamic_horizons(self):
        wf_src = (BACKEND_DIR / "app" / "api" / "workflow.py").read_text(encoding="utf-8")
        assert "normalize_horizon" in wf_src
        assert "horizon_from_weeks" in wf_src
        wf_model_src = (BACKEND_DIR / "app" / "models" / "workflow.py").read_text(encoding="utf-8")
        assert r'pattern=r"^\d+[dwmy]$"' in wf_model_src
        assert "(1|2|4|12|52)w" not in wf_model_src

    def test_workflow_planner_labels_multi_year(self):
        wp_src = (SERVICES_DIR / "workflow_planner.py").read_text(encoding="utf-8")
        assert '"3y":' in wp_src
        assert '"5y":' in wp_src
        assert '"10y":' in wp_src


# ─────────────────────────────────────────── 2. P1-1 Pre-Sim Baseline RAG ──

class TestBaselineRag:
    def test_ai_engineering_subdimension_decomposition_without_llm(self):
        req = "If big tech stops hiring junior engineers because of AI, what happens in 5 years?"
        fake_hits = [
            {
                "title": "Stack Overflow Developer Survey 2025",
                "url": "https://survey.stackoverflow.co/2025/",
                "snippet": "76% of developers use or plan to use AI coding tools; boilerplate generation sees largest gain while complex debugging lags.",
            }
        ]
        res = baseline_rag.build_pre_sim_baseline(
            req,
            countries=["United States"],
            time_horizon="5y",
            current_year=2026,
            search_fn=lambda q, n=4: fake_hits,
            llm_fn=lambda s, u: "",
        )
        assert res["as_of_year"] == 2026
        assert len(res["anchors"]) >= 1
        assert len(res["capability_decompositions"]) >= 1
        decomp = res["capability_decompositions"][0]
        sub_names = " ".join(s["name"].lower() for s in decomp["sub_dimensions"])
        assert "boilerplate" in sub_names
        assert "review" in sub_names
        assert "incident" in sub_names or "outage" in sub_names

        premise = baseline_rag.render_agent_premise(res)
        assert "REAL-WORLD BASELINE" in premise
        assert "Do NOT lump" in premise

        report_md = baseline_rag.render_report_baseline_md(res, lang="en")
        assert "Baseline Assumptions" in report_md
        assert "Sub-Dimension" in report_md or "sub-task" in report_md.lower() or "Boilerplate" in report_md

    def test_llm_synthesized_anchors_preserved(self):
        fake_llm_payload = json.dumps({
            "anchors": [
                {
                    "metric": "Big Tech entry-level SWE share of hiring",
                    "value": "12%–18%",
                    "year": 2025,
                    "source": "SignalFire Talent Report",
                    "scope": "United States",
                    "verified": True,
                }
            ],
            "capability_decompositions": [
                {
                    "composite_metric": "AI software engineering automation",
                    "sub_dimensions": [
                        {"name": "Boilerplate CRUD", "baseline_range": "65%–85%", "note": "High automation"},
                        {"name": "System design & triage", "baseline_range": "10%–25%", "note": "Human-led"},
                    ],
                }
            ],
            "shared_premise_brief": "As of 2026, entry-level SWE hiring is already compressed; agents must separate boilerplate automation from system reliability.",
        })
        res = baseline_rag.build_pre_sim_baseline(
            "Big tech junior hiring freeze 5 years",
            countries=["United States"],
            time_horizon="5y",
            current_year=2026,
            search_fn=lambda q, n=4: [{"title": "SignalFire", "url": "https://ex.com", "snippet": "12%-18%"}],
            llm_fn=lambda s, u: fake_llm_payload,
        )
        assert res["anchors"][0]["verified"] is True
        assert res["anchors"][0]["value"] == "12%–18%"
        assert "boilerplate" in res["shared_premise_brief"].lower()


# ─────────────────────────────────────────── 3. P0-2 Stepped World State ──

class TestWorldStateMachine:
    def test_five_year_round_schedule_and_snowball_evolution(self):
        req = "If big tech stops hiring junior engineers because of AI, what happens in 5 years?"
        ws = world_state_machine.init_world_state(
            req,
            time_horizon="5y",
            total_rounds=5,
            start_year=2026,
        )
        assert ws["is_multi_year"] is True
        assert len(ws["schedule"]) == 5
        assert ws["schedule"][0]["period_label"] == "Year 1 (2026)"
        assert ws["schedule"][4]["period_label"] == "Year 5 (2030)"

        # Verify domain-specific talent pipeline variables exist
        var_ids = [v["id"] for v in ws["variables"]]
        assert "junior_headcount_index" in var_ids
        assert "senior_workload_index" in var_ids
        assert "codebase_defect_index" in var_ids

        # Simulate 4 rounds of hiring freeze + AI push + senior overload discourse
        mock_actions = [
            {"agent_name": "VP Engineering", "action_type": "CREATE_POST",
             "action_args": {"content": "We are maintaining the hiring freeze on junior roles and replacing with AI agents for cost cut."}},
            {"agent_name": "Staff Engineer", "action_type": "CREATE_COMMENT",
             "action_args": {"content": "Code review queue is exploding — senior burnout and production incident outage risk are surging."}},
            {"agent_name": "Recruiter", "action_type": "CREATE_POST",
             "action_args": {"content": "External poaching of senior engineers is spiking wage inflation and retention bonuses."}},
        ]
        for r in range(1, 6):
            ws = world_state_machine.advance_world_state(ws, round_num=r, actions=mock_actions)
            if r < 5:
                brief = world_state_machine.format_round_state_brief(ws, r + 1)
                assert f"Year {r + 1}" in brief
                assert "WORLD STATE" in brief

        by_id = {v["id"]: v for v in ws["variables"]}
        # Hiring freeze drives junior_headcount_index down
        assert by_id["junior_headcount_index"]["current_value"] < 100.0
        # Snowball coupling drives senior_workload_index and codebase_defect_index UP
        assert by_id["senior_workload_index"]["current_value"] > 100.0
        assert by_id["codebase_defect_index"]["current_value"] > 100.0
        # Each variable's history has initial (round 0) + 5 evolved rounds
        assert len(by_id["junior_headcount_index"]["history"]) == 6

        md = world_state_machine.render_world_state_md(ws, lang="en")
        assert "World State" in md
        assert "Year 1 (2026)" in md
        assert "Year 5 (2030)" in md

    def test_universal_polarity_aware_heuristic_on_non_preset_tax_shock(self):
        """Regression test for the multi-case finding: on Japan consumption tax,
        strain/cost words MUST push tax/price UP while pushing household consumption
        and small retailer margin DOWN (never pushing everything upward)."""
        ws = world_state_machine.init_world_state(
            "If Japan raises consumption tax from 10% to 13% over 3 years",
            key_variables=[
                "consumption tax rate",
                "household consumption expenditure",
                "small retailer operating margin",
            ],
            time_horizon="3y",
            total_rounds=3,
            start_year=2026,
        )
        tax_actions = [
            {"agent_name": "SME Grocer", "action_type": "CREATE_POST",
             "action_args": {"content": "The 13% consumption tax hike puts massive cost pressure and repricing strain on small retailer operating margin, compressing profits."}},
            {"agent_name": "Household", "action_type": "CREATE_POST",
             "action_args": {"content": "Regressive tax burden and price inflation force low-income families to cut household consumption expenditure."}},
        ]
        ws = world_state_machine.advance_world_state(ws, round_num=1, actions=tax_actions, use_llm=False)
        by_name = {v["name"]: v["current_value"] for v in ws["variables"]}
        assert by_name["consumption tax rate"] > 100.0
        assert by_name["household consumption expenditure"] < 100.0
        assert by_name["small retailer operating margin"] < 100.0

    def test_universal_semantic_delta_evaluation_and_clamping(self):
        ws = world_state_machine.init_world_state(
            "45% US tariff on imported EVs and battery cells over 10 years",
            key_variables=["battery cell cost per kWh", "imported EV volume"],
            time_horizon="10y",
            total_rounds=5,
            start_year=2026,
        )
        ids = {v["name"]: v["id"] for v in ws["variables"]}
        fake_sem_json = json.dumps({
            "deltas": [
                {"id": ids["battery cell cost per kWh"], "delta": 45.0, "driver": "45% duty spikes imported cell costs"},
                {"id": ids["imported EV volume"], "delta": -14.5, "driver": "45% tariff sharply cuts import volume"},
            ]
        })
        actions = [
            {"agent_name": "Auto OEM", "action_type": "CREATE_POST",
             "action_args": {"content": "A 45% tariff spikes battery cell costs and slashes imported EV volume."}},
        ]
        ws = world_state_machine.advance_world_state(
            ws, round_num=1, actions=actions, llm_fn=lambda s, u: fake_sem_json
        )
        by_name = {v["name"]: v for v in ws["variables"]}
        # +45.0 must be clamped to +18.0 max per-round multi-year step!
        assert by_name["battery cell cost per kWh"]["current_value"] == pytest.approx(118.0)
        assert by_name["imported EV volume"]["current_value"] == pytest.approx(85.5)
        assert by_name["imported EV volume"]["history"][-1]["method"] == "semantic"


# ─────────────────────────────────────────── 4. P0-1 Calculation Ledger ──

class TestEconomicLedger:
    def test_safe_eval_rejects_unsafe_code(self):
        assert economic_ledger.safe_eval_expr("100 * (1 - 0.7)", {}) == pytest.approx(30.0)
        assert economic_ledger.safe_eval_expr("max(a, b) - min(a, b)", {"a": 10, "b": 4}) == pytest.approx(6.0)
        with pytest.raises(ValueError):
            economic_ledger.safe_eval_expr("__import__('os').system('echo hacked')", {})
        with pytest.raises(ValueError):
            economic_ledger.safe_eval_expr("(lambda x: x)(1)", {})

    def test_prd_case12_interval_propagation_fixes_arithmetic_contradiction(self):
        """Reproduces the exact PRD Case 12 bug:
        If gross savings = 100% and hidden offsets = 70%–140% (10%–25% AI compute +
        25%–50% senior wage inflation + 15%–30% incident debt + 20%–35% poaching),
        net savings MUST span -40% to +30% (cannot claim positive +35% net!).
        """
        spec = {
            "title": "5-Year Big Tech Junior Hiring Freeze Net Payroll Ledger",
            "inputs": [
                {"key": "gross_junior_payroll_saved", "label": "Gross Junior Payroll Saved", "unit": "%",
                 "low": 100, "mid": 100, "high": 100, "source_round": "Baseline", "source": "Policy premise"},
                {"key": "ai_compute_offset", "label": "AI Token & Infra Cost Offset", "unit": "%",
                 "low": 10, "mid": 17.5, "high": 25, "source_round": "Round 1–5", "source": "Infra team"},
                {"key": "senior_wage_inflation", "label": "Senior Wage Inflation Offset", "unit": "%",
                 "low": 25, "mid": 37.5, "high": 50, "source_round": "Round 3–5", "source": "HR & Recruiting"},
                {"key": "incident_rework_cost", "label": "Defect & Incident Rework Cost", "unit": "%",
                 "low": 15, "mid": 22.5, "high": 30, "source_round": "Round 2–5", "source": "SRE & Eng"},
                {"key": "external_poaching_premium", "label": "External Mid/Senior Poaching Premium", "unit": "%",
                 "low": 20, "mid": 27.5, "high": 35, "source_round": "Round 4–5", "source": "Talent Market"},
            ],
            "formulas": [
                {
                    "key": "total_hidden_offsets",
                    "label": "Total Hidden Cost Offsets (% of Gross Savings)",
                    "expr": "ai_compute_offset + senior_wage_inflation + incident_rework_cost + external_poaching_premium",
                    "unit": "%",
                },
                {
                    "key": "net_payroll_savings",
                    "label": "5-Year Net Payroll Savings (% of Gross Savings)",
                    "expr": "gross_junior_payroll_saved - total_hidden_offsets",
                    "unit": "%",
                },
            ],
        }
        ledger = economic_ledger.evaluate_ledger(spec)
        assert economic_ledger.audit_ledger_consistency(ledger) is True

        by_key = {c["key"]: c for c in ledger["computed"]}
        offsets = by_key["total_hidden_offsets"]
        assert offsets["low"] == pytest.approx(70.0)
        assert offsets["mid"] == pytest.approx(105.0)
        assert offsets["high"] == pytest.approx(140.0)

        net = by_key["net_payroll_savings"]
        # True interval propagation: 100 - [70, 140] = [-40, +30], mid = -5
        assert net["low"] == pytest.approx(-40.0)
        assert net["mid"] == pytest.approx(-5.0)
        assert net["high"] == pytest.approx(30.0)

        prompt_txt = economic_ledger.render_ledger_for_prompt(ledger)
        assert "DETERMINISTIC CALCULATION LEDGER" in prompt_txt
        assert "net_payroll_savings" in prompt_txt

        how_md = economic_ledger.render_how_its_calculated_md(ledger, lang="en")
        assert how_md.startswith("#### How it's calculated")
        assert "gross_junior_payroll_saved - total_hidden_offsets" in how_md

    def test_data_adapter_collapses_how_its_calculated_in_economic_report(self):
        ledger = economic_ledger.evaluate_ledger({
            "inputs": [
                {"key": "a", "label": "Gross Savings", "unit": "%", "low": 100, "mid": 100, "high": 100},
                {"key": "b", "label": "Hidden Offsets", "unit": "%", "low": 70, "mid": 105, "high": 140},
            ],
            "formulas": [
                {"key": "net", "label": "Net Savings", "expr": "a - b", "unit": "%"},
            ],
        })
        calc_md = economic_ledger.render_how_its_calculated_md(ledger, lang="en")
        sample_report = (
            "# Economic Report: Big Tech Hiring Freeze\n\n"
            "## 1. Executive Summary\n\nHeadline findings.\n\n"
            "## 2. Baseline Assumptions, State Evolution & Calculation Ledger\n\n"
            "### Baseline Assumptions\n\nTable here.\n\n"
            + calc_md
        )
        sections = data_adapter.md_to_sections(sample_report)
        assert len(sections) == 2
        cred_html = sections[1]["body"]
        assert '<details class="report-calculation">' in cred_html
        assert "<summary>How it&#x27;s calculated (Deterministic Calculation Ledger)</summary>" in cred_html
        assert "a - b" in cred_html
