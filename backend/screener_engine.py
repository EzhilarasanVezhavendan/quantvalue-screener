import re
import time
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

# Lowercase aliases -> exact canonical metric key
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
    "price to book value": "Price-to-Book (P/B)",
    "book value": "Book Value Per Share (BVPS)",
    "bvps": "Book Value Per Share (BVPS)",
    "pb x pe": "Graham P/B × P/E Multiplier",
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

# Precomputed lowercase lookup table for O(1) resolution
_LOWER_ALIAS_MAP = {k.lower(): v.lower() for k, v in METRIC_ALIASES.items()}

# In-memory TTL cache for flattened stock rows (15 minutes) so subsequent queries run in <2ms
_SCREENER_ROW_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 900

_CLAUSE_REGEX = re.compile(r"^(.+?)\s*(>=|<=|!=|=|>|<)\s*(-?\d+(?:\.\d+)?)\s*%?$")
_OR_SPLIT_REGEX = re.compile(r"\bor\b")
_AND_SPLIT_REGEX = re.compile(r"\band\b")


def flatten_stock_metrics(analysis: dict) -> tuple[dict, dict]:
    """Returns (display_metrics_dict, lowercase_metrics_dict) for O(1) query filtering."""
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
            flat.update(group_dict)

    flat_lower = {k.lower(): v for k, v in flat.items()}
    return flat, flat_lower


def _get_cached_or_analyze(ticker: str, analyze_fn) -> dict | None:
    now = time.time()
    cached = _SCREENER_ROW_CACHE.get(ticker)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    try:
        res = analyze_fn(ticker)
        flat, flat_lower = flatten_stock_metrics(res)
        row_obj = {
            "ticker": res["meta"]["ticker"],
            "name": res["meta"]["name"],
            "sector": res["meta"]["sector"],
            "industry": res["meta"]["industry"],
            "currency": res["meta"]["currency"],
            "verdict": res["forecast"]["ai_advisor"]["overall_verdict"],
            "verdict_badge": res["forecast"]["ai_advisor"]["verdict_badge"],
            "metrics": flat,
            "_metrics_lower": flat_lower,
        }
        _SCREENER_ROW_CACHE[ticker] = (now, row_obj)
        return row_obj
    except Exception:
        return None


def _resolve_lowercase_key(raw_field_lower: str, lower_keys: list[str]) -> str | None:
    """Resolves a normalized lowercase field string to an exact lowercase metric key."""
    cleaned = " ".join(raw_field_lower.split())
    if cleaned in _LOWER_ALIAS_MAP:
        return _LOWER_ALIAS_MAP[cleaned]
    if cleaned in lower_keys:
        return cleaned
    for k in lower_keys:
        if k.startswith(cleaned) or cleaned in k:
            return k
    return None


def parse_screener_query(query_str: str, lower_keys: list[str]) -> list[list[tuple[str, str, float]]]:
    """
    Normalizes the query string to lowercase once and parses OR/AND clauses into
    (lowercase_metric_key, operator, float_threshold).
    """
    q_low = (query_str or "").strip().lower()
    if not q_low:
        return []

    or_blocks = _OR_SPLIT_REGEX.split(q_low)
    parsed_or_groups = []

    for block in or_blocks:
        and_parts = _AND_SPLIT_REGEX.split(block.strip())
        and_conditions = []
        for part in and_parts:
            part = part.strip().strip("()")
            if not part:
                continue
            m = _CLAUSE_REGEX.match(part)
            if not m:
                raise ValueError(
                    f"Invalid condition syntax: '{part}'. Example: 'price-to-earnings (p/e) < 20' or 'roce > 15%'."
                )
            raw_field, op, num_str = m.group(1), m.group(2), m.group(3)
            resolved_key = _resolve_lowercase_key(raw_field, lower_keys)
            if not resolved_key:
                raise ValueError(f"Unknown ratio or field: '{raw_field.strip()}'. Use autocomplete or 'Show All Ratios'.")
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


def matches_query(metrics_lower: dict, or_groups: list[list[tuple[str, str, float]]]) -> bool:
    if not or_groups:
        return True
    for and_group in or_groups:
        if all(_evaluate_condition(metrics_lower.get(field), op, target) for field, op, target in and_group):
            return True
    return False


def run_stock_screen(
    analyze_fn,
    query_str: str = "",
    sector_key: str = "all",
    custom_tickers: list[str] | None = None,
) -> dict:
    """Runs the normalized query concurrently with TTL caching for sub-millisecond re-queries."""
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
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(_get_cached_or_analyze, t, analyze_fn) for t in tickers]
        for fut in futures:
            row = fut.result()
            if row is not None:
                analyzed_rows.append(row)

    available_keys = list(analyzed_rows[0]["metrics"].keys()) if analyzed_rows else list(dict.fromkeys(METRIC_ALIASES.values()))
    lower_keys = [k.lower() for k in available_keys]
    parsed_rules = parse_screener_query(query_str, lower_keys)

    matched = []
    for row in analyzed_rows:
        if matches_query(row["_metrics_lower"], parsed_rules):
            # Strip internal _metrics_lower before returning JSON payload
            clean_row = {k: v for k, v in row.items() if k != "_metrics_lower"}
            matched.append(clean_row)

    return {
        "universe_label": universe_label,
        "scanned_count": len(analyzed_rows),
        "matched_count": len(matched),
        "available_columns": available_keys,
        "results": matched,
    }