"""Run after npm run build. Requires the backend's Playwright dependency and Chromium."""

import json
import mimetypes
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
ORIGIN = "http://loka-fixture.test"
sys.path.insert(0, str(ROOT / "backend/app/services/personal"))
import pipeline_v2 as pipeline


def engine_fixture(question, kind, submode=None):
    card = pipeline.resolve_intake(question, card=None, complete_fn=None)
    assert card["template"] == kind
    if submode:
        assert card["sandbox"]["submode"] == submode
    if kind == "experiment":
        card["experiment"].update(n_subjects=1000, n_evaluators=100, apps_per_subject=10)
    info = pipeline.build_inputs(question, card, world={})
    # Deterministic fallback records exercise the real schema without calling a model.
    agents = pipeline.run_agent_layer(question, card, {}, info, complete_fn=lambda *_: "")
    results = pipeline.run_any_engine(card, info, eval_rec=agents)
    return {"intake": card, "assumptions": info, "agents": agents, "results": results}


def life_fixture(template):
    agents = {
        "config": {"rounds": 2},
        "roster": [{"id": "owner", "name": "Owner", "type": "Person", "department": "Family"}],
        "storylines": [{"key": "a", "label": "Main path"}],
        "actions": [
            {"round_num": 1, "action_type": "CREATE_POST", "agent_name": "Owner",
             "action_args": {"content": "Saved decision discussion"}, "timestamp": "r01-s0-00001"},
            {"round_num": 1, "action_type": "CREATE_COMMENT", "agent_name": "Advisor",
             "action_args": {"content": "Saved reply", "post_author_name": "Owner"}, "timestamp": "r01-s0-00002"},
        ],
        "stats": {"calls": 2, "failed": 0},
    }
    options = [{"id": "o1", "label": "Start a business"}, {"id": "o2", "label": "Take the job"}]
    results = {"template": template, "options": options, "best": "o1", "sims": 723}
    if template == "repeat_attempt":
        results = {"template": template, "headline": {"p_success_mc": 0.2, "ev_try": 10, "ev_job": 20, "sims": 723}}
    return {"intake": {"template": template, "options": options}, "agents": agents, "results": results}


def timeline_result(r):
    template = r["template"]
    fields = {
        "survey": ("overall", "optimal_price", "segments"),
        "experiment": ("totals",),
        "sandbox": ("submode", "kpis"),
        "generic": ("options", "best", "sims", "fixed_cash_schedule"),
        "repeat_attempt": (),
    }[template]
    data = {key: r[key] for key in fields if key in r}
    if template == "repeat_attempt":
        data["p_success"] = r["headline"]["p_success_mc"]
    return {"template": template, **data}


def attach_fixture(page, decision, authenticated, live=False):
    finished = {"value": not live}
    pid = "proj_studio_regression"
    run_id = "studio_regression"
    bundle = {
        "project_id": pid, "config": {"sim_kind": "personal"}, "requirement": "Fixture scenario",
        "decision": decision, "report_markdown": "# Fixture results\n\n## 1. Verdict\n\nSaved simulation output.",
    }
    saved_agents = decision["agents"]
    events = [
        ("personal_profile", decision["intake"]),
        ("assumptions_ready", {"template": decision["intake"]["template"]}),
        ("round_progress", {"round": 1, "total": saved_agents["stats"]["calls"]}),
        ("agents_done", {"agents": len(saved_agents["roster"]), "calls": saved_agents["stats"]["calls"],
                         "rounds": saved_agents.get("config", {}).get("rounds"),
                         "storylines": len(saved_agents.get("storylines", []))}),
        ("decision_ready", timeline_result(decision["results"])),
        ("report_ready", {"title": "Fixture results"}),
    ]

    def route(request):
        url = urlsplit(request.request.url)
        if url.hostname != "loka-fixture.test":
            return request.abort()
        if url.path.startswith("/api/"):
            if url.path == f"/api/project/{pid}/data" and finished["value"]:
                data = bundle
            elif url.path == "/api/dashboard":
                data = {"active": [] if finished["value"] else [{"run_id": run_id, "scenario": bundle["requirement"]}]}
            elif url.path.endswith("/status") and run_id in url.path:
                data = {"status": "completed" if finished["value"] else "running", "project_id": pid}
            elif url.path.endswith("/timeline"):
                cursor = int(parse_qs(url.query).get("cursor", ["0"])[0])
                data = {"events": [{"id": i, "type": kind, "data": d}
                                   for i, (kind, d) in enumerate(events, 1) if i > cursor], "cursor": len(events)}
            elif url.path.endswith(("/chat", "/list")):
                data = []
            else:
                data = {}
            return request.fulfill(json={"success": True, "data": data})
        path = DIST / (url.path.lstrip("/") or "index.html")
        if not path.is_file():
            return request.fulfill(status=404)
        content_type = "text/javascript" if path.suffix == ".js" else mimetypes.guess_type(path)[0]
        return request.fulfill(path=path, content_type=content_type)

    if authenticated:
        auth = json.dumps({"token": "fixture-only", "user": {"id": "fixture", "display_name": "Fixture Owner"}})
        page.add_init_script(f"localStorage.setItem('loka:auth:v1', {json.dumps(auth)});")
    page.route("**/*", route)
    query = "" if authenticated else "?share=fixture-only"
    fragment = "#studio" if live else f"#studio?project={pid}"
    page.goto(ORIGIN + "/" + query + fragment, wait_until="domcontentloaded")
    if live:
        expect(page.get_by_text("Writing the report…", exact=False)).to_be_visible(timeout=15000)
        finished["value"] = True
    expect(page.get_by_text("Run complete", exact=True)).to_be_visible(timeout=15000)


def check_panels(page, decision, count_label, activity_count):
    template = decision["intake"]["template"]
    record = decision["agents"]
    expect(page.locator(".st-rcard-sub")).to_contain_text(count_label)
    expect(page.locator(".st-personal-completion")).to_contain_text(count_label)
    expect(page.locator(".st-rcard-sub")).not_to_contain_text("10,000 simulated lives")
    expect(page.locator(".st-msg--setup")).to_have_count(0)
    page.get_by_role("tab", name="Agents", exact=True).click()
    expected_profiles = len(record.get("decisions", record.get("responses", record["roster"])))
    expect(page.locator(".st-agents--pop .st-agent")).to_have_count(expected_profiles)
    if template == "experiment":
        expect(page.locator(".st-work .st-mstats")).to_contain_text("100screenings")
        expect(page.locator(".st-work .st-mstats")).not_to_contain_text("rounds")
        page.locator(".st-agents--pop .st-agent").first.click()
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("Assigned applications")
        picked_id = record["decisions"][0]["stage1"][0]
        samples = decision.get("assumptions", {}).get("plan", {}).get("subjects", [])
        expected = next((sample["name"] for sample in samples if sample["id"] == picked_id), f"#{picked_id}")
        expect(dialog).to_contain_text(expected)
        page.keyboard.press("Escape")
    page.get_by_role("tab", name="Discussion", exact=True).click()
    expect(page.locator(".st-dth")).to_have_count(activity_count)
    if template == "sandbox":
        expect(page.locator(".st-tsep")).to_have_count(6)
        field = {"game": "Cumulative profit", "market": "Clearing price", "network": "Sentiment"}[decision["results"]["submode"]]
        expect(page.locator(".st-dths")).to_contain_text(field)
    if template in ("survey", "experiment", "sandbox"):
        expect(page.locator(".st-dths .st-tw")).to_have_count(0)
        page.get_by_role("tab", name="Run", exact=True).click()
        expect(page.locator(".st-pr")).not_to_contain_text("Parallel lives")
        expect(page.locator(".st-pr")).not_to_contain_text("storylines")
    elif activity_count:
        expect(page.locator(".st-dth")).to_contain_text("Saved decision discussion")
        expect(page.locator(".st-cmsg")).to_contain_text("Saved reply")
    else:
        expect(page.get_by_role("heading", name="No discussion records")).to_be_visible()


def main():
    if not (DIST / "index.html").is_file():
        raise SystemExit("Build the frontend with npm run build first.")
    cases = [
        (life_fixture("generic"), "723 simulated lives", 1),
        (life_fixture("repeat_attempt"), "723 simulated lives", 1),
        (engine_fixture("Run a market research survey of 150 synthetic respondents for a meeting assistant.",
                        "survey"), "150 synthetic respondents", 150),
        (engine_fixture("Simulate a price war between two delivery platforms over 6 rounds.",
                        "sandbox", "game"), "6 interactive rounds", 12),
        (engine_fixture("Simulate an auction matching 100 cars with 300 riders over 6 rounds.",
                        "sandbox", "market"), "6 interactive rounds", 6),
        (engine_fixture("Simulate how a PR crisis spreads through a social network of 1000 nodes over 6 days.",
                        "sandbox", "network"), "6 interactive rounds", 6),
        (engine_fixture("A controlled factorial 2x2 blind audit of candidate resumes with 100 evaluators.",
                        "experiment"), "100 screenings", 100),
    ]
    # Some older projects contain the screening decisions but no full sample plan.
    saved_experiment, label, records = cases[-1]
    older_experiment = {key: value for key, value in saved_experiment.items() if key != "assumptions"}
    cases.append((older_experiment, label, records))
    missing = life_fixture("generic")
    missing["results"].pop("sims")
    missing["agents"]["actions"] = []
    cases.append((missing, "Personal decision", 0))
    fixed = life_fixture("generic")
    fixed["results"]["fixed_cash_schedule"] = True
    cases.append((fixed, "Cash flow calculation", 1))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for decision, count_label, records in cases:
            for entry, authenticated, live in [("saved", True, False), ("shared", False, False), ("live", True, True)]:
                page = browser.new_page(viewport={"width": 390 if entry == "shared" else 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                attach_fixture(page, decision, authenticated, live=live)
                check_panels(page, decision, count_label, records)
                assert not errors, errors
                page.close()
                case = decision["results"].get("submode") or decision["intake"]["template"]
                if decision is older_experiment:
                    case = "older experiment"
                if decision is missing:
                    case = "missing records"
                if decision is fixed:
                    case = "fixed cash flow"
                print(f"{case} {entry}: passed", flush=True)
        browser.close()


if __name__ == "__main__":
    main()
