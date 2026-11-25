"""
Run one personal-decision case end to end WITHOUT Flask, Postgres or Docker.

It calls the same pipeline functions the workflow handlers call
(app/services/personal/*), against the real DeepSeek endpoint from .env
(and web search: DeepSeek Search API, Exa, Tavily), and writes every artifact into an
output folder:

    00_personal_profile.json   extracted profile (what the user stated / missing)
    00_self_world.json         person-centred world
    02_decision_assumptions.json
    06_decision.json           engine output (all numbers)
    05c_report.md              the decision report
    report_payload.json        the report as the frontend receives it (sections + exhibits)

Usage (from the repo root):
    python backend/scripts/run_personal_case.py                       # the acceptance case
    python backend/scripts/run_personal_case.py --question "..." --out some/dir
    python backend/scripts/run_personal_case.py --no-llm             # offline, defaults only
    python backend/scripts/run_personal_case.py --no-search

Only needs `requests` (no openai SDK).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]          # repo root
PERSONAL = ROOT / "backend" / "app" / "services" / "personal"
sys.path.insert(0, str(PERSONAL))

import pipeline  # noqa: E402
import self_world  # noqa: E402
import assumptions  # noqa: E402
import decision_report  # noqa: E402

ACCEPTANCE_QUESTION = (
    "主角：38 岁，做过 4 个产品都没做起来，存款还剩 4 万美元，手上有一份年薪 15 万的录用通知。"
    "人是虚构的。岔路：再花 18 个月做第 5 个，还是接下这份工作。"
    "模拟算两样东西：前 4 次都没成的人，第 5 次做成的那几遍占多少；每多试一次要付出什么："
    "存款烧掉多少，少拿多少工资。结论写成条件：在这些假设下，试到第几次以后，继续的收益低于接工作。"
    "片尾改一个输入：同一个人，前面有过一次小成功，或者存款多一倍，结果怎么变。"
)


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        os.environ.setdefault(k.strip(), v)


def _post(url: str, **kw):
    """POST ignoring the OS proxy settings first. On Windows, requests reads the
    system proxy from the registry, and a proxy registered as
    'https://127.0.0.1:7890' (TLS to a plain-HTTP proxy) fails every call with
    SSLEOFError while curl goes direct and works. Fall back to that proxy with
    the scheme corrected only when the direct route fails to connect."""
    s = requests.Session()
    s.trust_env = False
    try:
        return s.post(url, **kw)
    except (requests.exceptions.ConnectionError, requests.exceptions.SSLError):
        import urllib.request
        px = urllib.request.getproxies().get("https") or urllib.request.getproxies().get("http")
        if not px:
            raise
        px = "http://" + px.split("://", 1)[-1]
        return s.post(url, proxies={"http": px, "https": px}, **kw)


def make_complete_fn(max_tokens: int, temperature: float):
    base = (os.environ.get("LLM_BASE_URL") or "https://api.deepseek.com").rstrip("/")
    key = os.environ.get("LLM_API_KEY") or ""
    model = os.environ.get("LLM_MODEL_NAME") or "deepseek-v4-flash"
    if not key:
        return None
    url = base + ("/chat/completions" if base.endswith("/v1") or "deepseek" in base
                  else "/v1/chat/completions")
    body_extra = {"thinking": {"type": "disabled"}} if "deepseek" in base else {}

    def complete(system: str, user: str) -> str:
        last = None
        for attempt in range(3):
            try:
                r = _post(url, timeout=180, headers={"Authorization": f"Bearer {key}"},
                                  json={"model": model, "temperature": temperature,
                                        "max_tokens": max_tokens,
                                        "messages": [{"role": "system", "content": system},
                                                     {"role": "user", "content": user}],
                                        **body_extra})
                if r.status_code >= 500 or r.status_code == 429:
                    raise RuntimeError(f"HTTP {r.status_code}")
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"] or ""
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(3 * (attempt + 1))
        raise RuntimeError(f"LLM call failed: {last}")

    return complete


def make_search_fn():
    """DeepSeek Search API, then Exa, then Tavily (same order as app/services/web_search)."""
    ds = os.environ.get("DEEPSEEK_SEARCH_API_KEY") or (
        os.environ.get("LLM_API_KEY") if "deepseek" in (os.environ.get("LLM_BASE_URL") or "https://api.deepseek.com") else "") or ""
    exa = os.environ.get("EXA_API_KEY") or ""
    tav = os.environ.get("TAVILY_API_KEY") or ""
    if not ds and not exa and not tav:
        return None

    def search(q: str):
        errs = []
        if ds:
            try:
                r = _post("https://api.deepseek.com/v1/tools/search", timeout=30,
                          headers={"Authorization": f"Bearer {ds}"}, json={"query": q[:128], "count": 5})
                r.raise_for_status()
                return {"results": [{"title": x.get("title") or "", "url": x.get("url") or "",
                                     "content": x.get("summary") or x.get("snippet") or "",
                                     "published_date": x.get("date")}
                                    for x in r.json().get("results") or []],
                        "provider": "deepseek"}
            except Exception as e:  # noqa: BLE001
                errs.append(f"deepseek: {e}")
        if exa:
            try:
                r = _post("https://api.exa.ai/search", timeout=30, headers={"x-api-key": exa},
                          json={"query": q, "numResults": 4, "type": "auto",
                                "contents": {"text": {"maxCharacters": 1500}}})
                r.raise_for_status()
                return {"results": [{"title": x.get("title") or "", "url": x.get("url") or "",
                                     "content": x.get("text") or ""} for x in r.json().get("results") or []],
                        "provider": "exa"}
            except Exception as e:  # noqa: BLE001
                errs.append(f"exa: {e}")
        if tav:
            try:
                r = _post("https://api.tavily.com/search", timeout=30,
                          json={"api_key": tav, "query": q, "max_results": 4,
                                "search_depth": "basic", "include_answer": True})
                r.raise_for_status()
                return {**r.json(), "provider": "tavily"}
            except Exception as e:  # noqa: BLE001
                errs.append(f"tavily: {e}")
        return {"results": [], "error": "; ".join(errs)}

    return search


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=ACCEPTANCE_QUESTION)
    ap.add_argument("--profile-json", help="JSON file with a confirmed profile (skips extraction)")
    ap.add_argument("--out", help="output folder (default backend/uploads/personal_cases/<time>)")
    ap.add_argument("--sims", type=int, default=10_000)
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--no-search", action="store_true")
    a = ap.parse_args()

    load_env(ROOT / ".env")
    out = Path(a.out) if a.out else ROOT / "backend" / "uploads" / "personal_cases" / \
        datetime.now().strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)

    def save(name, obj):
        p = out / name
        p.write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2),
                     encoding="utf-8")

    llm_small = None if a.no_llm else make_complete_fn(1200, 0.1)
    llm_world = None if a.no_llm else make_complete_fn(2500, 0.3)
    llm_assm = None if a.no_llm else make_complete_fn(3000, 0.2)
    llm_report = None if a.no_llm else make_complete_fn(2500, 0.5)
    search = None if (a.no_search or a.no_llm) else make_search_fn()
    print(f"LLM: {'on' if llm_small else 'OFF'} · search: {'on' if search else 'OFF'} · out: {out}")

    t0 = time.time()
    given = json.loads(Path(a.profile_json).read_text(encoding="utf-8")) if a.profile_json else None
    if a.no_llm and not given:
        # offline: the acceptance case's numbers, typed in
        given = {"age": 38, "prior_failures": 4, "prior_successes": 0, "savings": 40000,
                 "offer_salary": 150000, "attempt_months": 18, "currency": "USD"}
    profile_info = pipeline.resolve_profile(a.question, given, llm_small)
    save(pipeline.F_PROFILE, profile_info)
    print(f"[{time.time() - t0:5.1f}s] profile: {json.dumps(profile_info['profile'], ensure_ascii=False)}"
          f" missing={profile_info['missing']}")

    world = (self_world.build_self_world(a.question, profile_info, llm_world) if llm_world
             else self_world.fallback_world(profile_info))
    save(pipeline.F_WORLD, world)
    print(f"[{time.time() - t0:5.1f}s] world: {len(world['nodes'])} nodes, {len(world['edges'])} edges"
          f"{' (fallback)' if world.get('fallback') else ''}")

    assm_info = assumptions.build_assumptions(a.question, profile_info, world, llm_assm, search)
    save(pipeline.F_ASSUMPTIONS, assm_info)
    print(f"[{time.time() - t0:5.1f}s] assumptions: "
          + ", ".join(f"{k}={v['value']:g}({v['source_kind']})" for k, v in assm_info["params"].items()
                      if v.get("value") is not None)
          + f" · sources={len(assm_info['sources'])}")

    res = pipeline.run_engine(profile_info, assm_info, sims=a.sims)
    save(pipeline.F_DECISION, res)
    h = res["headline"]
    print(f"[{time.time() - t0:5.1f}s] engine: p_success={h['p_success_mc']:.4f} "
          f"(analytic {h['p_success_analytic']:.4f}) runway={res['runway_months']:.1f}m "
          f"ev_gap={h['ev_gap']:,.0f} stop_after={res['stop_after']}")
    for v in res["variants"]:
        print(f"           variant {v['key']}: p={v['p_success']:.4f} ev_gap={v['ev_gap']:,.0f} "
              f"stop_after={v['stop_after']}")

    rep = decision_report.build_report(a.question, profile_info, world, assm_info, res,
                                       complete_fn=llm_report, use_llm=llm_report is not None)
    save("05c_report.md", rep["markdown"])
    save("05b_report.json", {"outline": {"title": rep["title"], "summary": rep["summary"]},
                             "markdown_content": rep["markdown"], "sim_kind": "personal",
                             "narrative_audit": rep["narrative_audit"]})
    print(f"[{time.time() - t0:5.1f}s] report: {len(rep['markdown'])} chars · "
          f"narrative audit {rep['narrative_audit']}")

    # Render the way /api/project/<id>/data would, if the adapter imports here.
    try:
        # data_adapter has no package imports — load it by path so the heavy
        # app.services package (openai, zep, camel) is not needed here.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "data_adapter", ROOT / "backend" / "app" / "services" / "data_adapter.py")
        data_adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(data_adapter)
        payload = data_adapter.build_report_payload(
            report_md=rep["markdown"], requirement=a.question,
            report_json={"outline": {"title": rep["title"], "summary": rep["summary"]}})
        save("report_payload.json", payload)
        n_ex = sum(s["body"].count('class="inline-exhibit"') for s in payload["sections"])
        print(f"           frontend payload: {len(payload['sections'])} sections, {n_ex} exhibits")
    except Exception as e:  # noqa: BLE001
        print(f"           (frontend payload check skipped: {type(e).__name__}: {e})")
    print(f"done in {time.time() - t0:.1f}s → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
