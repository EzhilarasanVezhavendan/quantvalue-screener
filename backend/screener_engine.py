import re
import time
from concurrent.futures import ThreadPoolExecutor

# ============================================================================
# 1. SECTOR-CATEGORIZED EQUITY UNIVERSE
# ============================================================================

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


# ============================================================================
# 2. SHORTHAND ALIASES & PRECOMPUTED LOWERCASE LOOKUP MAPS
# ============================================================================

# Maps Screener.in shorthand terms -> canonical metric titles in QuantValue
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
    "ncavps": "Net Current Asset Value Per Share (NCAVPS)",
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

# Precomputed lowercase dictionary for O(1) alias resolution
_LOWER_ALIAS_MAP = {k.lower(): v.lower() for k, v in METRIC_ALIASES.items()}

# In-memory TTL cache storing flattened stock rows for 15 minutes (900 seconds)
_SCREENER_ROW_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SECONDS = 900

# Precompiled regex patterns for fast query parsing
_CLAUSE_REGEX = re.compile(r"^(.+?)\s*(>=|<=|!=|=|>|<)\s*(-?\d+(?:\.\d+)?)\s*%?$")
_OR_SPLIT_REGEX = re.compile(r"\bor\b")
_AND_SPLIT_REGEX = re.compile(r"\band\b")


# ============================================================================
# 3. METRIC FLATTENING & CACHED STOCK EVALUATION
# ============================================================================

def flatten_stock_metrics(analysis: dict) -> tuple[dict, dict, dict]:
    """
    Flattens meta values, Guru scores, Sector score, and all 78+ fundamental ratios into:
      1. display_flat: Canonical display title -> numeric value
      2. lower_flat: Lowercase title -> numeric value (for O(1) query filtering)
      3. categorized_ratios: Category key -> list of metric titles (for Ratio Gallery tabs)
    """
    meta = analysis.get("meta") or {}
    gurus = analysis.get("gurus") or {}
    sec = analysis.get("sector_analysis") or {}
    ai = (analysis.get("forecast") or {}).get("ai_advisor") or {}

    display_flat = {
        "Current Price": meta.get("cmp"),
        "Blended Fair Value": ai.get("blended_fair_value"),
        "Margin of Safety (%)": ai.get("margin_of_safety_pct"),
        "Graham Score": (gurus.get("graham") or {}).get("score"),
        "Buffett Score": (gurus.get("buffett") or {}).get("score"),
        "Lynch Score": (gurus.get("lynch") or {}).get("score"),
        "Sector Fit Score": sec.get("score"),
    }

    categorized = {
        "most_used": [
            "Current Price",
            "Market Capitalization",
            "Price-to-Earnings (P/E)",
            "Price-to-Book (P/B)",
            "PEG Ratio",
            "Return on Capital Employed - ROCE (%)",
            "Return on Equity - ROE (%)",
            "Return on Assets - ROA (%)",
            "Debt-to-Equity (D/E)",
            "Interest Coverage Ratio",
            "Free Cash Flow Yield (%)",
            "Piotroski F-Score (0-9)",
            "Graham Score",
            "Buffett Score",
            "Lynch Score",
        ]
    }

    for cat_key, group_dict in (analysis.get("ratios") or {}).items():
        if isinstance(group_dict, dict):
            display_flat.update(group_dict)
            categorized[cat_key] = list(group_dict.keys())

    lower_flat = {k.lower(): v for k, v in display_flat.items()}
    return display_flat, lower_flat, categorized


def _get_cached_or_analyze(ticker: str, analyze_fn) -> dict | None:
    """Fetches a stock's flattened row from _SCREENER_ROW_CACHE or computes it once."""
    now = time.time()
    cached = _SCREENER_ROW_CACHE.get(ticker)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    try:
        res = analyze_fn(ticker)
        display_flat, lower_flat, categorized = flatten_stock_metrics(res)
        row_obj = {
            "ticker": res["meta"]["ticker"],
            "name": res["meta"]["name"],
            "sector": res["meta"]["sector"],
            "industry": res["meta"]["industry"],
            "currency": res["meta"]["currency"],
            "verdict": res["forecast"]["ai_advisor"]["overall_verdict"],
            "verdict_badge": res["forecast"]["ai_advisor"]["verdict_badge"],
            "metrics": display_flat,
            "_metrics_lower": lower_flat,
            "_categorized": categorized,
        }
        _SCREENER_ROW_CACHE[ticker] = (now, row_obj)
        return row_obj
    except Exception:
        return None


# ============================================================================
# 4. SAFE LOWERCASE QUERY PARSER & EVALUATOR (ZERO EVAL)
# ============================================================================

def _resolve_lowercase_key(raw_field_lower: str, lower_keys: list[str]) -> str | None:
    """Resolves a normalized lowercase field name to an exact lowercase metric key."""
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
    Normalizes the query string to lowercase once, strips trailing AND/OR keywords,
    and parses OR-separated blocks of AND-separated conditions into (lowercase_key, op, float_target).
    """
    q_low = (query_str or "").strip().lower()
    if not q_low:
        return []

    # Strip trailing 'and' or 'or' if the user left one at the end of a line
    q_low = re.sub(r"(?:\b(?:and|or)\b\s*)+$", "", q_low).strip()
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
                    f"Incomplete or invalid condition: '{part}'. Format each rule as '<Ratio> <Operator> <Number>' (e.g., 'pe < 20')."
                )
            raw_field, op, num_str = m.group(1), m.group(2), m.group(3)
            resolved_key = _resolve_lowercase_key(raw_field, lower_keys)
            if not resolved_key:
                raise ValueError(
                    f"Unknown ratio '{raw_field.strip()}'. Click 'SHOW ALL RATIOS' to insert a valid ratio name."
                )
            and_conditions.append((resolved_key, op, float(num_str)))

        if and_conditions:
            parsed_or_groups.append(and_conditions)

    return parsed_or_groups
    """
    Normalizes the query string to lowercase once and parses OR-separated blocks
    of AND-separated conditions into (lowercase_key, operator, float_target).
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
                raise ValueError(
                    f"Unknown ratio or field: '{raw_field.strip()}'. Use autocomplete or click 'Show All Ratios'."
                )
            and_conditions.append((resolved_key, op, float(num_str)))

        if and_conditions:
            parsed_or_groups.append(and_conditions)

    return parsed_or_groups


def _evaluate_condition(actual: float | None, op: str, target: float) -> bool:
    """Safely evaluates one numeric comparison without eval()."""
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
    """Returns True if metrics_lower passes all conditions in at least one OR-group."""
    if not or_groups:
        return True
    for and_group in or_groups:
        if all(_evaluate_condition(metrics_lower.get(field), op, target) for field, op, target in and_group):
            return True
    return False


# ============================================================================
# 5. MAIN SCREENER EXECUTION ENTRYPOINT
# ============================================================================

def run_stock_screen(
    analyze_fn,
    query_str: str = "",
    sector_key: str = "all",
    custom_tickers: list[str] | None = None,
) -> dict:
    """
    Executes a normalized Screener.in-style query concurrently across the selected
    sector universe or custom ticker list, returning matched stocks and categorized ratios.
    """
    clean_sector = (sector_key or "all").strip().lower()

    if custom_tickers:
        tickers = []
        for t in custom_tickers:
            clean = (t or "").strip().upper()
            if clean:
                tickers.append(clean if "." in clean else f"{clean}.NS")
        tickers = list(dict.fromkeys(tickers))[:30]
        universe_label = "Custom / Watchlist Tickers"
    else:
        sec_obj = UNIVERSE_BY_SECTOR.get(clean_sector) or UNIVERSE_BY_SECTOR["all"]
        tickers = sec_obj["tickers"]
        universe_label = sec_obj["label"]

    analyzed_rows = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(_get_cached_or_analyze, t, analyze_fn) for t in tickers]
        for fut in futures:
            row = fut.result()
            if row is not None:
                analyzed_rows.append(row)

    available_keys = (
        list(analyzed_rows[0]["metrics"].keys())
        if analyzed_rows
        else list(dict.fromkeys(METRIC_ALIASES.values()))
    )
    categorized_ratios = analyzed_rows[0]["_categorized"] if analyzed_rows else {}

    lower_keys = [k.lower() for k in available_keys]
    parsed_rules = parse_screener_query(query_str, lower_keys)

    matched = []
    for row in analyzed_rows:
        if matches_query(row["_metrics_lower"], parsed_rules):
            clean_row = {k: v for k, v in row.items() if not k.startswith("_")}
            matched.append(clean_row)

    return {
        "universe_label": universe_label,
        "scanned_count": len(analyzed_rows),
        "matched_count": len(matched),
        "total_ratios_count": len(available_keys),
        "available_columns": available_keys,
        "categorized_ratios": categorized_ratios,
        "results": matched,
    }