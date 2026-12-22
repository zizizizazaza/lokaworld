"""Public commercial terms. Fetch fixed URLs only, cache public parameters, never a seller's inputs."""
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
import os
import re

import requests

from . import v2_baseline_cache as cache
from .v2_evidence import network_disabled
from .v2_forecast import digest
from .v2_public_data import _download
from .v2_metrics import number

URLS = {
    "paddle": "https://www.paddle.com/pricing",
    "gumroad": "https://gumroad.com/help/article/66-gumroads-fees",
    "search_ads": "https://www.wordstream.com/blog/2026-google-ads-benchmarks",
}
# Each row is an industry in the study, not a match on a user or on a particular product name.
SECTORS = {
    "Animals & Pets": "宠物行业|动物与宠物", "Apparel / Fashion & Jewelry": "服装与珠宝|服装时尚与珠宝",
    "Arts & Entertainment": "艺术与娱乐", "Attorneys & Legal Services": "法律服务",
    "Automotive — For Sale": "汽车销售", "Automotive — Repair, Service & Parts": "汽车维修与零配件",
    "Beauty & Personal Care": "美容与个人护理", "Business Services": "企业服务|商业服务",
    "Career & Employment": "职业与就业", "Dentists & Dental Services": "牙科|口腔诊所",
    "Education & Instruction": "教育培训|教育与培训", "Finance & Insurance": "金融与保险",
    "Furniture": "家具", "Health & Fitness": "健康与健身", "Home & Home Improvement": "家居装修",
    "Industrial & Commercial": "工业与商业", "Personal Services": "个人服务",
    "Physicians & Surgeons": "医生与外科医生", "Real Estate": "房地产",
    "Restaurants & Food": "餐饮|餐厅与食品", "Shopping, Collectibles & Gifts": "购物收藏与礼品",
    "Sports & Recreation": "体育休闲", "Travel": "旅游",
}
CODES = {"paddle": "S9101", "gumroad_card": "S9102", "gumroad_discover": "S9103",
         "cpl": "S9111", "cpc": "S9112", "cvr": "S9113"}
TITLES = {
    "paddle": ("Paddle 标准结账", "Paddle standard checkout"),
    "gumroad_card": ("Gumroad 直链信用卡基础费率", "Gumroad direct card, standard tier"),
    "gumroad_discover": ("Gumroad 发现市场", "Gumroad Discover"),
    "cpl": ("每条线索成本中位数", "Median cost per lead"),
    "cpc": ("每次点击成本中位数", "Median cost per click"),
    "cvr": ("广告转化率中位数", "Median ad conversion rate"),
}
AD_METRICS = {"线索量": "cpl", "线索数": "cpl", "潜在客户数": "cpl", "leads": "cpl",
              "点击量": "cpc", "点击数": "cpc", "clicks": "cpc"}
CENT = Decimal(".01")


def money(x):
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def _only(pattern, text):
    hits = re.findall(pattern, text, re.I)
    if len(hits) != 1:
        raise ValueError("missing or ambiguous commercial terms")
    return hits[0]


def parse(provider, html):
    """A schema change invalidates the observation. No model-based extraction or price defaults."""
    from bs4 import BeautifulSoup
    page = BeautifulSoup(html, "html.parser")
    text = " ".join(" ".join(page.stripped_strings).split())
    if provider == "paddle":
        pct, cents = _only(r"(?<![\d.])(\d+(?:\.\d+)?)%\s*\+\s*(\d+)¢ per Checkout transaction\b", text)
        return {"paddle": dict(rate=float(pct), fixed=int(cents)/100)}
    if provider == "gumroad":
        pct, flat = _only(r"sales made on Gumroad's website, we charge a ([\d.]+)% \+ \$([\d.]+) fee", text)
        card, fixed = _only(r"Credit card processing \(([\d.]+)% \+ \$([\d.]+)\)", text)
        market = _only(r"discovery sales via Gumroad.com\) are subject to a flat ([\d.]+)% fee, which includes all processing fees", text)
        threshold = _only(r"paid sales in a calendar month reach \$([\d,]+), new direct sales", text)
        return dict(gumroad_card=dict(rate=float(Decimal(pct)+Decimal(card)), fixed=float(Decimal(flat)+Decimal(fixed)),
                                       threshold=int(threshold.replace(",", ""))),
                    gumroad_discover=dict(rate=float(market), fixed=0))
    if provider != "search_ads":
        raise ValueError("unknown source")
    size, start, end = _only(r"sample of ([\d,]+) US-based search advertising campaigns running between "
                              r"([A-Za-z]+ \d+, \d{4}), and ([A-Za-z]+ \d+, \d{4})\.", text)
    if "technically median figures" not in text or "currency values are posted in USD" not in text:
        raise ValueError("changed scope")
    def day(s):
        month, d, year = s.replace(",", "").split()
        months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
        return date(int(year), months.index(month[:3])+1, int(d)).isoformat()
    meta = dict(start=day(start), end=day(end), sample=int(size.replace(",", "")))
    rows = {}
    for table in page.find_all("table"):
        grid = [[" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["th","td"])]
                for tr in table.find_all("tr")]
        if not grid or len(grid[0]) != 2 or grid[0][0].lower() != "business category":
            continue
        key = {"average cpl":"cpl", "average cpc":"cpc", "average cvr":"cvr"}.get(grid[0][1].lower())
        if not key:
            continue
        for sector, price in grid[1:]:
            if sector not in SECTORS:
                continue
            raw = re.fullmatch(r"(\d+(?:\.\d+)?)%" if key == "cvr" else r"\$(\d+(?:\.\d+)?)", price)
            entry = rows.setdefault(sector, {})
            if not raw or key in entry:
                raise ValueError("invalid benchmark")
            entry[key] = float(raw[1])
    if not rows or any(set(v) != {"cpl","cpc","cvr"} for v in rows.values()):
        raise ValueError("incomplete tables")
    return dict(meta=meta, sectors=rows)


def _industry(spec, text):
    if not re.search(r"美国|\b(?:U\.?S\.?A?|(?i:United States))\b", text):
        return
    from .v2_public_data import _countries, _norm
    if any(_countries().get(_norm(c)) != "USA" for c in spec.get("explicit_countries", [])):
        return
    if (not re.search(r"搜索广告|搜索投放|\b(?:search ads?|paid search|search advertising)\b", text, re.I)
            or re.search(r"不投|不做|不使用|不含|非美国|美国以外|outside|加拿大|中国|英国|澳大利亚|日本|without|exclude|Canada|China|UK\b", text, re.I)):
        return
    hits = [s for s, names in SECTORS.items() if re.search(r"(?<![a-z])"+re.escape(s)+r"(?![a-z])", text, re.I)
            or any(n in text for n in names.split("|"))]
    if len(hits) == 1:
        return hits[0]


def needs(spec):
    if (spec.get("scope") not in ("personal", "org") or spec.get("has_doc_grounding")
            or spec.get("shock_magnitude") is not None or "history" in spec or "cohort" in spec):
        return {}
    plans = spec.get("plans") or []
    c = spec.get("constraints") or {}
    if any("sales" in p for p in plans):
        if (spec.get("metric") or {}).get("target") not in ("positive","rank"):
            return {}
        channels = set()
        for p in plans:
            sale = p.get("sales") or {}
            if not isinstance(sale, dict):
                return {}
            channel = sale.get("channel")
            if (p.get("currency") == "USD" and "unit_contribution" not in sale and
                    isinstance(channel, str) and channel in ("gumroad_discover","paddle")):
                channels.add(channel)
        return {c: None for c in sorted(channels)}
    if any(any(k in p for k in ("cost", "base_return","conversion","risk","monthly_cashflows")) for p in plans):
        return {}
    if c.get("currency") != "USD" or not 1 <= (number(c.get("budget")) or 0) <= 1e9:
        return {}
    text = " ".join(str(spec.get(k) or "") for k in ("event","question","target"))
    ad = str(spec.get("requested_metric") or "").strip().lower()
    if ad in AD_METRICS:
        sector = _industry(spec, text)
        if sector and not plans and not re.search(r"每月|每周|每天|月均|per (month|week|day)|monthly|weekly|daily", text, re.I) and re.search(r"广告预算|投放预算|搜索广告.{0,10}预算|ad budget|search budget|ad spend", text, re.I):
            return {k:sector for k in ("cpl","cpc","cvr")}
        return {}
    if (spec.get("metric") or {}).get("target") not in ("rank","net","positive","payback"):
        return {}
    from .v2_scenarios import operating_budget
    if not operating_budget(spec) or re.search(r"不使用|不用|排除|无手续费|免手续费|without|exclude|no fees|stripe|paypal|线下|实体商品", text, re.I):
        return {}
    if re.search("gumroad", text, re.I) and re.search("paddle", text, re.I):
        return {}
    if re.search(r"gumroad", text, re.I):
        if re.search(r"discover|发现市场", text, re.I):
            if re.search(r"直链|direct", text, re.I):
                return {}
            return {"gumroad_discover":None}
        return {"gumroad_card":None}
    if re.search(r"paddle|软件销售|数字软件|软件订阅|卖软件|付费软件|software subscription|software sales|(?<![a-z])saas(?![a-z])", text, re.I):
        return {"paddle":None}
    if re.search(r"数字产品|数字商品|数字下载|digital (?:products?|downloads?)", text, re.I):
        return {"gumroad_card":None}
    return {}


def _provider(code):
    return "gumroad" if code.startswith("gumroad_") else "paddle" if code == "paddle" else "search_ads"


def _row(code, sector, data, stamp, now):
    provider = _provider(code)
    when = datetime.fromisoformat(stamp)
    if not 0 <= (now-when).total_seconds() <= 86400:
        raise ValueError("expired commercial data")
    date_str = when.date().isoformat()
    zh, en = TITLES[code]
    if sector:
        meta = data["meta"]
        then = date.fromisoformat(meta["end"])
        if not (date.fromisoformat(meta["start"]) < then <= when.date() and
                (now.date()-then).days <= 548 and meta["sample"] > 0):
            raise ValueError("invalid study dates")
        date_str = meta["end"]
        value = data["sectors"][sector][code]
        unit = {"cpl":"USD/lead","cpc":"USD/click","cvr":"%"}[code]
        if not 0 < value <= (100 if code=="cvr" else 1e6):
            raise ValueError("invalid commercial benchmark")
        attrs = dict(meta, sector=sector)
        scope = ("美国搜索广告 · "+SECTORS[sector].split("|")[0], "US search ads · "+sector)
        title = "WordStream · US search advertising"
    else:
        attrs = data[code]
        value, unit = attrs["rate"], "%"
        if not (0 < value < 100 and 0 <= attrs["fixed"] <= 100 and attrs.get("threshold", 1)>0):
            raise ValueError("invalid fee")
        scope = ("美元标准价，按笔收取", "USD standard rate per transaction")
        title = en
    return dict(id=CODES[code], role="commercial", code=code, value=value, unit=unit, verified=True,
                metric_zh=zh, metric_en=en, title=title, scope_zh=scope[0], scope_en=scope[1],
                source=URLS[provider], provider=provider, as_of=date_str, retrieved_at=stamp,
                check="single", terms=attrs, eligible=False)


def retrieve(request, get=None, cancel=None):
    calls, errors, rows, states = {}, [], [], {}
    history = cache.for_request(True, get is not None)
    for provider in sorted({_provider(k) for k in request}):
        if cancel:
            cancel()
        calls[provider] = 0
        def fetch():
            calls[provider] += 1
            try:
                raw = (get or _download)(URLS[provider])
                parsed = parse(provider, raw)
                now = datetime.now(timezone.utc)
                entry = dict(data=parsed, stamp=now.isoformat())
                if provider == "search_ads":
                    for sector in parsed["sectors"]:
                        for key in ("cpl", "cpc", "cvr"):
                            _row(key, sector, parsed, entry["stamp"], now)
                else:
                    for key in parsed:
                        _row(key, None, parsed, entry["stamp"], now)
                return dict(status="ok", anchors=[entry])
            except (requests.RequestException, OSError, ArithmeticError, ValueError, TypeError, KeyError, IndexError, RecursionError):
                return dict(status="unavailable", anchors=[])
        result = cache.cached(history, "commerce-v1/"+URLS[provider], fetch, cancel)
        states[provider] = result["cache"]
        try:
            entry = result["anchors"][0]
            batch = [_row(code, sector, entry["data"], entry["stamp"], datetime.now(timezone.utc))
                     for code, sector in request.items() if _provider(code)==provider]
            for r in batch:
                r["version"] = digest(r)
            rows.extend(batch)
        except (KeyError, TypeError, IndexError, ValueError, OverflowError):
            errors.append(provider)
    return dict(anchors=rows, calls=calls, errors=errors, cache=states)


def selected(spec):
    bundle = spec.get("commerce")
    if not bundle or not isinstance(bundle,dict):
        return {}
    wanted = needs(spec)
    found = {}
    try:
        seen = {a["id"] for a in (spec.get("baseline_anchors") or {}).get("anchors", [])}
        for row in bundle["anchors"]:
            code = row["code"]
            sector, terms = wanted[code], row["terms"]
            data = {code:terms} if not sector else dict(meta={k:terms[k] for k in ("sample","start","end")},
                                                       sectors={sector:{code:row["value"]}})
            expected = _row(code, sector, data, row["retrieved_at"], datetime.now(timezone.utc))
            if row != dict(expected, version=digest(expected)) or row["id"] in seen:
                return {}
            seen.add(row["id"])
            found[code] = row
    except (KeyError, ValueError, OverflowError, TypeError, AttributeError):
        return {}
    return found


def attach(spec, get=None, cancel=None):
    if network_disabled() or os.getenv("LOKA_V2_PUBLIC_DATA","1").strip().lower() in ("0","false","off"):
        return False
    request = needs(spec)
    if not request:
        return False
    spec["commerce"] = retrieve(request, get, cancel)
    return "cpl" in request or any("sales" in p for p in spec.get("plans", []))


def unit_margin(obs, rates, paid, currency):
    """Never charge fees twice or silently treat missing costs as zero."""
    if "unit_contribution" in obs:
        return number(obs["unit_contribution"]), None
    channel = obs.get("channel")
    if channel not in ("direct_no_fee", "gumroad_discover", "paddle"):
        return None, None
    per_sale = ("unit_price","acquisition_cost","fulfillment_cost","other_variable_cost")
    totals = ("paid_receipts","acquisition_spend","delivery_spend","other_spend")
    ledger = any(k in obs for k in totals)
    if ledger and (not paid or any(k in obs for k in per_sale)):
        return None, None
    values = [number(obs.get(k)) for k in (totals if ledger else per_sale)]
    if any(x is None or not 0 <= x <= 1e10 or round(x,2)!=x for x in values):
        return None, None
    price, acquisition, delivery, other = [Decimal(str(x))/(paid if ledger else 1) for x in values]
    rate = rates.get(channel)
    fee = Decimal(0)
    if channel != "direct_no_fee":
        if currency != "USD" or not rate:
            return None, None
        fee = money(price * Decimal(str(rate["value"]))/100 + Decimal(str(rate["terms"]["fixed"])))
    margin = money(price-acquisition-delivery-other-fee)
    details = dict(channel=channel, basis="history" if ledger else "per_order",
                   price=float(money(price)), acquisition=float(money(acquisition)),
                   delivery=float(money(delivery)), other=float(money(other)),
                   fee=float(fee), contribution=float(margin), evidence=rate["id"] if rate else None)
    return float(margin), details


def fee_test(spec, spend, months, offers):
    """Here half the budget is non-processing spend, distinct from the all-in scenarios."""
    fee = next((r for r in selected(spec).values() if "fixed" in r["terms"]), None)
    if not fee:
        return
    rate, fixed = Decimal(str(fee["value"]))/100, Decimal(str(fee["terms"]["fixed"]))
    net = (spend/months).quantize(CENT, rounding=ROUND_CEILING)
    ticket = ((net+fixed)/(1-rate)).quantize(CENT, rounding=ROUND_CEILING)
    limit = fee["terms"].get("threshold")
    budget = Decimal(str(spec["constraints"]["budget"]))
    if ticket >= (limit or 1e9) or months*ticket > budget:
        return
    zh, en = TITLES[fee["code"]]
    sid = fee["id"]
    terms = f'{fee["value"]:g}% + US${fixed:.2f}'
    extra = f"月销售额低于 ${limit:,}，" if limit else ""
    restriction = f"monthly sales below ${limit:,}, " if limit else ""
    cn = (f"单独试算渠道费。假设符合{zh}条件 [{sid}]，{extra}每笔扣 {terms}。"
          f"若不含渠道费的总支出为 ${spend:,.2f}，每月收一笔、共 {months} 笔，每笔税前保守报价为 ${ticket:,.2f}，目标到账 ${net:,.2f}。"
          "假设没有退款，渠道费从剩余预算支付，不与前面的总支出重复相加。")
    eng = (f"Separate test for eligible {en} transactions [{sid}]. Assuming {restriction}fees of {terms}, "
           f"and ${spend:,.2f} spent before fees, one payment per month over {months} months implies a conservative price of "
           f"${ticket:,.2f} before tax to clear ${net:,.2f} each. Assume no refunds. Fees use the remaining budget and are not added to the all-in cases above.")
    detail = dict(channel=fee["code"], transactions=months, before_fees=float(spend), ticket=float(ticket),
                  net_required=float(net))
    for plan, sample, unit, price in offers:
        if unit not in ("month","year","item","order","unit") or price >= (limit or 1e9):
            continue
        if fee["code"] != "paddle" and not re.search(r"数字|下载|digital|gumroad", plan["label"], re.I):
            continue
        if fee["code"] == "paddle" and not re.search(r"saas|software|软件", plan["label"], re.I):
            continue
        after = price - money(price*rate+fixed)
        if after <= 0:
            continue
        count = int((spend/after).to_integral_value(rounding=ROUND_CEILING))
        if count*price > budget or (limit and count*price>=limit):
            continue
        ids = " ".join(f"[{a['id']}]" for a in sample)
        cn += f"若每次按样本价 ${price:,.2f} {ids} 独立结账，扣费后约剩 ${after:,.2f}，需 {count:,} 笔才能覆盖上述支出。"
        eng += f" At the illustrative ${price:,.2f} price {ids} per checkout, about ${after:,.2f} remains, requiring {count:,} payments."
        detail.update(price=float(price), net_per_payment=float(after), payments=count, plan=plan["id"])
        break
    return fee, detail, {"zh":cn, "en":eng}


def ad_scenario(spec):
    rows = selected(spec)
    key = AD_METRICS.get(str(spec.get("requested_metric") or "").strip().lower())
    if not key or not all(k in rows for k in ("cpl","cpc","cvr")):
        return
    row = rows[key]
    meta = row["terms"]
    budget = Decimal(str(spec["constraints"]["budget"]))
    price = Decimal(str(row["value"]))
    is_lead = key == "cpl"
    scenario = {}
    for lang in ("zh","en"):
        def t(zh, en):
            return zh if lang == "zh" else en
        unit = t("条线索","leads") if is_lead else t("次点击","clicks")
        stat = f"{int(budget/price):,} {unit}"
        sid = row["id"]
        scope = row["scope_"+lang]
        period = f"{meta['start']} – {meta['end']}"
        result_unit = t("每条线索","per lead") if is_lead else t("每次点击","per click")
        summary = t(f"若 ${budget:,.2f} 全部用于{scope}，按{result_unit} ${price:.2f} 试算，约能覆盖 {stat}。实际投放可能偏离行业中位数。",
                    f"If the full ${budget:,.2f} funds {scope} at ${price:.2f} {result_unit}, it covers about {stat}. Actual costs can differ from the median.")
        method = t(f"[{sid}] WordStream 统计期为 {period}，全行业共 {meta['sample']:,} 个广告活动。预算除以对应的行业成本中位数，向下取整，不含代理费和制作费。",
                   f"[{sid}] WordStream covered {meta['sample']:,} campaigns across industries in {period}. Divide media spend by the sector median and round down. Excludes agency and production fees.")
        cpc, cpl, cvr = (rows[k]["value"] for k in ("cpc","cpl","cvr"))
        context = t(f"该行业每次点击 ${cpc:g}，每条线索 ${cpl:g}，广告转化率 {cvr:g}%。三项中位数分别统计，不能相乘推算订单。广告转化可能只是一次咨询。",
                    f"Industry medians were ${cpc:g} per click, ${cpl:g} per lead and {cvr:g}% ad conversion. Separately calculated medians do not imply sales. An ad conversion may only be an inquiry.")
        cases = []
        for pct in (50,100,150):
            cost = money(price*pct/100)
            if cost > 0:
                cases.append(t(f"若单位成本为参考值的 {pct}%，约 ${cost:.2f}，可覆盖 {int(budget/cost):,} {unit}。",
                               f"At {pct}% of the benchmark, about ${cost:.2f} each, the budget covers {int(budget/cost):,} {unit}."))
        action = t("先小额投放，分别记录点击、去重线索与首次付费客户。用广告支出除以新增付费客户数，核对实际获客成本。",
                   "Pilot first. Track clicks, unique leads and first payments separately. Divide media spend by new paying customers to measure acquisition cost.")
        stop = t("没有付款时无法估算获客成本。若获客成本超过每位客户扣除交付和渠道费用后的贡献，暂停加投。",
                 "With no payments, acquisition cost is unknown. Pause expansion if it exceeds customer contribution after delivery and channel fees.")
        contribution = number(spec["constraints"].get("pre_ad_contribution"))
        if contribution and contribution > 0:
            orders = int((budget/Decimal(str(contribution))).to_integral_value(rounding=ROUND_CEILING))
            n = int(budget/price)
            bound = t(f"按每单投放前贡献 {contribution:g} 美元，至少需 {orders} 笔新订单才能收回广告费。",
                      f"At USD {contribution:g} contribution before ads, recovering media spend takes {orders} new orders. ")
            if n and orders <= n:
                rate = (Decimal(orders)*100/n).quantize(Decimal(".1"), rounding=ROUND_CEILING)
                bound += t(f"若每条记录最多产生一笔订单，需约 {rate}% 最终付款。", f"With one possible sale per result, about {rate}% must pay.")
            else:
                bound += t("按每条记录最多一单计算，当前数量不足以回本。", "Even one sale per result would not recover the outlay.")
            context += " " + bound
        scenario[lang] = dict(stat=stat, summary=summary, workings=[method,context], cases=cases,
                              action=action, stop=stop, decision=action, article=" ".join([summary,context,action]),
                              sources=[dict(title=row["title"],url=row["source"])])
    return dict(label_zh="广告预算可覆盖的线索量" if is_lead else "广告预算可覆盖的点击量",
                label_en="Leads within budget" if is_lead else "Clicks within budget",
                reason_zh="按美国行业搜索广告成本中位数试算，无法推断成交数。", reason_en="US search ad medians do not predict sales.",
                unit="leads" if is_lead else "clicks", scenario_type="ad_budget", scenario=scenario, used_anchor_ids=[row["id"]])
