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
                out = {
                    "source": "screener",
                    "url": url,
                    "company_name": None,
                    "sector": None,
                    "industry": None,
                    "high_52w": None,
                    "low_52w": None,
                    "top_ratios": {},
                    "tables": {},
                }

                # Extract full company name from H1
                h1 = soup.find("h1")
                if h1:
                    out["company_name"] = h1.get_text(strip=True)

                # Extract Sector & Industry breadcrumbs from #peers
                peers_sec = soup.find("section", id="peers")
                if peers_sec:
                    links = [
                        a.get_text(strip=True)
                        for a in peers_sec.select("p a")
                        if a.get_text(strip=True)
                    ]
                    if len(links) >= 1:
                        out["sector"] = links[0]
                    if len(links) >= 2:
                        out["industry"] = links[1]

                # Parse #top-ratios including both High and Low numbers in "High / Low"
                for li in soup.select("#top-ratios li"):
                    name_el = li.select_one(".name")
                    num_els = li.select(".number")
                    if not name_el or not num_els:
                        continue

                    key = name_el.get_text(strip=True)
                    parsed_nums = []
                    for el in num_els:
                        txt = el.get_text(strip=True).replace(",", "")
                        try:
                            parsed_nums.append(float(txt))
                        except ValueError:
                            pass

                    if "high / low" in key.lower() and parsed_nums:
                        out["high_52w"] = parsed_nums[0]
                        if len(parsed_nums) > 1:
                            out["low_52w"] = parsed_nums[1]
                        out["top_ratios"][key] = parsed_nums[0]
                    elif parsed_nums:
                        out["top_ratios"][key] = parsed_nums[0]
                    else:
                        out["top_ratios"][key] = num_els[0].get_text(strip=True)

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

    # Fetch Screener first for Indian stocks so metadata & CMP survive Yahoo cloud IP blocks
    screener_data = _parse_screener_tables(slug) if is_indian else {}
    top_ratios = screener_data.get("top_ratios", {}) if screener_data else {}

    yf_ticker = yf.Ticker(ticker)

    # Fetch MAX available historical price & volume data (uses chart endpoint, no crumb needed)
    hist = pd.DataFrame()
    try:
        hist = yf_ticker.history(period="max", interval="1d")
    except Exception as e:
        log_error("YF_HISTORY_MAX_FAILED", str(e), ticker)

    # Only call .info when Screener didn't already supply metadata (avoids 429/401 crumb block on Render)
    info = {}
    if not screener_data:
        try:
            info = yf_ticker.info or {}
        except Exception as e:
            log_error("YF_INFO_FAILED", str(e), ticker)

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

    screener_cmp = top_ratios.get("Current Price")
    cmp = (
        info.get("currentPrice")
        or info.get("regularMarketPrice")
        or (float(hist["Close"].iloc[-1]) if not hist.empty else None)
        or (float(screener_cmp) if isinstance(screener_cmp, (int, float)) else None)
    )

    # Compute 52W High/Low from Screener top_ratios, yf info, or trailing 252 trading days
    recent_1y = hist.tail(252) if not hist.empty else pd.DataFrame()
    hist_high_52w = (
        float(recent_1y["High"].max())
        if not recent_1y.empty and "High" in recent_1y.columns
        else None
    )
    hist_low_52w = (
        float(recent_1y["Low"].min())
        if not recent_1y.empty and "Low" in recent_1y.columns
        else None
    )

    high_52w = info.get("fiftyTwoWeekHigh") or screener_data.get("high_52w") or hist_high_52w
    low_52w = info.get("fiftyTwoWeekLow") or screener_data.get("low_52w") or hist_low_52w

    # Synthesize 1-row fallback price_history if Yahoo chart endpoint is also rate-limited
    if hist.empty and cmp is not None:
        hist = pd.DataFrame(
            {"Open": [cmp], "High": [high_52w or cmp], "Low": [low_52w or cmp], "Close": [cmp], "Volume": [0]},
            index=pd.DatetimeIndex([pd.Timestamp.now().normalize()]),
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
        "name": info.get("longName") or info.get("shortName") or screener_data.get("company_name") or slug,
        "sector": info.get("sector") or screener_data.get("sector") or "N/A",
        "industry": info.get("industry") or screener_data.get("industry") or "N/A",
        "currency": "₹" if is_indian else "$",
        "is_indian": is_indian,
        "cmp": cmp,
        "high_52w": high_52w,
        "low_52w": low_52w,
        "info": info,
        "price_history": hist,
        "screener": screener_data,
        "yf_financials": yf_financials,
    }