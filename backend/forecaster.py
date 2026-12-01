import numpy as np
import pandas as pd


def build_forecasts_and_verdict(
    bundle: dict,
    internals: dict,
    guru_results: dict,
    horizon_years: int = 10,
    custom_growth: float | None = None,
) -> dict:
    """
    1. Projects Share Price, EPS, Book Value Per Share, and Sales Per Share for `horizon_years`.
    2. Determines Undervalued / Fairly Valued / Overvalued verdict & Margin of Safety.
    3. Prepares full historical price, volume & 50/200 DMA series (1992/IPO to present) for Screener-style charts.
    4. Synthesizes Graham, Buffett, and Peter Lynch AI commentary + Entry Timing signal.
    """
    cmp = internals["cmp"]
    eps = max(internals["latest_eps"], 0.0)
    bvps = max(internals["bvps"], 0.0)
    sps = max(internals["sales_per_share"], 0.0)
    pe = internals["pe"] or 15.0

    eps_g5 = internals["eps_g5"] if internals["eps_g5"] is not None else 10.0
    bv_g5 = internals["bv_g5"] if internals["bv_g5"] is not None else 10.0
    sales_g5 = internals["sales_g5"] if internals["sales_g5"] is not None else 10.0

    base_eps_g = custom_growth if custom_growth is not None else max(min(eps_g5, 30.0), -10.0)
    base_bv_g = custom_growth if custom_growth is not None else max(min(bv_g5, 30.0), -10.0)
    base_sales_g = custom_growth if custom_growth is not None else max(min(sales_g5, 30.0), -10.0)

    terminal_pe = min(max(pe, 8.0), 25.0)

    years_axis = list(range(0, horizon_years + 1))
    price_base, price_bull, price_bear = [], [], []
    eps_proj, bvps_proj, sales_proj = [], [], []

    for yr in years_axis:
        f_eps = eps * ((1.0 + base_eps_g / 100.0) ** yr)
        f_bv = bvps * ((1.0 + base_bv_g / 100.0) ** yr)
        f_sales = sps * ((1.0 + base_sales_g / 100.0) ** yr)

        p_base = (f_eps * terminal_pe) if yr > 0 else cmp
        p_bull = (eps * ((1.0 + (base_eps_g + 3.0) / 100.0) ** yr) * min(terminal_pe * 1.1, 30.0)) if yr > 0 else cmp
        p_bear = (eps * ((1.0 + max(base_eps_g - 3.0, -15.0) / 100.0) ** yr) * max(terminal_pe * 0.85, 6.0)) if yr > 0 else cmp

        eps_proj.append(round(f_eps, 2))
        bvps_proj.append(round(f_bv, 2))
        sales_proj.append(round(f_sales, 2))
        price_base.append(round(p_base, 2))
        price_bull.append(round(p_bull, 2))
        price_bear.append(round(p_bear, 2))

    # Fair Value & Valuation Verdict Engine
    graham_num = internals["graham_number"]
    intrinsic_val = internals["intrinsic_val"]
    earnings_fair_val = round(eps * 15.0, 2) if eps > 0 else None

    val_candidates = [v for v in [graham_num, intrinsic_val, earnings_fair_val] if v is not None and v > 0]
    blended_fair_value = round(float(np.mean(val_candidates)), 2) if val_candidates else None

    if blended_fair_value and cmp > 0:
        upside_pct = round(((blended_fair_value - cmp) / blended_fair_value) * 100.0, 2)
        if cmp <= blended_fair_value * 0.85:
            verdict = "UNDERVALUED"
            verdict_badge = "success"
        elif cmp <= blended_fair_value * 1.15:
            verdict = "FAIRLY VALUED"
            verdict_badge = "warning"
        else:
            verdict = "OVERVALUED"
            verdict_badge = "danger"
    else:
        upside_pct = None
        verdict = "INSUFFICIENT EARNINGS DATA"
        verdict_badge = "secondary"

    # Full Historical Price, Volume & 50/200 DMA Series (1992 / IPO to Today)
    hist: pd.DataFrame = bundle.get("price_history", pd.DataFrame())
    price_chart = {"dates": [], "close": [], "volume": [], "dma50": [], "dma200": [], "fair_line": []}
    entry_timing = "NEUTRAL — Wait for Pullback"
    entry_badge = "warning"

    if not hist.empty and "Close" in hist.columns:
        df_p = hist[["Close"]].copy()
        df_p["Volume"] = hist["Volume"] if "Volume" in hist.columns else 0
        df_p["DMA50"] = df_p["Close"].rolling(50).mean()
        df_p["DMA200"] = df_p["Close"].rolling(200).mean()

        # Daily for last 2 years (crisp 1M/6M/1Yr), weekly before that (fast 30+ yr rendering)
        cutoff = df_p.index[-1] - pd.DateOffset(years=2)
        df_older = (
            df_p[df_p.index < cutoff]
            .resample("W")
            .agg({"Close": "last", "Volume": "sum", "DMA50": "last", "DMA200": "last"})
            .dropna(subset=["Close"])
        )
        df_recent = df_p[df_p.index >= cutoff].dropna(subset=["Close"])
        df_combined = pd.concat([df_older, df_recent])

        price_chart["dates"] = [d.strftime("%Y-%m-%d") for d in df_combined.index]
        price_chart["close"] = [round(float(x), 2) for x in df_combined["Close"]]
        price_chart["volume"] = [int(x) if not pd.isna(x) else 0 for x in df_combined["Volume"]]
        price_chart["dma50"] = [round(float(x), 2) if not pd.isna(x) else None for x in df_combined["DMA50"]]
        price_chart["dma200"] = [round(float(x), 2) if not pd.isna(x) else None for x in df_combined["DMA200"]]
        price_chart["fair_line"] = [blended_fair_value for _ in df_combined.index] if blended_fair_value else []

        latest_dma200 = df_p["DMA200"].dropna().iloc[-1] if not df_p["DMA200"].dropna().empty else cmp
        if verdict == "UNDERVALUED" and cmp <= latest_dma200 * 1.05:
            entry_timing = "FAVORABLE ENTRY ZONE (Undervalued & Near/Below 200-DMA)"
            entry_badge = "success"
        elif verdict in ("UNDERVALUED", "FAIRLY VALUED") and cmp > latest_dma200:
            entry_timing = "ACCUMULATE IN PHASES (Strong Uptrend Above 200-DMA)"
            entry_badge = "primary"
        elif verdict == "OVERVALUED":
            entry_timing = "AVOID LUMP-SUM ENTRY (Rich Valuation — Wait for Margin of Safety)"
            entry_badge = "danger"

    # AI Synthesis Advisor (Graham, Buffett & Peter Lynch Lens)
    g_score = guru_results["graham"]["score"]
    b_score = guru_results["buffett"]["score"]
    l_score = guru_results["lynch"]["score"]
    lynch_type = guru_results["lynch"]["classification"]["category"]

    ai_advisor = {
        "overall_verdict": verdict,
        "verdict_badge": verdict_badge,
        "blended_fair_value": blended_fair_value,
        "margin_of_safety_pct": upside_pct,
        "entry_timing": entry_timing,
        "entry_badge": entry_badge,
        "graham_take": (
            f"Graham Score: {g_score}/100. Graham Number is {graham_num} and Growth Intrinsic Value is {intrinsic_val}. "
            + ("Offers a defensive margin of safety at current levels." if (graham_num and cmp <= graham_num) else "Trades above strict Graham defensive asset/earnings multiples.")
        ),
        "buffett_take": (
            f"Buffett Score: {b_score}/100. 3Y Avg ROE is {internals['roe_3y']}% and 5Y ROIC is {internals['roic_5y']}% with Debt/Equity at {internals['de_ratio']}. "
            + ("Displays durable moat economics and strong cash conversion." if b_score >= 65 else "Capital returns or debt/CapEx intensity fall short of a wide-moat compounder.")
        ),
        "lynch_take": (
            f"Lynch Score: {l_score}/100 — Classified as a '{lynch_type}'. PEG Ratio is {internals['peg']} on {eps_g5}% 5Y EPS growth. "
            + ("Attractive GARP setup (PEG ≤ 1.0)." if (internals["peg"] and internals["peg"] <= 1.0) else "Growth is already priced into the current P/E multiple.")
        ),
    }

    return {
        "assumptions": {
            "horizon_years": horizon_years,
            "hist_eps_cagr_5y": eps_g5,
            "hist_bv_cagr_5y": bv_g5,
            "hist_sales_cagr_5y": sales_g5,
            "applied_growth_pct": round(base_eps_g, 2),
            "terminal_pe_used": round(terminal_pe, 2),
        },
        "projections": {
            "years": years_axis,
            "price_base": price_base,
            "price_bull": price_bull,
            "price_bear": price_bear,
            "eps": eps_proj,
            "bvps": bvps_proj,
            "sales_per_share": sales_proj,
        },
        "price_chart": price_chart,
        "ai_advisor": ai_advisor,
    }