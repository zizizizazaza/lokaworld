"""Web search: DeepSeek Search API, then Exa, then Tavily; a provider out of quota is skipped."""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(BACKEND / "app" / "services" / "personal"))

sys.path.insert(0, str(BACKEND))
import test_personal_v2  # noqa: E402,F401  — the openai / zep stubs, so `app` imports offline
from app.services import web_search as ws  # noqa: E402

import decision_model as dm  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_deepseek_key_from_env(monkeypatch):
    """The DeepSeek provider reuses the LLM key; keep the developer's .env out."""
    for k in ("DEEPSEEK_SEARCH_API_KEY", "LLM_BASE_URL", "LLM_API_KEY", "WEB_SEARCH_PROVIDERS"):
        monkeypatch.delenv(k, raising=False)
    ws._dead.clear()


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


def test_deepseek_reuses_the_llm_key_and_comes_first(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_API_KEY", "sk-ds")
    monkeypatch.setenv("EXA_API_KEY", "e")
    seen = []

    def post(url, json=None, timeout=None, headers=None):
        seen.append((url, json, headers))
        return Resp(200, {"results": [{"title": "杭州二手房", "url": "https://h", "snippet": "短",
                                       "summary": "2025年12月二手住宅均价 24845 元/平米", "rerank_score": 2.4,
                                       "date": "2026-01-07T16:00:00+00:00", "authority": 3}]})
    monkeypatch.setattr(ws.requests, "post", post)
    out = ws.search("杭州 二手房 均价", include_domains=["fang.com"])
    assert out["provider"] == "deepseek" and len(seen) == 1
    url, body, headers = seen[0]
    assert url == ws.DEEPSEEK_SEARCH_ENDPOINT and headers["Authorization"] == "Bearer sk-ds"
    assert body["query"] == "杭州 二手房 均价 site:fang.com" and body["count"] == 5
    r = out["results"][0]
    assert r["content"] == "2025年12月二手住宅均价 24845 元/平米" and r["published_date"].startswith("2026-01-07")
    assert 0.79 < r["score"] <= 1.0


def test_deepseek_not_used_when_the_llm_is_not_deepseek(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("LLM_API_KEY", "sk-other")
    monkeypatch.delenv("EXA_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    assert not ws.is_configured()
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "sk-ds2")
    assert ws._providers() == ["deepseek"]


def test_deepseek_out_of_balance_falls_back_to_exa(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "sk-ds")
    monkeypatch.setenv("EXA_API_KEY", "e")

    def post(url, json=None, timeout=None, headers=None):
        if "deepseek" in url:
            return Resp(402, {"error": {"message": "Insufficient Balance"}})
        return Resp(200, {"results": [{"title": "E", "url": "https://e", "text": "exa text"}]})
    monkeypatch.setattr(ws.requests, "post", post)
    out = ws.search("q")
    assert out["provider"] == "exa" and ws._dead.get("deepseek")


def test_searched_numbers_are_linked_even_without_a_bracket_citation():
    sources = [{"n": 1, "title": "房贷", "url": "https://a", "excerpt": "杭州首套房贷利率为3.05%，二套3.45%"},
               {"n": 2, "title": "房价", "url": "https://b", "excerpt": "2025年二手房同比跌2.4%至12.2%，均价24,845元/平米，环比跌0.3%，贷款1.3%"},
               {"n": 3, "title": "理财", "url": "https://c", "excerpt": "2025年低风险理财约3%"}]
    raw = [{"id": "mortgage_rate", "kind": "ratio", "value": 0.0305, "low": 0.029, "high": 0.034,
            "source": "model estimate", "rationale": "LPR 加点后的首套利率"},
           {"id": "appreciation", "kind": "ratio", "value": -0.02, "low": -0.08, "high": 0.02,
            "rationale": "2025年同比跌2.4%-12.2%"},
           {"id": "price_m2", "kind": "money", "value": 24845, "low": 22000, "high": 27000, "rationale": ""},
           {"id": "fin_return", "kind": "ratio", "value": 0.03, "low": 0.015, "high": 0.05,
            "rationale": "低风险理财约3%"},                       # "3" alone is too common to link
           {"id": "pressure", "kind": "score", "value": 2.4, "low": 1, "high": 4, "rationale": "2.4"},
           {"id": "rent_growth", "kind": "ratio", "value": 0.03, "low": 0, "high": 0.04,
            "source": "[3]", "rationale": ""},
           {"id": "gap_months", "kind": "months", "value": 4, "low": 2, "high": 9,
            "source": "[1]", "rationale": "找工作要几个月"},          # [1] has no such number: claim dropped
           {"id": "career", "kind": "score", "value": 6.5, "low": 5, "high": 8, "source": "[2]"},
           {"id": "loan_years", "kind": "number", "value": 30, "low": 25, "high": 30,
            "rationale": "与月供1.3万对应约250万贷款"},              # one short number is not enough
           {"id": "flat_rate", "kind": "ratio", "value": 0.05, "low": 0.003, "high": 0.06,
            "rationale": ""}]                                        # range end 0.3% must not link
    p = dm._clean_params(raw, [], sources)
    assert p["mortgage_rate"]["citations"] == [1] and p["mortgage_rate"]["source_kind"] == "web"
    assert p["appreciation"]["citations"] == [2]
    assert p["price_m2"]["citations"] == [2]
    assert p["fin_return"]["source_kind"] == "model_estimate"
    assert p["pressure"]["source_kind"] == "model_estimate"
    assert p["rent_growth"]["citations"] == [3]          # an explicit [n] the excerpt backs is kept
    for k in ("gap_months", "career", "loan_years", "flat_rate"):
        assert p[k]["source_kind"] == "model_estimate", k


def test_a_table_sent_as_a_title_becomes_the_host():
    r = ws.tidy_result({"title": "<table><tr><td>2020</td><td>814.33</td></tr></table>", "url": "https://stats.example.cn/a",
                        "content": "<p>离婚率 3.09&permil;</p>"})
    assert r["title"] == "stats.example.cn" and r["content"] == "离婚率 3.09‰"
    assert ws.tidy_result({"title": "<b>杭州</b>房价", "url": "https://x", "site_name": "X"})["title"] == "杭州 房价"

    def search(q):
        return {"results": [{"title": "<table><tr><td>年份</td></tr></table>", "url": "https://nbs.example/t",
                             "content": "<table><tr><td>2024</td><td>3.09</td></tr></table>"}]}
    intake = {"summary": "离婚", "lang": "zh", "options": [], "inputs": []}
    sources, text = dm.gather_evidence("q", intake, search, lambda s, u: '{"queries": ["离婚率"]}')
    assert sources[0]["title"] == "nbs.example" and "<" not in text and "3.09" in sources[0]["excerpt"]


def test_quoted_wan_figures_link_and_own_range_ends_do_not():
    sources = [{"n": 1, "title": "港八大就业", "url": "https://a", "excerpt": "授课型硕士毕业年薪48万，失业率1.8%"},
               {"n": 2, "title": "房贷", "url": "https://b", "excerpt": "公积金利率2.6%，二套利率3.5%"}]
    raw = [{"id": "hk_pay", "kind": "money", "value": 30000, "low": 20000, "high": 42000,
            "rationale": "授课硕士起薪约48万港币，折人民币月薪约2-4.2万"},
           {"id": "cash_return", "kind": "ratio", "value": 0.02, "low": 0.01, "high": 0.035,
            "rationale": "稳健理财年化约1%-3.5%"}]
    p = dm._clean_params(raw, [], sources)
    assert p["hk_pay"]["citations"] == [1]
    assert p["cash_return"]["source_kind"] == "model_estimate"
