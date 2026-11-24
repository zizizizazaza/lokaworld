"""Web search: Exa first, Tavily as fallback, a provider out of quota is skipped."""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

sys.path.insert(0, str(BACKEND))
import test_personal_v2  # noqa: E402,F401  — the openai / zep stubs, so `app` imports offline
from app.services import web_search as ws  # noqa: E402

import decision_model as dm  # noqa: E402


class Resp:
    def __init__(self, code, body):
        self.status_code, self._b = code, body
        self.text = str(body)

    def json(self):
        return self._b


def test_exa_first_then_tavily_when_exa_is_out_of_quota(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "e")
    monkeypatch.setenv("TAVILY_API_KEY", "t")
    ws._dead.clear()
    calls = []

    def post(url, json=None, timeout=None, headers=None):
        calls.append(url)
        if "exa" in url:
            return Resp(432, {"error": "limit"}) if len(calls) == 1 else Resp(200, {})
        return Resp(200, {"results": [{"title": "T", "url": "https://t", "content": "c", "score": 0.5}]})
    monkeypatch.setattr(ws.requests, "post", post)
    out = ws.search("q")
    assert out["provider"] == "tavily" and out["results"][0]["url"] == "https://t"
    out = ws.search("q2")                     # exa is skipped while disabled
    assert out["provider"] == "tavily" and sum("exa" in c for c in calls) == 1


def test_exa_results_are_normalised(monkeypatch):
    monkeypatch.setenv("EXA_API_KEY", "e")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    ws._dead.clear()
    monkeypatch.setattr(ws.requests, "post", lambda url, **k: Resp(200, {"results": [
        {"title": "杭州房价", "url": "https://x", "text": "2025 年均价 3.2 万", "publishedDate": "2025-06-01"}]}))
    out = ws.search("杭州 房价")
    assert out["provider"] == "exa" and out["results"][0]["content"] == "2025 年均价 3.2 万"
    assert ws.is_configured()


def test_no_provider_is_a_silent_no_op(monkeypatch):
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert not ws.is_configured()
    assert ws.search("q")["results"] == []


def test_targeted_evidence_searches_each_number_and_numbers_the_sources():
    intake = {"summary": "买车还是不买", "lang": "zh", "options": [{"id": "o1", "label": "买"}],
              "inputs": [{"id": "x", "label": "新能源车年使用成本", "value": None}]}
    seen = []

    def search(q):
        seen.append(q)
        return {"results": [{"title": f"r-{q}", "url": f"https://{len(seen)}", "content": "约 6000 元/年"},
                            {"title": "dup", "url": "https://same", "content": ""}]}
    llm = lambda s, u: '{"queries": ["广州 新能源车 年使用成本", "广州 二手车 残值率", "汽车贷款 利率 2025"]}'  # noqa: E731
    sources, text = dm.gather_evidence("q", intake, search, llm)
    assert sorted(seen) == sorted(["广州 新能源车 年使用成本", "广州 二手车 残值率", "汽车贷款 利率 2025"])
    assert [s["n"] for s in sources] == list(range(1, len(sources) + 1))
    assert len({s["url"] for s in sources}) == len(sources) == 4      # duplicates dropped
    assert "[1]" in text and "约 6000 元/年" in text
    assert dm.gather_evidence("q", intake, None, llm) == ([], "")
