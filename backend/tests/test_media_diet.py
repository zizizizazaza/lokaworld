"""Phase 2 media-diet tests: fetch (injected) / channel distribute / attitude update."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app", "services"))
import media_diet as md          # noqa: E402
import survey_engine as se       # noqa: E402
import population_models as pm   # noqa: E402


def _persona(pid, channels):
    return pm.SyntheticPersona(
        persona_id=pid,
        demographics=pm.Demographics(age_band="25-34", gender="female"),
        behavior=pm.BehaviorProfile(media_diet={c: 1.0 for c in channels}),
        narrative=f"persona {pid}",
    )


NEWS = [
    md.NewsItem(news_id="a", title="利好报道", channel="tiktok", stance=0.5),
    md.NewsItem(news_id="b", title="利空报道", channel="tv", stance=-0.5),
]
BY_ID = {n.news_id: n for n in NEWS}


# ── fetch (injected) ──────────────────────────────────────────

def test_fetch_news_injected():
    items = md.fetch_news("碳税", fetch_fn=lambda q: [
        {"news_id": "x", "title": "标题", "channel": "weibo"}])
    assert len(items) == 1 and items[0].channel == "weibo"


# ── distribute (filter bubble) ────────────────────────────────

def test_distribute_by_channel():
    tiktoker = _persona("t", ["tiktok"])
    tv_viewer = _persona("v", ["tv"])
    offline = _persona("o", [])
    seen = md.distribute([tiktoker, tv_viewer, offline], NEWS)
    assert seen["t"] == ["a"]        # only tiktok item
    assert seen["v"] == ["b"]        # only tv item
    assert seen["o"] == []           # no media diet → sees nothing


# ── attitude update (cost-gated) ──────────────────────────────

def test_update_attitudes_only_those_who_saw():
    tiktoker = _persona("t", ["tiktok"])
    offline = _persona("o", [])
    seen = md.distribute([tiktoker, offline], NEWS)
    calls = []

    def upd(persona, items, topic):
        calls.append(persona.persona_id)
        return {"stance": 0.7, "reason": "看了利好"}

    n = md.update_attitudes([tiktoker, offline], seen, BY_ID, "碳税", update_fn=upd)
    assert n == 1 and calls == ["t"]              # offline persona never triggers LLM
    assert tiktoker.attitude["碳税"]["stance"] == 0.7
    assert tiktoker.attitude["碳税"]["seen"] == 1
    assert "碳税" not in offline.attitude


def test_run_media_diet_summary():
    ps = [_persona("t", ["tiktok"]), _persona("v", ["tv"])]
    out = md.run_media_diet(ps, "碳税",
                            fetch_fn=lambda q: [n.model_dump() for n in NEWS],
                            update_fn=lambda p, items, t: {"stance": -0.2, "reason": "r"})
    assert out["news"] == 2 and out["reached"] == 2 and out["updated"] == 2


# ── attitude flows into the survey prompt ─────────────────────

def test_attitude_in_survey_prompt():
    p = _persona("t", ["tiktok"])
    p.attitude["碳税"] = {"stance": -0.6, "reason": "涨价担忧"}
    prompt = se._system_prompt(p)
    assert "近期态度" in prompt and "碳税" in prompt and "涨价担忧" in prompt
