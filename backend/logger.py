import os
import json
import logging
import threading
from datetime import datetime, timezone

# ============================================================================
# 1. AUTOMATIC LOG DIRECTORY & FILE INITIALIZATION
# ============================================================================

# Resolve the project root directory safely regardless of where uvicorn is launched
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, "logs")

# Create the logs/ folder automatically if it is missing (e.g., fresh Render deploy)
os.makedirs(LOG_DIR, exist_ok=True)

APP_LOG_PATH = os.path.join(LOG_DIR, "app.log")
if not os.path.exists(APP_LOG_PATH):
    with open(APP_LOG_PATH, "a", encoding="utf-8"):
        pass

# Lock ensures multiple background threads never interleave JSON lines
_LOG_WRITE_LOCK = threading.Lock()


def get_current_analytics_file() -> str:
    """
    Returns the path to the active monthly JSON-Lines analytics file
    (e.g., logs/analytics_2026_12.jsonl) and creates an empty file if missing.
    """
    month_tag = datetime.now(timezone.utc).strftime("%Y_%m")
    file_path = os.path.join(LOG_DIR, f"analytics_{month_tag}.jsonl")
    if not os.path.exists(file_path):
        with open(file_path, "a", encoding="utf-8"):
            pass
    return file_path


# ============================================================================
# 2. STANDARD CONSOLE & FILE LOGGER CONFIGURATION
# ============================================================================

_logger = logging.getLogger("quantvalue")
_logger.setLevel(logging.INFO)

# Prevent duplicate handlers when FastAPI reloads in development mode
if not _logger.handlers:
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")

    file_handler = logging.FileHandler(APP_LOG_PATH, encoding="utf-8")
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    _logger.addHandler(file_handler)
    _logger.addHandler(stream_handler)


# ============================================================================
# 3. STRUCTURED EVENT & ERROR LOGGING HELPERS
# ============================================================================

def _write_jsonl_record(record: dict) -> None:
    """Safely appends one JSON object per line to the active monthly analytics file."""
    target_file = get_current_analytics_file()
    serialized = json.dumps(record, default=str, ensure_ascii=False)
    with _LOG_WRITE_LOCK:
        with open(target_file, "a", encoding="utf-8") as f:
            f.write(serialized + "\n")


def log_event(event_type: str, status: str = "SUCCESS", ticker: str = "", details: dict | None = None) -> None:
    """
    Records a structured business/telemetry event (e.g., ANALYZE_COMPLETED,
    SCREENER_QUERY_RUN, COMPARE_COMPLETED) to both app.log and analytics_YYYY_MM.jsonl.
    """
    clean_ticker = (ticker or "").strip().upper()
    clean_details = details or {}

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "status": status,
        "ticker": clean_ticker,
        "details": clean_details,
    }
    _write_jsonl_record(record)
    _logger.info(f"[{event_type}] status={status} ticker={clean_ticker or '-'} details={clean_details}")


def log_error(event_type: str, error_message: str, ticker: str = "") -> None:
    """
    Records a structured failure event (e.g., ANALYZE_CRASH, FETCH_STOCK_FAILED)
    without raising secondary exceptions if disk I/O is constrained.
    """
    clean_ticker = (ticker or "").strip().upper()
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "status": "FAILED",
        "ticker": clean_ticker,
        "details": {"error": str(error_message)},
    }
    try:
        _write_jsonl_record(record)
    except Exception:
        pass
    _logger.error(f"[{event_type}] ticker={clean_ticker or '-'} | {error_message}")