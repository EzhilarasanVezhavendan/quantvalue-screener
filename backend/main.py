import os
import json
import math
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.fetcher import search_companies, fetch_stock_bundle
from backend.ratios_core import compute_all_ratios
from backend.gurus import analyze_gurus
from backend.sector_analyzer import analyze_sector
from backend.forecaster import build_forecasts_and_verdict
from backend.screener_engine import UNIVERSE_BY_SECTOR, run_stock_screen
from backend.logger import log_event, log_error, get_current_analytics_file

# ============================================================================
# 1. FASTAPI APPLICATION & MIDDLEWARE INITIALIZATION
# ============================================================================

app = FastAPI(
    title="QuantValue — Fundamental Equity Screener & Guru Valuation Engine",
    version="2.1.0",
)

# Enable CORS so frontend clients or local tools can query the API cleanly
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


# ============================================================================
# 2. JSON SANITIZER & CORE SINGLE-STOCK ANALYSIS PIPELINE
# ============================================================================

def _sanitize_json(obj):
    """
    Recursively converts float NaN, Infinity, and -Infinity to None so Starlette's
    strict JSON encoder never crashes on edge-case financial ratios.
    """
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    return obj


def _build_single_analysis(
    ticker: str,
    graham_mult: float = 22.5,
    growth_rate: float | None = None,
    horizon: int = 10,
    bond_yield: float = 7.0,
) -> dict:
    """
    Orchestrates the complete 5-stage fundamental analysis pipeline for one ticker:
      1. Fetch price history & financial statements (Screener.in / Yahoo Finance).
      2. Compute 78+ valuation, profitability, solvency, growth, and cash flow ratios.
      3. Run Benjamin Graham, Warren Buffett, and Peter Lynch investment checklists.
      4. Evaluate sector-specific investor playbook rules.
      5. Project 10/20-year share prices (Bear/Base/Bull) and synthesize AI verdict.
    """
    clean_ticker = (ticker or "").strip().upper()
    if not clean_ticker:
        raise ValueError("Ticker symbol cannot be empty.")

    bundle = fetch_stock_bundle(clean_ticker)
    if not bundle or not bundle.get("cmp"):
        raise ValueError(f"No market data found for '{clean_ticker}'. Please verify the exchange symbol.")

    ratio_pack = compute_all_ratios(
        bundle,
        graham_mult=graham_mult,
        custom_growth=growth_rate,
        bond_yield=bond_yield,
    )
    internals = ratio_pack["internals"]
    guru_results = analyze_gurus(internals)
    sector_pack = analyze_sector(bundle, internals, ratio_pack["ratios"])
    forecast_pack = build_forecasts_and_verdict(
        bundle,
        internals,
        guru_results,
        horizon_years=horizon,
        custom_growth=growth_rate,
    )

    return {
        "meta": {
            "ticker": bundle["ticker"],
            "name": bundle["name"],
            "sector": bundle["sector"],
            "industry": bundle["industry"],
            "currency": bundle["currency"],
            "cmp": round(float(bundle["cmp"]), 2),
            "high_52w": bundle["high_52w"],
            "low_52w": bundle["low_52w"],
        },
        "ratios": ratio_pack["ratios"],
        "historical_series": internals["series"],
        "sector_analysis": sector_pack,
        "gurus": guru_results,
        "forecast": forecast_pack,
    }


# ============================================================================
# 3. PYDANTIC REQUEST SCHEMAS (TYPE-SAFE INPUT VALIDATION)
# ============================================================================

class UILogPayload(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=80)
    ticker: str = Field(default="", max_length=32)
    details: dict = Field(default_factory=dict)


class ScreenerQueryPayload(BaseModel):
    query: str = Field(default="", max_length=2000)
    sector: str = Field(default="all", max_length=64)
    custom_tickers: list[str] = Field(default_factory=list)


# ============================================================================
# 4. HEALTH CHECK, TELEMETRY & LOG INSPECTION ENDPOINTS
# ============================================================================

@app.get("/health")
def api_health_check():
    """Lightweight liveness/readiness endpoint for Render and uptime monitors."""
    return {"status": "ok", "service": "quantvalue-api", "version": "2.1.0"}


@app.post("/api/log")
def api_log_ui_event(payload: UILogPayload):
    """Records frontend user telemetry events into the structured monthly JSONL log."""
    log_event(
        event_type=payload.event_type,
        status="SUCCESS",
        ticker=payload.ticker,
        details=payload.details,
    )
    return {"logged": True}


@app.get("/api/logs/recent")
def api_recent_logs(limit: int = Query(50, ge=1, le=500)):
    """Returns the most recent structured log entries from the active monthly log file."""
    current_file = get_current_analytics_file()
    if not os.path.exists(current_file):
        return {"file": os.path.basename(current_file), "logs": []}

    with open(current_file, "r", encoding="utf-8") as f:
        lines = f.readlines()[-limit:]

    parsed_logs = []
    for line in reversed(lines):
        stripped = line.strip()
        if stripped:
            try:
                parsed_logs.append(json.loads(stripped))
            except json.JSONDecodeError:
                continue

    return {"file": os.path.basename(current_file), "logs": parsed_logs}


# ============================================================================
# 5. CORE EQUITY SEARCH, ANALYSIS, COMPARISON & SCREENER ENDPOINTS
# ============================================================================

@app.get("/api/search")
def api_search(q: str = Query(..., min_length=1, max_length=100)):
    """Autocomplete endpoint searching Indian (Screener) and Global (Yahoo) equities."""
    return {"results": search_companies(q)}


@app.get("/api/analyze/{ticker}")
def api_analyze(
    ticker: str,
    graham_mult: float = Query(22.5, ge=1.0, le=100.0),
    growth_rate: float | None = Query(None, ge=-50.0, le=100.0),
    horizon: int = Query(10, ge=1, le=30),
    bond_yield: float = Query(7.0, ge=1.0, le=20.0),
):
    """Runs full fundamental, guru, sector, and valuation analysis for a single stock."""
    try:
        payload = _build_single_analysis(
            ticker,
            graham_mult=graham_mult,
            growth_rate=growth_rate,
            horizon=horizon,
            bond_yield=bond_yield,
        )
        log_event(
            "ANALYZE_COMPLETED",
            status="SUCCESS",
            ticker=payload["meta"]["ticker"],
            details={
                "graham_mult": graham_mult,
                "growth_rate": growth_rate,
                "horizon": horizon,
                "verdict": payload["forecast"]["ai_advisor"]["overall_verdict"],
            },
        )
        return _sanitize_json(payload)
    except ValueError as ve:
        log_error("ANALYZE_NOT_FOUND", str(ve), ticker)
        raise HTTPException(status_code=404, detail=str(ve))
    except HTTPException:
        raise
    except Exception as e:
        log_error("ANALYZE_CRASH", str(e), ticker)
        raise HTTPException(status_code=500, detail=f"Internal calculation error: {str(e)}")


@app.get("/api/compare")
def api_compare(tickers: str = Query(..., min_length=2, description="Comma-separated list of 2 to 3 tickers")):
    """Evaluates and compares 2 to 3 companies side-by-side in parallel."""
    raw_list = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    deduped = list(dict.fromkeys(raw_list))

    if len(deduped) < 2 or len(deduped) > 3:
        raise HTTPException(status_code=400, detail="Please provide 2 or 3 distinct tickers to compare.")

    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [executor.submit(_build_single_analysis, t) for t in deduped]
            items = []
            for fut in futures:
                try:
                    items.append(fut.result())
                except ValueError as ve:
                    raise HTTPException(status_code=404, detail=str(ve))

        log_event(
            "COMPARE_COMPLETED",
            status="SUCCESS",
            ticker=",".join(deduped),
            details={"count": len(items)},
        )
        return _sanitize_json({"items": items})
    except HTTPException:
        raise
    except Exception as e:
        log_error("COMPARE_CRASH", str(e), ",".join(deduped))
        raise HTTPException(status_code=500, detail=f"Comparison error: {str(e)}")


@app.get("/api/screener/universe")
def api_screener_universe():
    """Lists all available sector filters and stock counts for the Custom Query Screener."""
    return {
        "sectors": [
            {"key": k, "label": v["label"], "count": len(v["tickers"])}
            for k, v in UNIVERSE_BY_SECTOR.items()
        ]
    }


@app.post("/api/screener/run")
def api_screener_run(payload: ScreenerQueryPayload):
    """Evaluates a Screener.in-style custom query across a sector or custom ticker list."""
    try:
        result = run_stock_screen(
            analyze_fn=_build_single_analysis,
            query_str=payload.query,
            sector_key=payload.sector,
            custom_tickers=payload.custom_tickers or None,
        )
        log_event(
            "SCREENER_QUERY_RUN",
            status="SUCCESS",
            ticker=payload.sector,
            details={"query": payload.query, "matched": result["matched_count"]},
        )
        return _sanitize_json(result)
    except ValueError as ve:
        log_error("SCREENER_BAD_QUERY", str(ve), payload.sector)
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        log_error("SCREENER_CRASH", str(e), payload.sector)
        raise HTTPException(status_code=500, detail=f"Screener error: {str(e)}")


# ============================================================================
# 6. STATIC FRONTEND & PWA ASSET SERVING
# ============================================================================

FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
if os.path.exists(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

    @app.get("/sw.js")
    def serve_service_worker():
        sw_path = os.path.join(FRONTEND_DIR, "sw.js")
        if not os.path.exists(sw_path):
            raise HTTPException(status_code=404, detail="Service worker not found")
        return FileResponse(sw_path, media_type="application/javascript")

    @app.get("/offline.html")
    def serve_offline_page():
        offline_path = os.path.join(FRONTEND_DIR, "offline.html")
        if not os.path.exists(offline_path):
            raise HTTPException(status_code=404, detail="Offline fallback page not found")
        return FileResponse(offline_path, media_type="text/html")   