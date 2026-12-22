"""Parse explicit facts before retrieval. Resolve only facts compatible with the selected estimator."""
import re
from decimal import Decimal, ROUND_CEILING
from functools import lru_cache
from unicodedata import normalize

from . import v2_metrics as metrics
from . import v2_crosscheck as cross
from .horizon_utils import normalize_horizon

_DURATION = r"(?<![\d.])([1-9]\d{0,2})\s*(个月|年|周|天|days?\b|weeks?\b|months?\b|years?\b)"
_TIME = re.compile(r"(?:(?:未来|接下来|再过|in\s+|over the next\s+)" + _DURATION +
                   r"(?:以后|之后|后|内)?|" + _DURATION + r"(?:以后|之后|后|内|\s+from now))", re.I)
_MONEY = r"(USD|CNY|EUR|GBP|[$¥￥£€])\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?(?!\d|[.,]\d|[kK万%％+\-~–至到])"
_SYMBOL = {"$":"USD","¥":"CNY","￥":"CNY","£":"GBP","€":"EUR"}


def _duration(match):
    n, u, n2, u2 = match.groups()
    unit = (u or u2).lower()
    return normalize_horizon((n or n2)+{"个月":"m","年":"y","周":"w","天":"d"}.get(unit, unit[0]), strict=True)


@lru_cache(maxsize=1)
def _labels():
    from .v2_public_data import INDICATORS
    from .v2_official import MONTHLY
    return sorted({s.casefold() for item in (*INDICATORS,*MONTHLY)
                   for s in (item.zh,item.en,*item.aliases.split("|")) if s}, key=len, reverse=True)


def _national(body, horizon):
    """Only complete baseline questions. Removing unknown words could erase a shock or subgroup."""
    from . import v2_public_data as annual, v2_official as official
    try:
        countries = annual._countries()
    except ImportError:
        return
    body = re.sub(r"^(?:(?:请|帮我|请帮我)?(?:预测|估计)(?:一下)?|what (?:will|is)|forecast|predict)\s*", "",body,flags=re.I)
    body = re.sub(r"(?:会是|将是|大概|预计|会达到|会有|能达到|是|为)?(?:多少|如何|会怎样|会怎么样|what)?$","",body).strip()
    body = re.sub(r"\s+be$", "", body,flags=re.I).strip()
    body = re.sub(r"^the\s+","",body,flags=re.I)
    # Reuse the provider catalogue including industry groups and lengths of follow-up.
    match = re.fullmatch(r"(.+?)(?:的)?((?:[1-5]年)?(?:存续率|存活率|生存率))",body)
    if match and official.match(dict(target=match[1], requested_metric=match[2], time_horizon=horizon)):
        return dict(target=match[1].strip(),metric=match[2],event="维持现状")
    for label in _labels():
        match = re.fullmatch(r"(.+?)(?:的|'s |’s |\s+)?"+re.escape(label),body,re.I)
        if not match:
            match = re.fullmatch(re.escape(label)+r"\s+(?:of|in|for)\s+(.+)",body,re.I)
        if not match:
            continue
        country = match[1].strip()
        if annual._norm(country) not in countries:
            continue
        probe = dict(target=country,requested_metric=label,time_horizon=horizon)
        if official.match(probe) or annual.match(probe):
            return dict(target=country, metric=label, event="维持现状" if re.search("[一-龥]", body) else "status quo")


def parse(question, slots, horizon, allow_public=True):
    """Preserve explicit fields. Conflicting horizons never grant a new public-data route."""
    fields = dict(slots or {})
    text = normalize("NFKC", str(question)).strip(" \n。?？")
    span = horizon or normalize_horizon(fields.get("horizon") or "", strict=True)
    if not text or len(text)>2000:
        return fields, span or "12w", []
    windows = {_duration(m) for m in _TIME.finditer(text)}
    if windows and (len(windows)!=1 or None in windows):
        return fields, span or "12w", []
    inferred = next(iter(windows),None)
    if span and inferred and cross.window(span)!=cross.window(inferred):
        return fields,span,[]
    changes = []
    if inferred and not span:
        span = inferred
        changes.append("horizon")
    if allow_public and not any(k in fields for k in ("plans", "history", "cohort", "planA", "planB",
                                                      "plan_a", "plan_b", "optionA", "optionB", "extra_plans",
                                                      "extraPlans", "shock_magnitude", "change", "audience")):
        from .v2_probability import parse_groups
        event_text = normalize("NFKC", str(fields.get("event") or text)).strip(" 。?？")
        groups = parse_groups(event_text, span)
        if groups:
            values, duration = groups
            key = values["plans"][0]["cohort"]["metric"]
            expected = {metrics.plan_id(p["label"]) for p in values["plans"]}
            provided = {p["id"] for p in metrics.extract_plans("", "personal", fields)}
            if ((not fields.get("target") or expected == provided)
                    and (not fields.get("metric") or re.fullmatch(metrics.RATES[key], str(fields["metric"]), re.I))):
                added = {k:v for k,v in values.items() if not fields.get(k)}
                return dict(fields, **added), duration, changes + list(added) + ([] if span else ["horizon"])
    span = span or "12w"
    if fields.get("metric") and fields.get("target"):
        return fields,span,changes
    # Recover a complete composer question received without its original slots.
    # Keep the original intervention (including a shock), subject and metric together.
    if inferred and not any(fields.get(k) for k in ("event","metric","target","plans")):
        template = _TIME.sub("〈period〉",text)
        match = re.fullmatch(r"如果(.{1,500}),\s*预测(.{1,200}?)的([^,。?]{1,100})在\s*〈period〉\s*会怎样",template)
        if not match:
            match = re.fullmatch(r"If\s+(.{1,500}),\s*predict\s+(.{1,200})\s+on\s+(.{1,100}?)\s+〈period〉",template,re.I)
        if match and template.count("〈period〉")==1:
            for key,value in zip(("event","target","metric"),match.groups()):
                fields[key] = value.strip()
                changes.append(key)
            return fields,span,changes
    body = _TIME.sub(" ",text).strip(" ,，")
    body = re.sub(r"在\s*(?=会怎样|会怎么样|是多少|$)", "", body).strip()
    body = re.sub(r"\s+", " ", body)
    clauses = [v.strip() for v in re.split(r"[,，]", body) if v.strip()]
    if len(clauses)==2 and cross.stationary(clauses[0]):
        body = clauses[1]
    proposed = {}
    if allow_public and not fields.get("plans") and cross.stationary(str(fields.get("event") or "")):
        proposed = _national(body,span) or {}
    if not proposed and not fields.get("metric"):
        rates = [k for k,pattern in metrics.RATES.items() if re.search(pattern,text,re.I)]
        if len(rates)==1 and not re.search(r"变化|涨幅|下降|上升|提高|增长|difference|change|growth",text,re.I) and re.search(r"过去|历史|上期|上一批|previous|last |past ", text,re.I):
            proposed["metric"] = metrics.RATE_LABELS[rates[0]]
        elif re.search(r"过去|最近|last ", text, re.I) and re.search(r"依次为|分别为|[：:]", text):
            labels = [m[0] for _,_,pattern in metrics.COUNT_METRICS.values() if (m:=re.search(pattern,text,re.I))]
            if len(labels)==1 and not re.search(r"增长|变动|合计|累计|change|growth|total",text,re.I):
                proposed["metric"]=labels[0]
        elif re.search(r"搜索广告|search ads?|paid search", text,re.I):
            from .v2_commerce import AD_METRICS
            hits = [m for m in AD_METRICS if m in text.lower()]
            if not hits and re.search(r"(?:多少|几)(?:条|个)?线索",text):
                hits=["线索量"]
            if not hits and re.search(r"(?:多少|几)(?:次|个)?点击",text):
                hits=["点击量"]
            if len(hits)==1 and not re.search(r"订单|成交|订单量|收入|购买|revenue|sales|purchases",text,re.I):
                proposed["metric"] = hits[0]
        elif re.search(r"回本|保本|盈亏平衡|break[ -]?even",text,re.I) and not re.search(r"概率|可能性|probability|odds",text,re.I):
            proposed["metric"] = "回本周期" if re.search(r"多久|多长|how long",text,re.I) else "回本门槛"
    if not proposed and not fields.get("target") and not fields.get("plans"):
        # Keep only the alternatives in a financial comparison, never the surrounding budget.
        choice = re.fullmatch(r"(.+?)[,;。:]\s*(?:预测|比较|compare\s+)?([^,;。:?]{3,150}?)(?:的|,\s*)"
                              r"(净收益排名第一的概率|盈利概率|正现金流概率|谁更赚钱|哪个更赚钱|which is most profitable)(?:会怎样|是多少)?",body,re.I)
        if choice and re.search(r"\bvs\.?\s|、|还是|或者|\sor\s",choice[2],re.I):
            proposed=dict(event=choice[1],target=choice[2].strip(),metric=choice[3])
            if choice[3] in ("谁更赚钱","哪个更赚钱"):
                proposed["metric"]="净收益排名第一的概率"
    if any(fields.get(k) and str(fields[k]).casefold()!=v.casefold() for k,v in proposed.items() if k!="event"):
        return fields,span,changes
    for k,v in proposed.items():
        if not fields.get(k):
            fields[k]=v
            changes.append(k)
    return fields,span,changes


def costs(question, slots):
    """One business, one order basis. Refuse missing variable costs, ambiguous currencies or ranges."""
    text = normalize("NFKC", str(question or "")).strip()
    if (len(text)>1600 or not re.search(r"回本|保本|盈亏平衡|break[ -]?even",text,re.I)
            or re.search(r"每月|每年|每周|每天|monthly|weekly|annually|per (month|day|year)|预计|约为|至少|最多|介于|大约|about|roughly|between|vs\.?|或者|或是|分别|[~～–]|[\d]\s*[-至到]\s*[$¥￥€£\d]",text,re.I)):
        return
    if re.search(r"概率|可能性|probability|odds|每月|每周|每天|/月|/年|/周|/天|per month|per year|per day|/mo|按月|每季|每季度|每小时", text,re.I):
        return
    text = re.sub(r"(?<![\d.$¥￥€£])(\d+(?:\.\d{1,2})?)\s*(美元|人民币|元|英镑|欧元)(?![/每])",
                  lambda m: {"美元":"USD","英镑":"GBP","欧元":"EUR"}.get(m[2],"CNY")+m[1],text)
    def single(key):
        pattern = "(?:"+key+r")\s*(?:是|为|等于|is|of|[:=])?\s*"+_MONEY
        found = re.findall(pattern,text,re.I)
        if len(found)!=1:
            return
        mark, value, cents = found[0]
        return _SYMBOL.get(mark,mark.upper()), Decimal(value.replace(",","")+"."+(cents or "0"))
    fixed = single(r"固定(?:支出|成本|费用)|fixed (?:costs?|expenses?)")
    net = single(r"(?:每单|单笔|每件|每份)(?:净贡献|边际贡献)|contribution per (?:sale|order|unit)")
    price = single(r"单价|每单售价|每件售价|每份售价|unit price|price per (?:sale|unit|order)")
    variable = single(r"(?:每单|单笔|每件|每份|单位)(?:全部|总)?变动成本|variable cost per (?:order|unit|sale)")
    values = [v for v in (fixed,net,price,variable) if v]
    if (not fixed or not (net and not price and not variable or not net and price and variable)
            or len({v[0] for v in values})!=1 or len(re.findall(_MONEY,text,re.I))!=len(values)
            or slots.get("currency") and slots["currency"]!=fixed[0]
            or fixed[1]<=0 or any(x>10**10 for _,x in values)):
        return
    contribution = net[1] if net else price[1]-variable[1]
    return dict(currency=fixed[0], fixed=str(fixed[1]), contribution=str(contribution),
                price=str(price[1]) if price else None, variable=str(variable[1]) if variable else None)


def cost_case(spec):
    c = spec.get("explicit_costs")
    if (not c or spec.get("plans") or spec.get("scope") not in ("personal","org")
            or spec.get("shock_magnitude") is not None or spec.get("has_doc_grounding")
            or c != costs(spec.get("question"),spec.get("constraints") or {})):
        return
    fixed, margin, unit = Decimal(c["fixed"]), Decimal(c["contribution"]), c["currency"]
    if margin<=0:
        return
    count = int((fixed/margin).to_integral_value(rounding=ROUND_CEILING))
    scenario = {}
    for lang in ("zh","en"):
        def t(a,b):
            return a if lang=="zh" else b
        stat = f"{count:,} "+t("单","orders")
        summary = t(f"按每单贡献 {margin:,.2f} {unit} 计算，至少成交 {stat} 才能覆盖固定成本。",f"At {margin:,.2f} {unit} contribution per order, covering fixed costs takes {stat}.")
        math = f"{fixed:,.2f} ÷ {margin:,.2f}"
        workings = [t(f"固定成本除以单笔贡献，{math}，向上取整。", f"Divide fixed costs by contribution per order ({math}) and round up.")]
        if c["price"]:
            workings.insert(0,t(f"单价 {c['price']} 减去每单变动成本 {c['variable']}，每单剩余 {margin} {unit}。",
                                f"Price {c['price']} less variable cost {c['variable']} leaves {margin} {unit} per order."))
        cases = []
        for k in (count-1,count,count+1):
            net=k*margin-fixed
            cases.append(t(f"成交 {k:,} 单，净额 {net:,.2f} {unit}。", f"At {k:,} orders net cash is {net:,.2f} {unit}."))
        action=t("按实际到账验证单笔贡献，检查是否漏计获客、渠道费、交付和退款。","Verify contribution against receipts, acquisition, fees, delivery and refunds.")
        stop=t("如果可交付订单上限低于回本量，先调整定价或固定成本。","If capacity falls short of break-even volume, revise price or overhead before scaling.")
        scenario[lang]=dict(stat=stat,summary=summary,workings=workings,cases=cases,action=action,stop=stop,
                            decision=stop,article=" ".join([summary,cases[0],cases[1],action]),sources=[])
    return dict(scenario=scenario,scenario_type="order_floor",unit="orders",label_zh="回本所需订单数",
                label_en="Break-even orders",reason_zh="仅按给定成本试算，订单门槛不能证明销量或盈利概率。",
                reason_en="The threshold assumes the supplied costs and cannot predict sales or profit probability.")


def plan(spec):
    """Names and dependencies only. No scraped text, private observations or model-supplied numbers."""
    from .v2_mobility import _topic
    from .v2_scenarios import operating_budget
    from .v2_commerce import needs
    from . import v2_official, v2_public_data
    m = spec.get("metric") or {}
    outcome = m.get("target","unknown")
    fields = []
    def add(name, source, owner=None):
        fields.append(dict(name=name, source=source, plan_id=owner))
    mode = "open"
    routes = needs(spec)
    public = v2_official.match(spec) or v2_public_data.match(spec)
    description = " ".join(str(spec.get(k) or "") for k in ("question","event","target"))
    sector = _topic(description,spec.get("requested_metric") or "",m)
    if spec.get("explicit_costs"):
        mode="unit_cost"
        for name in ("fixed_cost","unit_contribution"):
            add(name,"input")
    elif "cpl" in routes:
        mode="ads"
        add("budget","input")
        for key in routes:
            add(key,"commercial")
    elif public:
        mode="series"
        measure,_ = public
        outcome = getattr(measure, "code", None) or measure.wb or measure.owid[0]
        add("matched_history","official")
    elif sector:
        mode="capacity"
        add("daily_orders","local_or_search")
        add("active_workers","local_or_search")
        if outcome=="survival":
            add("matched_follow_up","cohort")
    elif outcome in ("positive","rank","net","payback") and (operating_budget(spec) or any("sales" in p for p in spec.get("plans",[]))):
        mode="business"
        if not any("sales" in p for p in spec.get("plans",[])):
            for name in ("budget","total_hours"):
                add(name,"input")
        for channel in routes:
            add(channel,"commercial")
        for p in spec.get("plans",[])[:12]:
            for key in ("unit_price","paid_sample","unit_contribution","fixed_cost","opportunities","capacity"):
                add(key,"local_or_search" if key=="unit_price" else "input",p.get("id"))
    elif outcome in metrics.RATES:
        mode="rate"
        groups = [p for p in spec.get("plans",[]) if p.get("cohort")]
        if groups:
            for p in spec["plans"]:
                add("matched_follow_up","cohort",p.get("id"))
        else:
            add("matched_follow_up","cohort")
    elif spec.get("history") or outcome=="monthly_count":
        mode="history"
        add("matched_history","input")
    else:
        add("unit_price" if outcome=="unit_price" else "matched_observation","search")
    return dict(mode=mode, outcome=outcome, horizon=spec.get("time_horizon"), parameters=fields)


def audit(spec, result):
    """Only mark solver-consumed evidence. Separate contextual prices from real payment history."""
    layout = spec.get("parameter_plan")
    if not layout:
        return
    scenario = result.get("scenario_type")
    mode = layout["mode"]
    used = set(result.get("used_anchor_ids") or [])
    plans = {p["id"]:p for p in spec.get("plans",[]) if p.get("id")}
    bundle = spec.get("baseline_anchors") or {}
    rows = [a for a in [*(bundle.get("anchors") or []), *((spec.get("commerce") or {}).get("anchors") or [])]
            if isinstance(a,dict) and isinstance(a.get("id"),str) and a["id"] in used]
    direct = result["metric"].get("tier")=="direct"
    resolved=[]
    for field in layout["parameters"]:
        key,pid = field["name"],field["plan_id"]
        def relevant(a):
            if pid and a.get("plan_id")!=pid:
                return False
            if key=="matched_history":
                return a.get("role") in ("annual","monthly","cohort")
            if key=="matched_follow_up":
                return a.get("benchmark") in metrics.RATES or a.get("purpose")=="follow_up"
            return key in (a.get("role"),a.get("code")) or key=="matched_observation"
        pool = [a for a in rows if relevant(a)]
        ids = sorted({a["id"] for a in pool})
        state = "used" if ids else "missing"
        if key in (spec.get("constraints") or {}) or key in (spec.get("explicit_costs") or {}):
            state="supplied"
        if mode=="capacity" and key in ("daily_orders","active_workers"):
            if spec.get(key) or key=="active_workers" and spec.get("active_riders"):
                state="supplied"
        if mode in ("rate","history") and direct and not ids and not used:
            state="supplied"
        sale = plans.get(pid,{}).get("sales") or {}
        if sale and ("sales_posterior" in result.get("models_used",[]) or scenario=="sales_envelope"):
            if key=="paid_sample" or key in sale:
                state="supplied"
            elif key=="unit_contribution" or key=="unit_price" and "paid_receipts" in sale:
                state="derived"
            elif key=="unit_price":
                state="not_required"
        resolved.append(dict(field, state=state, evidence=ids))
    note = {}
    if scenario=="cash" and plans:
        prices=sum(1 for f in resolved if f["name"]=="unit_price" and f["state"]=="used")
        note=dict(zh=f"共 {len(plans)} 个方案，{prices} 个有可试算的单价。先在同一时间窗口分别记录接触人数、实付订单、退款与交付工时，再用每单实收扣除获客、渠道和交付费用。仅凭报价无法排出盈利胜率。",
                  en=f"Usable price examples cover {prices} of {len(plans)} options. Over equal windows track prospects, paid orders, refunds and delivery hours. Deduct acquisition, channel and fulfillment costs from receipts. Listings alone cannot establish profit odds.")
    elif scenario=="capacity" and layout["outcome"]=="survival":
        note=dict(zh="要核验岗位留存，先固定期初各职业的在岗名单。到期分别统计原岗、转岗、退出和失访人数，转岗单列。人均单量只能解释工作负荷。",
                  en="Freeze a starting roster for each occupation. Track same-role employment, transfers, exits and missing follow-up separately. Workload alone cannot establish retention.")
    if mode=="open" and not direct:
        names = {"zh":[], "en":[]}
        for item in bundle.get("questions",[])[:4]:
            if not isinstance(item,dict) or not all(isinstance(item.get(k),str) for k in names):
                continue
            for lang in names:
                names[lang].append(item[lang])
        if names["zh"]:
            note=dict(zh="先按相同地区、对象和观察期核对这些指标，再判断能否据此估算结果。"+"、".join(names["zh"])+"。",
                      en="Check these measures for the same region, population and period before estimating the outcome. "+", ".join(names["en"])+".")
    result["parameter_audit"]=dict(mode=mode,parameters=resolved, note=note)
