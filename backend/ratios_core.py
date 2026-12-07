import math
import numpy as np
import pandas as pd


# ============================================================================
# 1. SAFE MATH & STATISTICAL HELPERS
# ============================================================================

def _safe_div(num, den, mult: float = 1.0):
    """Safely divides num by den, returning None instead of NaN/Inf on zero or missing inputs."""
    if num is None or den is None or pd.isna(num) or pd.isna(den) or den == 0:
        return None
    return round(float((num / den) * mult), 2)


def _cagr(series: pd.Series, years: int):
    """Computes annualized Compound Annual Growth Rate (%) over `years` periods."""
    s = series.dropna()
    if len(s) <= years:
        return None
    end_val = float(s.iloc[-1])
    start_val = float(s.iloc[-(years + 1)])
    if start_val <= 0 or end_val <= 0:
        return None
    return round(((end_val / start_val) ** (1.0 / years) - 1.0) * 100.0, 2)


def _growth_variance(series: pd.Series, years: int):
    """Computes sample variance of YoY % growth rates over the trailing `years` periods."""
    s = series.dropna()
    if len(s) < years + 1:
        return None
    sub = s.iloc[-(years + 1):]
    yoy = sub.pct_change().dropna() * 100.0
    yoy = yoy.replace([np.inf, -np.inf], np.nan).dropna()
    if len(yoy) < 2:
        return None
    return round(float(np.var(yoy, ddof=1)), 2)


def _past_val(series: pd.Series, years_back: int):
    """Returns the historical value `years_back` periods prior to the latest period."""
    s = series.dropna()
    if len(s) <= years_back:
        return None
    return round(float(s.iloc[-(years_back + 1)]), 2)


def _avg_last_n(series: pd.Series, n: int):
    """Returns the arithmetic mean of the trailing `n` valid observations."""
    s = series.dropna()
    if s.empty:
        return None
    return round(float(s.iloc[-min(n, len(s)):].mean()), 2)


def _get_row(df: pd.DataFrame, keywords: list[str]) -> pd.Series:
    """Finds the first matching row in a statement DataFrame by case-insensitive keyword."""
    if df is None or df.empty:
        return pd.Series(dtype=float)
    for kw in keywords:
        for idx in df.index:
            if kw.lower() in str(idx).lower():
                return df.loc[idx]
    return pd.Series(dtype=float)


# ============================================================================
# 2. CORE FUNDAMENTAL RATIO & HISTORICAL SERIES ENGINE
# ============================================================================

def compute_all_ratios(
    bundle: dict,
    graham_mult: float = 22.5,
    custom_growth: float | None = None,
    bond_yield: float = 7.0,
) -> dict:
    """
    Computes all 78+ fundamental ratios, Free Cash Flow metrics, historical chart
    series (including BVPS), and scalar inputs for Guru & Sector models.
    """
    info = bundle.get("info", {})
    scr = bundle.get("screener", {})
    tables = scr.get("tables", {})
    top = scr.get("top_ratios", {})
    cmp = float(bundle.get("cmp") or 0.0)

    # Initialize all statement Series upfront to prevent UnboundLocalError on incomplete tickers
    empty_s = pd.Series(dtype=float)
    sales = expenses = op_profit = opm_series = interest = depreciation = empty_s
    net_profit = eps_series = emp_cost = ebit = ebitda = empty_s
    equity_cap = reserves = borrowings = other_liab = total_liab = empty_s
    other_assets = total_assets = current_assets = current_liab = empty_s
    cash_eq = inventory = receivables = working_capital = net_worth = capital_employed = empty_s
    cfo = cfi = capex_raw = net_cf = empty_s

    # ------------------------------------------------------------------------
    # Branch A: Indian Equities (Screener.in Consolidated / Standalone Tables)
    # ------------------------------------------------------------------------
    if tables:
        pl = tables.get("profit-loss", pd.DataFrame())
        bs = tables.get("balance-sheet", pd.DataFrame())
        cf = tables.get("cash-flow", pd.DataFrame())

        sales = _get_row(pl, ["Sales", "Revenue"])
        expenses = _get_row(pl, ["Expenses"])
        op_profit = _get_row(pl, ["Operating Profit", "Financing Profit"])
        opm_series = _get_row(pl, ["OPM"])
        interest = _get_row(pl, ["Interest"])
        depreciation = _get_row(pl, ["Depreciation"])
        net_profit = _get_row(pl, ["Net Profit"])
        eps_series = _get_row(pl, ["EPS in Rs"])
        emp_cost = _get_row(pl, ["Employee Cost"])

        equity_cap = _get_row(bs, ["Equity Capital"])
        reserves = _get_row(bs, ["Reserves"])
        borrowings = _get_row(bs, ["Borrowings"])
        other_liab = _get_row(bs, ["Other Liabilities"])
        total_liab = _get_row(bs, ["Total Liabilities"])
        other_assets = _get_row(bs, ["Other Assets"])
        total_assets = _get_row(bs, ["Total Assets"])

        cfo = _get_row(cf, ["Cash from Operating Activity"])
        cfi = _get_row(cf, ["Cash from Investing Activity"])
        capex_raw = _get_row(cf, ["Fixed Assets Purchased", "Capital Expenditure"])
        net_cf = _get_row(cf, ["Net Cash Flow"])

        cash_eq = _get_row(bs, ["Cash Equivalents"])
        if cash_eq.empty:
            cash_eq = other_assets * 0.15
        inventory = _get_row(bs, ["Inventory"])
        receivables = _get_row(bs, ["Trade Receivables"])

        current_assets = other_assets
        current_liab = other_liab
        working_capital = current_assets.subtract(current_liab, fill_value=0.0)
        net_worth = equity_cap.add(reserves, fill_value=0.0)
        capital_employed = net_worth.add(borrowings, fill_value=0.0)
        ebit = op_profit.subtract(depreciation, fill_value=0.0)
        ebitda = op_profit

        market_cap = float(top.get("Market Cap") or _safe_div(info.get("marketCap"), 1e7) or 0.0)
        face_value = float(top.get("Face Value") or 1.0)
        shares_cr = (
            float(equity_cap.dropna().iloc[-1]) / face_value
            if (not equity_cap.dropna().empty and face_value)
            else (market_cap / cmp if cmp else 1.0)
        )
        bvps = top.get("Book Value") or _safe_div(
            net_worth.dropna().iloc[-1] if not net_worth.dropna().empty else None, shares_cr
        )
        latest_eps = (
            float(eps_series.dropna().iloc[-1])
            if not eps_series.dropna().empty
            else float(info.get("trailingEps") or 0.0)
        )
        div_yield = float(top.get("Dividend Yield") or round((info.get("dividendYield") or 0) * 100, 2))
        pledge_pct = float(scr.get("promoter_pledge", 0.0))
        export_pct = scr.get("export_pct")

    # ------------------------------------------------------------------------
    # Branch B: Global Equities (Yahoo Finance Income, Balance Sheet & Cash Flow)
    # ------------------------------------------------------------------------
    else:
        yf_fin = bundle.get("yf_financials", {})
        inc_raw = yf_fin.get("income")
        bal_raw = yf_fin.get("balance")
        csh_raw = yf_fin.get("cashflow")

        inc = inc_raw.iloc[:, ::-1] if isinstance(inc_raw, pd.DataFrame) and not inc_raw.empty else pd.DataFrame()
        bal = bal_raw.iloc[:, ::-1] if isinstance(bal_raw, pd.DataFrame) and not bal_raw.empty else pd.DataFrame()
        csh = csh_raw.iloc[:, ::-1] if isinstance(csh_raw, pd.DataFrame) and not csh_raw.empty else pd.DataFrame()

        sales = _get_row(inc, ["Total Revenue"])
        expenses = _get_row(inc, ["Operating Expense"])
        op_profit = _get_row(inc, ["Operating Income", "EBITDA"])
        interest = _get_row(inc, ["Interest Expense"])
        depreciation = _get_row(csh, ["Depreciation"])
        net_profit = _get_row(inc, ["Net Income"])
        eps_series = _get_row(inc, ["Diluted EPS", "Basic EPS"])
        ebitda = _get_row(inc, ["EBITDA"])
        ebit = _get_row(inc, ["EBIT", "Operating Income"])
        opm_series = ((op_profit / sales) * 100.0).replace([np.inf, -np.inf], np.nan) if not sales.empty else empty_s

        equity_cap = _get_row(bal, ["Common Stock", "Capital Stock"])
        reserves = _get_row(bal, ["Retained Earnings"])
        borrowings = _get_row(bal, ["Total Debt"])
        total_assets = _get_row(bal, ["Total Assets"])
        total_liab = _get_row(bal, ["Total Liabilities"])
        current_assets = _get_row(bal, ["Current Assets"])
        current_liab = _get_row(bal, ["Current Liabilities"])
        cash_eq = _get_row(bal, ["Cash And Cash Equivalents"])
        inventory = _get_row(bal, ["Inventory"])
        receivables = _get_row(bal, ["Accounts Receivable"])
        net_worth = _get_row(bal, ["Stockholders Equity", "Total Equity"])
        if net_worth.empty and (not equity_cap.empty or not reserves.empty):
            net_worth = equity_cap.add(reserves, fill_value=0.0)

        working_capital = current_assets.subtract(current_liab, fill_value=0.0)
        capital_employed = total_assets.subtract(current_liab, fill_value=0.0)

        cfo = _get_row(csh, ["Operating Cash Flow"])
        cfi = _get_row(csh, ["Investing Cash Flow"])
        capex_raw = _get_row(csh, ["Capital Expenditure", "Purchase Of PPE"])
        net_cf = _get_row(csh, ["Changes In Cash"])

        market_cap = float(info.get("marketCap") or 0.0)
        shares_cr = float(info.get("sharesOutstanding") or (market_cap / cmp if cmp else 1.0) or 1.0)
        bvps = info.get("bookValue") or _safe_div(
            net_worth.dropna().iloc[-1] if not net_worth.dropna().empty else None, shares_cr
        )
        latest_eps = float(info.get("trailingEps") or (eps_series.dropna().iloc[-1] if not eps_series.dropna().empty else 0.0))
        div_yield = round((info.get("dividendYield") or 0) * 100, 2)
        face_value = 1.0
        pledge_pct = 0.0
        export_pct = None

    # ------------------------------------------------------------------------
    # 3. LATEST SCALAR EXTRACTION & FREE CASH FLOW SERIES
    # ------------------------------------------------------------------------
    s_last = float(sales.dropna().iloc[-1]) if not sales.dropna().empty else 0.0
    s_prev = float(sales.dropna().iloc[-2]) if len(sales.dropna()) >= 2 else None
    exp_last = float(expenses.dropna().iloc[-1]) if not expenses.dropna().empty else 0.0
    np_last = float(net_profit.dropna().iloc[-1]) if not net_profit.dropna().empty else 0.0
    debt_last = float(borrowings.dropna().iloc[-1]) if not borrowings.dropna().empty else 0.0
    nw_last = float(net_worth.dropna().iloc[-1]) if not net_worth.dropna().empty else 0.0
    ta_last = float(total_assets.dropna().iloc[-1]) if not total_assets.dropna().empty else 0.0
    tl_last = float(total_liab.dropna().iloc[-1]) if not total_liab.dropna().empty else 0.0
    res_last = float(reserves.dropna().iloc[-1]) if not reserves.dropna().empty else 0.0
    ce_last = float(capital_employed.dropna().iloc[-1]) if not capital_employed.dropna().empty else 0.0
    ebit_last = float(ebit.dropna().iloc[-1]) if not ebit.dropna().empty else 0.0
    ebitda_last = float(ebitda.dropna().iloc[-1]) if not ebitda.dropna().empty else 0.0
    dep_last = float(depreciation.dropna().iloc[-1]) if not depreciation.dropna().empty else 0.0
    int_last = abs(float(interest.dropna().iloc[-1])) if not interest.dropna().empty else 0.0
    cfo_last = float(cfo.dropna().iloc[-1]) if not cfo.dropna().empty else 0.0
    ncf_last = float(net_cf.dropna().iloc[-1]) if not net_cf.dropna().empty else 0.0
    ca_last = float(current_assets.dropna().iloc[-1]) if not current_assets.dropna().empty else 0.0
    cl_last = float(current_liab.dropna().iloc[-1]) if not current_liab.dropna().empty else 0.0
    wc_last = float(working_capital.dropna().iloc[-1]) if not working_capital.dropna().empty else 0.0
    cash_last = float(cash_eq.dropna().iloc[-1]) if not cash_eq.dropna().empty else 0.0
    inv_last = float(inventory.dropna().iloc[-1]) if not inventory.dropna().empty else 0.0
    inv_prev = float(inventory.dropna().iloc[-2]) if len(inventory.dropna()) >= 2 else None
    rec_last = float(receivables.dropna().iloc[-1]) if not receivables.dropna().empty else 0.0
    emp_last = float(emp_cost.dropna().iloc[-1]) if not emp_cost.dropna().empty else None

    # CapEx & Free Cash Flow Series (CFO - CapEx)
    if not capex_raw.dropna().empty:
        capex_series = capex_raw.abs()
    elif not cfi.dropna().empty:
        capex_series = cfi.apply(lambda v: abs(float(v)) if (pd.notna(v) and float(v) < 0) else 0.0)
    else:
        capex_series = pd.Series(0.0, index=cfo.index)

    capex_proxy = float(capex_series.dropna().iloc[-1]) if not capex_series.dropna().empty else 0.0
    fcf_series = cfo.subtract(capex_series, fill_value=0.0) if not cfo.empty else empty_s
    fcf_last = float(fcf_series.dropna().iloc[-1]) if not fcf_series.dropna().empty else (cfo_last - capex_proxy)
    fcf_margin_series = (
        ((fcf_series / sales) * 100.0).replace([np.inf, -np.inf], np.nan)
        if (not fcf_series.empty and not sales.empty)
        else empty_s
    )

    nopat_last = ebit_last * 0.75
    invested_cap = nw_last + debt_last - cash_last

    # Multi-year return series
    roe_series = ((net_profit / net_worth) * 100.0).replace([np.inf, -np.inf], np.nan) if not net_worth.empty else empty_s
    roce_series = ((ebit / capital_employed) * 100.0).replace([np.inf, -np.inf], np.nan) if not capital_employed.empty else empty_s
    ic_series = net_worth.add(borrowings, fill_value=0.0).subtract(cash_eq, fill_value=0.0)
    roic_series = (((ebit * 0.75) / ic_series) * 100.0).replace([np.inf, -np.inf], np.nan) if not ic_series.empty else empty_s

    # ------------------------------------------------------------------------
    # 4. VALUATION, PROFITABILITY, GROWTH, SOLVENCY & QUALITY SCORES
    # ------------------------------------------------------------------------
    pe = _safe_div(cmp, latest_eps) if latest_eps > 0 else None
    pb = _safe_div(cmp, bvps) if (bvps and bvps > 0) else None
    sales_per_share = _safe_div(s_last, shares_cr)
    ps = _safe_div(cmp, sales_per_share)
    eps_g5 = _cagr(eps_series, 5) or _cagr(net_profit, 5)
    growth_for_val = custom_growth if custom_growth is not None else (eps_g5 if eps_g5 and eps_g5 > 0 else 10.0)
    peg = _safe_div(pe, growth_for_val) if (pe and growth_for_val > 0) else None

    ev = round(market_cap + debt_last - cash_last, 2)
    ev_ebitda = _safe_div(ev, ebitda_last) if ebitda_last > 0 else None
    mcap_sales = _safe_div(market_cap, s_last)
    cmp_fcf = _safe_div(market_cap, fcf_last) if fcf_last > 0 else None
    pcf = _safe_div(market_cap, cfo_last) if cfo_last > 0 else None
    fcf_yield = _safe_div(fcf_last, market_cap, 100.0) if market_cap > 0 else None
    fcf_margin = _safe_div(fcf_last, s_last, 100.0) if s_last > 0 else None
    fcf_to_pat = _safe_div(fcf_last, np_last, 100.0) if np_last > 0 else None
    capex_to_cfo = _safe_div(capex_proxy, cfo_last, 100.0) if cfo_last > 0 else None
    fcf_g5 = _cagr(fcf_series, 5)
    ex_cash_pe = _safe_div(ev, np_last) if (ev > 0 and np_last > 0) else None
    earnings_yield = _safe_div(ebit_last, ev, 100.0) if ev > 0 else _safe_div(latest_eps, cmp, 100.0)
    cash_mcap = _safe_div(cash_last, market_cap, 100.0)
    pb_x_pe = round(pb * pe, 2) if (pb is not None and pe is not None) else None

    intrinsic_val = (
        round((latest_eps * (8.5 + 2.0 * growth_for_val) * 4.4) / max(bond_yield, 1.0), 2)
        if latest_eps > 0
        else None
    )
    graham_number = (
        round(math.sqrt(graham_mult * latest_eps * float(bvps)), 2)
        if (latest_eps > 0 and bvps and bvps > 0 and graham_mult > 0)
        else None
    )
    ncavps = _safe_div(ca_last - tl_last, shares_cr)

    # 10-Year Cumulative EPS Growth (Graham defensive criterion: >= 33% over 10 yrs)
    eps_clean = eps_series.dropna()
    eps_10y_cum_growth = None
    if len(eps_clean) >= 6:
        first_3_avg = float(eps_clean.iloc[:3].mean())
        last_3_avg = float(eps_clean.iloc[-3:].mean())
        if first_3_avg > 0:
            eps_10y_cum_growth = round(((last_3_avg - first_3_avg) / first_3_avg) * 100.0, 2)

    # Profitability & Returns
    roe = _safe_div(np_last, nw_last, 100.0)
    roce = _safe_div(ebit_last, ce_last, 100.0)
    roic = _safe_div(nopat_last, invested_cap, 100.0)
    croic = _safe_div(fcf_last, invested_cap, 100.0)
    roa = _safe_div(np_last, ta_last, 100.0)
    opm = (
        round(float(opm_series.dropna().iloc[-1]), 2)
        if not opm_series.dropna().empty
        else _safe_div(op_profit.dropna().iloc[-1] if not op_profit.dropna().empty else 0, s_last, 100.0)
    )
    npm = _safe_div(np_last, s_last, 100.0)

    # Growth & Multi-year Variances
    sales_g1 = _cagr(sales, 1)
    sales_g3 = _cagr(sales, 3)
    sales_g5 = _cagr(sales, 5)
    sales_v3 = _growth_variance(sales, 3)
    sales_v5 = _growth_variance(sales, 5)

    prof_g1 = _cagr(net_profit, 1)
    prof_g3 = _cagr(net_profit, 3)
    prof_g5 = _cagr(net_profit, 5)
    prof_v3 = _growth_variance(net_profit, 3)
    prof_v5 = _growth_variance(net_profit, 5)
    prof_v7 = _growth_variance(net_profit, 7)

    eps_v3 = _growth_variance(eps_series, 3)
    eps_v5 = _growth_variance(eps_series, 5)
    eps_v7 = _growth_variance(eps_series, 7)
    eps_v10 = _growth_variance(eps_series, 10)

    inv_growth_yoy = _safe_div(inv_last - inv_prev, inv_prev, 100.0) if (inv_prev and inv_prev > 0) else None
    sales_growth_yoy = _safe_div(s_last - s_prev, s_prev, 100.0) if (s_prev and s_prev > 0) else None

    # Debt & Solvency
    de_ratio = _safe_div(debt_last, nw_last)
    debt_capacity = _safe_div(debt_last, ebitda_last)
    debt_to_fcf = _safe_div(debt_last, fcf_last) if fcf_last > 0 else None
    debt_to_profit = _safe_div(debt_last, np_last)
    debt_plus = _safe_div(debt_last + cl_last - cash_last, ebitda_last)
    int_cov = _safe_div(ebit_last, int_last) if int_last > 0 else 99.0

    # Altman Z-Score
    x1 = (wc_last / ta_last) if ta_last else 0.0
    x2 = (res_last / ta_last) if ta_last else 0.0
    x3 = (ebit_last / ta_last) if ta_last else 0.0
    x4 = (market_cap / tl_last) if tl_last else 0.0
    x5 = (s_last / ta_last) if ta_last else 0.0
    altman_z = round(1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5, 2) if ta_last else None

    # Liquidity, Working Capital & Efficiency
    curr_ratio = _safe_div(ca_last, cl_last)
    inv_turnover = _safe_div(s_last, inv_last) if inv_last > 0 else None
    inv_days = _safe_div(365.0, inv_turnover) if inv_turnover else None
    rec_days = _safe_div(rec_last, s_last, 365.0) if (rec_last > 0 and s_last > 0) else 0.0
    pay_days = _safe_div(cl_last, max(exp_last, 1.0), 365.0) if cl_last > 0 else 0.0
    ccc = round((inv_days or 0.0) + rec_days - pay_days, 1) if (inv_days is not None or rec_days > 0) else None

    # Piotroski F-Score (0 to 9)
    f_score = 0
    if len(net_profit.dropna()) >= 2 and len(total_assets.dropna()) >= 2 and len(cfo.dropna()) >= 2 and ta_last > 0:
        roa_curr = np_last / ta_last
        prev_ta = float(total_assets.dropna().iloc[-2])
        roa_prev = float(net_profit.dropna().iloc[-2]) / prev_ta if prev_ta > 0 else 0.0
        if roa_curr > 0:
            f_score += 1
        if cfo_last > 0:
            f_score += 1
        if roa_curr > roa_prev:
            f_score += 1
        if cfo_last > np_last:
            f_score += 1
        if len(borrowings.dropna()) >= 2 and prev_ta > 0 and (debt_last / ta_last) < (
            float(borrowings.dropna().iloc[-2]) / prev_ta
        ):
            f_score += 1
        if len(current_assets.dropna()) >= 2 and len(current_liab.dropna()) >= 2:
            cr_prev = float(current_assets.dropna().iloc[-2]) / max(float(current_liab.dropna().iloc[-2]), 1.0)
            if (curr_ratio or 0) > cr_prev:
                f_score += 1
        if len(equity_cap.dropna()) >= 2 and float(equity_cap.dropna().iloc[-1]) <= float(equity_cap.dropna().iloc[-2]):
            f_score += 1
        if len(opm_series.dropna()) >= 2 and float(opm_series.dropna().iloc[-1]) > float(opm_series.dropna().iloc[-2]):
            f_score += 1
        if len(sales.dropna()) >= 2 and prev_ta > 0 and (s_last / ta_last) > (
            float(sales.dropna().iloc[-2]) / prev_ta
        ):
            f_score += 1

    # Mohanram G-Factor (0 to 8)
    g_factor = 0
    if (roa or 0) > 10.0:
        g_factor += 1
    if (cfo_last / max(ta_last, 1.0)) * 100.0 > 10.0:
        g_factor += 1
    if cfo_last > np_last:
        g_factor += 1
    if (sales_v5 or 999) < 400:
        g_factor += 1
    if (prof_v5 or 999) < 600:
        g_factor += 1
    if (capex_proxy / max(ta_last, 1.0)) > 0.03:
        g_factor += 1
    if (sales_g3 or 0) > 10.0:
        g_factor += 1
    if (opm or 0) > 12.0:
        g_factor += 1

    # ------------------------------------------------------------------------
    # 5. HISTORICAL ANNUAL CHART SERIES ALIGNMENT (INCLUDING BVPS)
    # ------------------------------------------------------------------------
    hist_df: pd.DataFrame = bundle.get("price_history", pd.DataFrame())
    year_end_prices = {}
    if not hist_df.empty and "Close" in hist_df.columns:
        for dt, row in hist_df.iterrows():
            year_end_prices[str(dt.year)] = float(row["Close"])

    ref_years = sales.dropna().index if not sales.dropna().empty else borrowings.dropna().index
    year_labels = [str(c) for c in ref_years.tolist()]

    def _align_series(s: pd.Series) -> list:
        if s is None or s.empty or len(ref_years) == 0:
            return []
        aligned = s.reindex(ref_years)
        return [round(float(v), 2) if pd.notna(v) else None for v in aligned]

    de_series = (
        (borrowings / net_worth).replace([np.inf, -np.inf], np.nan)
        if (not borrowings.empty and not net_worth.empty)
        else empty_s
    )

    bvps_series = []
    hist_pe, hist_pb, hist_ev_ebitda, hist_mcap_sales = [], [], [], []

    for idx_label in ref_years:
        yr_digits = "".join(ch for ch in str(idx_label) if ch.isdigit())
        yr_str = yr_digits[-4:] if len(yr_digits) >= 4 else ""
        p_yr = year_end_prices.get(yr_str)

        eps_v = float(eps_series.get(idx_label)) if (idx_label in eps_series and pd.notna(eps_series.get(idx_label))) else None
        nw_v = float(net_worth.get(idx_label)) if (idx_label in net_worth and pd.notna(net_worth.get(idx_label))) else None
        s_v = float(sales.get(idx_label)) if (idx_label in sales and pd.notna(sales.get(idx_label))) else None
        eb_v = float(ebitda.get(idx_label)) if (idx_label in ebitda and pd.notna(ebitda.get(idx_label))) else None
        d_v = float(borrowings.get(idx_label)) if (idx_label in borrowings and pd.notna(borrowings.get(idx_label))) else 0.0
        c_v = float(cash_eq.get(idx_label)) if (idx_label in cash_eq and pd.notna(cash_eq.get(idx_label))) else 0.0

        bvps_v = (nw_v / shares_cr) if (nw_v is not None and shares_cr and shares_cr > 0) else None
        mcap_v = (p_yr * shares_cr) if (p_yr and shares_cr) else None

        bvps_series.append(round(bvps_v, 2) if bvps_v is not None else None)
        hist_pe.append(round(p_yr / eps_v, 2) if (p_yr and eps_v and eps_v > 0) else None)
        hist_pb.append(round(p_yr / bvps_v, 2) if (p_yr and bvps_v and bvps_v > 0) else None)
        hist_mcap_sales.append(round(mcap_v / s_v, 2) if (mcap_v and s_v and s_v > 0) else None)
        hist_ev_ebitda.append(round((mcap_v + d_v - c_v) / eb_v, 2) if (mcap_v and eb_v and eb_v > 0) else None)

    ratios = {
        "valuation": {
            "Market Capitalization": market_cap,
            "Current Market Price (CMP)": round(cmp, 2),
            "52-Week High / Low": f"{bundle.get('high_52w') or 'N/A'} / {bundle.get('low_52w') or 'N/A'}",
            "Price-to-Earnings (P/E)": pe,
            "Ex-Cash P/E Ratio": ex_cash_pe,
            "Price-to-Book (P/B)": pb,
            "Price-to-Sales (P/S)": ps,
            "PEG Ratio": peg,
            "Enterprise Value (EV)": ev,
            "EV / EBITDA": ev_ebitda,
            "Market Cap-to-Sales": mcap_sales,
            "CMP-to-Free-Cash-Flow (P/FCF)": cmp_fcf,
            "Free Cash Flow Yield (%)": fcf_yield,
            "Price-to-Cash-Flow (P/CF)": pcf,
            "Earnings Yield (%)": earnings_yield,
            "Cash-to-Market-Cap (%)": cash_mcap,
            "P/B × P/E Ratio": pb_x_pe,
            "Intrinsic Value (Graham Formula)": intrinsic_val,
            "Graham Number": graham_number,
            "NCAVPS": ncavps,
            "Book Value Per Share (BVPS)": round(float(bvps), 2) if bvps else None,
            "Dividend Yield (%)": div_yield,
            "Face Value": face_value,
        },
        "profitability": {
            "Return on Equity - ROE (%)": roe,
            "Return on Capital Employed - ROCE (%)": roce,
            "Return on Invested Capital - ROIC (%)": roic,
            "Cash Return on Invested Capital - CROIC (%)": croic,
            "Return on Assets - ROA (%)": roa,
            "Operating Profit Margin - OPM (%)": opm,
            "Net Profit Margin - NPM (%)": npm,
            "Free Cash Flow Margin (%)": fcf_margin,
            "ROE 3-Year Avg (%)": _avg_last_n(roe_series, 3),
            "ROCE 3-Year Avg (%)": _avg_last_n(roce_series, 3),
            "ROIC 3-Year Avg (%)": _avg_last_n(roic_series, 3),
            "ROIC 5-Year Avg (%)": _avg_last_n(roic_series, 5),
        },
        "growth_variance": {
            "Sales Growth 1-Year (%)": sales_g1,
            "Sales Growth 3-Year CAGR (%)": sales_g3,
            "Sales Growth 5-Year CAGR (%)": sales_g5,
            "Sales Growth 3-Year Variance": sales_v3,
            "Sales Growth 5-Year Variance": sales_v5,
            "Profit Growth 1-Year (%)": prof_g1,
            "Profit Growth 3-Year CAGR (%)": prof_g3,
            "Profit Growth 5-Year CAGR (%)": prof_g5,
            "Profit Growth 3-Year Variance": prof_v3,
            "Profit Growth 5-Year Variance": prof_v5,
            "Profit Growth 7-Year Variance": prof_v7,
            "EPS Growth 5-Year CAGR (%)": eps_g5,
            "EPS 10-Year Cumulative Growth (%)": eps_10y_cum_growth,
            "Free Cash Flow 5-Year CAGR (%)": fcf_g5,
            "EPS Variance 3-Year": eps_v3,
            "EPS Variance 5-Year": eps_v5,
            "EPS Variance 7-Year": eps_v7,
            "EPS Variance 10-Year": eps_v10,
        },
        "solvency_debt": {
            "Total Debt": round(debt_last, 2),
            "Debt-to-Equity Ratio": de_ratio,
            "Debt Capacity Ratio (Debt/EBITDA)": debt_capacity,
            "Debt Payoff Years (Debt/FCF)": debt_to_fcf,
            "Debt-to-Profit Ratio": debt_to_profit,
            "DebtPlus Ratio": debt_plus,
            "Debt (3 Years Back)": _past_val(borrowings, 3),
            "Debt (5 Years Back)": _past_val(borrowings, 5),
            "Debt (7 Years Back)": _past_val(borrowings, 7),
            "Debt (10 Years Back)": _past_val(borrowings, 10),
            "Interest Coverage Ratio": int_cov,
            "Altman Z-Score": altman_z,
            "Promoter Pledge (%)": pledge_pct,
        },
        "efficiency_cashflow": {
            "Free Cash Flow (FCF)": round(fcf_last, 2),
            "Cash Flow from Operations (CFO)": round(cfo_last, 2),
            "Capital Expenditure (CapEx)": round(capex_proxy, 2),
            "FCF to Net Profit Conversion (%)": fcf_to_pat,
            "CapEx to CFO Intensity (%)": capex_to_cfo,
            "Net Cash Flow": round(ncf_last, 2),
            "Current Ratio": curr_ratio,
            "Working Capital (Current)": round(wc_last, 2),
            "Previous Year Working Capital": _past_val(working_capital, 1),
            "Working Capital (3 Years Back)": _past_val(working_capital, 3),
            "Working Capital (5 Years Back)": _past_val(working_capital, 5),
            "Working Capital (7 Years Back)": _past_val(working_capital, 7),
            "Working Capital (10 Years Back)": _past_val(working_capital, 10),
            "Cash Conversion Cycle (Days)": ccc,
            "Inventory Turnover Ratio": inv_turnover,
            "Inventory Days": inv_days,
            "Total Assets": round(ta_last, 2),
            "Reserves": round(res_last, 2),
            "Employee Cost": round(emp_last, 2) if emp_last is not None else "N/A",
            "Export Revenue (%)": export_pct if export_pct is not None else "N/A (See Annual Report)",
            "Piotroski F-Score (0-9)": f_score,
            "G Factor / Mohanram Score (0-8)": g_factor,
        },
    }

    internals = {
        "cmp": cmp,
        "shares_cr": shares_cr,
        "latest_eps": latest_eps,
        "bvps": float(bvps) if bvps else 0.0,
        "sales_per_share": sales_per_share or 0.0,
        "pe": pe,
        "ex_cash_pe": ex_cash_pe,
        "pb": pb,
        "peg": peg,
        "pb_x_pe": pb_x_pe,
        "graham_number": graham_number,
        "intrinsic_val": intrinsic_val,
        "ncavps": ncavps,
        "earnings_yield": earnings_yield,
        "bond_yield": bond_yield,
        "roe": roe,
        "roe_3y": _avg_last_n(roe_series, 3),
        "roce": roce,
        "roce_3y": _avg_last_n(roce_series, 3),
        "roic": roic,
        "roic_5y": _avg_last_n(roic_series, 5),
        "opm": opm,
        "npm": npm,
        "de_ratio": de_ratio,
        "debt_to_fcf": debt_to_fcf,
        "curr_ratio": curr_ratio,
        "int_cov": int_cov,
        "altman_z": altman_z,
        "f_score": f_score,
        "g_factor": g_factor,
        "pledge_pct": pledge_pct,
        "sales_g5": sales_g5,
        "prof_g5": prof_g5,
        "eps_g5": eps_g5,
        "eps_10y_cum_growth": eps_10y_cum_growth,
        "eps_v10": eps_v10,
        "bv_g5": _cagr(net_worth, 5),
        "cfo_last": cfo_last,
        "np_last": np_last,
        "fcf_last": round(fcf_last, 2),
        "fcf_yield": fcf_yield,
        "fcf_margin": fcf_margin,
        "fcf_to_pat": fcf_to_pat,
        "cmp_fcf": cmp_fcf,
        "fcf_g5": fcf_g5,
        "capex_proxy": round(capex_proxy, 2),
        "dep_last": dep_last,
        "wc_last": wc_last,
        "wc_prev": _past_val(working_capital, 1) or wc_last,
        "debt_last": debt_last,
        "debt_5y_back": _past_val(borrowings, 5),
        "cash_last": cash_last,
        "market_cap": market_cap,
        "div_yield": div_yield,
        "inv_days": inv_days,
        "inv_growth_yoy": inv_growth_yoy,
        "sales_growth_yoy": sales_growth_yoy,
        "series": {
            "years": year_labels,
            "sales": _align_series(sales),
            "net_profit": _align_series(net_profit),
            "opm": _align_series(opm_series),
            "eps": _align_series(eps_series),
            "cfo": _align_series(cfo),
            "bvps": bvps_series,
            "capex": _align_series(capex_series),
            "fcf": _align_series(fcf_series),
            "fcf_margin": _align_series(fcf_margin_series),
            "debt": _align_series(borrowings),
            "debt_to_equity": _align_series(de_series),
            "cash_reserves": _align_series(cash_eq),
            "reserves": _align_series(reserves),
            "working_capital": _align_series(working_capital),
            "pe_history": hist_pe,
            "pb_history": hist_pb,
            "ev_ebitda_history": hist_ev_ebitda,
            "mcap_sales_history": hist_mcap_sales,
        },
    }

    return {"ratios": ratios, "internals": internals}