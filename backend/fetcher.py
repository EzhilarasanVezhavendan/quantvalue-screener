import re
from typing import Any, Dict, List, Optional
import pandas as pd
import requests
import yfinance as yf
from bs4 import BeautifulSoup
from cachetools import TTLCache

# 1-hour in-memory TTL cache to prevent repeated upstream requests on Render
_FETCH_CACHE: TTLCache = TTLCache(maxsize=256, ttl=3600)

SCREENER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _clean_number(text: str) -> Optional[float]:
    if not text:
        return None
    cleaned = text.replace(",", "").replace("₹", "").replace("$", "").replace("%", "").strip()
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _normalize_ticker(raw_ticker: str) -> Dict[str, Any]:
    t = raw_ticker.strip().upper()
    is_indian = t.endswith(".NS") or t.endswith(".BO")
    base_symbol = t.replace(".NS", "").replace(".BO", "")
    # Default NSE suffix if user enters a bare Indian symbol like "ITC"
    if not is_indian and "." not in t and t.isalpha() and len(t) > 4:
        yf_symbol = f"{t}.NS"
        is_indian = True
    else:
        yf_symbol = t

    return {
        "input": t,
        "yf_symbol": yf_symbol,
        "screener_symbol": base_symbol,
        "is_indian": is_indian,
        "currency": "INR" if is_indian else "USD",
        "symbol_char": "₹" if is_indian else "$",
    }


def _parse_screener_table(section_el) -> Dict[str, Dict[str, float]]:
    """
    Parses a Screener.in financial statement table into:
    { "Row Label": { "Mar 2015": 1234.0, ... } }
    """
    if not section_el:
        return {}
    table = section_el.find("table")
    if not table:
        return {}

    headers: List[str] = []
    thead = table.find("thead")
    if thead:
        ths = thead.find_all("th")
        headers = [th.get_text(" ", strip=True) for th in ths[1:]]

    rows_data: Dict[str, Dict[str, float]] = {}
    tbody = table.find("tbody")
    if not tbody:
        return rows_data

    for tr in tbody.find_all("tr"):
        cells = tr.find_all(["td", "th"])
        if len(cells) < 2:
            continue
        row_name = re.sub(r"\s*\+\s*$", "", cells[0].get_text(" ", strip=True)).strip()
        if not row_name:
            continue
        series: Dict[str, float] = {}
        for idx, td in enumerate(cells[1:]):
            if idx >= len(headers):
                break
            col_label = headers[idx]
            val = _clean_number(td.get_text(" ", strip=True))
            if val is not None:
                series[col_label] = val
        if series:
            rows_data[row_name] = series

    return rows_data


def extract_screener_header_metrics(soup: BeautifulSoup) -> Dict[str, Any]:
    """
    Extracts Current Price, 52W High/Low, Market Cap, Stock P/E, Book Value,
    Dividend Yield, ROCE, ROE, and Face Value from Screener.in #top-ratios.
    Acts as primary metadata source and resilient fallback when Yahoo blocks cloud IPs.
    """
    meta: Dict[str, Any] = {
        "company_name": None,
        "sector": "N/A",
        "industry": "N/A",
        "current_price": None,
        "high_52w": None,
        "low_52w": None,
        "market_cap": None,
        "pe_ratio": None,
        "book_value": None,
        "dividend_yield": None,
        "roce": None,
        "roe": None,
        "face_value": None,
    }

    h1 = soup.find("h1")
    if h1:
        meta["company_name"] = h1.get_text(strip=True)

    # Extract Sector / Industry breadcrumbs if present
    peers_section = soup.select_one("#peers")
    if peers_section:
        links = [a.get_text(strip=True) for a in peers_section.select("p a") if a.get_text(strip=True)]
        if len(links) >= 1:
            meta["sector"] = links[0]
        if len(links) >= 2:
            meta["industry"] = links[1]

    for li in soup.select("#top-ratios li"):
        name_el = li.select_one(".name")
        val_el = li.select_one(".value")
        if not name_el or not val_el:
            continue

        label = name_el.get_text(strip=True).lower()
        raw_text = val_el.get_text(" ", strip=True).replace(",", "")
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", raw_text)]
        if not nums:
            continue

        if "current price" in label:
            meta["current_price"] = nums[0]
        elif "high / low" in label:
            meta["high_52w"] = nums[0]
            if len(nums) > 1:
                meta["low_52w"] = nums[1]
        elif "market cap" in label:
            meta["market_cap"] = nums[0]
        elif "stock p/e" in label:
            meta["pe_ratio"] = nums[0]
        elif "book value" in label:
            meta["book_value"] = nums[0]
        elif "dividend yield" in label:
            meta["dividend_yield"] = nums[0]
        elif "roce" in label:
            meta["roce"] = nums[0]
        elif "roe" in label:
            meta["roe"] = nums[0]
        elif "face value" in label:
            meta["face_value"] = nums[0]

    return meta


def fetch_screener_data(symbol: str) -> Dict[str, Any]:
    """
    Fetches consolidated (or standalone fallback) financial statements and top ratios
    from Screener.in for Indian equities.
    """
    urls = [
        f"https://www.screener.in/company/{symbol}/consolidated/",
        f"https://www.screener.in/company/{symbol}/",
    ]

    for url in urls:
        try:
            resp = requests.get(url, headers=SCREENER_HEADERS, timeout=15)
            if resp.status_code != 200:
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            meta = extract_screener_header_metrics(soup)

            pnl = _parse_screener_table(soup.select_one("#profit-loss"))
            bs = _parse_screener_table(soup.select_one("#balance-sheet"))
            cf = _parse_screener_table(soup.select_one("#cash-flow"))
            quarters = _parse_screener_table(soup.select_one("#quarters"))
            ratios = _parse_screener_table(soup.select_one("#ratios"))
            shareholding = _parse_screener_table(soup.select_one("#shareholding"))

            # If consolidated P&L is empty, fall through to standalone URL
            if not pnl and url.endswith("/consolidated/"):
                continue

            return {
                "source": "screener",
                "meta": meta,
                "pnl": pnl,
                "balance_sheet": bs,
                "cash_flow": cf,
                "quarters": quarters,
                "ratios": ratios,
                "shareholding": shareholding,
            }
        except Exception as exc:
            print(f"[WARN] Screener fetch error for {url}: {exc}")

    return {}


def fetch_yfinance_history_safe(yf_symbol: str) -> Dict[str, Any]:
    """
    Fetches full historical OHLCV data using /v8/finance/chart/ via .history().
    Explicitly avoids .info / .fast_info which trigger Yahoo's crumb-gated
    quoteSummary endpoint (HTTP 429 / 401 Invalid Crumb on cloud servers).
    """
    result: Dict[str, Any] = {
        "current_price": None,
        "high_52w": None,
        "low_52w": None,
        "dates": [],
        "closes": [],
        "volumes": [],
    }

    try:
        ticker_obj = yf.Ticker(yf_symbol)
        hist = ticker_obj.history(period="max", interval="1d", auto_adjust=True)

        if hist is None or hist.empty or "Close" not in hist.columns:
            return result

        hist = hist.dropna(subset=["Close"])
        if hist.empty:
            return result

        closes = hist["Close"].tolist()
        result["dates"] = [idx.strftime("%Y-%m-%d") for idx in hist.index]
        result["closes"] = [round(float(c), 2) for c in closes]
        result["volumes"] = (
            [int(v) if pd.notna(v) else 0 for v in hist["Volume"].tolist()]
            if "Volume" in hist.columns
            else []
        )
        result["current_price"] = round(float(closes[-1]), 2)

        recent_1y = hist.tail(252)
        if "High" in recent_1y.columns and not recent_1y["High"].dropna().empty:
            result["high_52w"] = round(float(recent_1y["High"].max()), 2)
        else:
            result["high_52w"] = round(float(recent_1y["Close"].max()), 2)

        if "Low" in recent_1y.columns and not recent_1y["Low"].dropna().empty:
            result["low_52w"] = round(float(recent_1y["Low"].min()), 2)
        else:
            result["low_52w"] = round(float(recent_1y["Close"].min()), 2)

    except Exception as exc:
        print(f"[WARN] yfinance history unavailable for {yf_symbol}: {exc}")

    return result


def _df_to_statement_dict(df: Optional[pd.DataFrame]) -> Dict[str, Dict[str, float]]:
    """Converts a yfinance financial statement DataFrame into Screener-style dict."""
    if df is None or df.empty:
        return {}
    out: Dict[str, Dict[str, float]] = {}
    # Sort columns chronologically ascending
    cols = sorted(list(df.columns))
    for row_label in df.index:
        series: Dict[str, float] = {}
        for col in cols:
            val = df.loc[row_label, col]
            if pd.notna(val):
                col_name = col.strftime("%b %Y") if hasattr(col, "strftime") else str(col)
                # Convert USD raw dollars to Millions for clean scaling
                series[col_name] = round(float(val) / 1e6, 2)
        if series:
            out[str(row_label)] = series
    return out


def fetch_us_yfinance_statements(yf_symbol: str) -> Dict[str, Any]:
    """Fetches financial statements for non-Indian (e.g., Nasdaq/NYSE) tickers."""
    try:
        t = yf.Ticker(yf_symbol)
        pnl = _df_to_statement_dict(getattr(t, "financials", None))
        bs = _df_to_statement_dict(getattr(t, "balance_sheet", None))
        cf = _df_to_statement_dict(getattr(t, "cashflow", None))
        return {
            "source": "yfinance",
            "meta": {"company_name": yf_symbol, "sector": "Global Equity", "industry": "N/A"},
            "pnl": pnl,
            "balance_sheet": bs,
            "cash_flow": cf,
            "quarters": {},
            "ratios": {},
            "shareholding": {},
        }
    except Exception as exc:
        print(f"[WARN] US statements fetch error for {yf_symbol}: {exc}")
        return {}


def fetch_stock_bundle(raw_ticker: str) -> Dict[str, Any]:
    """
    Unified entry point: fetches price history + fundamental statements,
    merges Screener.in and yfinance safely with Screener price fallbacks,
    and caches the normalized bundle for 1 hour.
    """
    norm = _normalize_ticker(raw_ticker)
    cache_key = norm["yf_symbol"]

    if cache_key in _FETCH_CACHE:
        return _FETCH_CACHE[cache_key]

    yf_hist = fetch_yfinance_history_safe(norm["yf_symbol"])

    if norm["is_indian"]:
        fund_data = fetch_screener_data(norm["screener_symbol"])
        # Fallback if bare symbol failed on Screener
        if not fund_data and norm["input"] != norm["screener_symbol"]:
            fund_data = fetch_screener_data(norm["input"])
    else:
        fund_data = fetch_us_yfinance_statements(norm["yf_symbol"])

    meta = fund_data.get("meta", {}) if fund_data else {}

    # Priority: live yfinance chart close -> Screener.in CMP -> None
    current_price = yf_hist.get("current_price") or meta.get("current_price")
    high_52w = yf_hist.get("high_52w") or meta.get("high_52w")
    low_52w = yf_hist.get("low_52w") or meta.get("low_52w")

    # If yfinance chart history was blocked on cloud IP, synthesize a minimal
    # fallback point from Screener CMP so charts never crash on empty arrays
    dates = yf_hist.get("dates") or []
    closes = yf_hist.get("closes") or []
    volumes = yf_hist.get("volumes") or []
    if not closes and current_price is not None:
        dates = [pd.Timestamp.utcnow().strftime("%Y-%m-%d")]
        closes = [float(current_price)]
        volumes = [0]

    bundle: Dict[str, Any] = {
        "ticker": norm["yf_symbol"],
        "symbol": norm["screener_symbol"],
        "is_indian": norm["is_indian"],
        "currency": norm["currency"],
        "currency_symbol": norm["symbol_char"],
        "company_name": meta.get("company_name") or norm["screener_symbol"],
        "sector": meta.get("sector") or "N/A",
        "industry": meta.get("industry") or "N/A",
        "current_price": current_price,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "market_cap": meta.get("market_cap"),
        "pe_ratio": meta.get("pe_ratio"),
        "book_value": meta.get("book_value"),
        "dividend_yield": meta.get("dividend_yield"),
        "roce": meta.get("roce"),
        "roe": meta.get("roe"),
        "face_value": meta.get("face_value"),
        "price_history": {
            "dates": dates,
            "closes": closes,
            "volumes": volumes,
        },
        "statements": {
            "pnl": fund_data.get("pnl", {}) if fund_data else {},
            "balance_sheet": fund_data.get("balance_sheet", {}) if fund_data else {},
            "cash_flow": fund_data.get("cash_flow", {}) if fund_data else {},
            "quarters": fund_data.get("quarters", {}) if fund_data else {},
            "ratios": fund_data.get("ratios", {}) if fund_data else {},
            "shareholding": fund_data.get("shareholding", {}) if fund_data else {},
        },
    }

    # Only cache when we actually retrieved meaningful price or statement data
    if current_price is not None or bundle["statements"]["pnl"]:
        _FETCH_CACHE[cache_key] = bundle

    return bundle