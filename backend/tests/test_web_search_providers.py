"""DeepSeek-only search and evidence handling, fully offline."""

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
def _isolate_search(monkeypatch):
    for key in ("DEEPSEEK_SEARCH_API_KEY", "LLM_BASE_URL", "LLM_API_KEY", "LOKA_BENCHMARK_NO_LEAK"):
        monkeypatch.delenv(key, raising=False)
    # Even if obsolete credentials and ordering are present, only DeepSeek is allowed.
    monkeypatch.setenv("TAVILY_API_KEY", "obsolete-one")
    monkeypatch.setenv("EXA_API_KEY", "obsolete-two")
    monkeypatch.setenv("WEB_SEARCH_PROVIDERS", "exa,tavily")
    monkeypatch.setattr(ws, "_retry_after", 0)
    monkeypatch.setattr(ws.requests.sessions.Session, "request",
                        lambda *a, **kw: pytest.fail("unexpected network request"))
    ws.reset_session()
    yield
    ws.reset_session()


class Resp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


def simulate(monkeypatch, *responses):
    pending = iter(responses)
    calls = []

    def post(url, **kw):
        assert url == "https://api.deepseek.com/v1/tools/search"
        assert kw["allow_redirects"] is False
        calls.append(kw)
        response = next(pending, None)
        if response is None:
            pytest.fail("unexpected provider retry")
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(ws.requests, "post", post)
    return calls


@pytest.mark.parametrize("base", [
    "", "https://api.openai.com/v1", "http://api.deepseek.com", "https://api.deepseek.com:8080",
    "https://api.deepseek.com.attacker.invalid", "https://evil-deepseek.com",
    "https://api.deepseek.com@attacker.invalid", "https://other.invalid/api.deepseek.com",
    "https://other.invalid/?next=https://api.deepseek.com", "https://abc@api.deepseek.com/v1",
    "https://api.deepseek.com:bad", "https://[malformed",
])
def test_legacy_keys_and_untrusted_llm_bases_never_enable_search(monkeypatch, base):
    monkeypatch.setenv("LLM_BASE_URL", base)
    monkeypatch.setenv("LLM_API_KEY", "private")
    assert not ws.is_configured()
    out = ws.search("question")
    assert out["results"] == [] and out["error"] == "deepseek: not_configured"


@pytest.mark.parametrize("base", ["https://api.deepseek.com", "HTTPS://API.DEEPSEEK.COM:443/v1/"])
def test_deepseek_reuses_only_official_llm_key(monkeypatch, base):
    monkeypatch.setenv("LLM_BASE_URL", base)
    monkeypatch.setenv("LLM_API_KEY", "llm-test")
    calls = simulate(monkeypatch, Resp(200, {"results": [
        {"title": "杭州二手房", "url": "https://h", "snippet": "短",
         "summary": "2025年12月二手住宅均价 24845 元/平米", "rerank_score": 2.4,
         "date": "2026-01-07T16:00:00+00:00", "authority": 3}]}))
    assert ws.is_configured()
    out = ws.search("杭州 二手房 均价", include_domains=["fang.com"], exclude_domains=["other.test"],
                    search_depth="advanced", include_answer=True, timeout=7)
    assert out["provider"] == "deepseek" and not out["error"] and out["answer"] is None
    assert len(calls) == 1 and calls[0]["headers"]["Authorization"] == "Bearer llm-test"
    assert calls[0]["timeout"] == 7
    assert calls[0]["json"] == {"query": "杭州 二手房 均价 site:fang.com -site:other.test", "count": 5}
    r = out["results"][0]
    assert r["content"] == "2025年12月二手住宅均价 24845 元/平米" and r["published_date"].startswith("2026-01-07")
    assert r["score"] == pytest.approx(0.8)


def test_dedicated_key_and_limits(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://api.deepseek.com")
    monkeypatch.setenv("LLM_API_KEY", "llm-test")
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "tool-test")
    calls = simulate(monkeypatch, Resp(200, {"results": []}), Resp(200, {"results": []}))
    out = ws.search("词" * 150, max_results=100, include_domains=["one.example", "two.example"])
    assert not out["error"] and not out["results"]
    assert calls[0]["headers"]["Authorization"] == "Bearer tool-test"
    assert calls[0]["json"]["count"] == 50
    q = calls[0]["json"]["query"]
    assert len(q) == 128 and q.endswith(" site:one.example OR site:two.example")
    assert ws.search("q", exclude_domains=["x" * 130])["error"] == "deepseek: filters_too_long"
    ws.search("q", max_results=0)
    assert calls[1]["json"]["count"] == 1


@pytest.mark.parametrize("flag", ["1", "yes", " TRUE ", "on"])
def test_no_leak_short_circuits_even_with_a_dedicated_key(monkeypatch, flag):
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "tool-test")
    monkeypatch.setenv("LOKA_BENCHMARK_NO_LEAK", flag)
    assert not ws.is_configured()
    out = ws.search("personal question")
    assert out["results"] == [] and out["error"] == "deepseek: no_leak"
    assert "personal question" not in ws.dump_session()


@pytest.mark.parametrize("code", [401, 402, 403, 429])
def test_no_provider_fallback_and_cooldown_expires(monkeypatch, code):
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "tool-test")
    calls = simulate(monkeypatch, Resp(code, {"error": "secret"}), Resp(200, {"results": []}))
    assert ws.search("q")["error"] == f"deepseek: http_{code}"
    assert ws.search("q")["error"] == "deepseek: cooldown"
    assert len(calls) == 1
    monkeypatch.setattr(ws, "_retry_after", ws.time.monotonic() - 1)
    assert ws.search("q")["error"] is None and len(calls) == 2


@pytest.mark.parametrize(("response", "reason"), [
    (Resp(307, {}), "http_307"), (Resp(500, {"message": "secret"}), "http_500"),
    (Resp(200, ValueError("secret")), "invalid_json"),
    (Resp(200, {"error": {"message": "secret"}, "results": []}), "invalid_response"),
    (Resp(200, ["secret"]), "invalid_response"),
    (Resp(200, {"results": [None, {"url": "javascript:secret"}]}), "invalid_results"),
    (ws.requests.Timeout("secret"), "timeout"), (RuntimeError("secret"), "request_failed"),
])
def test_sanitized_observable_errors(monkeypatch, response, reason):
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "tool-test")
    log = []
    monkeypatch.setattr(ws.logger, "warning", lambda *args: log.append(str(args)))
    calls = simulate(monkeypatch, response)
    out = ws.search("my private question", stage="my private question")
    assert out["error"] == f"deepseek: {reason}" and out["results"] == []
    summary = ws.dump_session()
    assert len(calls) == 1 and reason in summary and reason in log[0]
    for value in ("secret", "tool-test", "my private question"):
        assert value not in summary + log[0] + out["error"]


def test_continuous_evidence_and_redacted_thread_local_sessions(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "tool-test")
    passage = "连续文本" * 180
    body = {"results": [None, {"url": "https://bad:auth@example.com"},
                        {"title": "secret", "url": "https://example.org/private", "rerank_score": "bad",
                         "content": passage + "2025年均价<b>24,</b>845 元/平米。", "summary": "改写后", "snippet": "碎片"},
                        {"url": "https://two.example", "summary": "  ", "snippet": "第二条"}]}
    simulate(monkeypatch, Resp(200, body), Resp(200, body))
    out = ws.search("private question", stage="personal")
    expected = passage + "2025年均价24,845 元/平米。"
    assert [r["content"] for r in out["results"]] == [expected, "第二条"]
    assert out["results"][0]["score"] == 0
    prompt = ws.format_results_for_llm(out)
    assert expected in prompt and "https://example.org/private" in prompt and "private question" not in prompt

    def worker():
        assert ws.dump_session() is None
        ws.search("other question", stage="fact-sheet")
        return ws.dump_session()

    with ThreadPoolExecutor(max_workers=1) as pool:
        other = pool.submit(worker).result()
    first = ws.dump_session("run-1")
    assert "run-1" in first and "stage=personal" in first and "2 results" in first
    assert "stage=fact-sheet" in other and "personal" not in other
    for value in ("question", "secret", "example.org", "tool-test", "24,845"):
        assert value not in first + other
    assert ws.dump_session() is None
    ws.search(" ")
    ws.reset_session()
    assert ws.dump_session() is None


def test_cli_searches_share_the_single_endpoint_and_no_leak_guard(monkeypatch):
    import io
    import runpy

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setitem(sys.modules, "web_search", ws)
    case = runpy.run_path(str(BACKEND / "scripts" / "run_personal_case.py"))
    citations = runpy.run_path(str(BACKEND.parent / "scripts" / "backfill_citation_urls.py"))
    assert case["make_search_fn"]() is None
    monkeypatch.setenv("DEEPSEEK_SEARCH_API_KEY", "tool-test")
    body = {"results": [{"url": "https://example.org.invalid/wrong-123"},
                        {"url": "https://research.example.org/actual-123"}]}
    calls = simulate(monkeypatch, Resp(200, body), Resp(200, body))
    search = case["make_search_fn"]()
    assert search("example")["provider"] == "deepseek"
    find = citations["_best_url_for"]
    assert find("example.org", "Example", "research topic") == "https://research.example.org/actual-123"
    assert calls[1]["json"]["query"].endswith(" site:example.org")
    monkeypatch.setenv("LOKA_BENCHMARK_NO_LEAK", "1")
    assert not search("example")["results"]
    assert find("example.org", "Example", "research topic") is None
    assert len(calls) == 2


def test_report_search_logs_exclude_queries_and_results(monkeypatch):
    from app.services import report_agent as report

    events = []
    writer = report.ReportLogger.__new__(report.ReportLogger)
    monkeypatch.setattr(writer, "log", lambda **event: events.append(event["details"]))
    writer.log_tool_call("chapter", 0, "web_search", {"query": "private question"}, 1)
    writer.log_tool_result("chapter", 0, "web_search", "private question and answer", 1)
    writer.log_llm_response("chapter", 0, "<tool_call>web_search private question</tool_call>", 1, True, False)
    assert len(events) == 3 and "private" not in str(events)
    assert events[1]["result_length"] == len("private question and answer")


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
