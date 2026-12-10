"""Unit & integration tests for Batch B Economic credibility upgrades:

1. P1-2: Anti-Echo-Chamber role pool balancing in `world_builder.py` (30%-40%
   external ecosystem nodes) and `population_from_world.py` (30%-40% seat share).
2. P1-2: Dedicated `Ecosystem Winners & Losers` matrix chapter directive in
   `report_agent.py`.
3. P2: `Executive Timeline Summary` (3-4 plain-language causal milestones +
   Top 5 high-conflict verbatim agent quotes + 1-click copy text) in
   `executive_timeline.py` and wired through `data_adapter.py`.
"""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
SERVICES_DIR = BACKEND_DIR / "app" / "services"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

if "app" not in sys.modules:
    _app_pkg = types.ModuleType("app")
    _app_pkg.__path__ = [str(BACKEND_DIR / "app")]
    sys.modules["app"] = _app_pkg
if "app.services" not in sys.modules:
    _svc_pkg = types.ModuleType("app.services")
    _svc_pkg.__path__ = [str(SERVICES_DIR)]
    sys.modules["app.services"] = _svc_pkg


def _load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, str(file_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


world_builder = _load_module("world_builder_b", SERVICES_DIR / "world_builder.py")
population_from_world = _load_module("population_from_world_b", SERVICES_DIR / "population_from_world.py")
world_state_machine = _load_module("world_state_machine_b", SERVICES_DIR / "world_state_machine.py")
economic_ledger = _load_module("economic_ledger_b", SERVICES_DIR / "economic_ledger.py")
executive_timeline = _load_module("executive_timeline_b", SERVICES_DIR / "executive_timeline.py")

from app.services import data_adapter  # noqa: E402


# ─────────────────────────────────── 1. P1-2 Anti-Echo-Chamber Balancing ──

class TestAntiEchoChamberBalancing:
    def test_world_builder_rebalances_big_tech_internal_echo_chamber(self):
        topic = "If big tech stops hiring junior engineers because of AI, what happens in 5 years?"
        echo_world = {
            "topic": topic,
            "summary": "Big tech internal hiring debate",
            "domains": ["Software Engineering", "AI"],
            "countries": ["United States"],
            "nodes": [
                {"id": "cfo", "name": "Big Tech CFO Office", "kind": "institution", "category": "financial", "authority": 5, "influence": 5, "role": "payroll budget"},
                {"id": "cto", "name": "Big Tech CTO Office", "kind": "institution", "category": "market", "authority": 5, "influence": 5, "role": "engineering strategy"},
                {"id": "vp_eng", "name": "VP of Engineering Council", "kind": "institution", "category": "market", "authority": 4, "influence": 4, "role": "delivery targets"},
                {"id": "hr", "name": "Corporate HR & Comp", "kind": "institution", "category": "market", "authority": 3, "influence": 3, "role": "hiring policy"},
                {"id": "sre", "name": "Internal SRE & Infra", "kind": "institution", "category": "market", "authority": 3, "influence": 4, "role": "reliability"},
                {"id": "legal", "name": "Corporate Legal & Compliance", "kind": "institution", "category": "government", "authority": 3, "influence": 3, "role": "risk"},
            ],
            "edges": [
                {"from": "cfo", "to": "vp_eng", "mechanism": "headcount cap", "strength": 5},
            ],
        }
        balanced = world_builder.ensure_ecosystem_balance(echo_world, topic)
        eb = balanced["ecosystem_balance"]
        assert eb["rebalanced"] is True
        assert eb["external_node_share"] >= 0.30
        assert eb["external_count"] >= 3
        ext_names = " ".join(eb["external_nodes"]).lower()
        assert "startup" in ext_names
        assert "displaced" in ext_names or "graduate" in ext_names or "junior" in ext_names
        # Ensure causal edges link injected external nodes to core
        assert len(balanced["edges"]) > 1

    def test_population_allocator_guarantees_external_seat_share(self):
        nodes = [
            {"id": "inc1", "name": "Big Tech CFO", "kind": "institution", "category": "financial", "authority": 5, "influence": 5, "ecosystem_tier": "incumbent"},
            {"id": "inc2", "name": "Big Tech CTO", "kind": "institution", "category": "market", "authority": 5, "influence": 5, "ecosystem_tier": "incumbent"},
            {"id": "inc3", "name": "Big Tech VP Eng", "kind": "group", "category": "market", "authority": 4, "influence": 4, "ecosystem_tier": "incumbent"},
            {"id": "inc4", "name": "Big Tech HR", "kind": "group", "category": "market", "authority": 3, "influence": 3, "ecosystem_tier": "incumbent"},
            {"id": "inc5", "name": "Big Tech SRE", "kind": "group", "category": "market", "authority": 3, "influence": 4, "ecosystem_tier": "incumbent"},
            {"id": "ext1", "name": "AI-Native Startups", "kind": "institution", "category": "market", "authority": 2, "influence": 4, "ecosystem_tier": "external"},
            {"id": "ext2", "name": "Universities & Bootcamps", "kind": "institution", "category": "academic", "authority": 2, "influence": 3, "ecosystem_tier": "external"},
        ]
        alloc = population_from_world._allocate(nodes, target_count=100)
        total = sum(alloc.values())
        ext_seats = alloc["ext1"] + alloc["ext2"]
        assert ext_seats / total >= 0.33

        # Verify ecosystem_share_stats matches
        fake_agents = []
        for nid, cnt in alloc.items():
            for i in range(cnt):
                fake_agents.append({"node_id": nid, "name": f"{nid}_{i}"})
        stats = population_from_world.ecosystem_share_stats(fake_agents, {"nodes": nodes})
        assert stats["external_share"] >= 0.33
        assert stats["external_agents"] == ext_seats


# ──────────────────────────── 2. P1-2 Ecosystem Winners & Losers Matrix ──

class TestEcosystemWinnersLosersReport:
    def test_report_agent_mandates_winners_losers_matrix(self):
        src = (SERVICES_DIR / "report_agent.py").read_text(encoding="utf-8")
        assert "Ecosystem Winners & Losers" in src
        assert "Tier (Incumbent / External Ecosystem)" in src
        assert "至少 25%" in src or "≥25%" in src or "25%-35%" in src


# ──────────────────────────── 3. P2 Executive Timeline & Conflict Quotes ──

class TestExecutiveTimelineSummary:
    def _sample_actions(self):
        return [
            # System posts MUST be filtered out
            {"round": 1, "agent_id": 0, "agent_name": "System_State_Anchor", "action_type": "CREATE_POST",
             "action_args": {"content": "[CALIBRATED 2026 REAL-WORLD BASELINE] Boilerplate 65-85%."}},
            {"round": 2, "agent_id": 0, "agent_name": "System_State_Anchor", "action_type": "CREATE_POST",
             "action_args": {"content": "[REALIZED WORLD STATE — Year 2 (2027)] Senior load spiked +12."}},
            {"round": 4, "agent_id": 0, "agent_name": "Department of Labor·Deputy Assistant Secretary", "action_type": "CREATE_POST",
             "action_args": {"content": "[YEAR 4 (2029) — REALIZED WORLD STATE UPDATE AFTER YEAR 3 (2028)] It is now Year 4 (2029). The following state shifts have ALREADY OCCURRED based on prior decisions."}},
            # Real high-conflict stakeholder quotes
            {"round": 1, "agent_id": 1, "agent_name": "Big Tech CFO Office·Chief Financial Officer", "action_type": "CREATE_POST",
             "action_args": {"content": "Freezing entry-level hiring saves $239B in gross payroll over 5 years and boosts operating margin by 14% immediately."}},
            {"round": 2, "agent_id": 2, "agent_name": "Internal SRE·Principal Reliability Engineer", "action_type": "CREATE_COMMENT",
             "action_args": {"content": "I strongly disagree with the CFO's illusion: AI cannot replace incident triage, and our review bottleneck is already pushing outage risk up 28%!"}},
            {"round": 3, "agent_id": 3, "agent_name": "AI-Native Startups·Seed-Stage Startup CTO", "action_type": "CREATE_POST",
             "action_args": {"content": "Big Tech's shortsighted freeze is our biggest arbitrage opportunity — we are poaching hungry CS grads at 35% lower cost and shipping 2x faster."}},
            {"round": 4, "agent_id": 4, "agent_name": "Executive Tech Recruiter·Managing Partner", "action_type": "CREATE_COMMENT",
             "action_args": {"content": "However, reality is brutal: mid-level pipeline shortage has triggered a 42% poaching war for senior engineers, wiping out the gross savings!"}},
            {"round": 5, "agent_id": 5, "agent_name": "Displaced Entry-Level Engineers·Indie AI-App Builder", "action_type": "CREATE_POST",
             "action_args": {"content": "Locked out of Big Tech, thousands of junior builders are launching vertical SaaS micro-products — incumbents are bleeding niche revenue."}},
            # Duplicate agent should NOT appear twice in Top 5
            {"round": 5, "agent_id": 2, "agent_name": "Internal SRE·Principal Reliability Engineer", "action_type": "CREATE_POST",
             "action_args": {"content": "Another warning: burnout and turnover among staff engineers just crossed 30% this quarter — total false economy!"}},
        ]

    def test_executive_timeline_package_with_multi_year_world_state(self):
        req = "If big tech stops hiring junior engineers because of AI, what happens in 5 years?"
        ws = world_state_machine.init_world_state(req, time_horizon="5y", total_rounds=5, start_year=2026)
        actions = self._sample_actions()
        for r in range(1, 6):
            ws = world_state_machine.advance_world_state(ws, round_num=r, actions=actions)

        ledger = economic_ledger.evaluate_ledger({
            "inputs": [
                {"key": "gross", "label": "Gross Payroll Saved", "unit": "%", "low": 100, "mid": 100, "high": 100},
                {"key": "offsets", "label": "Hidden Cost Offsets", "unit": "%", "low": 70, "mid": 105, "high": 140},
            ],
            "formulas": [
                {"key": "net_savings", "label": "5-Year Net Payroll Savings", "expr": "gross - offsets", "unit": "%"},
            ],
        })

        pkg = executive_timeline.build_executive_timeline_package(
            world_state=ws,
            actions=actions,
            ledger=ledger,
            time_horizon="5y",
            requirement=req,
            title="Big Tech Junior Hiring Freeze: 5-Year Impact",
            lang="en",
        )
        assert pkg is not None
        assert len(pkg["milestones"]) == 4
        assert pkg["milestones"][0]["period"].startswith("Day 1")
        assert "Year 5 (2030)" in pkg["milestones"][-1]["period"]

        quotes = pkg["conflict_quotes"]
        assert len(quotes) == 5
        # System posts must never leak into quotes
        for q in quotes:
            assert not q["quote"].startswith("[CALIBRATED")
            assert not q["quote"].startswith("[REALIZED WORLD STATE")
            assert "System_State_Anchor" not in q["agent_name"]
        # Unique agent per quote
        assert len({q["agent_name"] for q in quotes}) == 5
        # 1-click copy text contains milestones & verbatim quotes
        assert "Big Tech Junior Hiring Freeze: 5-Year Impact" in pkg["copy_text"]
        assert "[Top 5 High-Conflict Verbatim Agent Quotes]" in pkg["copy_text"]
        assert "arbitrage opportunity" in pkg["copy_text"]

    def test_data_adapter_attaches_exec_card_for_economic_only(self):
        actions = self._sample_actions()
        econ_payload = data_adapter.build_report_payload(
            report_md="# Economic Report\n\n## 1. Executive Summary\n\nBody.",
            requirement="Big tech hiring freeze",
            actions=actions,
            time_horizon="5y",
        )
        assert "executive_summary_card" in econ_payload
        assert len(econ_payload["executive_summary_card"]["conflict_quotes"]) == 5

        personal_payload = data_adapter.build_report_payload(
            report_md="# 个人决策推演：测试\n\n## 1. 结论\n\nBody.",
            requirement="个人决策",
            actions=actions,
            time_horizon="1y",
        )
        assert "executive_summary_card" not in personal_payload
