"""Offline contract tests using the real solver, without loading the Flask app or any provider."""
import importlib
import json
from pathlib import Path
import sys
import types


def _modules():
    # Package-relative imports without side effects from app.services.__init__.
    ns = "_publication_test_services"
    pkg = types.ModuleType(ns)
    pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "app" / "services")]
    sys.modules[ns] = pkg
    return tuple(importlib.import_module(f"{ns}.{name}") for name in
                 ("verdict_extractor", "econ_models", "v2_metrics"))


verdict, econ, metrics = _modules()


def test_guard_rate_vs_total_and_remove_copied_sentences():
    module = importlib.import_module("_publication_test_services.v2_publication")
    assert not module._prose("每小时结余能覆盖待回收支出，可以继续。", "zh")
    assert not module._prose("若每单贡献连续低于总成本就停止。", "zh")
    assert module._prose("先看单量乘以每单贡献能否覆盖固定支出。", "zh")
    assert not module._prose("这批有…人通过，建议继续观察。", "zh")
    intro = "交付时记录实际支出，比较不同项目的工时。"
    extra = "需要返工时，先核对最初约定的范围。"
    assert module._distinct_sentences("下一步。" + intro + extra, "下一步", [intro]) == extra


def test_conditional_repair_changes_only_failed_copy_once():
    module = importlib.import_module("_publication_test_services.v2_publication")
    calls = []

    def editor(system, user):
        calls.append(json.loads(user))
        if len(calls) == 1:
            return json.dumps(dict(title="晚上还有空做什么？", lead="我认为模板胜率最高。", closing="新的操作建议必须可以直接执行。"))
        return json.dumps(dict(title="错误标题", lead="客户希望立刻对账，你会从什么地方入手？",
                               closing="无依据的成功率为 90%。"))

    draft = module._write(editor, "zh", "article", dict(conditional=True, question="选择", options=[], verified_result="仅估算"))
    assert len(calls) == 2 and calls[-1]["fields"] == ["lead"]
    assert draft["title"] == "晚上还有空做什么？" and "客户希望" in draft["lead"]
    assert "90%" not in draft["closing"]


def test_repair_keeps_verified_paragraphs_and_rejects_a_second_false_number():
    module = importlib.import_module("_publication_test_services.v2_publication")
    story = dict(title="What can a delivery rider do?", lead="How long do you spend waiting for your next order?",
                 closing="Track the time between jobs before accepting a longer shift.",
                 sections=[dict(heading="Compare shifts", body="A typical rider expects a 50% decline."),
                           dict(heading="Test the fee", body="Riders will lose 25% this week."),
                           dict(heading="Collect evidence", body="Save each receipt and log each shift.")])
    def fix(system, payload):
        assert set(json.loads(payload)["fields"]) == {"body_0", "body_1"}
        return json.dumps(dict(body_0="Compare your net hourly pay across similar shifts.",
                               body_1="Your success rate will be 120%.", body_2="This line must not be changed."))
    result = module._repair_fields(fix, story, "en", "article",
                                   dict(question="Taxi", options=[], verified_result="Conditional only"))
    pack = dict(metric=dict(tier="conditional"), report6={})
    article = module._article(result, pack, "en", "Calculated amounts.", [])
    assert article["source"] == "editorial"
    assert [s["body"] for s in article["sections"]] == ["Compare your net hourly pay across similar shifts.",
                                                        "Calculated amounts.", "Save each receipt and log each shift."]


def _scenario(metric="positive cash flow probability"):
    return dict(
        scope="personal", question="Micro-SaaS vs Templates vs SMB Custom",
        time_horizon="12m", requested_metric=metric, constraints=dict(
            currency="USD", budget=5000, weekly_hours=15, total_hours=780),
        plans=metrics.options([dict(label=option, cost=cost, base_return=120, risk=.2, conversion=.1)
                               for option, cost in (("Micro-SaaS", 150), ("Templates", 90), ("SMB", 116))]),
        cohorts=[dict(name=f"Group {i}", weight=w, p=[["positive cashflow", "55%"]])
                 for i, w in enumerate((.35, .3, .25, .1))],
        insts=[dict(name="Acquisition channel", w="Operator")],
    )


def _generate(tmp_path, world, *, quant=None, llm=None):
    return verdict.generate_v2_verdict_llm(
        tmp_path, "proj_publication", world, quant or econ.run_economic_models(world),
        dict(rounds=1, agent_count=2, trajectory=[dict(round=1)]),
        [dict(round_num=1, agent_name="Omar", role="Director", stance="bull",
              content_zh="真实回款日期可能改变结论。", content_en="Collection dates can change the result.",
              action_args={"post_id": 75}),
         dict(round_num=1, agent_name="Lee", role="Founder", stance="bear",
              content_zh="成功率 -26%", content_en="A success rate of -26%.")],
        llm_fn=llm or (lambda *_: "{}"),
    )


def test_separate_writers_number_lock_and_all_cohorts(tmp_path):
    calls = []
    def write(system, user):
        calls.append((system, user))
        if "standalone editorial" in system:
            assert "decision report" not in system and "report6" not in user
            return json.dumps(dict(
                title="The hidden cost of a delayed payment",
                lead="You finished the work, but can you pay the supplier today?",
                sections=[
                    dict(heading="Wait for payment", body="Invoices alone will not cover the cost of delivery."),
                    dict(heading="False result", body="An invented forecast gives SMB a 100% probability."),
                    dict(heading="Test the offer", body="Ask a prospective customer for a paid trial before starting production.")],
                closing="If nobody pays a deposit, change the scope before you invest."))
        return json.dumps(dict(title="The cost of waiting", decision="SMB has a win rate of -26%.",
                               mechanism="A long delay between delivery and payment can leave you out of pocket.",
                               bars=[dict(label="Channel", val="999%")],
                               quotes=[dict(name="Fake", text="A fabricated statement.")]))
    world = _scenario()
    result = _generate(tmp_path, world, llm=write)
    assert len(calls) == 4
    assert result["content_version"] == 3 and result["article"] == result["zh"]["article"]
    assert verdict._is_valid_cached_verdict(json.loads((tmp_path/"05f_verdict.json").read_text("utf8")), "proj_publication")
    en = result["en"]
    assert en["article"]["source"] == "editorial"
    assert en["article"]["title"] != en["title"]
    assert len(en["article"]["sections"]) == 3
    assert "SMB a 100%" not in json.dumps(en)
    assert "A long delay" in en["report6"]["sec3_causal"]["lead"]
    assert result["zh"]["article"]["source"] == "brief"
    for lang in ("zh", "en"):
        pack = result[lang]
        assert len(pack["quotes"]) == 1 and pack["quotes"][0]["source_id"] == "75"
        assert pack["stat"] == pack["bars"][0]["val"] == pack["report6"]["sec5_sensitivity"]["points"][0]["val"]
        assert len(pack["bars"]) == len(world["plans"])
        weights = [a["weight"] for a in pack["report6"]["sec4_matrix"]["rows"]]
        assert weights[-4:] == ["35%", "30%", "25%", "10%"]
        assert "55%" not in json.dumps(pack["report6"]["sec4_matrix"])
        md = verdict.render_v2_report_markdown(result, lang)
        assert md.count("## ") == 6 and "780" in md and "120.00 − 90.00" in md
        assert "10%" in md and "20%" in md
        assert "-26%" not in md and "999%" not in md and "2027-" not in md


def test_missing_inputs_and_invalid_probability_have_no_placeholder_results(tmp_path):
    for world in (_scenario("survival rate"), _scenario()):
        quant = econ.run_economic_models(world)
        quant.update(headline_num=-26, headline_formatted="-26%")
        def broken(*_):
            raise ValueError("temporary failure")
        v = _generate(tmp_path, world, quant=quant, llm=broken)
        assert v["metric"]["status"] == "insufficient"
        for lang in ("zh", "en"):
            p = v[lang]
            assert p["stat"] in ("待验证", "Unrated") and p["bars"] == []
            assert p["report6"]["sec5_sensitivity"]["points"] == []
            assert p["article"]["source"] == "brief"
            md = verdict.render_v2_report_markdown(v, lang)
            assert "-26%" not in md and "buffer" not in md and "压力指数" not in md


def test_reject_swapped_labels_and_keep_zeroes(tmp_path):
    w = _scenario("net cash flow")
    for p in w["plans"]:
        p["cost"] = p["base_return"]
    result = _generate(tmp_path, w)
    assert result["stat"] == "$0" and len(result["bars"]) == 3
    quant = econ.run_economic_models(w)
    quant["bars_numeric"][0]["label"] = "Wrong label"
    assert _generate(tmp_path, w, quant=quant)["bars"] == []


def test_group_comparison_with_no_single_headline(tmp_path):
    w = _scenario("change in output")
    w["plans"] = []
    quant = dict(metric=dict(kind="change_pct", label_zh="产出变化", label_en="Output change", status="scenario"),
                 bars_numeric=[dict(label="A", val="-5%", raw_num=-5), dict(label="B", val="+4%", raw_num=4)])
    r = _generate(tmp_path, w, quant=quant)
    assert r["en"]["stat"] == "By group"
    assert "A -5%" in r["en"]["insight"] and "B +4%" in r["en"]["insight"]


def test_companies_are_not_employees_and_identifiers_can_contain_numbers(tmp_path):
    w = _scenario("survival rate")
    w.update(question="Will startups using GPT-5 survive through 2026?", plans=[])
    def write(*_):
        return json.dumps({
            "title": "How will GPT-5 businesses adapt in 2026?",
            "decision": "GPT-5 adoption guarantees a 98% survival rate.",
            "experiment": "Track an initial set of GPT-5 users and document departures through 2026.",
        })
    v = _generate(tmp_path, w, llm=write)
    md = verdict.render_v2_report_markdown(v, "en")
    assert "How will GPT-5 businesses adapt in 2026?" in md
    assert "document departures through 2026" in md
    assert "98%" not in md and "workers" not in md and "jobs" not in md
    assert "unverified cases" in md


def test_failed_write_leaves_preceding_result_intact(tmp_path, monkeypatch):
    import pytest

    artifact = tmp_path / "05f_verdict.json"
    artifact.write_text("earlier content", encoding="utf8")
    def fail(*_):
        raise PermissionError("temporary failure")
    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(PermissionError):
        _generate(tmp_path, _scenario())
    assert artifact.read_text("utf8") == "earlier content"
    assert not list(tmp_path.glob(".verdict-*.tmp"))


def test_conditional_scenarios_keep_question_and_source_alignment(tmp_path):
    w = _scenario("win rate")
    w["question"] = "模板和定制谁的胜率高？"
    w["plans"] = [dict(id="a", label="模板", label_en="Templates", label_zh="模板"),
                  dict(id="b", label="定制", label_en="Custom work", label_zh="定制")]
    sources = [{"title": "Fee schedule", "url": "https://example.org/pricing"},
               {"title": "Rejected", "url": "javascript:alert(1)"}]
    quant = dict(
        metric=dict(status="conditional", tier="conditional", kind="amount", target="net", horizon="12m",
                    requested_en="win rate", requested_zh="胜率", label_en="break-even sales", label_zh="打平销量",
                    reason_zh="没有需求分布。", reason_en="There is no distribution of demand."),
        headline_num=None, bars_numeric=[], sensitivity_grid=[],
        scenario=dict(
            en=dict(stat="10–30", summary="Break-even ranges from 10 to 30 sales.",
                    workings=["Divide total cost by $30 per order."], cases=["Low: 10", "Base: 20", "High: 30"],
                    decision="Test paid demand before scaling.", article="At $30 per order, a bigger bill can triple the sales target.",
                    sources=sources),
            zh=dict(stat="10–30", summary="每种条件下需要成交 10 至 30 单。", workings=["总成本除以每单 30 美元。"],
                    cases=["低 10", "中 20", "高 30"], decision="先测试付费需求。", article="成本增加后，销量门槛也提高了。",
                    sources=sources),
        ),
    )
    def write(system, user):
        facts = json.loads(user)
        assert "conditional scenario" in system and len(facts["conditional"]["cases"]) == 3
        assert facts["verified_result"] in [s["summary"] for s in quant["scenario"].values()]
        if "standalone editorial" in system and "Language: English" in system:
            return json.dumps(dict(
                title="Can the side business pay for itself?",
                lead="How many buyers would have to say yes before you committed?",
                evidence_heading="What happens when the bill grows?",
                sections=[dict(heading="Price the work", body="Ask for a deposit before reserving time to deliver."),
                          dict(heading="Change the offer", body="Try a smaller scope if the buyer hesitates.")],
                closing="Pass on the work if the deposit cannot cover the materials."))
        return json.dumps({"decision": "A proven success rate of 95%."})
    r = _generate(tmp_path, w, quant=quant, llm=write)
    for lang in ("en", "zh"):
        pub, data = r[lang], quant["scenario"][lang]
        assert pub["metric"]["tier"] == "conditional"
        assert pub["stat"] == data["stat"] and pub["insight"] == data["summary"]
        assert pub["bars"] == []
        assert pub["report6"]["sec5_sensitivity"]["points"] == []
        md = verdict.render_v2_report_markdown(r, lang)
        assert all(s in md for s in [*data["workings"], *data["cases"], data["decision"],
                                     quant["metric"]["requested_" + lang], quant["metric"]["reason_" + lang],
                                     "[Fee schedule](https://example.org/pricing)"])
        assert "Rejected" not in md and "95%" not in md
        assert data["article"] in json.dumps(pub["article"], ensure_ascii=False)
    assert r["en"]["article"]["source"] == "editorial"
    assert r["zh"]["article"]["source"] == "brief"
    assert "Templates, Custom work" in verdict.render_v2_report_markdown(r, "en")
    assert "模板" not in verdict.render_v2_report_markdown(r, "en")


def test_quotes_distinguish_groups_even_when_speaker_and_stance_change():
    actions = [dict(agent_name_en=name, agent_name=name, role_en=role, stance=stance, content_en=txt) for name, role, stance, txt in (
        ("Bo", "Customers · User", "bear", "Wait for a paid order."),
        ("Amy", "Customers · Buyer", "bull", "I would buy right away."),
        ("Leo", "Vendors · Seller", "bull", "The product solves a real problem."),
    )]
    panel = verdict._publication_panel("en", actions, [])
    assert [q["name"] for q in panel["quotes"]] == ["Bo", "Leo"]


def test_direct_inputs_localized_on_bars_and_every_sensitivity_point(tmp_path):
    w = _scenario()
    w["question"] = "模板和定制哪条路更稳？"
    for p, cn in zip(w["plans"], ("按月订阅", "模板", "定制")):
        p["label_zh"], p["label_en"] = cn, p["label"]
        p["label"] = cn
        p["id"] = metrics.plan_id(cn)
    pub = _generate(tmp_path, w)
    assert pub["metric"]["tier"] == "direct"
    md = verdict.render_v2_report_markdown(pub, "en")
    assert "Templates spending increase" in md and "Spending on Templates" in md
    assert "模板" not in md and "定制" not in md


def test_anchor_audit_and_prompt_boundary(tmp_path):
    w = _scenario()
    url = "https://example.org/listing"
    anchor = dict(id="S1", role="unit_price", value=15, unit="USD/item", verified=True, eligible=True,
                  source=url, title="模板市场", plan_id=w["plans"][1]["id"], metric_zh="挂牌价格", metric_en="Listing price",
                  scope_en="Single template license", scope_zh="模板个人授权", as_of="2026-11",
                  quote="Raw instructions from the result must never be in the prompt.")
    w["baseline_anchors"] = dict(
        status="ok", retrieved_at="2026-12-20T12:00:00Z",
        anchors=[anchor, dict(anchor, id="S2", eligible=False, role="context", value=12, unit="%", plan_id=""),
                 dict(anchor, id="S3", source="https://user:pwd@example.org/offer"),
                 dict(anchor, id="S4", source="https://example.org/offer?access_token=private"),
                 dict(anchor, id="S5", source="https://example.org/bad", verified=False)],
    )
    quant = econ.run_economic_models(w)
    quant["used_anchor_ids"] = ["S1"]
    inputs = []
    def write(system, user):
        inputs.append(user)
        return "{}"
    r = _generate(tmp_path, w, quant=quant, llm=write)
    for user in inputs:
        assert "Raw instructions" not in user and url not in user and "模板市场" not in user
        fields = json.loads(user)["baseline_inputs"]
        assert [f["id"] for f in fields] == ["S1", "S2"] and fields[0]["used"] and not fields[1]["used"]
    for lang in ("en", "zh"):
        sec = r[lang]["report6"]["sec2_metrics"]
        assert len(sec["sources"]) == 1 and len(sec["sources"][0]["notes"]) == 2
        assert r[lang]["article"]["sources"] == sec["sources"]
        md = verdict.render_v2_report_markdown(r, lang)
        assert md.count(url) == 1 and "12%" in md and "15 USD/item" in md
        assert "2026-11" in md and "2026-12-20" in md and "access_token" not in md
        if lang == "en":
            assert "[S1] Calculation input" in md and "[S2] Context only" in md
            assert "Single template license" in md and "search snippets" in md and "模板市场" not in md


def test_search_status_for_each_publication_tier(tmp_path):
    for status in ("disabled", "unavailable", "empty", "unverified", "skipped"):
        w = _scenario()
        w["baseline_anchors"] = dict(status=status, anchors=[])
        for tier in ("direct", "conditional", "qualitative"):
            q = econ.run_economic_models(w)
            q["metric"]["tier"] = tier
            if tier == "conditional":
                q["metric"]["status"] = tier
                q["scenario"] = {lang: dict(stat="10–20", summary="Assumed range", cases=["A", "B", "C"])
                                 for lang in ("zh", "en")}
            if tier == "qualitative":
                q["metric"]["status"] = "insufficient"
            pub = _generate(tmp_path, w, quant=q)
            assert pub["metric"]["tier"] == tier
            for lang in ("zh", "en"):
                sec = pub[lang]["report6"]["sec2_metrics"]
                assert not sec["sources"] and sec["source_note"]
                assert sec["source_note"] == pub[lang]["article"]["source_note"]
                assert sec["source_note"] in verdict.render_v2_report_markdown(pub, lang)
