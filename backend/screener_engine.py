import re
from concurrent.futures import ThreadPoolExecutor

UNIVERSE_BY_SECTOR = {
    "all": {
        "label": "All Sectors (Flagship Universe)",
        "tickers": [
            "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "IDFCFIRSTB.NS", "KTKBANK.NS",
            "TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS",
            "ITC.NS", "HINDUNILVR.NS", "NESTLEIND.NS", "JYOTHYLAB.NS",
            "SUNPHARMA.NS", "NATCOPHARM.NS", "DRREDDY.NS", "CIPLA.NS",
            "TMPV.NS", "MARUTI.NS", "M&M.NS", "BAJAJ-AUTO.NS",
            "RELIANCE.NS", "TATASTEEL.NS", "ONGC.NS", "PIDILITIND.NS",
            "LT.NS", "NTPC.NS", "POWERGRID.NS", "IEX.NS",
            "AAPL", "MSFT", "NVDA", "GOOGL",
        ],
    },
    "banking_finance": {
        "label": "Banking & Financial Services",
        "tickers": [
            "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS",
            "AXISBANK.NS", "IDFCFIRSTB.NS", "KTKBANK.NS", "INDUSINDBK.NS",
            "SOUTHBANK.NS", "BAJFINANCE.NS", "MANAPPURAM.NS", "JPM",
        ],
    },
    "it_software": {
        "label": "IT Services & Software",
        "tickers": [
            "TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS",
            "TECHM.NS", "LTIM.NS", "PERSISTENT.NS", "KPITTECH.NS",
            "MSFT", "AAPL", "GOOGL", "NVDA",
        ],
    },
    "fmcg_consumer": {
        "label": "FMCG & Consumer Staples",
        "tickers": [
            "ITC.NS", "HINDUNILVR.NS", "NESTLEIND.NS", "BRITANNIA.NS",
            "DABUR.NS", "MARICO.NS", "GODREJCP.NS", "TATACONSUM.NS",
            "JYOTHYLAB.NS", "VBL.NS", "PG", "KO",
        ],
    },
    "pharma_healthcare": {
        "label": "Pharma & Healthcare",
        "tickers": [
            "SUNPHARMA.NS", "NATCOPHARM.NS", "DRREDDY.NS", "CIPLA.NS",
            "DIVISLAB.NS", "LUPIN.NS", "APOLLOHOSP.NS", "AUROPHARMA.NS",
            "JNJ", "LLY",
        ],
    },
    "auto_ancillary": {
        "label": "Auto & Auto Ancillaries",
        "tickers": [
            "TMPV.NS", "MARUTI.NS", "M&M.NS", "BAJAJ-AUTO.NS",
            "EICHERMOT.NS", "HEROMOTOCO.NS", "TVSMOTOR.NS", "BHARATFORG.NS",
            "MOTHERSON.NS", "TSLA",
        ],
    },
    "commodities_energy": {
        "label": "Metals, Oil, Gas & Chemicals",
        "tickers": [
            "RELIANCE.NS", "TATASTEEL.NS", "HINDALCO.NS", "JSWSTEEL.NS",
            "ONGC.NS", "COALINDIA.NS", "PIDILITIND.NS", "SRF.NS",
            "DEEPAKNTR.NS", "XOM",
        ],
    },
    "industrials_infra": {
        "label": "Capital Goods, Power & Infra",
        "tickers": [
            "LT.NS", "NTPC.NS", "POWERGRID.NS", "IEX.NS",
            "SIEMENS.NS", "ABB.NS", "HAL.NS", "BEL.NS",
            "ULTRACEMCO.NS", "ADANIPORTS.NS",
        ],
    },
}

# Natural-language & Screener.in shorthand aliases -> exact flattened metric keys
METRIC_ALIASES = {
    "cmp": "Current Price",
    "price": "Current Price",
    "current price": "Current Price",
    "market cap": "Market Capitalization",
    "market capitalization": "Market Capitalization",
    "mar cap": "Market Capitalization",
    "pe": "Price-to-Earnings (P/E)",
    "p/e": "Price-to-Earnings (P/E)",
    "price to earning": "Price-to-Earnings (P/E)",
    "price to earnings": "Price-to-Earnings (P/E)",
    "pb": "Price-to-Book (P/B)",
    "p/b": "Price-to-Book (P/B)",
    "price to book": "Price-to-Book (P/B)",
    "peg": "PEG Ratio",
    "peg ratio": "PEG Ratio",
    "pegy": "PEGY Ratio",
    "roe": "Return on Equity - ROE (%)",
    "return on equity": "Return on Equity - ROE (%)",
    "roe 3yr": "ROE 3-Year Avg (%)",
    "roe 5yr": "ROE 5-Year Avg (%)",
    "roce": "Return on Capital Employed - ROCE (%)",
    "return on capital employed": "Return on Capital Employed - ROCE (%)",
    "roce 3yr": "ROCE 3-Year Avg (%)",
    "roce 5yr": "ROCE 5-Year Avg (%)",
    "roic": "Return on Invested Capital - ROIC (%)",
    "roic 3yr": "ROIC 3-Year Avg (%)",
    "roic 5yr": "ROIC 5-Year Avg (%)",
    "croic": "Cash Return on Invested Capital - CROIC (%)",
    "roa": "Return on Assets - ROA (%)",
    "return on assets": "Return on Assets - ROA (%)",
    "opm": "Operating Profit Margin - OPM (%)",
    "npm": "Net Profit Margin - NPM (%)",
    "debt to equity": "Debt-to-Equity (D/E)",
    "debt/equity": "Debt-to-Equity (D/E)",
    "d/e": "Debt-to-Equity (D/E)",
    "int coverage": "Interest Coverage Ratio",
    "interest coverage": "Interest Coverage Ratio",
    "current ratio": "Current Ratio",
    "ev/ebitda": "EV / EBITDA",
    "ev / ebitda": "EV / EBITDA",
    "fcf yield": "Free Cash Flow Yield (%)",
    "p/fcf": "Price to Free Cash Flow (P/FCF)",
    "fcf to pat": "FCF to Net Profit (%)",
    "graham number": "Graham Number",
    "intrinsic value": "Graham Intrinsic Value",
    "piotroski": "Piotroski F-Score (0-9)",
    "piotroski score": "Piotroski F-Score (0-9)",
    "altman z": "Altman Z-Score",
    "g-factor": "Mohanram G-Factor (0-8)",
    "graham score": "Graham Score",
    "buffett score": "Buffett Score",
    "lynch score": "Lynch Score",
    "sector score": "Sector Fit Score",
    "sales growth 5yr": "Sales 5-Year CAGR (%)",
    "profit growth 5yr": "Net Profit 5-Year CAGR (%)",
    "eps growth 5yr": "EPS 5-Year CAGR (%)",
    "dividend yield": "Dividend Yield (%)",
    "div yld": "Dividend Yield (%)",
    "promoters": "Promoter Holding (%)",
    "promoter holding": "Promoter Holding (%)",
    "pledge": "Pledged Percentage (%)",
}


def flatten_stock_metrics(analysis: dict) -> dict:
    """Combines meta, guru scores, sector score, and all 78+ ratios into a flat lookup dict."""
    meta = analysis.get("meta") or {}
    gurus = analysis.get("gurus") or {}
    sec = analysis.get("sector_analysis") or {}
    ai = (analysis.get("forecast") or {}).get("ai_advisor") or {}

    flat = {
        "Current Price": meta.get("cmp"),
        "Blended Fair Value": ai.get("blended_fair_value"),
        "Margin of Safety (%)": ai.get("margin_of_safety_pct"),
        "Graham Score": (gurus.get("graham") or {}).get("score"),
        "Buffett Score": (gurus.get("buffett") or {}).get("score"),
        "Lynch Score": (gurus.get("lynch") or {}).get("score"),
        "Sector Fit Score": sec.get("score"),
    }

    for _, group_dict in (analysis.get("ratios") or {}).items():
        if isinstance(group_dict, dict):
            for k, v in group_dict.items():
                flat[k] = v

    return flat


def _resolve_metric_key(raw_field: str, available_keys: list[str]) -> str | None:
    """Matches user-typed field names (exact, alias, or case-insensitive substring) to an exact key."""
    cleaned = re.sub(r"\s+", " ", raw_field.strip()).lower()
    if cleaned in METRIC_ALIASES:
        return METRIC_ALIASES[cleaned]

    lower_map = {k.lower(): k for k in available_keys}
    if cleaned in lower_map:
        return lower_map[cleaned]

    # Prefix / substring match fallback
    for k_low, orig in lower_map.items():
        if k_low.startswith(cleaned) or cleaned in k_low:
            return orig
    return None


def parse_screener_query(query_str: str, available_keys: list[str]) -> list[list[tuple[str, str, float]]]:
    """
    Parses a Screener-style query string into Disjunctive Normal Form:
      OR-separated groups of AND-separated conditions: (field, op, threshold).
    Example: 'Market cap > 500 AND PE < 20 AND ROCE > 15%'
    """
    if not query_str or not query_str.strip():
        return []

    or_blocks = re.split(r"\bOR\b", query_str.strip(), flags=re.IGNORECASE)
    parsed_or_groups = []

    clause_pattern = re.compile(r"^(.+?)\s*(>=|<=|!=|=|>|<)\s*(-?\d+(?:\.\d+)?)\s*%?$")

    for block in or_blocks:
        and_parts = re.split(r"\bAND\b", block.strip(), flags=re.IGNORECASE)
        and_conditions = []
        for part in and_parts:
            part = part.strip().strip("()")
            if not part:
                continue
            m = clause_pattern.match(part)
            if not m:
                raise ValueError(
                    f"Invalid condition syntax: '{part}'. Expected format like 'Price-to-Earnings (P/E) < 20' or 'ROCE > 15%'."
                )
            raw_field, op, num_str = m.group(1), m.group(2), m.group(3)
            resolved_key = _resolve_metric_key(raw_field, available_keys)
            if not resolved_key:
                raise ValueError(f"Unknown ratio or field: '{raw_field.strip()}'. Click 'Show All Ratios' to see valid names.")
            and_conditions.append((resolved_key, op, float(num_str)))

        if and_conditions:
            parsed_or_groups.append(and_conditions)

    return parsed_or_groups


def _evaluate_condition(actual: float | None, op: str, target: float) -> bool:
    if actual is None or not isinstance(actual, (int, float)):
        return False
    if op == ">":
        return actual > target
    if op == "<":
        return actual < target
    if op == ">=":
        return actual >= target
    if op == "<=":
        return actual <= target
    if op == "=":
        return abs(actual - target) < 1e-6
    if op == "!=":
        return abs(actual - target) >= 1e-6
    return False


def matches_query(flat_metrics: dict, or_groups: list[list[tuple[str, str, float]]]) -> bool:
    """Returns True if flat_metrics satisfies any OR-group (where every AND-condition in that group passes)."""
    if not or_groups:
        return True
    for and_group in or_groups:
        if all(_evaluate_condition(flat_metrics.get(field), op, target) for field, op, target in and_group):
            return True
    return False


def run_stock_screen(
    analyze_fn,
    query_str: str = "",
    sector_key: str = "all",
    custom_tickers: list[str] | None = None,
) -> dict:
    """
    Runs the query across the chosen sector universe (or custom tickers) concurrently,
    returning matched rows with their full flattened ratio maps for instant sorting/column edits.
    """
    if custom_tickers:
        tickers = []
        for t in custom_tickers:
            clean = t.strip().upper()
            if clean:
                tickers.append(clean if "." in clean else f"{clean}.NS")
        tickers = list(dict.fromkeys(tickers))[:30]
        universe_label = "Custom / Watchlist Tickers"
    else:
        sec_obj = UNIVERSE_BY_SECTOR.get(sector_key) or UNIVERSE_BY_SECTOR["all"]
        tickers = sec_obj["tickers"]
        universe_label = sec_obj["label"]

    analyzed_rows = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        future_map = {executor.submit(analyze_fn, t): t for t in tickers}
        for fut, t in future_map.items():
            try:
                res = fut.result()
                flat = flatten_stock_metrics(res)
                analyzed_rows.append({
                    "ticker": res["meta"]["ticker"],
                    "name": res["meta"]["name"],
                    "sector": res["meta"]["sector"],
                    "industry": res["meta"]["industry"],
                    "currency": res["meta"]["currency"],
                    "verdict": res["forecast"]["ai_advisor"]["overall_verdict"],
                    "verdict_badge": res["forecast"]["ai_advisor"]["verdict_badge"],
                    "metrics": flat,
                })
            except Exception:
                continue

    available_keys = list(analyzed_rows[0]["metrics"].keys()) if analyzed_rows else list(METRIC_ALIASES.values())
    parsed_rules = parse_screener_query(query_str, available_keys)

    matched = [row for row in analyzed_rows if matches_query(row["metrics"], parsed_rules)]

    return {
        "universe_label": universe_label,
        "scanned_count": len(analyzed_rows),
        "matched_count": len(matched),
        "available_columns": available_keys,
        "results": matched,
    }