import os
import json
import logging
from datetime import datetime, timezone

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)


def _get_monthly_paths() -> tuple[str, str]:
    ym = datetime.now(timezone.utc).strftime("%Y_%m")
    analytics_path = os.path.join(LOG_DIR, f"analytics_{ym}.jsonl")
    error_path = os.path.join(LOG_DIR, f"errors_{ym}.log")
    return analytics_path, error_path


def get_current_analytics_file() -> str:
    return _get_monthly_paths()[0]


def log_event(event_type: str, status: str = "SUCCESS", ticker: str = "", details: dict | None = None):
    """Continuously appends structured JSON events into the active monthly log file."""
    analytics_file, _ = _get_monthly_paths()
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "status": status,
        "ticker": ticker,
        "details": details or {},
    }
    try:
        with open(analytics_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass


def log_error(context: str, message: str, ticker: str = ""):
    """Continuously appends debug errors to errors_YYYY_MM.log and records FAILED in analytics_YYYY_MM.jsonl."""
    _, error_file = _get_monthly_paths()
    logger = logging.getLogger(f"quantvalue_{os.path.basename(error_file)}")
    logger.setLevel(logging.ERROR)
    if not logger.handlers:
        fh = logging.FileHandler(error_file, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(fh)
    logger.error(f"[{context}] ticker={ticker} | {message}")
    log_event(event_type=context, status="FAILED", ticker=ticker, details={"error": message})