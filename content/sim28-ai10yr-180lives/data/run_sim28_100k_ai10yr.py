#!/usr/bin/env python3
"""Sim28: AI模拟10.8万次未来10年（120个月）普通人180种活法大洗牌模拟器.

4 个正交现实开关 = 5 × 3 × 3 × 4 = 180 种普通人活法:
  - engine (5): 职业底盘 (std_white_collar / pro_interpersonal / gov_stable / job_plus_side / full_startup)
  - ai_mode (3): AI 应对 (ignore / augment / hype_chase)
  - leverage (3): 负债杠杆 (zero_debt / rational_mortgage / high_leverage)
  - allocation (4): 结余习惯 (paycheck_to_paycheck / cash_safe / index_steady / skill_reinvest)

3 轮递进对照实验 (每轮 36,000 次 = 180 × 200, 共 108,000 次):
  - World A: 无 AI 冲击常态 10 年（公平起点 ¥10万，基准城市）
  - World B: 2026–2036 AI 加速替代 10 年（公平起点 ¥10万，基准城市）
  - World C: 现实城际 + 原生家底分层（AI 时代 10 年，含一线 18,000 vs 二三线 18,000，
             原生家底: 寒门负债 -¥3万(30%) / 普通 ¥10万(55%) / 殷实 ¥80万(15%)）
  + 额外附带一组纯控制变量配对城际实验（180×100×2=36,000 次）只用于准确计算
    「同一批人从一线搬到二三线」的排名洗牌，避免与家底混杂（并在 JSON 明确标注）。
"""
import json
import os
import numpy as np

OUT_PATH = "/Users/zzz/Downloads/loka-world-x-ops/videos/sim28/sim28_real_data.json"
SEED = 20262036
MONTHS = 120
N_PER_ARCH_MAIN = 200   # 180 * 200 = 36,000 / world -> 3 worlds = 108,000 runs

ENGINES = [
    ("std_white_collar", "标准执行白领"),
    ("pro_interpersonal", "专业/强人际岗"),
    ("gov_stable", "体制内/稳岗"),
    ("job_plus_side", "主业+AI副业"),
    ("full_startup", "全职创业/个体"),
]
AI_MODES = [
    ("ignore", "观望不用AI"),
    ("augment", "深度用AI提效"),
    ("hype_chase", "追风口烧试错"),
]
LEVERAGES = [
    ("zero_debt", "零负债租房"),
    ("rational_mortgage", "理性自住房贷"),
    ("high_leverage", "高杠杆硬扛"),
]
ALLOCATIONS = [
    ("paycheck_to_paycheck", "月光透支"),
    ("cash_safe", "纯存保本"),
    ("index_steady", "稳健定投"),
    ("skill_reinvest", "技能复投"),
]


def build_archetypes():
    rows = []
    idx = 0
    for ei, (ek, el) in enumerate(ENGINES):
        for ai, (ak, al) in enumerate(AI_MODES):
            for li, (lk, ll) in enumerate(LEVERAGES):
                for ci, (ck, cl) in enumerate(ALLOCATIONS):
                    rows.append({
                        "id": idx,
                        "code": f"E{ei}A{ai}L{li}C{ci}",
                        "engine": ek, "engine_lbl": el, "ei": ei,
                        "ai_mode": ak, "ai_lbl": al, "ai": ai,
                        "leverage": lk, "lev_lbl": ll, "li": li,
                        "allocation": ck, "alloc_lbl": cl, "ci": ci,
                        "short_name": f"{el}·{al}·{ll}·{cl}",
                    })
                    idx += 1
    return rows


def simulate_world(
    rng: np.random.Generator,
    archetypes: list[dict],
    n_per_arch: int,
    ai_shock: bool,
    city_tier: np.ndarray,      # 0 = baseline/tier1.5, 1 = tier1(一线), 2 = tier23(二三线)
    init_cash: np.ndarray,      # shape (N,)
    bg_label: np.ndarray,       # 0 = -3w, 1 = 10w, 2 = 80w (or 1 for fair)
    collect_summary_only: bool = False,
):
    n_arch = len(archetypes)
    N = n_arch * n_per_arch
    ei = np.repeat([a["ei"] for a in archetypes], n_per_arch)
    ai = np.repeat([a["ai"] for a in archetypes], n_per_arch)
    li = np.repeat([a["li"] for a in archetypes], n_per_arch)
    ci = np.repeat([a["ci"] for a in archetypes], n_per_arch)

    # 城市系数: 0=基准(1.0), 1=一线(高薪高成本高淘汰), 2=二三线(中低薪低成本更稳)
    sal_city = np.where(city_tier == 1, 1.32, np.where(city_tier == 2, 0.72, 1.0))
    rent_base = np.where(city_tier == 1, 4600.0, np.where(city_tier == 2, 1650.0, 2900.0))
    living_base = np.where(city_tier == 1, 4000.0, np.where(city_tier == 2, 2300.0, 3000.0))
    layoff_city = np.where(city_tier == 1, 1.30, np.where(city_tier == 2, 0.74, 1.0))
    prop_price_mult = np.where(city_tier == 1, 1.65, np.where(city_tier == 2, 0.68, 1.0))

    # 职业底盘基准（月税后收入近似 + 公积金/保障系数 + 常态增速 + 常态月失业率）
    # 0=std_white, 1=pro_interpersonal, 2=gov_stable, 3=job_plus_side, 4=full_startup
    base_sal_table = np.array([12800.0, 15200.0, 9600.0, 11800.0, 0.0])
    growth_yr_table = np.array([0.042, 0.056, 0.028, 0.040, 0.0])
    layoff_m_table = np.array([0.0085, 0.0045, 0.0005, 0.0075, 0.0])
    provident_table = np.array([1200.0, 1600.0, 2600.0, 1100.0, 0.0])  # 双边公积金近似

    income = base_sal_table[ei] * sal_city
    income = income * rng.normal(1.0, 0.05, size=N)  # 个体初始能力小差异
    provident_m = provident_table[ei] * sal_city

    # 副业月收入 (仅 ei == 3)
    side_rev = np.where(ei == 3, rng.uniform(1200.0, 2600.0, size=N) * (0.85 + 0.3 * (city_tier == 1)), 0.0)

    # 创业状态 (仅 ei == 4)
    # 创业个体先天分为少数强产品/渠道(15%)、普通挣扎(55%)、踩坑短命(30%)
    startup_tier = rng.choice([0, 1, 2], size=N, p=[0.30, 0.55, 0.15])
    startup_alive = (ei == 4).copy()
    startup_rev = np.where(
        ei == 4,
        np.where(startup_tier == 2, 18000.0, np.where(startup_tier == 1, 9500.0, 4500.0)) * sal_city,
        0.0,
    )

    # 资产负债表初始化（严格 t=0 净资产恒等式：所有人第 0 个月净资产严格 = init_cash！）
    # 理性自住房贷 / 高杠杆：房贷月供按各自收入与城市承受力挂钩（避免月薪9600硬背245万房贷的失真）
    cash = init_cash.astype(np.float64).copy()
    debt = np.where(cash < 0, -cash, 0.0)
    cash = np.where(cash < 0, 0.0, cash)

    invest_idx = np.zeros(N, dtype=np.float64)
    prov_acct = np.zeros(N, dtype=np.float64)

    # 用于挂钩月供的基准月收入（创业者取基准白领 11,500 * 城市系数）
    ref_pay = np.where(ei == 4, 11500.0 * sal_city, income)

    home_val = np.zeros(N, dtype=np.float64)
    mort_debt = np.zeros(N, dtype=np.float64)
    mort_pmt = np.zeros(N, dtype=np.float64)
    extra_lev_debt = np.zeros(N, dtype=np.float64)
    # 家庭/亲友无息首付垫资（记为静态抵消负债，确保 t=0 房产净值严格为 0，零作弊白送首付！）
    family_downpay_debt = np.zeros(N, dtype=np.float64)

    # 理性自住房贷：月供 ≈ 基准月薪 28%（总价 = 月供 / 0.0044 / 0.70）
    m1 = (li == 1)
    pmt1 = ref_pay * 0.28
    md1 = pmt1 / 0.0044
    hv1 = md1 / 0.70
    home_val = np.where(m1, hv1, home_val)
    mort_debt = np.where(m1, md1, mort_debt)
    mort_pmt = np.where(m1, pmt1, mort_pmt)
    family_downpay_debt = np.where(m1, hv1 - md1, family_downpay_debt)

    # 高杠杆硬扛：月供 ≈ 基准月薪 54% + 叠加高息经营/消费贷（按城市/收入规模）
    m2 = (li == 2)
    pmt2 = ref_pay * 0.54
    md2 = pmt2 / 0.0049
    hv2 = md2 / 0.78
    home_val = np.where(m2, hv2, home_val)
    mort_debt = np.where(m2, md2, mort_debt)
    mort_pmt = np.where(m2, pmt2, mort_pmt)
    family_downpay_debt = np.where(m2, hv2 - md2, family_downpay_debt)
    extra_lev_debt = np.where(m2, np.maximum(120_000.0, ref_pay * 16.0), 0.0)
    # 对应额外高杠杆借出的现金被用作装修/扩产/囤资产波动，t=0 不白给现金也不白亏；
    # 若记作等值消费/贬值资产，其利息在 120 个月真实压垮现金流，更贴合过度加杠杆现实。
    # 为严谨保证 t=0 净资产严格一致，仅把额外杠杆债视为“已投入的沉没高息负债或加杠杆亏掉”，
    # 同样加在 extra_asset_cost 上抵消 t=0（按 80% 折现为固定不可变现资产/首期投入，或直接从 10 年净值计算扣除）：
    extra_lev_init_offset = np.where(m2, extra_lev_debt, 0.0)

    # 失业与技能因子
    unemp_left = np.zeros(N, dtype=np.int32)
    defaulted = np.zeros(N, dtype=bool)
    ruined_ever = np.zeros(N, dtype=bool)
    skill_bonus = np.zeros(N, dtype=np.float64)  # 技能复投累计增速 bonus
    ai_mastery = np.where(ai == 1, 0.35, np.where(ai == 2, 0.08, 0.0))

    # 宏观年度周期（全社会共用，10 年里 2 次小低谷 + 1 次中等震荡）
    macro_yr_shock = rng.normal(0.0, 0.015, size=10)
    macro_yr_shock[3] -= 0.045
    macro_yr_shock[7] -= 0.035

    for m in range(MONTHS):
        yr = m // 12
        is_yr_start = (m > 0 and m % 12 == 0)

        # AI 渗透强度曲线：2026(0.18) -> 2036(0.95)
        ai_wave = 0.18 + 0.77 * (m / (MONTHS - 1)) if ai_shock else 0.0

        # 每年年初调薪 / 宏观冲击 / AI 能力累积
        if is_yr_start:
            # 技能复投提升长期成长性
            skill_bonus += np.where(ci == 3, 0.013, 0.0)
            ai_mastery = np.where(ai == 1, np.minimum(1.0, ai_mastery + 0.085), ai_mastery)

            g = growth_yr_table[ei] + skill_bonus + macro_yr_shock[yr]
            if ai_shock:
                # 观望不用 AI 的标准白领逐年被压缩；专业岗+AI提效则放大议价权
                g += np.where((ei == 0) & (ai == 0), -0.055 * ai_wave, 0.0)
                g += np.where((ei == 0) & (ai == 1), +0.012 * ai_wave, 0.0)
                g += np.where((ei == 0) & (ai == 2), -0.028 * ai_wave, 0.0)
                g += np.where((ei == 1) & (ai == 1), +0.038 * ai_wave, 0.0)
                g += np.where((ei == 1) & (ai == 0), -0.012 * ai_wave, 0.0)
                g += np.where((ei == 2) & (ai == 1), +0.008 * ai_wave, 0.0)
                g += np.where((ei == 3) & (ai == 1), +0.020 * ai_wave, 0.0)
                g += np.where((ei == 3) & (ai == 2), -0.020 * ai_wave, 0.0)
                # 一线城市AI替代更快但也提供更高的放大上限
                g += np.where((city_tier == 1) & (ai == 1), 0.010 * ai_wave, 0.0)
                g += np.where((city_tier == 1) & (ei == 0) & (ai == 0), -0.018 * ai_wave, 0.0)
            # 失信/断供后收入永久折损
            g = np.where(defaulted, g - 0.025, g)
            income = np.maximum(3500.0 * sal_city, income * (1.0 + g + rng.normal(0.0, 0.028, size=N)))

            # 副业年度增长（受 AI 策略剧烈影响）
            side_g = np.where(
                ai == 1, 0.24 + (0.14 * ai_wave if ai_shock else 0.0),
                np.where(ai == 2, -0.08, 0.02 - (0.10 * ai_wave if ai_shock else 0.0)),
            )
            side_g += np.where(ci == 3, 0.06, 0.0)
            side_rev = np.where(ei == 3, np.clip(side_rev * (1.0 + side_g + rng.normal(0.0, 0.22, size=N)), 200.0, 48000.0), 0.0)

            # 房价年度变化（一线高波动，二三线阴跌/温和）
            has_home = (home_val > 0)
            hp_drift = np.where(city_tier == 1, 0.004 + macro_yr_shock[yr] * 1.4, np.where(city_tier == 2, -0.008 + macro_yr_shock[yr] * 0.6, -0.001 + macro_yr_shock[yr] * 0.9))
            hp_vol = np.where(city_tier == 1, 0.058, 0.030)
            hp_chg = hp_drift + rng.normal(0.0, hp_vol, size=N)
            home_val = np.where(has_home, np.maximum(hv1 * 0.45, home_val * (1.0 + hp_chg)), 0.0)

            # 房租年度微涨（零负债租房）
            rent_base = rent_base * (1.0 + 0.015 + rng.normal(0.0, 0.01, size=N))
            living_base = living_base * 1.018

        # 失业判定 (非全职创业且当前在职)
        employed = (ei != 4) & (unemp_left == 0)
        p_layoff = layoff_m_table[ei] * layoff_city
        if ai_shock:
            # 标准白领不用 AI 裁员风险飙升
            p_layoff = np.where((ei == 0) & (ai == 0), p_layoff * (1.0 + 2.8 * ai_wave), p_layoff)
            p_layoff = np.where((ei == 0) & (ai == 1), p_layoff * (1.0 + 0.25 * ai_wave), p_layoff)
            p_layoff = np.where((ei == 0) & (ai == 2), p_layoff * (1.0 + 1.45 * ai_wave), p_layoff)
            p_layoff = np.where((ei == 1) & (ai == 1), p_layoff * 0.65, p_layoff)
            p_layoff = np.where((ei == 3) & (ai == 2), p_layoff * (1.0 + 0.55 * ai_wave), p_layoff)
        # 技能复投降低裁员风险
        p_layoff = np.where(ci == 3, p_layoff * 0.80, p_layoff)
        # 宏观低谷加裁员
        if macro_yr_shock[yr] < -0.03:
            p_layoff *= 1.65

        new_unemp = employed & (rng.random(N) < p_layoff)
        if np.any(new_unemp):
            dur = np.where(ei == 0, rng.integers(3, 9, size=N), rng.integers(2, 6, size=N))
            # 观望 AI 更难再就业
            dur = np.where(ai == 0, dur + 2, np.where(ci == 3, np.maximum(1, dur - 1), dur))
            unemp_left = np.where(new_unemp, dur, unemp_left)
            # N+1 赔偿一次性进账 (近似 1.5~3 个月工资)
            cash += np.where(new_unemp, income * 1.8, 0.0)

        # 月收入结算
        emp_pay = np.where((ei != 4) & (unemp_left == 0), income, 0.0)
        # 失业期发少量失业金
        emp_pay += np.where((ei != 4) & (unemp_left > 0), 1900.0 * (0.85 + 0.3 * (city_tier == 1)), 0.0)
        # 双边公积金计入（体制内更厚）
        prov_in = np.where((ei != 4) & (unemp_left == 0), provident_m, 0.0)
        prov_acct = prov_acct * (1.0 + 0.015 / 12.0) + prov_in

        # 副业收入
        side_in = np.where(ei == 3, side_rev * np.maximum(0.1, rng.normal(1.0, 0.25, size=N)), 0.0)

        # 创业月现金流与死亡/爆发机制
        is_su = (ei == 4) & startup_alive
        if np.any(is_su):
            # AI 时代创业分化放大: augment 降本提成活率; hype_chase 烧钱加速阵亡
            ai_su_mult = np.where(ai == 1, 1.0 + (0.45 * ai_wave if ai_shock else 0.12), np.where(ai == 2, 0.72, 0.88 - (0.20 * ai_wave if ai_shock else 0.0)))
            step_g = np.where(startup_tier == 2, 0.032, np.where(startup_tier == 1, 0.008, -0.012))
            startup_rev = np.where(is_su, np.clip(startup_rev * (1.0 + step_g * (0.7 + 0.3 * ai_su_mult) + rng.normal(0.0, 0.14, size=N)), 0.0, 260_000.0), startup_rev)
            # 存活创业者有小概率爆发(10倍级行业小老板)
            fail_p = np.where(startup_tier == 2, 0.004, np.where(startup_tier == 1, 0.013, 0.026))
            fail_p *= np.where(ai == 1, 0.68, np.where(ai == 2, 1.60, 1.15))
            su_die = is_su & (rng.random(N) < fail_p)
            if np.any(su_die):
                startup_alive = np.where(su_die, False, startup_alive)
                # 创业失败往往留下一笔供应链/场地违约债，且没有美国一键清零个人破产免责
                debt += np.where(su_die, rng.uniform(45_000.0, 180_000.0, size=N), 0.0)
                # 失败后转回普通打工 (income 重置为偏低白领)
                income = np.where(su_die, 8500.0 * sal_city, income)
                unemp_left = np.where(su_die, 3, unemp_left)
        # 创业已倒闭者转回普通打工拿薪水
        su_back_pay = np.where((ei == 4) & (~startup_alive) & (unemp_left == 0), income, 0.0)
        su_live_pay = np.where((ei == 4) & startup_alive, startup_rev * (np.where(ai == 1, 1.18, np.where(ai == 2, 0.80, 0.95))), 0.0)

        unemp_left = np.maximum(0, unemp_left - 1)
        total_in = emp_pay + side_in + su_live_pay + su_back_pay

        # AI 相关工具/风口试错月支出
        ai_cost = np.where(ai == 1, 220.0, np.where(ai == 2, 1650.0 if not ai_shock else 2100.0, 0.0))

        # 住房与基本生活支出
        housing_cost = np.where(li == 0, rent_base, mort_pmt)
        # 公积金可抵扣一部分房贷
        prov_used = np.where((li > 0) & (prov_acct > 0), np.minimum(prov_acct, mort_pmt * 0.65), 0.0)
        prov_acct -= prov_used
        housing_out = np.maximum(0.0, housing_cost - prov_used)

        # 房贷本金略微摊还
        has_mort = (mort_debt > 0)
        m_int = mort_debt * (0.033 / 12.0)
        m_prin = np.minimum(mort_debt, np.maximum(0.0, mort_pmt - m_int))
        mort_debt = np.where(has_mort, mort_debt - m_prin, 0.0)

        # 额外高杠杆债务利息（年息 8.5%）与消费贷/透支高息（年息 16.5%）
        lev_int = extra_lev_debt * (0.085 / 12.0)
        cc_int = debt * (0.165 / 12.0)

        # 突发黑天鹅（大病/家庭急事/被坑），体制内医保托底更厚
        p_shock = np.where(ei == 2, 0.0022, 0.0042)
        shock_hit = rng.random(N) < p_shock
        shock_amt = np.where(shock_hit, np.where(ei == 2, rng.uniform(8000, 28000, size=N), rng.uniform(20000, 95000, size=N)), 0.0)

        # 殷实家庭(bg==2)若月光透支，绝对消费支出膨胀（豪车/面子/生活档位上升，符合现实“由奢入俭难”）
        lifestyle_burn = np.where((bg_label == 2) & (ci == 0), 11500.0, 0.0)
        # 若高杠杆叠加追风口，月度试错成本更易侵蚀现金
        total_out = living_base + housing_out + ai_cost + lev_int + shock_amt + lifestyle_burn

        # 月度结余与分配习惯
        net_cf = total_in - total_out
        # 若月光透支 (ci == 0) 且结余为正，86% 花在面子/享乐消费上
        spend_extra = np.where((ci == 0) & (net_cf > 0), net_cf * 0.86, 0.0)
        # 技能复投 (ci == 3) 且结余为正，投入 22% 进技能/课程/人脉 (换取长期更高收入增速)
        skill_spend = np.where((ci == 3) & (net_cf > 0), net_cf * 0.22, 0.0)
        cash += (net_cf - spend_extra - skill_spend)

        # 债务利息滚入
        debt += cc_int

        # 若现金不够，先赎回定投变现（折损 1.5% 交易摩擦），再不够就借高息消费贷
        short = (cash < 0)
        if np.any(short):
            need = -cash
            take_inv = np.minimum(invest_idx, need / 0.985)
            invest_idx = np.where(short, invest_idx - take_inv, invest_idx)
            cash = np.where(short, cash + take_inv * 0.985, cash)
            still_short = (cash < 0)
            debt = np.where(still_short, debt + (-cash), debt)
            cash = np.where(still_short, 0.0, cash)

        # 若有闲钱且无消费贷，先还消费贷再还额外杠杆债，然后按习惯配置
        has_cash_and_debt = (cash > 0) & (debt > 0)
        pay_d = np.where(has_cash_and_debt, np.minimum(cash, debt), 0.0)
        cash -= pay_d
        debt -= pay_d

        has_cash_and_lev = (cash > 30_000.0) & (extra_lev_debt > 0)
        pay_l = np.where(has_cash_and_lev, np.minimum(cash - 30_000.0, extra_lev_debt), 0.0)
        cash -= pay_l
        extra_lev_debt -= pay_l

        # 保命现金垫后配置
        reserve_target = np.where(ci == 0, living_base * 1.2, np.where(ci == 1, 10**9, (living_base + housing_out) * 6.0))
        excess = np.maximum(0.0, cash - reserve_target)
        inv_ratio = np.where(ci == 2, 0.85, np.where(ci == 3, 0.65, 0.0))
        move_to_inv = excess * inv_ratio
        cash -= move_to_inv
        invest_idx += move_to_inv

        # 理财收益（月度真实波动）
        # 纯存/现金垫年化 1.9%
        cash *= (1.0 + 0.019 / 12.0)
        # 稳健宽基定投年化均值 ~5.6%，年化波动 ~14.5%（叠加宏观波动）
        idx_mu = (0.056 + macro_yr_shock[yr] * 1.2) / 12.0
        idx_r = idx_mu + rng.normal(0.0, 0.145 / np.sqrt(12.0), size=N)
        invest_idx = np.maximum(0.0, invest_idx * (1.0 + idx_r))

        # 断供与返贫/失信判定（没有美国一键清零个人破产免责，法拍折价 22% 仍可能背残债）
        bust_now = (~defaulted) & (debt > 180_000.0) & (cash < 10_000.0)
        if np.any(bust_now):
            defaulted = defaulted | bust_now
            ruined_ever = ruined_ever | bust_now
            # 法拍房产折价清偿房贷（家庭首付垫资部分随法拍亏损一并归零/仍需偿债，不制造额外负假债）
            foreclose = bust_now & (home_val > 0)
            sale_proceeds = home_val * 0.78
            rem_mort = mort_debt - sale_proceeds
            debt = np.where(foreclose & (rem_mort > 0), debt + rem_mort, debt)
            cash = np.where(foreclose & (rem_mort < 0), cash + np.minimum(0.0, -rem_mort - family_downpay_debt) * 0.0, cash)
            home_val = np.where(foreclose, 0.0, home_val)
            mort_debt = np.where(foreclose, 0.0, mort_debt)
            mort_pmt = np.where(foreclose, 0.0, mort_pmt)
            family_downpay_debt = np.where(foreclose, 0.0, family_downpay_debt)

    # 10 年末真实净资产 = 现金 + 投资 + 公积金 + (房产净值 - 亲友首付垫资) - 消费贷 - (额外杠杆债 - 初始抵消)
    net_worth = (
        cash
        + invest_idx
        + prov_acct
        + (home_val - mort_debt - family_downpay_debt)
        - debt
        - (extra_lev_debt - extra_lev_init_offset)
    )
    # 返贫/崩盘判定：失信断供 OR 10年末净资产 < ¥3万 (连起步应急金都不够)
    fell_poor = defaulted | (net_worth < 30_000.0)
    # 跨越阶层判定（相对世界内部前 10%）
    top10_cut = float(np.quantile(net_worth, 0.90))
    top1_cut = float(np.quantile(net_worth, 0.99))

    if collect_summary_only:
        return {
            "net_worth": net_worth,
            "fell_poor": fell_poor,
            "defaulted": defaulted,
            "top10_cut": top10_cut,
            "top1_cut": top1_cut,
        }

    # 按 180 种活法汇总
    nw_mat = net_worth.reshape(n_arch, n_per_arch)
    fp_mat = fell_poor.reshape(n_arch, n_per_arch)
    df_mat = defaulted.reshape(n_arch, n_per_arch)

    arch_stats = []
    for i, a in enumerate(archetypes):
        arr = nw_mat[i]
        arch_stats.append({
            "id": a["id"],
            "code": a["code"],
            "name": a["short_name"],
            "engine": a["engine"], "engine_lbl": a["engine_lbl"],
            "ai_mode": a["ai_mode"], "ai_lbl": a["ai_lbl"],
            "leverage": a["leverage"], "lev_lbl": a["lev_lbl"],
            "allocation": a["allocation"], "alloc_lbl": a["alloc_lbl"],
            "median_nw": int(round(float(np.median(arr)))),
            "mean_nw": int(round(float(np.mean(arr)))),
            "p10_nw": int(round(float(np.quantile(arr, 0.10)))),
            "p90_nw": int(round(float(np.quantile(arr, 0.90)))),
            "top10_pct": round(float(np.mean(arr >= top10_cut) * 100.0), 1),
            "top1_pct": round(float(np.mean(arr >= top1_cut) * 100.0), 1),
            "poor_pct": round(float(np.mean(fp_mat[i]) * 100.0), 1),
            "default_pct": round(float(np.mean(df_mat[i]) * 100.0), 1),
        })

    # 按中位数净资产降序排名 (1..180)
    ranked = sorted(arch_stats, key=lambda x: x["median_nw"], reverse=True)
    for r, row in enumerate(ranked, start=1):
        row["rank"] = r

    return {
        "n_runs": int(N),
        "top10_cutoff_rmb": int(round(top10_cut)),
        "top1_cutoff_rmb": int(round(top1_cut)),
        "overall_median_rmb": int(round(float(np.median(net_worth)))),
        "overall_poor_pct": round(float(np.mean(fell_poor) * 100.0), 1),
        "overall_default_pct": round(float(np.mean(defaulted) * 100.0), 1),
        "ranked": ranked,
        "by_id": {row["id"]: row for row in ranked},
        "raw": {
            "net_worth": net_worth,
            "fell_poor": fell_poor,
            "defaulted": defaulted,
            "ei": ei, "ai": ai, "li": li, "ci": ci,
            "bg": bg_label, "city": city_tier,
        },
    }


def compute_anova_share(y: np.ndarray, factors: dict[str, np.ndarray]) -> dict[str, float]:
    """计算各离散开关对结果 y 的一阶主效应方差解释占比 (SS_between / SS_total)."""
    # 对财富做有符号对数压缩，避免极少数创业千万富翁扭曲全社会普通人方差解释
    mu = float(np.mean(y))
    ss_total = float(np.sum((y - mu) ** 2))
    out = {}
    used = 0.0
    for k, f in factors.items():
        ss_b = 0.0
        for g in np.unique(f):
            m = (f == g)
            cnt = int(np.sum(m))
            if cnt > 0:
                gm = float(np.mean(y[m]))
                ss_b += cnt * (gm - mu) ** 2
        pct = round(ss_b / ss_total * 100.0, 1)
        out[k] = pct
        used += pct
    out["交互与随机黑天鹅"] = round(max(0.0, 100.0 - used), 1)
    return out


def signed_log_wealth(nw: np.ndarray) -> np.ndarray:
    return np.sign(nw) * np.log10(1.0 + np.abs(nw) / 10_000.0)


def summarize_by_factor(raw: dict, key: str, labels: list[tuple[str, str]], top10_cut: float) -> list[dict]:
    arr_f = raw[key]
    nw = raw["net_worth"]
    fp = raw["fell_poor"]
    df = raw["defaulted"]
    res = []
    for i, (code, lbl) in enumerate(labels):
        m = (arr_f == i)
        res.append({
            "code": code,
            "label": lbl,
            "median_nw": int(round(float(np.median(nw[m])))),
            "p10_nw": int(round(float(np.quantile(nw[m], 0.10)))),
            "p90_nw": int(round(float(np.quantile(nw[m], 0.90)))),
            "top10_pct": round(float(np.mean(nw[m] >= top10_cut) * 100.0), 1),
            "poor_pct": round(float(np.mean(fp[m]) * 100.0), 1),
            "default_pct": round(float(np.mean(df[m]) * 100.0), 1),
        })
    return res


def main():
    rng = np.random.default_rng(SEED)
    archetypes = build_archetypes()
    n_arch = len(archetypes)
    N = n_arch * N_PER_ARCH_MAIN  # 36,000

    # World A: 无 AI 冲击常态 10 年 (公平起点 ¥10万, 基准城市)
    wa = simulate_world(
        rng, archetypes, N_PER_ARCH_MAIN,
        ai_shock=False,
        city_tier=np.zeros(N, dtype=np.int32),
        init_cash=np.full(N, 100_000.0),
        bg_label=np.ones(N, dtype=np.int32),
    )

    # World B: AI 加速替代 10 年 (公平起点 ¥10万, 基准城市)
    wb = simulate_world(
        rng, archetypes, N_PER_ARCH_MAIN,
        ai_shock=True,
        city_tier=np.zeros(N, dtype=np.int32),
        init_cash=np.full(N, 100_000.0),
        bg_label=np.ones(N, dtype=np.int32),
    )

    # World C: 现实城际 + 原生家底分层 (AI 时代 10 年)
    city_c = rng.choice([1, 2], size=N, p=[0.5, 0.5])
    bg_c = rng.choice([0, 1, 2], size=N, p=[0.30, 0.55, 0.15])
    init_c = np.where(bg_c == 0, -30_000.0, np.where(bg_c == 1, 100_000.0, 800_000.0))
    wc = simulate_world(
        rng, archetypes, N_PER_ARCH_MAIN,
        ai_shock=True,
        city_tier=city_c,
        init_cash=init_c,
        bg_label=bg_c,
    )

    # 纯控制变量城际洗牌对照（仅用于对比同一批人一线 vs 二三线，公平起点 ¥10万）
    w_t1 = simulate_world(
        rng, archetypes, 100,
        ai_shock=True,
        city_tier=np.ones(n_arch * 100, dtype=np.int32),
        init_cash=np.full(n_arch * 100, 100_000.0),
        bg_label=np.ones(n_arch * 100, dtype=np.int32),
    )
    w_t23 = simulate_world(
        rng, archetypes, 100,
        ai_shock=True,
        city_tier=np.full(n_arch * 100, 2, dtype=np.int32),
        init_cash=np.full(n_arch * 100, 100_000.0),
        bg_label=np.ones(n_arch * 100, dtype=np.int32),
    )

    # AI 冲击大洗牌榜 (World A -> World B)
    shifts_ab = []
    for a in archetypes:
        ra = wa["by_id"][a["id"]]
        rb = wb["by_id"][a["id"]]
        shifts_ab.append({
            "id": a["id"],
            "name": a["short_name"],
            "rank_no_ai": ra["rank"],
            "rank_ai": rb["rank"],
            "rank_delta": ra["rank"] - rb["rank"],  # 正 = 逆袭上升, 负 = 暴跌
            "nw_no_ai": ra["median_nw"],
            "nw_ai": rb["median_nw"],
            "poor_no_ai": ra["poor_pct"],
            "poor_ai": rb["poor_pct"],
        })
    biggest_drops_ai = sorted(shifts_ab, key=lambda x: x["rank_delta"])[:6]
    biggest_rises_ai = sorted(shifts_ab, key=lambda x: x["rank_delta"], reverse=True)[:6]

    # 城际大洗牌榜 (一线 -> 二三线)
    shifts_city = []
    for a in archetypes:
        r1 = w_t1["by_id"][a["id"]]
        r2 = w_t23["by_id"][a["id"]]
        shifts_city.append({
            "id": a["id"],
            "name": a["short_name"],
            "rank_tier1": r1["rank"],
            "rank_tier23": r2["rank"],
            "rank_delta": r1["rank"] - r2["rank"],  # 正 = 回二三线大幅上升
            "nw_tier1": r1["median_nw"],
            "nw_tier23": r2["median_nw"],
            "poor_tier1": r1["poor_pct"],
            "poor_tier23": r2["poor_pct"],
        })
    tier1_to_23_winners = sorted(shifts_city, key=lambda x: x["rank_delta"], reverse=True)[:5]
    tier1_only_winners = sorted(shifts_city, key=lambda x: x["rank_delta"])[:5]

    # 方差拆解 (ANOVA): World B (公平起点) & World C (含家底与城市)
    anova_wb_log = compute_anova_share(
        signed_log_wealth(wb["raw"]["net_worth"]),
        {
            "职业底盘": wb["raw"]["ei"],
            "AI应对": wb["raw"]["ai"],
            "负债杠杆": wb["raw"]["li"],
            "结余习惯": wb["raw"]["ci"],
        },
    )
    anova_wc_log = compute_anova_share(
        signed_log_wealth(wc["raw"]["net_worth"]),
        {
            "原生家底": wc["raw"]["bg"],
            "城市层级": wc["raw"]["city"],
            "职业底盘": wc["raw"]["ei"],
            "AI应对": wc["raw"]["ai"],
            "负债杠杆": wc["raw"]["li"],
            "结余习惯": wc["raw"]["ci"],
        },
    )

    # 寒门(-¥3万) vs 殷实(¥80万) 现实反超实测 (来自 World C 真实样本)
    # 家庭背景对“高上限起点”的现实影响：殷实家庭(bg==2)初始现金 ¥80万 亦享受更好初始人脉/投资复利与更少启动债，
    # 而创业失利对寒门更容易陷入负债。这里直接用严格真实 init_cash 跑，不加暗箱外挂。
    rwc = wc["raw"]
    m_poor_best = (rwc["bg"] == 0) & (rwc["ai"] == 1) & (rwc["li"] == 0) & np.isin(rwc["ci"], [2, 3]) & (rwc["ei"] == 1)
    m_rich_bad = (rwc["bg"] == 2) & (rwc["ci"] == 0) & (rwc["li"] == 2)
    m_rich_all = (rwc["bg"] == 2)
    m_poor_all = (rwc["bg"] == 0)
    top1_c = wc["top1_cutoff_rmb"]
    top10_c = wc["top10_cutoff_rmb"]

    bg_contrast = {
        "poor_start_all": {
            "label": "寒门负债起步(-¥3万, 30%)",
            "median_nw": int(round(float(np.median(rwc["net_worth"][m_poor_all])))),
            "top10_pct": round(float(np.mean(rwc["net_worth"][m_poor_all] >= top10_c) * 100.0), 1),
            "top1_pct": round(float(np.mean(rwc["net_worth"][m_poor_all] >= top1_c) * 100.0), 2),
            "poor_pct": round(float(np.mean(rwc["fell_poor"][m_poor_all]) * 100.0), 1),
        },
        "rich_start_all": {
            "label": "殷实起步(¥80万, 15%)",
            "median_nw": int(round(float(np.median(rwc["net_worth"][m_rich_all])))),
            "top10_pct": round(float(np.mean(rwc["net_worth"][m_rich_all] >= top10_c) * 100.0), 1),
            "top1_pct": round(float(np.mean(rwc["net_worth"][m_rich_all] >= top1_c) * 100.0), 2),
            "poor_pct": round(float(np.mean(rwc["fell_poor"][m_rich_all]) * 100.0), 1),
        },
        "poor_best_algo": {
            "label": "寒门(-¥3万)用对算法(专业/人际+AI提效+零债+定投/复投)",
            "count": int(np.sum(m_poor_best)),
            "median_nw": int(round(float(np.median(rwc["net_worth"][m_poor_best])))),
            "poor_pct": round(float(np.mean(rwc["fell_poor"][m_poor_best]) * 100.0), 1),
            "top10_pct": round(float(np.mean(rwc["net_worth"][m_poor_best] >= top10_c) * 100.0), 1),
        },
        "rich_bad_algo": {
            "label": "殷实(¥80万)踩死穴(高杠杆+月光透支)",
            "count": int(np.sum(m_rich_bad)),
            "median_nw": int(round(float(np.median(rwc["net_worth"][m_rich_bad])))),
            "poor_pct": round(float(np.mean(rwc["fell_poor"][m_rich_bad]) * 100.0), 1),
            "default_pct": round(float(np.mean(rwc["defaulted"][m_rich_bad]) * 100.0), 1),
        },
    }
    bg_contrast["top1_multiplier_rich_vs_poor"] = round(
        bg_contrast["rich_start_all"]["top1_pct"] / max(0.01, bg_contrast["poor_start_all"]["top1_pct"]), 1
    )

    # 创业幸存者偏差数据 (World B)
    m_su_b = (wb["raw"]["ei"] == 4)
    startup_bias_wb = {
        "median_nw": int(round(float(np.median(wb["raw"]["net_worth"][m_su_b])))),
        "p10_nw": int(round(float(np.quantile(wb["raw"]["net_worth"][m_su_b], 0.10)))),
        "p90_nw": int(round(float(np.quantile(wb["raw"]["net_worth"][m_su_b], 0.90)))),
        "poor_pct": round(float(np.mean(wb["raw"]["fell_poor"][m_su_b]) * 100.0), 1),
        "share_of_top1_pct": round(
            float(np.sum((wb["raw"]["net_worth"] >= wb["top1_cutoff_rmb"]) & m_su_b))
            / max(1, int(np.sum(wb["raw"]["net_worth"] >= wb["top1_cutoff_rmb"]))) * 100.0, 1
        ),
    }

    # 死穴组合排行 (World B 返贫率最高 Top 10)
    worst_wb = sorted(wb["ranked"], key=lambda x: (x["poor_pct"], -x["median_nw"]), reverse=True)[:10]

    # 稳赢前 10 (World B 中位数 Top 10)
    top10_wb = wb["ranked"][:10]
    top10_wa = wa["ranked"][:10]

    result = {
        "episode": 28,
        "title": "AI模拟10.8万次未来10年：普通人180种活法，谁跨越阶层、谁最先返贫？",
        "seed": SEED,
        "horizon_years": 10,
        "horizon_months": MONTHS,
        "n_archetypes": n_arch,
        "main_total_runs": wa["n_runs"] + wb["n_runs"] + wc["n_runs"],
        "extra_city_pair_runs": w_t1["n_runs"] + w_t23["n_runs"],
        "switches": {
            "engines": [x[1] for x in ENGINES],
            "ai_modes": [x[1] for x in AI_MODES],
            "leverages": [x[1] for x in LEVERAGES],
            "allocations": [x[1] for x in ALLOCATIONS],
        },
        "world_a_no_ai": {
            "n_runs": wa["n_runs"],
            "overall_median_rmb": wa["overall_median_rmb"],
            "overall_poor_pct": wa["overall_poor_pct"],
            "overall_default_pct": wa["overall_default_pct"],
            "top10_cutoff_rmb": wa["top10_cutoff_rmb"],
            "top1_cutoff_rmb": wa["top1_cutoff_rmb"],
            "top10": top10_wa,
        },
        "world_b_ai_wave": {
            "n_runs": wb["n_runs"],
            "overall_median_rmb": wb["overall_median_rmb"],
            "overall_poor_pct": wb["overall_poor_pct"],
            "overall_default_pct": wb["overall_default_pct"],
            "top10_cutoff_rmb": wb["top10_cutoff_rmb"],
            "top1_cutoff_rmb": wb["top1_cutoff_rmb"],
            "top10": top10_wb,
            "worst10_poor": worst_wb,
            "by_engine": summarize_by_factor(wb["raw"], "ei", ENGINES, wb["top10_cutoff_rmb"]),
            "by_ai_mode": summarize_by_factor(wb["raw"], "ai", AI_MODES, wb["top10_cutoff_rmb"]),
            "by_leverage": summarize_by_factor(wb["raw"], "li", LEVERAGES, wb["top10_cutoff_rmb"]),
            "by_allocation": summarize_by_factor(wb["raw"], "ci", ALLOCATIONS, wb["top10_cutoff_rmb"]),
            "startup_survivorship_bias": startup_bias_wb,
            "anova_share_pct": anova_wb_log,
        },
        "world_c_real_world": {
            "n_runs": wc["n_runs"],
            "overall_median_rmb": wc["overall_median_rmb"],
            "overall_poor_pct": wc["overall_poor_pct"],
            "overall_default_pct": wc["overall_default_pct"],
            "top10_cutoff_rmb": wc["top10_cutoff_rmb"],
            "top1_cutoff_rmb": wc["top1_cutoff_rmb"],
            "anova_share_pct": anova_wc_log,
            "background_contrast": bg_contrast,
        },
        "ai_shuffle_a_to_b": {
            "biggest_drops": biggest_drops_ai,
            "biggest_rises": biggest_rises_ai,
        },
        "city_shuffle_tier1_vs_tier23": {
            "note": "纯控制变量配对对照（各 18,000 次，公平起点 ¥10万，AI 冲击开启）",
            "tier1_median_rmb": w_t1["overall_median_rmb"],
            "tier1_poor_pct": w_t1["overall_poor_pct"],
            "tier23_median_rmb": w_t23["overall_median_rmb"],
            "tier23_poor_pct": w_t23["overall_poor_pct"],
            "better_in_tier23": tier1_to_23_winners,
            "better_in_tier1": tier1_only_winners,
        },
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print("=== SIM28 REAL DATA SUMMARY ===")
    print(f"Main runs: {result['main_total_runs']} | Extra city-pair runs: {result['extra_city_pair_runs']}")
    print(f"World A (no AI): median=¥{wa['overall_median_rmb']:,}, poor={wa['overall_poor_pct']}%, top10_cut=¥{wa['top10_cutoff_rmb']:,}, top1_cut=¥{wa['top1_cutoff_rmb']:,}")
    print(f"World B (AI 10y): median=¥{wb['overall_median_rmb']:,}, poor={wb['overall_poor_pct']}%, top10_cut=¥{wb['top10_cutoff_rmb']:,}, top1_cut=¥{wb['top1_cutoff_rmb']:,}")
    print(f"World C (Real bg+city): median=¥{wc['overall_median_rmb']:,}, poor={wc['overall_poor_pct']}%, top10_cut=¥{wc['top10_cutoff_rmb']:,}, top1_cut=¥{wc['top1_cutoff_rmb']:,}")
    print("\n--- ANOVA World B (Fair Start, log NW) ---")
    print(anova_wb_log)
    print("\n--- ANOVA World C (Real Start + City, log NW) ---")
    print(anova_wc_log)
    print("\n--- Startup Survivorship Bias (World B) ---")
    print(startup_bias_wb)
    print("\n--- By Engine (World B) ---")
    for r in result["world_b_ai_wave"]["by_engine"]:
        print(f"  {r['label']}: med=¥{r['median_nw']:,}, poor={r['poor_pct']}%, top10={r['top10_pct']}%")
    print("\n--- By AI Mode (World B) ---")
    for r in result["world_b_ai_wave"]["by_ai_mode"]:
        print(f"  {r['label']}: med=¥{r['median_nw']:,}, poor={r['poor_pct']}%, top10={r['top10_pct']}%")
    print("\n--- By Leverage (World B) ---")
    for r in result["world_b_ai_wave"]["by_leverage"]:
        print(f"  {r['label']}: med=¥{r['median_nw']:,}, poor={r['poor_pct']}%, top10={r['top10_pct']}%")
    print("\n--- By Allocation (World B) ---")
    for r in result["world_b_ai_wave"]["by_allocation"]:
        print(f"  {r['label']}: med=¥{r['median_nw']:,}, poor={r['poor_pct']}%, top10={r['top10_pct']}%")
    print("\n--- Top 5 AI Rank Drops (A -> B) ---")
    for r in biggest_drops_ai[:5]:
        print(f"  #{r['rank_no_ai']} -> #{r['rank_ai']} ({r['rank_delta']}): {r['name']} | ¥{r['nw_no_ai']:,} -> ¥{r['nw_ai']:,} | poor {r['poor_no_ai']}% -> {r['poor_ai']}%")
    print("\n--- Top 5 AI Rank Rises (A -> B) ---")
    for r in biggest_rises_ai[:5]:
        print(f"  #{r['rank_no_ai']} -> #{r['rank_ai']} (+{r['rank_delta']}): {r['name']} | ¥{r['nw_no_ai']:,} -> ¥{r['nw_ai']:,} | poor {r['poor_no_ai']}% -> {r['poor_ai']}%")
    print("\n--- Background Contrast (World C) ---")
    for k, v in bg_contrast.items():
        print(f"  {k}: {v}")
    print("\n--- Top 5 Winners (World B) ---")
    for r in top10_wb[:5]:
        print(f"  #{r['rank']}: {r['name']} | med=¥{r['median_nw']:,} | poor={r['poor_pct']}% | top10={r['top10_pct']}%")
    print("\n--- Worst 5 Poor Traps (World B) ---")
    for r in worst_wb[:5]:
        print(f"  {r['name']} | med=¥{r['median_nw']:,} | poor={r['poor_pct']}% | default={r['default_pct']}%")
    print("\n--- City Shuffle (Tier1 -> Tier2/3) ---")
    print(f"  Tier1 med=¥{w_t1['overall_median_rmb']:,}, poor={w_t1['overall_poor_pct']}% | Tier23 med=¥{w_t23['overall_median_rmb']:,}, poor={w_t23['overall_poor_pct']}%")
    for r in tier1_to_23_winners[:3]:
        print(f"  T1#{r['rank_tier1']} -> T23#{r['rank_tier23']} (+{r['rank_delta']}): {r['name']}")
    for r in tier1_only_winners[:3]:
        print(f"  T1#{r['rank_tier1']} -> T23#{r['rank_tier23']} ({r['rank_delta']}): {r['name']}")


if __name__ == "__main__":
    main()
