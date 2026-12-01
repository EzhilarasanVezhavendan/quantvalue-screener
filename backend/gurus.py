def classify_peter_lynch_category(internals: dict) -> dict:
    """Auto-classifies the stock into one of Peter Lynch's 6 famous categories."""
    eps_g5 = internals.get("eps_g5") or 0.0
    sales_g5 = internals.get("sales_g5") or 0.0
    eps_v10 = internals.get("eps_v10") or 0.0
    pb = internals.get("pb") or 99.0
    div_yield = internals.get("div_yield") or 0.0
    np_series = internals.get("series", {}).get("net_profit", [])

    # Check for Turnaround: negative profit 2-4 years ago, positive now
    had_recent_loss = any(p < 0 for p in np_series[-4:-1]) if len(np_series) >= 4 else False
    currently_profitable = (np_series[-1] > 0) if np_series else False

    if had_recent_loss and currently_profitable:
        return {
            "category": "Turnaround",
            "badge": "warning",
            "reason": "Recovered from recent net losses back into profitability.",
        }
    if pb < 1.0 and (internals.get("ncavps") or 0) > (internals.get("cmp") or 0) * 0.6:
        return {
            "category": "Asset Play",
            "badge": "info",
            "reason": f"Trading below book value (P/B {pb}x) with significant underlying net assets.",
        }
    if eps_v10 > 2500 or (len(np_series) >= 5 and sum(1 for p in np_series[-6:] if p < 0) >= 1):
        return {
            "category": "Cyclical",
            "badge": "secondary",
            "reason": f"High 10-year earnings volatility (EPS Variance: {eps_v10}) tied to business/commodity cycles.",
        }
    if eps_g5 >= 18.0 and sales_g5 >= 15.0:
        return {
            "category": "Fast Grower",
            "badge": "success",
            "reason": f"Aggressive compounding with 5Y EPS CAGR of {eps_g5}% and Sales CAGR of {sales_g5}%.",
        }
    if 8.0 <= eps_g5 < 18.0:
        return {
            "category": "Stalwart",
            "badge": "primary",
            "reason": f"Steady, reliable compounder delivering {eps_g5}% 5-year annual EPS growth.",
        }
    return {
        "category": "Slow Grower",
        "badge": "dark",
        "reason": f"Mature business with modest 5Y EPS growth ({eps_g5}%) and {div_yield}% dividend yield.",
    }


def analyze_gurus(internals: dict) -> dict:
    """Runs separate Benjamin Graham, Warren Buffett, and Peter Lynch investment analyses."""
    cmp = internals["cmp"]
    eps = internals["latest_eps"]
    bvps = internals["bvps"]
    pe = internals["pe"]
    pb = internals["pb"]
    pb_x_pe = internals["pb_x_pe"]
    graham_num = internals["graham_number"]
    intrinsic_val = internals["intrinsic_val"]
    ncavps = internals["ncavps"]
    curr_ratio = internals["curr_ratio"]
    de = internals["de_ratio"]
    f_score = internals["f_score"]
    g_factor = internals["g_factor"]
    np_series = internals["series"].get("net_profit", [])

    # ==========================================================
    # 1. BENJAMIN GRAHAM ANALYSIS (Deep Value & Margin of Safety)
    # ==========================================================
    profitable_years = sum(1 for p in np_series[-10:] if p > 0)
    total_checked_years = min(len(np_series), 10)
    mos_pct = (
        round(((intrinsic_val - cmp) / intrinsic_val) * 100.0, 2)
        if (intrinsic_val and intrinsic_val > 0 and cmp > 0)
        else None
    )

    graham_checks = [
        {"rule": "P/E Ratio ≤ 15", "value": pe, "passed": pe is not None and 0 < pe <= 15},
        {"rule": "P/B Ratio ≤ 1.5", "value": pb, "passed": pb is not None and 0 < pb <= 1.5},
        {"rule": "Graham Product (P/E × P/B ≤ 22.5)", "value": pb_x_pe, "passed": pb_x_pe is not None and pb_x_pe <= 22.5},
        {"rule": "Current Ratio ≥ 2.0", "value": curr_ratio, "passed": curr_ratio is not None and curr_ratio >= 2.0},
        {"rule": "Debt-to-Equity ≤ 0.5", "value": de, "passed": de is not None and de <= 0.5},
        {"rule": "10-Year Earnings Stability (No Loss Years)", "value": f"{profitable_years}/{total_checked_years} yrs", "passed": total_checked_years >= 5 and profitable_years == total_checked_years},
        {"rule": "CMP Below Graham Number", "value": f"{cmp} vs {graham_num}", "passed": graham_num is not None and cmp <= graham_num},
        {"rule": "Piotroski F-Score ≥ 7", "value": f"{f_score}/9", "passed": f_score >= 7},
    ]
    graham_score = round((sum(1 for c in graham_checks if c["passed"]) / len(graham_checks)) * 100)

    # ==========================================================
    # 2. WARREN BUFFETT ANALYSIS (Moat, Quality & Owner Earnings)
    # ==========================================================
    delta_wc = internals["wc_last"] - internals["wc_prev"]
    owner_earnings = round(internals["np_last"] + internals["dep_last"] - internals["capex_proxy"] - delta_wc, 2)
    fcf_yield = round((internals["fcf_last"] / internals["market_cap"]) * 100.0, 2) if internals["market_cap"] > 0 else None
    cfo_pat = round(internals["cfo_last"] / internals["np_last"], 2) if internals["np_last"] > 0 else None
    capex_ni = round((internals["capex_proxy"] / internals["np_last"]) * 100.0, 2) if internals["np_last"] > 0 else None
    debt_5y = internals["debt_5y_back"]
    debt_reduced = (debt_5y is not None and internals["debt_last"] <= debt_5y) or (de is not None and de < 0.2)

    buffett_checks = [
        {"rule": "Consistent ROE ≥ 15% (3Y Avg)", "value": internals["roe_3y"], "passed": (internals["roe_3y"] or 0) >= 15.0},
        {"rule": "High ROCE ≥ 15% (3Y Avg)", "value": internals["roce_3y"], "passed": (internals["roce_3y"] or 0) >= 15.0},
        {"rule": "Strong ROIC ≥ 12% (5Y Avg)", "value": internals["roic_5y"], "passed": (internals["roic_5y"] or 0) >= 12.0},
        {"rule": "Durable Operating Margin (OPM ≥ 15%)", "value": internals["opm"], "passed": (internals["opm"] or 0) >= 15.0},
        {"rule": "Conservative Debt (D/E ≤ 0.5)", "value": de, "passed": de is not None and de <= 0.5},
        {"rule": "Debt Reduced or Minimal vs 5Y Ago", "value": f"{internals['debt_last']} vs {debt_5y}", "passed": debt_reduced},
        {"rule": "Cash Conversion Quality (CFO / PAT ≥ 0.8)", "value": cfo_pat, "passed": cfo_pat is not None and cfo_pat >= 0.8},
        {"rule": "Low Maintenance CapEx (< 50% of Net Profit)", "value": f"{capex_ni}%", "passed": capex_ni is not None and capex_ni < 50.0},
    ]
    buffett_score = round((sum(1 for c in buffett_checks if c["passed"]) / len(buffett_checks)) * 100)

    # ==========================================================
    # 3. PETER LYNCH ANALYSIS (GARP & PEG)
    # ==========================================================
    lynch_cat = classify_peter_lynch_category(internals)
    eps_g5 = internals["eps_g5"] or 0.0
    div_y = internals["div_yield"] or 0.0
    pegy = round(pe / (eps_g5 + div_y), 2) if (pe and (eps_g5 + div_y) > 0) else None
    net_cash_per_share = round((internals["cash_last"] - internals["debt_last"]) / max(internals["shares_cr"], 1.0), 2)

    lynch_checks = [
        {"rule": "PEG Ratio ≤ 1.0 (Fair Price for Growth)", "value": internals["peg"], "passed": internals["peg"] is not None and 0 < internals["peg"] <= 1.0},
        {"rule": "Dividend-Adjusted PEGY ≤ 1.0", "value": pegy, "passed": pegy is not None and 0 < pegy <= 1.0},
        {"rule": "Sweet-Spot 5Y EPS Growth (10% - 25%)", "value": f"{eps_g5}%", "passed": 10.0 <= eps_g5 <= 25.0},
        {"rule": "Strong Balance Sheet (D/E ≤ 0.6)", "value": de, "passed": de is not None and de <= 0.6},
        {"rule": "Mohanram Growth G-Factor ≥ 5/8", "value": f"{g_factor}/8", "passed": g_factor >= 5},
        {"rule": "Zero Promoter Pledge", "value": f"{internals['pledge_pct']}%", "passed": (internals["pledge_pct"] or 0) == 0},
    ]
    lynch_score = round((sum(1 for c in lynch_checks if c["passed"]) / len(lynch_checks)) * 100)

    return {
        "graham": {
            "score": graham_score,
            "graham_number": graham_num,
            "intrinsic_value": intrinsic_val,
            "ncavps": ncavps,
            "margin_of_safety_pct": mos_pct,
            "checks": graham_checks,
        },
        "buffett": {
            "score": buffett_score,
            "owner_earnings": owner_earnings,
            "fcf_yield_pct": fcf_yield,
            "cfo_to_pat": cfo_pat,
            "capex_to_ni_pct": capex_ni,
            "checks": buffett_checks,
        },
        "lynch": {
            "score": lynch_score,
            "classification": lynch_cat,
            "pegy_ratio": pegy,
            "net_cash_per_share": net_cash_per_share,
            "checks": lynch_checks,
        },
    }   