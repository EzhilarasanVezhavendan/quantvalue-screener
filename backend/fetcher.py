import re
import requests
import pandas as pd
import yfinance as yf
from bs4 import BeautifulSoup
from cachetools import TTLCache, cached
from backend.logger import log_event, log_error

# Cache responses for 1 hour to stay fast and respect rate limits
_data_cache = TTLCache(maxsize=150, ttl=3600)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
    )
}


def search_companies(query: str) -> list[dict]:
    """Search Indian (Screener + NSE/BSE) and Global (Yahoo) stocks by name or ticker."""
    results = []
    seen = set()

    # 1. Screener.in autocomplete for Indian NSE/BSE stocks
    try:
        resp = requests.get(
            f"https://www.screener.in/api/company/search/?q={requests.utils.quote(query)}",
            headers=HEADERS,
            timeout=6,
        )
        if resp.status_code == 200:
            for item in resp.json()[:8]:
                url = item.get("url", "")
                parts = [p for p in url.split("/") if p]
                symbol = parts[1] if len(parts) >= 2 else ""
                if symbol and symbol not in seen:
                    seen.add(symbol)
                    results.append({
                        "symbol": f"{symbol}.NS",
                        "screener_slug": symbol,
                        "name": item.get("name", symbol),
                        "exchange": "NSE/BSE (India)",
                    })
    except Exception as e:
        log_error("SEARCH_SCREENER_FAILED", str(e), query)

    # 2. Yahoo Finance autocomplete fallback (Global + NSE/BSE)
    try:
        yf_resp = requests.get(
            f"https://query2.finance.yahoo.com/v1/finance/search?q={requests.utils.quote(query)}&quotesCount=8",
            headers=HEADERS,
            timeout=6,
        )
        if yf_resp.status_code == 200:
            for q in yf_resp.json().get("quotes", []):
                sym = q.get("symbol", "")
                if sym and sym not in seen and q.get("quoteType") == "EQUITY":
                    seen.add(sym)
                    results.append({
                        "symbol": sym,
                        "screener_slug": sym.replace(".NS", "").replace(".BO", ""),
                        "name": q.get("longname") or q.get("shortname") or sym,
                        "exchange": q.get("exchDisp", "Global"),
                    })
    except Exception as e:
        log_error("SEARCH_YAHOO_FAILED", str(e), query)

    log_event(
        "SEARCH_EXECUTED",
        status="SUCCESS" if results else "WARNING",
        details={"query": query, "result_count": len(results)},
    )
    return results[:10]


def _parse_screener_tables(slug: str) -> dict:
    """Scrapes all available historical years (up to 12+ yrs) of P&L, Balance Sheet, Cash Flow & Shareholding."""
    for suffix in ["consolidated/", ""]:
        url = f"https://www.screener.in/company/{slug}/{suffix}"
        try:
            resp = requests.get(url, headers=HEADERS, timeout=10)
            if resp.status_code == 200 and "profit-loss" in resp.text:
                soup = BeautifulSoup(resp.text, "lxml")
                out = {"source": "screener", "url": url, "top_ratios": {}, "tables": {}}

                for li in soup.select("#top-ratios li"):
                    name_el = li.select_one(".name")
                    val_el = li.select_one(".number")
                    if name_el and val_el:
                        key = name_el.get_text(strip=True)
                        val_txt = val_el.get_text(strip=True).replace(",", "")
                        try:
                            out["top_ratios"][key] = float(val_txt)
                        except ValueError:
                            out["top_ratios"][key] = val_txt

                for sec_id in ["profit-loss", "balance-sheet", "cash-flow", "shareholding"]:
                    sec = soup.find("section", id=sec_id)
                    if not sec:
                        continue
                    table = sec.find("table", class_="data-table")
                    if not table:
                        continue
                    headers = [th.get_text(strip=True) for th in table.select("thead th")]
                    if not headers:
                        continue
                    headers[0] = "Metric"
                    rows = []
                    for tr in table.select("tbody tr"):
                        cells = [td.get_text(strip=True).replace(",", "").replace("%", "") for td in tr.find_all("td")]
                        if len(cells) == len(headers):
                            cells[0] = re.sub(r"\+$", "", cells[0]).strip()
                            rows.append(cells)
                    if rows:
                        df = pd.DataFrame(rows, columns=headers).set_index("Metric")
                        ttm_col = df["TTM"] if "TTM" in df.columns else None
                        annual_cols = [c for c in df.columns if c != "TTM"]
                        df_num = df[annual_cols].apply(pd.to_numeric, errors="coerce")
                        out["tables"][sec_id] = df_num
                        if ttm_col is not None:
                            out["tables"][f"{sec_id}_ttm"] = pd.to_numeric(ttm_col, errors="coerce")

                pledge = 0.0
                sh = out["tables"].get("shareholding")
                if sh is not None:
                    for idx in sh.index:
                        if "pledge" in idx.lower():
                            pledge = float(sh.loc[idx].dropna().iloc[-1]) if not sh.loc[idx].dropna().empty else 0.0
                out["promoter_pledge"] = pledge
                return out
        except Exception as e:
            log_error("SCREENER_SCRAPE_ERROR", str(e), slug)
    return {}


@cached(_data_cache)
def fetch_stock_bundle(ticker: str) -> dict:
    """Unified fetcher pulling MAX available price history (back to 1992/IPO) + 10-12Y statements."""
    ticker = ticker.upper().strip()
    is_indian = ticker.endswith(".NS") or ticker.endswith(".BO")
    slug = ticker.replace(".NS", "").replace(".BO", "")

    yf_ticker = yf.Ticker(ticker)
    info = {}
    try:
        info = yf_ticker.info or {}
    except Exception as e:
        log_error("YF_INFO_FAILED", str(e), ticker)

    # Fetch MAX available historical price & volume data (from 1992 / listing date to today)
    hist = pd.DataFrame()
    try:
        hist = yf_ticker.history(period="max", interval="1d")
    except Exception as e:
        log_error("YF_HISTORY_MAX_FAILED", str(e), ticker)

    screener_data = _parse_screener_tables(slug) if is_indian else {}

    yf_financials = {}
    if not screener_data:
        try:
            yf_financials = {
                "income": yf_ticker.financials,
                "balance": yf_ticker.balance_sheet,
                "cashflow": yf_ticker.cashflow,
            }
        except Exception as e:
            log_error("YF_STATEMENTS_FAILED", str(e), ticker)

    cmp = (
        info.get("currentPrice")
        or info.get("regularMarketPrice")
        or (float(hist["Close"].iloc[-1]) if not hist.empty else None)
    )

    if cmp:
        earliest_date = hist.index[0].strftime("%Y-%m-%d") if not hist.empty else "N/A"
        log_event(
            "FETCH_STOCK_SUCCESS",
            status="SUCCESS",
            ticker=ticker,
            details={
                "cmp": cmp,
                "earliest_price_date": earliest_date,
                "price_rows": len(hist),
                "has_screener": bool(screener_data),
            },
        )
    else:
        log_error("FETCH_STOCK_FAILED", "No CMP or historical price returned", ticker)

    return {
        "ticker": ticker,
        "name": info.get("longName") or info.get("shortName") or slug,
        "sector": info.get("sector", "N/A"),
        "industry": info.get("industry", "N/A"),
        "currency": "₹" if is_indian else "$",
        "is_indian": is_indian,
        "cmp": cmp,
        "high_52w": info.get("fiftyTwoWeekHigh"),
        "low_52w": info.get("fiftyTwoWeekLow"),
        "info": info,
        "price_history": hist,
        "screener": screener_data,
        "yf_financials": yf_financials,
    }