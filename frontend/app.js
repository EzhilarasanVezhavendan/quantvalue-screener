/**
 * ============================================================================
 * QuantValue Frontend Controller (frontend/app.js)
 * ============================================================================
 * Single-Page Application (SPA) controller responsible for:
 *   1. Safe storage & HTML escaping utilities (edge-case protection).
 *   2. View routing & browser history persistence (?ticker=, ?compare=, ?view=).
 *   3. Appearance theme switching (Cosmic Purple, Pure Black, Clean White).
 *   4. Debounced company autocomplete & smart NSE/BSE/Global ticker resolution.
 *   5. Screener.in-style Custom Query Builder:
 *        - Floating cursor-positioned ratio autocomplete (keyboard + mouse).
 *        - Inline Ratio Gallery (+, -, /, *, >, <, AND, OR operators + live preview).
 *        - Dynamic ratio count badge ("SHOW ALL RATIOS (N)").
 *        - Customizable 10-column table with ascending/descending sorting.
 *   6. Head-to-head 2-to-3 stock comparison (overlay chart + winner matrix).
 *   7. Interactive multi-metric Chart.js visualizations with crosshair & drag-CAGR.
 *   8. Sector playbooks, Guru scorecards, 78+ ratio grid, and Ratio Guide modal.
 *   9. 3-Color Valuation Watchlist (Undervalued / Fair / Overvalued).
 *  10. Direct one-click PDF report generation (Dashboard, Comparison, Screener).
 *  11. Service Worker registration & offline detection.
 */

// ============================================================================
// 1. GLOBAL APPLICATION STATE & DOM SELECTOR HELPER
// ============================================================================

const $ = (id) => document.getElementById(id);

let currentTicker = null;
let activeCategory = "all";
let lastData = null;
let lastCompareData = null;
let lastScreenerData = null;
const charts = {};

// Chart timeframe & display mode state
let activeTimeframe = "MAX";
let activeChartMode = "price";
let showReturnBanner = false;
let activeCompareChartMode = "indexed_price";

// Default 10 columns displayed in the Custom Query Screener results table
const DEFAULT_SCREENER_COLUMNS = [
  "Current Price",
  "Price-to-Earnings (P/E)",
  "Price-to-Book (P/B)",
  "PEG Ratio",
  "Return on Capital Employed - ROCE (%)",
  "Return on Equity - ROE (%)",
  "Return on Assets - ROA (%)",
  "Free Cash Flow Yield (%)",
  "Debt-to-Equity (D/E)",
  "Graham Score",
];

// ============================================================================
// 2. SAFE STORAGE, ESCAPING & TELEMETRY UTILITIES
// ============================================================================

/**
 * Safely reads and parses JSON from localStorage without throwing if storage
 * is corrupted, full, or blocked by browser privacy settings.
 */
function readLocalJson(key, fallbackValue) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallbackValue;
  } catch (_) {
    return fallbackValue;
  }
}

/**
 * Safely serializes and writes JSON to localStorage.
 */
function writeLocalJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch (_) {}
}

/**
 * Escapes HTML special characters so dynamic company names or ratio titles
 * never break DOM attributes or cause XSS issues.
 */
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

let activeScreenerColumns = readLocalJson("qv_screener_cols_v1", [...DEFAULT_SCREENER_COLUMNS]);
if (!Array.isArray(activeScreenerColumns) || activeScreenerColumns.length === 0) {
  activeScreenerColumns = [...DEFAULT_SCREENER_COLUMNS];
}
let screenerSortCol = "Return on Capital Employed - ROCE (%)";
let screenerSortDir = "desc";

/**
 * Sends non-blocking frontend telemetry events to the backend analytics logger.
 */
function sendTelemetry(eventType, details = {}, ticker = currentTicker || "") {
  fetch("/api/log", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ event_type: eventType, ticker, details }),
  }).catch(() => {});
}

// ============================================================================
// 3. SPA VIEW NAVIGATION & URL STATE PERSISTENCE
// ============================================================================

/**
 * Switches between the 5 primary SPA views (home, screener, compare, watchlist,
 * dashboard) and updates the browser URL history entry when requested.
 */
function showView(viewName, updateUrl = true) {
  $("homeView")?.classList.toggle("d-none", viewName !== "home");
  $("screenerView")?.classList.toggle("d-none", viewName !== "screener");
  $("compareView")?.classList.toggle("d-none", viewName !== "compare");
  $("watchlistView")?.classList.toggle("d-none", viewName !== "watchlist");
  $("dashboard")?.classList.toggle("d-none", viewName !== "dashboard");
  $("navSearchWrapper")?.classList.toggle("d-none", viewName === "home");
  $("errorBox")?.classList.add("d-none");

  if (viewName === "home") {
    currentTicker = null;
    document.title = "QuantValue — Fundamental Equity Screener";
    renderHomeWatchlistPreview();
    if (updateUrl) {
      window.history.pushState({ view: "home" }, "", window.location.pathname);
    }
  } else if (viewName === "screener") {
    currentTicker = null;
    document.title = "Custom Query Screener — QuantValue";
    renderSavedQueriesStrip();
    updateShowAllRatiosCount();
    if (updateUrl) {
      window.history.pushState({ view: "screener" }, "", `${window.location.pathname}?view=screener`);
    }
  } else if (viewName === "compare") {
    currentTicker = null;
    document.title = "Compare Stocks Head-to-Head — QuantValue";
    if (updateUrl) {
      window.history.pushState({ view: "compare" }, "", `${window.location.pathname}?view=compare`);
    }
  } else if (viewName === "watchlist") {
    currentTicker = null;
    document.title = "My Watchlist — QuantValue";
    renderFullWatchlistPage();
    if (updateUrl) {
      window.history.pushState({ view: "watchlist" }, "", `${window.location.pathname}?view=watchlist`);
    }
  }

  sendTelemetry("VIEW_NAVIGATION", { view: viewName });
}

$("brandHomeLink")?.addEventListener("click", (e) => {
  e.preventDefault();
  showView("home");
});
$("navHomeBtn")?.addEventListener("click", () => showView("home"));
$("navScreenerBtn")?.addEventListener("click", () => showView("screener"));
$("openScreenerFromHomeBtn")?.addEventListener("click", () => showView("screener"));
$("navCompareBtn")?.addEventListener("click", () => showView("compare"));
$("navWatchlistBtn")?.addEventListener("click", () => showView("watchlist"));
$("openWatchlistFromHomeBtn")?.addEventListener("click", () => showView("watchlist"));

// ============================================================================
// 4. APPEARANCE THEME ENGINE (Cosmic Purple | Pure Black | Clean White)
// ============================================================================

/**
 * Applies the selected CSS variable theme and re-renders active charts so
 * axis tick colors stay legible in both dark and daylight modes.
 */
function applyTheme(themeName) {
  const validThemes = ["purple", "black", "white"];
  const safeTheme = validThemes.includes(themeName) ? themeName : "purple";
  document.documentElement.setAttribute("data-theme", safeTheme);
  try {
    localStorage.setItem("qv_theme", safeTheme);
  } catch (_) {}

  if (lastData) {
    renderMainScreenerChart();
    if (lastData.forecast?.projections) {
      renderProjectionChart(lastData.meta.currency, lastData.forecast);
    }
  }
  if (lastCompareData) {
    renderCompareOverlayChart();
  }
}

document.querySelectorAll(".theme-option").forEach((btn) => {
  btn.addEventListener("click", () => {
    const choice = btn.dataset.themeChoice;
    applyTheme(choice);
    sendTelemetry("THEME_CHANGED", { theme: choice });
  });
});

// ============================================================================
// 5. DEBOUNCED COMPANY AUTOCOMPLETE & SMART TICKER RESOLUTION
// ============================================================================

/**
 * Binds debounced search autocomplete (300ms) and Enter/Button submission to a
 * search input + dropdown pair.
 */
function bindSearchPair(inputEl, dropdownEl, btnEl, onSelectCallback = null) {
  if (!inputEl || !dropdownEl) return;
  let timer = null;

  inputEl.addEventListener("input", () => {
    clearTimeout(timer);
    const q = inputEl.value.trim();
    if (q.length < 2) {
      dropdownEl.classList.add("d-none");
      return;
    }

    timer = setTimeout(async () => {
      try {
        const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
        if (!res.ok) return;
        const data = await res.json();
        dropdownEl.innerHTML = "";

        if (!data.results || data.results.length === 0) {
          dropdownEl.classList.add("d-none");
          return;
        }

        data.results.forEach((item) => {
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "list-group-item list-group-item-action bg-dark text-light border-secondary d-flex justify-content-between";
          btn.innerHTML = `<span><strong>${escapeHtml(item.name)}</strong> <small class="text-secondary">(${escapeHtml(item.symbol)})</small></span><span class="badge bg-secondary">${escapeHtml(item.exchange)}</span>`;
          btn.onclick = () => {
            dropdownEl.classList.add("d-none");
            if (onSelectCallback) {
              inputEl.value = item.symbol;
              onSelectCallback(item.symbol);
            } else {
              inputEl.value = "";
              loadStock(item.symbol);
            }
          };
          dropdownEl.appendChild(btn);
        });
        dropdownEl.classList.remove("d-none");
      } catch (_) {}
    }, 300);
  });

  // Hide dropdown when clicking outside
  document.addEventListener("click", (e) => {
    if (!inputEl.contains(e.target) && !dropdownEl.contains(e.target)) {
      dropdownEl.classList.add("d-none");
    }
  });

  if (!btnEl) return;

  async function executeSearch() {
    const val = inputEl.value.trim();
    if (!val) return;
    inputEl.value = "";
    dropdownEl.classList.add("d-none");

    // If user typed an explicit symbol (e.g., AAPL, NVDA, ITC.NS), load directly
    if (val.includes(".") || (val === val.toUpperCase() && !val.includes(" "))) {
      loadStock(val.includes(".") ? val.toUpperCase() : `${val.toUpperCase()}.NS`);
      return;
    }

    // Otherwise resolve company name via search endpoint first
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(val)}`);
      const data = await res.json();
      if (data.results && data.results.length > 0) {
        loadStock(data.results[0].symbol);
      } else {
        loadStock(`${val.toUpperCase().replace(/\s+/g, "")}.NS`);
      }
    } catch (_) {
      loadStock(`${val.toUpperCase().replace(/\s+/g, "")}.NS`);
    }
  }

  btnEl.addEventListener("click", executeSearch);
  inputEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      executeSearch();
    }
  });
}

bindSearchPair($("homeSearchInput"), $("homeSearchDropdown"), $("homeSearchBtn"));
bindSearchPair($("navSearchInput"), $("navSearchDropdown"), $("navSearchBtn"));
bindSearchPair($("cmpInput1"), $("cmpDropdown1"), null, () => {});
bindSearchPair($("cmpInput2"), $("cmpDropdown2"), null, () => {});
bindSearchPair($("cmpInput3"), $("cmpDropdown3"), null, () => {});

document.querySelectorAll(".quick-stock-btn").forEach((btn) => {
  btn.addEventListener("click", () => loadStock(btn.dataset.ticker));
});

document.querySelectorAll(".quick-compare-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const list = (btn.dataset.tickers || "").split(",").map((s) => s.trim()).filter(Boolean);
    loadComparison(list);
  });
});

$("compareThisStockBtn")?.addEventListener("click", () => {
  if (!currentTicker) return;
  $("cmpInput1").value = currentTicker;
  $("cmpInput2").value = "";
  $("cmpInput3").value = "";
  $("compareResultsSection").classList.add("d-none");
  showView("compare");
  $("cmpInput2").focus();
});

// ============================================================================
// 6. CUSTOM QUERY SCREENER (Autocomplete, Ratio Gallery, Sector & 10 Columns)
// ============================================================================

const ALL_AUTOCOMPLETE_METRICS = Array.from(
  new Set([
    "Market Capitalization",
    "Current Price",
    "Price-to-Earnings (P/E)",
    "Price-to-Book (P/B)",
    "Book Value Per Share (BVPS)",
    "Graham P/B × P/E Multiplier",
    "PEG Ratio",
    "PEGY Ratio",
    "Return on Equity - ROE (%)",
    "ROE 3-Year Avg (%)",
    "ROE 5-Year Avg (%)",
    "Return on Capital Employed - ROCE (%)",
    "ROCE 3-Year Avg (%)",
    "ROCE 5-Year Avg (%)",
    "Return on Invested Capital - ROIC (%)",
    "ROIC 3-Year Avg (%)",
    "ROIC 5-Year Avg (%)",
    "Cash Return on Invested Capital - CROIC (%)",
    "Return on Assets - ROA (%)",
    "Operating Profit Margin - OPM (%)",
    "Net Profit Margin - NPM (%)",
    "Debt-to-Equity (D/E)",
    "Interest Coverage Ratio",
    "Current Ratio",
    "EV / EBITDA",
    "Free Cash Flow Yield (%)",
    "Price to Free Cash Flow (P/FCF)",
    "FCF to Net Profit (%)",
    "Graham Number",
    "Graham Intrinsic Value",
    "Net Current Asset Value Per Share (NCAVPS)",
    "Piotroski F-Score (0-9)",
    "Altman Z-Score",
    "Mohanram G-Factor (0-8)",
    "Graham Score",
    "Buffett Score",
    "Lynch Score",
    "Sector Fit Score",
    "Sales 5-Year CAGR (%)",
    "Net Profit 5-Year CAGR (%)",
    "EPS 5-Year CAGR (%)",
    "Dividend Yield (%)",
    "Promoter Holding (%)",
    "Pledged Percentage (%)",
    ...(typeof RATIOS_GUIDE !== "undefined" ? Object.keys(RATIOS_GUIDE) : []),
  ])
);

/**
 * Updates the "SHOW ALL RATIOS (N)" button label dynamically based on the exact
 * number of available ratios in the screener engine.
 */
function updateShowAllRatiosCount() {
  const btn = $("openScreenerRatiosHelperBtn");
  if (!btn) return;
  const totalCount = lastScreenerData?.total_ratios_count || ALL_AUTOCOMPLETE_METRICS.length;
  const isGalleryOpen = !$("inlineRatioGallery")?.classList.contains("d-none");
  btn.textContent = isGalleryOpen
    ? "✕ CLOSE GALLERY"
    : `🧪 SHOW ALL RATIOS (${totalCount})`;
}

/**
 * Inserts a ratio name or operator (+, -, /, *, >, <, AND, OR) cleanly at the
 * user's current cursor position inside #screenerQueryInput.
 */
function insertTextAtQueryCursor(snippet, addTrailingSpace = true) {
  const ta = $("screenerQueryInput");
  if (!ta) return;
  const start = ta.selectionStart ?? ta.value.length;
  const end = ta.selectionEnd ?? ta.value.length;
  const before = ta.value.slice(0, start);
  const after = ta.value.slice(end);
  const needsLeadingSpace = before.length > 0 && !/[\s(\n]$/.test(before);
  const inserted = `${needsLeadingSpace ? " " : ""}${snippet}${addTrailingSpace ? " " : ""}`;
  ta.value = before + inserted + after;
  const nextPos = before.length + inserted.length;
  ta.focus();
  ta.setSelectionRange(nextPos, nextPos);
}

/**
 * Updates the blue right-hand Query Helper Card (matching Screener.in) to show
 * the formula, purpose, and benchmark of whichever ratio the user hovers or selects.
 */
function updateQuerySideHelperCard(metricName) {
  const titleEl = $("queryHelperTitle");
  const descEl = $("queryHelperDesc");
  const metaEl = $("queryHelperMeta");
  if (!titleEl || !descEl || !metaEl) return;

  const info = typeof getRatioExplanation === "function" ? getRatioExplanation(metricName) : null;
  if (info) {
    titleEl.textContent = metricName;
    descEl.textContent = `${info.purpose} Formula: ${info.formula}`;
    metaEl.textContent = `Benchmark: ${info.benchmark}`;
  } else {
    titleEl.textContent = metricName;
    descEl.textContent = "Fundamental screening metric evaluated across all companies in the selected sector.";
    metaEl.textContent = "Use operators: > , < , >= , <= , = , AND , OR";
  }
}

/**
 * Initializes Screener.in-style cursor-following floating autocomplete on the
 * Query textarea with ArrowUp/ArrowDown navigation, Enter/Tab selection, and mouse hover.
 */
(function initScreenerQueryAutocomplete() {
  const ta = $("screenerQueryInput");
  const menu = $("queryAutocompleteMenu");
  if (!ta || !menu) return;

  let matches = [];
  let activeIdx = 0;
  let tokenStartPos = 0;

  function getCaretCoordinates(element, position) {
    const div = document.createElement("div");
    const style = window.getComputedStyle(element);
    [
      "boxSizing", "width", "height", "overflowX", "overflowY",
      "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth",
      "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
      "fontStyle", "fontVariant", "fontWeight", "fontStretch",
      "fontSize", "fontSizeAdjust", "lineHeight", "fontFamily",
      "textAlign", "textTransform", "textIndent", "textDecoration",
      "letterSpacing", "wordSpacing", "tabSize",
    ].forEach((prop) => {
      div.style[prop] = style[prop];
    });
    div.style.position = "absolute";
    div.style.visibility = "hidden";
    div.style.whiteSpace = "pre-wrap";
    div.style.wordWrap = "break-word";
    div.textContent = element.value.substring(0, position);

    const span = document.createElement("span");
    span.textContent = element.value.substring(position) || ".";
    div.appendChild(span);
    document.body.appendChild(div);

    const coords = {
      top: span.offsetTop - element.scrollTop + parseInt(style.lineHeight || 22, 10) + 4,
      left: Math.min(span.offsetLeft - element.scrollLeft, Math.max(0, element.clientWidth - 280)),
    };
    document.body.removeChild(div);
    return coords;
  }

  function getCurrentTokenInfo() {
    const cursor = ta.selectionStart;
    const beforeCursor = ta.value.slice(0, cursor);
    const boundaryMatch = beforeCursor.match(/(?:^|\n|\bAND\b|\bOR\b)\s*([^\n><=!]*)$/i);
    if (!boundaryMatch) return null;

    const trimmed = boundaryMatch[1].trimStart();
    if (trimmed.length < 2) return null;

    return {
      token: trimmed.toLowerCase(),
      startIdx: cursor - trimmed.length,
    };
  }

  function hideMenu() {
    menu.classList.add("d-none");
    matches = [];
    activeIdx = 0;
  }

  function applySelection(metricName) {
    const cursor = ta.selectionStart;
    const before = ta.value.slice(0, tokenStartPos);
    const after = ta.value.slice(cursor);
    const insertion = `${metricName} `;
    ta.value = before + insertion + after;
    const newPos = before.length + insertion.length;
    ta.focus();
    ta.setSelectionRange(newPos, newPos);
    updateQuerySideHelperCard(metricName);
    hideMenu();
  }

  function renderMenu() {
    if (matches.length === 0) {
      hideMenu();
      return;
    }
    menu.innerHTML = matches
      .map(
        (m, idx) =>
          `<div class="query-autocomplete-item ${idx === activeIdx ? "active" : ""}" data-idx="${idx}">${escapeHtml(m)}</div>`
      )
      .join("");

    menu.querySelectorAll(".query-autocomplete-item").forEach((el) => {
      el.addEventListener("mouseenter", () => {
        activeIdx = parseInt(el.dataset.idx, 10);
        updateQuerySideHelperCard(matches[activeIdx]);
        menu.querySelectorAll(".query-autocomplete-item").forEach((item, i) => {
          item.classList.toggle("active", i === activeIdx);
        });
      });
      el.addEventListener("mousedown", (e) => {
        e.preventDefault();
        applySelection(matches[parseInt(el.dataset.idx, 10)]);
      });
    });

    const coords = getCaretCoordinates(ta, tokenStartPos);
    menu.style.top = `${Math.max(28, coords.top)}px`;
    menu.style.left = `${Math.max(0, coords.left)}px`;
    menu.classList.remove("d-none");

    const activeEl = menu.children[activeIdx];
    if (activeEl) activeEl.scrollIntoView({ block: "nearest" });
  }

  ta.addEventListener("input", () => {
    const info = getCurrentTokenInfo();
    if (!info) {
      hideMenu();
      return;
    }
    tokenStartPos = info.startIdx;
    const q = info.token;
    const pool = lastScreenerData?.available_columns
      ? Array.from(new Set([...lastScreenerData.available_columns, ...ALL_AUTOCOMPLETE_METRICS]))
      : ALL_AUTOCOMPLETE_METRICS;

    const starts = pool.filter((m) => m.toLowerCase().startsWith(q));
    const contains = pool.filter((m) => !m.toLowerCase().startsWith(q) && m.toLowerCase().includes(q));
    matches = [...starts, ...contains].slice(0, 10);
    activeIdx = 0;
    if (matches[0]) updateQuerySideHelperCard(matches[0]);
    renderMenu();
  });

  ta.addEventListener("keydown", (e) => {
    if (menu.classList.contains("d-none") || matches.length === 0) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      activeIdx = (activeIdx + 1) % matches.length;
      updateQuerySideHelperCard(matches[activeIdx]);
      renderMenu();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      activeIdx = (activeIdx - 1 + matches.length) % matches.length;
      updateQuerySideHelperCard(matches[activeIdx]);
      renderMenu();
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      applySelection(matches[activeIdx]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      hideMenu();
    }
  });

  ta.addEventListener("blur", () => {
    setTimeout(hideMenu, 150);
  });
})();

/**
 * Renders the inline Screener.in-style Ratio Gallery chips filtered by active
 * category tab and search input.
 */
let activeGalleryTab = "all";

function renderInlineRatioGallery() {
  const chipsContainer = $("galleryRatioChips");
  if (!chipsContainer) return;

  const searchQ = ($("galleryRatioSearchInput")?.value || "").toLowerCase().trim();
  const catMap = lastScreenerData?.categorized_ratios || {};
  let pool = [];

  if (activeGalleryTab === "all") {
    pool = lastScreenerData?.available_columns || ALL_AUTOCOMPLETE_METRICS;
  } else if (catMap[activeGalleryTab]) {
    pool = catMap[activeGalleryTab];
  } else {
    pool = ALL_AUTOCOMPLETE_METRICS;
  }

  const filtered = pool.filter((r) => !searchQ || r.toLowerCase().includes(searchQ));
  if (filtered.length === 0) {
    chipsContainer.innerHTML = `<span class="small text-muted-custom">No matching ratios found.</span>`;
    return;
  }

  chipsContainer.innerHTML = filtered
    .map(
      (r) => `
      <button type="button" class="btn btn-sm btn-outline-secondary gallery-ratio-chip"
              data-ratio="${escapeHtml(r)}" style="color: var(--text-main); border-color: var(--border-subtle);">
        ${escapeHtml(r)}
      </button>`
    )
    .join("");

  chipsContainer.querySelectorAll(".gallery-ratio-chip").forEach((chip) => {
    chip.addEventListener("mouseenter", () => updateQuerySideHelperCard(chip.dataset.ratio));
    chip.addEventListener("click", () => {
      updateQuerySideHelperCard(chip.dataset.ratio);
      insertTextAtQueryCursor(chip.dataset.ratio, true);
    });
  });
}

// Toggle inline Ratio Gallery open/closed
$("openScreenerRatiosHelperBtn")?.addEventListener("click", () => {
  const gallery = $("inlineRatioGallery");
  if (!gallery) return;
  gallery.classList.toggle("d-none");
  updateShowAllRatiosCount();
  if (!gallery.classList.contains("d-none")) {
    renderInlineRatioGallery();
  }
});

// Operator buttons (+, -, /, *, >, <, AND, OR) inside Ratio Gallery
document.querySelectorAll(".query-op-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const op = btn.dataset.op;
    if (op === "AND" || op === "OR") {
      const ta = $("screenerQueryInput");
      if (ta) {
        const prefix = ta.value.trim() ? `${ta.value.trim()} ${op}\n` : "";
        ta.value = prefix;
        ta.focus();
      }
    } else {
      insertTextAtQueryCursor(op, true);
    }
  });
});

// Category tabs inside Ratio Gallery
document.querySelectorAll("#galleryCategoryTabs .nav-link").forEach((tabBtn) => {
  tabBtn.addEventListener("click", () => {
    document.querySelectorAll("#galleryCategoryTabs .nav-link").forEach((b) => b.classList.remove("active"));
    tabBtn.classList.add("active");
    activeGalleryTab = tabBtn.dataset.gcat || "all";
    renderInlineRatioGallery();
  });
});

$("galleryRatioSearchInput")?.addEventListener("input", renderInlineRatioGallery);

// Sector & Preset Query handlers
$("screenerSectorSelect")?.addEventListener("change", (e) => {
  $("screenerCustomTickersBox")?.classList.toggle("d-none", e.target.value !== "custom");
});

document.querySelectorAll(".preset-screen-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    $("screenerSectorSelect").value = btn.dataset.sector || "all";
    $("screenerCustomTickersBox")?.classList.add("d-none");
    $("screenerQueryInput").value = btn.dataset.query || "";
    executeScreenerQuery();
  });
});

$("clearScreenerQueryBtn")?.addEventListener("click", () => {
  $("screenerQueryInput").value = "";
  $("screenerResultsCard")?.classList.add("d-none");
  $("errorBox")?.classList.add("d-none");
});

$("runScreenerQueryBtn")?.addEventListener("click", executeScreenerQuery);

/**
 * Normalizes query & sector to lowercase and posts to /api/screener/run.
 */
async function executeScreenerQuery() {
  const sectorVal = ($("screenerSectorSelect")?.value || "all").toLowerCase();
  const queryText = ($("screenerQueryInput")?.value || "").trim().toLowerCase();
  let customTickers = [];

  if (sectorVal === "watchlist") {
    customTickers = getWatchlist().map((w) => w.ticker);
    if (customTickers.length === 0) {
      $("errorBox").textContent = "Your Watchlist is empty. Add stocks to your Watchlist or choose a Sector.";
      $("errorBox").classList.remove("d-none");
      return;
    }
  } else if (sectorVal === "custom") {
    customTickers = ($("screenerCustomTickersInput")?.value || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (customTickers.length === 0) {
      $("errorBox").textContent = "Please enter at least one ticker in the Custom Tickers box.";
      $("errorBox").classList.remove("d-none");
      return;
    }
  }

  $("loaderText").textContent = "Running custom query screen across sector companies & computing 78+ ratios...";
  $("loader").classList.remove("d-none");
  $("errorBox").classList.add("d-none");

  try {
    const res = await fetch("/api/screener/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        query: queryText,
        sector: sectorVal,
        custom_tickers: customTickers,
      }),
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to execute query.");
    }
    lastScreenerData = await res.json();
    updateShowAllRatiosCount();
    renderScreenerResultsTable();
    sendTelemetry("SCREENER_QUERY_EXECUTED", {
      sector: sectorVal,
      matched: lastScreenerData.matched_count,
    });
  } catch (err) {
    $("errorBox").textContent = err.message;
    $("errorBox").classList.remove("d-none");
  } finally {
    $("loader").classList.add("d-none");
    $("loaderText").textContent = "Crawling historical statements, full price timeline, and computing 78+ ratios...";
  }
}

/**
 * Renders the matched companies table with 10 editable columns and click-to-sort
 * ascending/descending headers.
 */
function renderScreenerResultsTable() {
  if (!lastScreenerData) return;
  $("screenerResultsCard").classList.remove("d-none");
  $("screenerResultSummary").textContent = `${lastScreenerData.matched_count} results found (out of ${lastScreenerData.scanned_count} companies scanned in ${lastScreenerData.universe_label})`;

  const head = $("screenerResultsHead");
  const body = $("screenerResultsBody");

  const rows = [...(lastScreenerData.results || [])];
  if (screenerSortCol) {
    rows.sort((a, b) => {
      if (screenerSortCol === "__name__") {
        return screenerSortDir === "asc"
          ? a.name.localeCompare(b.name)
          : b.name.localeCompare(a.name);
      }
      const va = a.metrics?.[screenerSortCol];
      const vb = b.metrics?.[screenerSortCol];
      const na = typeof va === "number" && !Number.isNaN(va) ? va : -Infinity;
      const nb = typeof vb === "number" && !Number.isNaN(vb) ? vb : -Infinity;
      return screenerSortDir === "asc" ? na - nb : nb - na;
    });
  }

  const arrow = (colKey) => {
    if (screenerSortCol !== colKey) return "";
    return screenerSortDir === "asc" ? " ↑" : " ↓";
  };

  head.innerHTML = `
    <tr class="text-muted-custom">
      <th>S.No.</th>
      <th class="sortable-th" data-sort-col="__name__">Company${arrow("__name__")}</th>
      <th>Sector</th>
      ${activeScreenerColumns
        .map((col) => `<th class="sortable-th text-end" data-sort-col="${escapeHtml(col)}">${escapeHtml(col)}${arrow(col)}</th>`)
        .join("")}
    </tr>`;

  head.querySelectorAll(".sortable-th").forEach((th) => {
    th.addEventListener("click", () => {
      const col = th.dataset.sortCol;
      if (screenerSortCol === col) {
        screenerSortDir = screenerSortDir === "desc" ? "asc" : "desc";
      } else {
        screenerSortCol = col;
        screenerSortDir = col === "__name__" ? "asc" : "desc";
      }
      renderScreenerResultsTable();
    });
  });

  if (rows.length === 0) {
    body.innerHTML = `<tr><td colspan="${activeScreenerColumns.length + 3}" class="text-center text-muted-custom py-4">No companies matched your query conditions. Try relaxing a threshold or switching sectors.</td></tr>`;
    return;
  }

  body.innerHTML = rows
    .map((r, idx) => {
      const cells = activeScreenerColumns
        .map((col) => {
          const val = r.metrics?.[col];
          const disp = val !== null && val !== undefined ? val : "N/A";
          return `<td class="text-end">${escapeHtml(disp)}</td>`;
        })
        .join("");

      return `
        <tr>
          <td class="text-muted-custom">${idx + 1}.</td>
          <td>
            <a href="#" class="text-decoration-none fw-semibold screener-company-link"
               data-ticker="${escapeHtml(r.ticker)}" style="color: #60a5fa;">${escapeHtml(r.name)}</a>
            <small class="text-muted-custom d-block">${escapeHtml(r.ticker)}</small>
          </td>
          <td><span class="badge bg-secondary">${escapeHtml(r.sector || "N/A")}</span></td>
          ${cells}
        </tr>`;
    })
    .join("");

  body.querySelectorAll(".screener-company-link").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      loadStock(link.dataset.ticker);
    });
  });
}

// Edit 10 Screener Columns Modal
$("openEditColumnsBtn")?.addEventListener("click", () => {
  const allCols =
    lastScreenerData?.available_columns ||
    Array.from(new Set([...DEFAULT_SCREENER_COLUMNS, ...ALL_AUTOCOMPLETE_METRICS]));

  let tempSelected = [...activeScreenerColumns];

  const renderCheckboxes = (filter = "") => {
    const low = filter.toLowerCase().trim();
    $("selectedColCountBadge").textContent = `${tempSelected.length} / 10`;
    const box = $("editColumnsCheckboxes");
    box.innerHTML = allCols
      .filter((c) => !low || c.toLowerCase().includes(low))
      .map((col) => {
        const checked = tempSelected.includes(col);
        const disabled = !checked && tempSelected.length >= 10;
        return `
          <div class="col-md-6">
            <label class="ratio-tile d-flex align-items-center gap-2 small w-100" style="cursor: pointer;">
              <input type="checkbox" class="form-check-input mt-0 col-pick-cb" value="${escapeHtml(col)}"
                     ${checked ? "checked" : ""} ${disabled ? "disabled" : ""} />
              <span>${escapeHtml(col)}</span>
            </label>
          </div>`;
      })
      .join("");

    box.querySelectorAll(".col-pick-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        if (cb.checked) {
          if (tempSelected.length < 10 && !tempSelected.includes(cb.value)) {
            tempSelected.push(cb.value);
          }
        } else {
          tempSelected = tempSelected.filter((x) => x !== cb.value);
        }
        renderCheckboxes($("columnSearchInput").value);
      });
    });
  };

  $("columnSearchInput").value = "";
  renderCheckboxes("");
  $("columnSearchInput").oninput = (e) => renderCheckboxes(e.target.value);

  $("resetDefaultColsBtn").onclick = () => {
    tempSelected = [...DEFAULT_SCREENER_COLUMNS];
    renderCheckboxes($("columnSearchInput").value);
  };

  $("applyScreenerColumnsBtn").onclick = () => {
    if (tempSelected.length > 0) {
      activeScreenerColumns = tempSelected;
      writeLocalJson("qv_screener_cols_v1", activeScreenerColumns);
      renderScreenerResultsTable();
    }
  };

  new bootstrap.Modal($("editColumnsModal")).show();
});

// Saved Custom Queries Management
function getSavedQueries() {
  const list = readLocalJson("qv_saved_queries_v1", []);
  return Array.isArray(list) ? list : [];
}

function renderSavedQueriesStrip() {
  const strip = $("savedQueriesStrip");
  if (!strip) return;
  const list = getSavedQueries();
  if (list.length === 0) {
    strip.innerHTML = `<span class="small text-muted-custom">Saved Queries:</span><span class="small text-muted-custom">None saved yet.</span>`;
    return;
  }
  strip.innerHTML =
    `<span class="small text-muted-custom">Saved Queries:</span>` +
    list
      .map(
        (q, idx) => `
        <span class="badge bg-dark border border-secondary d-inline-flex align-items-center gap-2 py-1 px-2">
          <a href="#" class="text-info text-decoration-none saved-query-load" data-idx="${idx}">${escapeHtml(q.name)}</a>
          <span style="cursor:pointer;" class="text-danger saved-query-del" data-idx="${idx}">×</span>
        </span>`
      )
      .join("");

  strip.querySelectorAll(".saved-query-load").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      const item = getSavedQueries()[parseInt(el.dataset.idx, 10)];
      if (!item) return;
      $("screenerSectorSelect").value = item.sector || "all";
      $("screenerQueryInput").value = item.query || "";
      executeScreenerQuery();
    });
  });

  strip.querySelectorAll(".saved-query-del").forEach((el) => {
    el.addEventListener("click", () => {
      const updated = getSavedQueries();
      updated.splice(parseInt(el.dataset.idx, 10), 1);
      writeLocalJson("qv_saved_queries_v1", updated);
      renderSavedQueriesStrip();
    });
  });
}

$("saveScreenerQueryBtn")?.addEventListener("click", () => {
  const query = ($("screenerQueryInput")?.value || "").trim();
  const sector = $("screenerSectorSelect")?.value || "all";
  const name = prompt("Enter a name for this saved screen:", `${sector.toUpperCase()} Screen`);
  if (!name) return;
  const list = getSavedQueries();
  list.push({ name: name.trim(), sector, query });
  writeLocalJson("qv_saved_queries_v1", list);
  renderSavedQueriesStrip();
});

// ============================================================================
// 7. HEAD-TO-HEAD COMPARISON CONTROLLER & RENDERERS
// ============================================================================

function normalizeTickerInput(raw) {
  const val = (raw || "").trim().toUpperCase();
  if (!val) return "";
  return val.includes(".") ? val : `${val}.NS`;
}

$("runCompareBtn")?.addEventListener("click", () => {
  const tickers = [
    normalizeTickerInput($("cmpInput1")?.value),
    normalizeTickerInput($("cmpInput2")?.value),
    normalizeTickerInput($("cmpInput3")?.value),
  ].filter(Boolean);

  if (tickers.length < 2) {
    $("errorBox").textContent = "Please enter at least 2 tickers to compare (e.g., HDFCBANK.NS and ICICIBANK.NS).";
    $("errorBox").classList.remove("d-none");
    return;
  }
  loadComparison(tickers);
});

$("clearCompareBtn")?.addEventListener("click", () => {
  $("cmpInput1").value = "";
  $("cmpInput2").value = "";
  $("cmpInput3").value = "";
  $("compareResultsSection").classList.add("d-none");
  $("errorBox").classList.add("d-none");
  lastCompareData = null;
});

async function loadComparison(tickers, updateUrl = true) {
  const cleanTickers = Array.from(new Set(tickers.map((t) => normalizeTickerInput(t)).filter(Boolean))).slice(0, 3);
  if (cleanTickers.length < 2) return;

  $("cmpInput1").value = cleanTickers[0] || "";
  $("cmpInput2").value = cleanTickers[1] || "";
  $("cmpInput3").value = cleanTickers[2] || "";

  showView("compare", false);
  if (updateUrl) {
    window.history.pushState(
      { view: "compare", tickers: cleanTickers },
      "",
      `${window.location.pathname}?compare=${encodeURIComponent(cleanTickers.join(","))}`
    );
  }

  $("loaderText").textContent = `Comparing ${cleanTickers.join(" vs ")} across 78+ fundamental ratios, FCF & Guru models...`;
  $("loader").classList.remove("d-none");
  $("compareResultsSection").classList.add("d-none");
  $("errorBox").classList.add("d-none");

  try {
    const res = await fetch(`/api/compare?tickers=${encodeURIComponent(cleanTickers.join(","))}`);
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to compare tickers.");
    }
    const data = await res.json();
    lastCompareData = data.items || [];
    document.title = `${lastCompareData.map((i) => i.meta.name).join(" vs ")} — QuantValue`;
    renderComparisonDashboard(lastCompareData);
    sendTelemetry("COMPARE_EXECUTED", { tickers: cleanTickers }, cleanTickers.join(","));
  } catch (err) {
    $("errorBox").textContent = err.message;
    $("errorBox").classList.remove("d-none");
  } finally {
    $("loader").classList.add("d-none");
    $("loaderText").textContent = "Crawling historical statements, full price timeline, and computing 78+ ratios...";
  }
}

function renderComparisonDashboard(items) {
  if (!items || items.length < 2) return;
  $("compareResultsSection").classList.remove("d-none");

  const cardsRow = $("compareSummaryCards");
  cardsRow.innerHTML = "";
  const colClass = items.length === 3 ? "col-lg-4" : "col-lg-6";

  items.forEach((item) => {
    const m = item.meta || {};
    const ai = item.forecast?.ai_advisor || {};
    const sec = item.sector_analysis || {};
    const g = item.gurus || {};
    cardsRow.innerHTML += `
      <div class="${colClass}">
        <div class="card glass-card h-100 p-3">
          <div class="d-flex justify-content-between align-items-start gap-2 mb-2">
            <div>
              <h5 class="fw-bold mb-0">${escapeHtml(m.name)}</h5>
              <small class="text-muted-custom">${escapeHtml(m.ticker)} • ${escapeHtml(m.sector)}</small>
            </div>
            <div class="text-end">
              <div class="fs-4 fw-bold text-accent">${escapeHtml(m.currency)}${m.cmp ?? "N/A"}</div>
              <span class="badge bg-${ai.verdict_badge || "secondary"}">${escapeHtml(ai.overall_verdict || "N/A")}</span>
            </div>
          </div>
          <div class="small text-muted-custom mb-2">
            Blended Fair Value: <strong>${escapeHtml(m.currency)}${ai.blended_fair_value ?? "N/A"}</strong> |
            MoS: <strong>${ai.margin_of_safety_pct ?? "N/A"}%</strong> |
            Lynch: <strong>${escapeHtml(g.lynch?.classification?.category || "N/A")}</strong>
          </div>
          <div class="d-flex flex-wrap gap-1 mb-3">
            <span class="badge bg-info text-dark">Graham: ${g.graham?.score ?? "N/A"}/100</span>
            <span class="badge bg-warning text-dark">Buffett: ${g.buffett?.score ?? "N/A"}/100</span>
            <span class="badge bg-success">Lynch: ${g.lynch?.score ?? "N/A"}/100</span>
            <span class="badge bg-${sec.verdict_badge || "secondary"}">Sector: ${sec.score ?? "N/A"}/100</span>
          </div>
          <button class="btn btn-sm btn-outline-secondary w-100 mt-auto cmp-open-stock-btn"
                  data-ticker="${escapeHtml(m.ticker)}" style="color: var(--text-main);">Open Full Single-Stock Report →</button>
        </div>
      </div>`;
  });

  cardsRow.querySelectorAll(".cmp-open-stock-btn").forEach((btn) => {
    btn.addEventListener("click", () => loadStock(btn.dataset.ticker));
  });

  renderCompareOverlayChart();
  renderCompareMatrixTable(items);
}

function renderCompareOverlayChart() {
  if (!lastCompareData || lastCompareData.length < 2) return;
  if (charts.compareChart) charts.compareChart.destroy();

  const isLight = document.documentElement.getAttribute("data-theme") === "white";
  const tickColor = isLight ? "#334155" : "#cbd5e1";
  const palette = ["#a855f7", "#22c55e", "#38bdf8"];

  let labels = [];
  let datasets = [];

  if (activeCompareChartMode === "indexed_price") {
    const lengths = lastCompareData
      .map((it) => (it.forecast?.price_chart?.close || []).length)
      .filter((len) => len > 0);
    const minLen = lengths.length > 0 ? Math.min(252, ...lengths) : 0;
    labels = (lastCompareData[0].forecast?.price_chart?.dates || []).slice(-minLen);

    datasets = lastCompareData.map((it, idx) => {
      const closes = (it.forecast?.price_chart?.close || []).slice(-minLen);
      const base = closes.find((v) => v !== null && v > 0) || 1;
      const norm = closes.map((v) => (v !== null ? +((v / base) * 100).toFixed(2) : null));
      return {
        label: `${it.meta.name} (Base 100)`,
        data: norm,
        borderColor: palette[idx % palette.length],
        borderWidth: 2.2,
        pointRadius: 0,
        tension: 0.15,
      };
    });
  } else {
    const yearSet = new Set();
    lastCompareData.forEach((it) => {
      (it.historical_series?.years || []).forEach((y) => yearSet.add(y));
    });
    labels = Array.from(yearSet);

    datasets = lastCompareData.map((it, idx) => {
      const yrs = it.historical_series?.years || [];
      const arr = it.historical_series?.[activeCompareChartMode] || [];
      const map = {};
      yrs.forEach((y, i) => {
        map[y] = arr[i];
      });
      return {
        label: it.meta.name,
        data: labels.map((y) => (map[y] !== undefined ? map[y] : null)),
        borderColor: palette[idx % palette.length],
        backgroundColor: `${palette[idx % palette.length]}55`,
        borderWidth: 2.2,
        tension: 0.2,
      };
    });
  }

  charts.compareChart = new Chart($("compareOverlayChart"), {
    type: "line",
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { labels: { color: tickColor } } },
      scales: {
        x: { ticks: { color: tickColor, maxTicksLimit: 10 }, grid: { display: false } },
        y: { ticks: { color: tickColor } },
      },
    },
  });
}

document.querySelectorAll(".cmp-chart-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".cmp-chart-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeCompareChartMode = btn.dataset.cmode;
    renderCompareOverlayChart();
  });
});

const LOWER_IS_BETTER_KEYWORDS = [
  "p/e", "p/b", "p/s", "peg", "ev / ebitda", "market cap-to-sales",
  "p/fcf", "p/cf", "p/b × p/e", "debt", "variance", "days", "cycle", "pledge", "capex to cfo",
];

function findWinnerIndex(metricLabel, numericVals) {
  const valid = numericVals
    .map((v, i) => ({ v, i }))
    .filter((x) => typeof x.v === "number" && !Number.isNaN(x.v));
  if (valid.length < 2) return -1;

  const lowerBetter = LOWER_IS_BETTER_KEYWORDS.some((kw) => metricLabel.toLowerCase().includes(kw));
  const positives = lowerBetter ? valid.filter((x) => x.v > 0) : valid;
  if (positives.length === 0) return -1;

  positives.sort((a, b) => (lowerBetter ? a.v - b.v : b.v - a.v));
  if (positives.length > 1 && positives[0].v === positives[1].v) return -1;
  return positives[0].i;
}

function renderCompareMatrixTable(items) {
  const head = $("compareMatrixHead");
  const body = $("compareMatrixBody");
  const filterTxt = ($("compareFilterInput")?.value || "").toLowerCase().trim();

  head.innerHTML = `
    <tr class="text-muted-custom">
      <th style="min-width: 240px;">Fundamental / Guru Metric</th>
      ${items.map((it) => `<th>${escapeHtml(it.meta.name)} <small class="text-muted-custom">(${escapeHtml(it.meta.ticker)})</small></th>`).join("")}
    </tr>`;

  const sections = [
    {
      title: "Guru & Sector Fit Scores (0–100)",
      rows: [
        { label: "Benjamin Graham Score", vals: items.map((it) => it.gurus?.graham?.score ?? null) },
        { label: "Warren Buffett Score", vals: items.map((it) => it.gurus?.buffett?.score ?? null) },
        { label: "Peter Lynch Score", vals: items.map((it) => it.gurus?.lynch?.score ?? null) },
        { label: "Sector Playbook Score", vals: items.map((it) => it.sector_analysis?.score ?? null) },
        { label: "Blended Fair Value", vals: items.map((it) => it.forecast?.ai_advisor?.blended_fair_value ?? null) },
        { label: "Margin of Safety (%)", vals: items.map((it) => it.forecast?.ai_advisor?.margin_of_safety_pct ?? null) },
      ],
    },
  ];

  const catTitles = {
    valuation: "Valuation & Free Cash Flow Multiples",
    profitability: "Profitability & Capital Returns",
    growth_variance: "Multi-Year Growth & Stability",
    solvency_debt: "Debt, Coverage & Solvency",
    efficiency_cashflow: "Cash Flow, Working Capital & Forensics",
  };

  Object.entries(catTitles).forEach(([catKey, catName]) => {
    const keys = Object.keys(items[0].ratios?.[catKey] || {});
    sections.push({
      title: catName,
      rows: keys.map((k) => ({
        label: k,
        vals: items.map((it) => it.ratios?.[catKey]?.[k] ?? null),
      })),
    });
  });

  let html = "";
  sections.forEach((sec) => {
    const filteredRows = sec.rows.filter((r) => !filterTxt || r.label.toLowerCase().includes(filterTxt));
    if (filteredRows.length === 0) return;

    html += `<tr><td colspan="${items.length + 1}" class="fw-bold text-accent pt-3">${escapeHtml(sec.title)}</td></tr>`;
    filteredRows.forEach((r) => {
      const winnerIdx = findWinnerIndex(r.label, r.vals);
      html += `
        <tr>
          <td class="small">${escapeHtml(r.label)}</td>
          ${r.vals
            .map((v, idx) => {
              const disp = v !== null && v !== undefined ? v : "N/A";
              const cls = idx === winnerIdx ? "cmp-winner-cell" : "";
              return `<td class="${cls}">${escapeHtml(disp)}</td>`;
            })
            .join("")}
        </tr>`;
    });
  });

  body.innerHTML = html;
}

$("compareFilterInput")?.addEventListener("input", () => {
  if (lastCompareData) renderCompareMatrixTable(lastCompareData);
});

// ============================================================================
// 8. VALUATION PARAMETER RECALCULATION & RESET CONTROLS
// ============================================================================

$("recalcBtn")?.addEventListener("click", () => {
  if (!currentTicker) return;
  sendTelemetry("RECALCULATE_PARAMETERS", {
    graham_mult: $("grahamMultInput").value,
    growth_rate: $("growthInput").value || "auto",
    horizon: $("horizonInput").value,
    bond_yield: $("yieldInput").value,
  });
  loadStock(currentTicker, false);
});

$("resetParamsBtn")?.addEventListener("click", () => {
  $("grahamMultInput").value = 22.5;
  $("growthInput").value = "";
  $("horizonInput").value = "10";
  $("yieldInput").value = 7.0;
  if (currentTicker) loadStock(currentTicker, false);
});

// ============================================================================
// 9. SINGLE-STOCK DATA FETCHER & DASHBOARD RENDERER
// ============================================================================

/**
 * Fetches full fundamental, sector, guru, and forecast data for one ticker
 * and renders the dashboard with full error boundary protection.
 */
async function loadStock(ticker, updateUrl = true) {
  const cleanTicker = (ticker || "").trim();
  if (!cleanTicker) return;

  currentTicker = cleanTicker;
  if (updateUrl) {
    window.history.pushState(
      { view: "dashboard", ticker: cleanTicker },
      "",
      `${window.location.pathname}?ticker=${encodeURIComponent(cleanTicker)}`
    );
  }

  if ($("homeSearchInput")) $("homeSearchInput").value = "";
  if ($("navSearchInput")) $("navSearchInput").value = "";
  showView("dashboard", false);

  $("loader").classList.remove("d-none");
  $("dashboard").classList.add("d-none");
  $("errorBox").classList.add("d-none");

  const gMult = $("grahamMultInput")?.value || 22.5;
  const gRate = $("growthInput")?.value || "";
  const horizon = $("horizonInput")?.value || 10;
  const bYield = $("yieldInput")?.value || 7.0;

  let url = `/api/analyze/${encodeURIComponent(cleanTicker)}?graham_mult=${gMult}&horizon=${horizon}&bond_yield=${bYield}`;
  if (gRate !== "") url += `&growth_rate=${gRate}`;

  try {
    const res = await fetch(url);
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Failed to analyze ticker.");
    }
    const data = await res.json();
    lastData = data;
    syncWatchlistMetadata(data);

    try {
      renderDashboard(data);
    } catch (renderErr) {
      console.error("Dashboard render error:", renderErr);
      $("dashboard").classList.add("d-none");
      $("errorBox").textContent = `UI Render Error: ${renderErr.message}`;
      $("errorBox").classList.remove("d-none");
    }
  } catch (err) {
    if (!navigator.onLine) {
      window.location.href = "/offline.html";
      return;
    }
    $("errorBox").textContent = err.message;
    $("errorBox").classList.remove("d-none");
  } finally {
    $("loader").classList.add("d-none");
  }
}

/**
 * Populates all Company Header, Sector Playbook, Multi-Guru Advisor, Charts,
 * Guru Scorecards, and 78-Ratio Grid sections safely.
 */
function renderDashboard(data) {
  if (!data || !data.meta) {
    throw new Error("Incomplete stock payload received from server.");
  }

  const meta = data.meta || {};
  const ratios = data.ratios || {};
  const gurus = data.gurus || {};
  const forecast = data.forecast || {};
  const cur = meta.currency || "₹";

  document.title = `${meta.name || meta.ticker} (${cur}${meta.cmp ?? "N/A"}) — QuantValue`;

  $("compName").textContent = meta.name || meta.ticker || "—";
  $("compTicker").textContent = meta.ticker || "—";
  $("compMeta").textContent = `${meta.sector || "N/A"} • ${meta.industry || "N/A"}`;
  $("compPrice").textContent = `${cur}${meta.cmp ?? "N/A"}`;
  $("comp52w").textContent = `52W High: ${cur}${meta.high_52w || "N/A"} | 52W Low: ${cur}${meta.low_52w || "N/A"}`;

  const lynchCat = gurus?.lynch?.classification || {
    category: "Unclassified",
    badge: "secondary",
    reason: "",
  };
  const catBadge = $("lynchCategoryBadge");
  if (catBadge) {
    catBadge.textContent = `Lynch Type: ${lynchCat.category}`;
    catBadge.className = `badge bg-${lynchCat.badge}`;
    catBadge.title = lynchCat.reason || "";
  }

  const ai = forecast?.ai_advisor || {};
  const vBadge = $("verdictBadge");
  if (vBadge) {
    vBadge.textContent = ai.overall_verdict || "N/A";
    vBadge.className = `badge fs-6 bg-${ai.verdict_badge || "secondary"}`;
  }

  updateWatchlistButtonState();
  renderSectorPlaybook(data.sector_analysis);

  $("grahamMultVal").textContent = $("grahamMultInput")?.value || "22.5";
  $("fairValueTag").textContent = `Blended Fair Value: ${cur}${ai.blended_fair_value ?? "N/A"} (MoS: ${ai.margin_of_safety_pct ?? "N/A"}%)`;

  const eBadge = $("entryTimingBadge");
  if (eBadge) {
    eBadge.textContent = ai.entry_timing || "N/A";
    eBadge.className = `badge bg-${ai.entry_badge || "secondary"}`;
  }

  $("aiGrahamText").textContent = ai.graham_take || "—";
  $("aiBuffettText").textContent = ai.buffett_take || "—";
  $("aiLynchText").textContent = ai.lynch_take || "—";

  renderMainScreenerChart();
  if (forecast?.projections) {
    renderProjectionChart(cur, forecast);
    renderProjectionTable(cur, forecast.projections);
  }
  if (gurus?.graham && gurus?.buffett && gurus?.lynch) {
    renderGuruCards(cur, gurus);
  }
  renderRatiosGrid(ratios);

  $("dashboard").classList.remove("d-none");
}

// ============================================================================
// 10. SCREENER-STYLE INTERACTIVE CHARTS, CROSSHAIR & DRAG-TO-MEASURE CAGR
// ============================================================================

/**
 * Slices daily price arrays to match preset timeframes (1M, 6M, 1Y, 3Y, 5Y,
 * 7Y, 10Y) or any dynamic custom year count ("4Y", "12Y", etc.).
 */
function sliceByTimeframe(dates, arraysObj, tf) {
  if (!dates || dates.length === 0 || tf === "MAX") {
    return { dates, ...arraysObj };
  }
  const endDate = new Date(dates[dates.length - 1]);
  const startDate = new Date(endDate);

  if (tf === "1M") {
    startDate.setMonth(startDate.getMonth() - 1);
  } else if (tf === "6M") {
    startDate.setMonth(startDate.getMonth() - 6);
  } else if (tf.endsWith("Y")) {
    const yrs = parseInt(tf.replace("Y", ""), 10) || 10;
    startDate.setMonth(startDate.getMonth() - yrs * 12);
  }

  let startIdx = dates.findIndex((d) => new Date(d) >= startDate);
  if (startIdx < 0) startIdx = 0;

  const sliced = { dates: dates.slice(startIdx) };
  for (const [k, arr] of Object.entries(arraysObj)) {
    sliced[k] = Array.isArray(arr) ? arr.slice(startIdx) : [];
  }
  return sliced;
}

function computeRangeMetrics(startDateStr, endDateStr, startVal, endVal) {
  if (!startVal || !endVal || startVal <= 0) return null;
  const totalPct = ((endVal - startVal) / startVal) * 100.0;
  const d1 = new Date(startDateStr);
  const d2 = new Date(endDateStr);
  const years = Math.max((d2 - d1) / (1000 * 60 * 60 * 24 * 365.25), 1 / 365.25);
  const cagr = years >= 1.0 ? (((endVal / startVal) ** (1.0 / years) - 1.0) * 100.0) : null;
  return {
    totalPct: totalPct.toFixed(1),
    cagr: cagr !== null ? cagr.toFixed(1) : null,
    years: years.toFixed(1),
  };
}

function updatePeriodReturnPill(dates, values) {
  const pill = $("periodReturnReadout");
  if (!pill) return;
  if (!showReturnBanner || !dates || dates.length < 2) {
    pill.classList.add("d-none");
    return;
  }
  const validPairs = dates
    .map((d, i) => ({ d, v: values[i] }))
    .filter((p) => p.v !== null && p.v !== undefined);
  if (validPairs.length < 2) {
    pill.classList.add("d-none");
    return;
  }
  const first = validPairs[0];
  const last = validPairs[validPairs.length - 1];
  const m = computeRangeMetrics(first.d, last.d, first.v, last.v);
  if (!m) {
    pill.classList.add("d-none");
    return;
  }
  const isPos = parseFloat(m.totalPct) >= 0;
  pill.className = `badge bg-dark border border-secondary fs-6 ms-1 ${isPos ? "text-success" : "text-danger"}`;
  pill.textContent = `${isPos ? "↗" : "↘"} ${m.totalPct}%${m.cagr !== null ? `  |  ${m.cagr}% CAGR` : ` in ${activeTimeframe}`}`;
  pill.classList.remove("d-none");
}

const hoverCrosshairPlugin = {
  id: "hoverCrosshair",
  afterDatasetsDraw(chart) {
    const { ctx, chartArea } = chart;
    if (!chartArea || chart._hoverX === undefined || chart._hoverX === null) return;
    const x = chart._hoverX;
    if (x < chartArea.left || x > chartArea.right) return;

    ctx.save();
    ctx.beginPath();
    ctx.setLineDash([4, 4]);
    ctx.lineWidth = 1.2;
    ctx.strokeStyle = "#94a3b8";
    ctx.moveTo(x, chartArea.top);
    ctx.lineTo(x, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
};

function computeMedian(arr) {
  const nums = (arr || [])
    .filter((v) => v !== null && v !== undefined && !Number.isNaN(v))
    .sort((a, b) => a - b);
  if (nums.length === 0) return null;
  const mid = Math.floor(nums.length / 2);
  return nums.length % 2 !== 0 ? nums[mid] : +((nums[mid - 1] + nums[mid]) / 2).toFixed(2);
}

function renderSeriesCheckboxes(chart) {
  const box = $("chartSeriesCheckboxes");
  if (!box) return;
  box.innerHTML = "";
  chart.data.datasets.forEach((ds, idx) => {
    const visible = chart.isDatasetVisible(idx);
    const color = Array.isArray(ds.borderColor)
      ? ds.borderColor[0]
      : ds.borderColor || ds.backgroundColor || "#818cf8";
    const labelEl = document.createElement("label");
    labelEl.className = "d-inline-flex align-items-center gap-1 small user-select-none";
    labelEl.style.cursor = "pointer";
    labelEl.innerHTML = `
      <input type="checkbox" class="form-check-input mt-0" ${visible ? "checked" : ""}
             style="accent-color: ${color}; cursor: pointer;" />
      <span>${escapeHtml(ds.label)}</span>
    `;
    labelEl.querySelector("input").addEventListener("change", (e) => {
      chart.setDatasetVisibility(idx, e.target.checked);
      chart.update();
    });
    box.appendChild(labelEl);
  });
}

function renderMainScreenerChart() {
  if (!lastData) return;
  if (charts.screenerMain) charts.screenerMain.destroy();
  $("dragRangeBanner")?.classList.add("d-none");
  $("dragHighlightBox")?.classList.add("d-none");

  const cur = lastData.meta.currency || "₹";
  const pc = lastData.forecast?.price_chart || {};
  const hs = lastData.historical_series || {};
  const isLight = document.documentElement.getAttribute("data-theme") === "white";
  const tickColor = isLight ? "#334155" : "#cbd5e1";

  let labels = [];
  let datasets = [];
  let primaryValues = [];
  let showRightAxis = activeChartMode === "price" || activeChartMode === "pe";

  if (activeChartMode === "price") {
    const sliced = sliceByTimeframe(
      pc.dates || [],
      { close: pc.close, dma50: pc.dma50, dma200: pc.dma200, volume: pc.volume },
      activeTimeframe
    );
    labels = sliced.dates;
    primaryValues = sliced.close || [];
    datasets = [
      { type: "line", label: `Price (${cur})`, data: sliced.close, borderColor: "#818cf8", borderWidth: 2, pointRadius: 0, yAxisID: "y" },
      { type: "line", label: "50 DMA", data: sliced.dma50, borderColor: "#f59e0b", borderWidth: 1.3, pointRadius: 0, yAxisID: "y" },
      { type: "line", label: "200 DMA", data: sliced.dma200, borderColor: "#10b981", borderWidth: 1.5, pointRadius: 0, yAxisID: "y" },
      { type: "bar", label: "Volume", data: sliced.volume, backgroundColor: "rgba(99, 102, 241, 0.25)", yAxisID: "y1" },
    ];
  } else {
    const yrs = hs.years || [];
    let takeN = yrs.length;
    if (activeTimeframe !== "MAX") {
      if (activeTimeframe === "1M" || activeTimeframe === "6M") {
        takeN = 2;
      } else if (activeTimeframe.endsWith("Y")) {
        takeN = parseInt(activeTimeframe.replace("Y", ""), 10) || yrs.length;
      }
    }
    takeN = Math.min(takeN, yrs.length);
    const startIdx = Math.max(yrs.length - takeN, 0);
    labels = yrs.slice(startIdx);
    const sliceArr = (arr) => (Array.isArray(arr) ? arr.slice(startIdx) : []);

    const makeMedianDataset = (vals, labelPrefix, axisId = "y") => {
      const med = computeMedian(vals);
      if (med === null) return null;
      return {
        type: "line",
        label: `Median ${labelPrefix} = ${med}`,
        data: labels.map(() => med),
        borderColor: "#94a3b8",
        borderDash: [5, 5],
        borderWidth: 1.5,
        pointRadius: 0,
        yAxisID: axisId,
      };
    };

    if (activeChartMode === "pe") {
      primaryValues = sliceArr(hs.pe_history);
      const epsBars = sliceArr(hs.eps);
      const medDs = makeMedianDataset(primaryValues, "PE", "y");
      datasets = [
        { type: "line", label: "PE", data: primaryValues, borderColor: "#818cf8", borderWidth: 2.2, tension: 0.2, yAxisID: "y" },
        ...(medDs ? [medDs] : []),
        { type: "bar", label: `EPS (${cur})`, data: epsBars, backgroundColor: "rgba(99, 102, 241, 0.28)", borderRadius: 3, yAxisID: "y1" },
      ];
    } else if (activeChartMode === "fcf_margin") {
      primaryValues = sliceArr(hs.fcf);
      showRightAxis = true;
      const medDs = makeMedianDataset(primaryValues, "FCF", "y1");
      datasets = [
        { type: "bar", label: `Free Cash Flow (${cur} Cr)`, data: primaryValues, backgroundColor: "rgba(34, 197, 94, 0.72)", borderRadius: 3, yAxisID: "y1" },
        { type: "line", label: "FCF Margin %", data: sliceArr(hs.fcf_margin), borderColor: "#38bdf8", borderWidth: 2.2, tension: 0.2, yAxisID: "y" },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "cfo_capex") {
      primaryValues = sliceArr(hs.cfo);
      const medDs = makeMedianDataset(primaryValues, "CFO");
      datasets = [
        { type: "bar", label: `Operating Cash Flow (${cur} Cr)`, data: primaryValues, backgroundColor: "rgba(129, 140, 248, 0.72)", borderRadius: 3 },
        { type: "bar", label: `CapEx (${cur} Cr)`, data: sliceArr(hs.capex), backgroundColor: "rgba(245, 158, 11, 0.72)", borderRadius: 3 },
        { type: "line", label: `Free Cash Flow (${cur} Cr)`, data: sliceArr(hs.fcf), borderColor: "#22c55e", borderWidth: 2.3, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "pb") {
      primaryValues = sliceArr(hs.pb_history);
      const medDs = makeMedianDataset(primaryValues, "P/B");
      datasets = [
        { type: "line", label: "Price to Book", data: primaryValues, borderColor: "#38bdf8", borderWidth: 2.2, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "ev_ebitda") {
      primaryValues = sliceArr(hs.ev_ebitda_history);
      const medDs = makeMedianDataset(primaryValues, "EV/EBITDA");
      datasets = [
        { type: "line", label: "EV / EBITDA", data: primaryValues, borderColor: "#f59e0b", borderWidth: 2.2, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "mcap_sales") {
      primaryValues = sliceArr(hs.mcap_sales_history);
      const medDs = makeMedianDataset(primaryValues, "MCap/Sales");
      datasets = [
        { type: "line", label: "Market Cap / Sales", data: primaryValues, borderColor: "#10b981", borderWidth: 2.2, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "sales_margin") {
      primaryValues = sliceArr(hs.sales);
      showRightAxis = true;
      datasets = [
        { type: "bar", label: "Sales", data: primaryValues, backgroundColor: "rgba(168, 85, 247, 0.55)", yAxisID: "y1" },
        { type: "bar", label: "Net Profit", data: sliceArr(hs.net_profit), backgroundColor: "rgba(34, 197, 94, 0.7)", yAxisID: "y1" },
        { type: "line", label: "OPM %", data: sliceArr(hs.opm), borderColor: "#fbbf24", borderWidth: 2, yAxisID: "y" },
      ];
    } else if (activeChartMode === "debt") {
      primaryValues = sliceArr(hs.debt);
      const medDs = makeMedianDataset(primaryValues, "Debt");
      datasets = [
        { type: "bar", label: `Total Debt (${cur} Cr)`, data: primaryValues, backgroundColor: "rgba(239, 68, 68, 0.65)" },
        { type: "line", label: `Reserves (${cur} Cr)`, data: sliceArr(hs.reserves), borderColor: "#22c55e", borderWidth: 2.3, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "debt_equity") {
      primaryValues = sliceArr(hs.debt_to_equity);
      const medDs = makeMedianDataset(primaryValues, "D/E");
      datasets = [
        { type: "line", label: "Debt to Equity", data: primaryValues, borderColor: "#f87171", borderWidth: 2.2, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    } else if (activeChartMode === "cash_reserves") {
      primaryValues = sliceArr(hs.reserves);
      const medDs = makeMedianDataset(primaryValues, "Reserves");
      datasets = [
        { type: "line", label: `Reserves (${cur} Cr)`, data: primaryValues, borderColor: "#22c55e", borderWidth: 2.4, tension: 0.2 },
        { type: "line", label: `Cash & Equivalents (${cur} Cr)`, data: sliceArr(hs.cash_reserves), borderColor: "#38bdf8", borderWidth: 2.2, tension: 0.2 },
        ...(medDs ? [medDs] : []),
      ];
    }
  }

  const hasValidData = primaryValues && primaryValues.some((v) => v !== null && v !== undefined && !Number.isNaN(v));
  $("mainChartNoData")?.classList.toggle("d-none", hasValidData);
  updatePeriodReturnPill(labels, primaryValues);

  const scales = {
    x: { ticks: { color: tickColor, maxTicksLimit: 10 }, grid: { display: false } },
    y: { beginAtZero: true, position: showRightAxis ? "right" : "left", ticks: { color: tickColor } },
  };
  if (showRightAxis) {
    scales.y1 = { beginAtZero: true, position: "left", grid: { drawOnChartArea: false }, ticks: { color: tickColor } };
  }

  charts.screenerMain = new Chart($("screenerMainChart"), {
    data: { labels, datasets },
    plugins: [hoverCrosshairPlugin],
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      onHover: (event, _elements, chart) => {
        if (event && event.x !== null) {
          chart._hoverX = event.x;
          chart.draw();
        }
      },
      plugins: { legend: { display: false } },
      scales,
    },
  });

  renderSeriesCheckboxes(charts.screenerMain);
}

$("mainChartWrapper")?.addEventListener("mouseleave", () => {
  if (charts.screenerMain) {
    charts.screenerMain._hoverX = null;
    charts.screenerMain.draw();
  }
});

document.querySelectorAll(".tf-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tf-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    if ($("customTfYearsInput")) $("customTfYearsInput").value = "";
    activeTimeframe = btn.dataset.tf;
    renderMainScreenerChart();
    sendTelemetry("CHART_TIMEFRAME_CHANGED", { timeframe: activeTimeframe, mode: activeChartMode });
  });
});

function applyCustomTimeframeYears() {
  const raw = parseInt($("customTfYearsInput")?.value, 10);
  if (!raw || raw < 1) return;
  document.querySelectorAll(".tf-btn").forEach((b) => b.classList.remove("active"));
  activeTimeframe = `${raw}Y`;
  renderMainScreenerChart();
  sendTelemetry("CHART_TIMEFRAME_CHANGED", { timeframe: activeTimeframe, mode: activeChartMode });
}

$("customTfYearsInput")?.addEventListener("change", applyCustomTimeframeYears);
$("customTfYearsInput")?.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    applyCustomTimeframeYears();
  }
});

document.querySelectorAll(".chart-mode-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".chart-mode-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeChartMode = btn.dataset.mode;
    renderMainScreenerChart();
    sendTelemetry("CHART_MODE_SWITCHED", { mode: activeChartMode });
  });
});

$("returnToggleBtn")?.addEventListener("click", () => {
  showReturnBanner = !showReturnBanner;
  $("returnToggleBtn").classList.toggle("active", showReturnBanner);
  renderMainScreenerChart();
});

(function initChartDragSelection() {
  const wrapper = $("mainChartWrapper");
  const box = $("dragHighlightBox");
  const banner = $("dragRangeBanner");
  if (!wrapper || !box || !banner) return;

  let isDragging = false;
  let startX = 0;

  wrapper.addEventListener("mousedown", (e) => {
    if (!charts.screenerMain) return;
    const rect = wrapper.getBoundingClientRect();
    startX = e.clientX - rect.left;
    isDragging = true;
    box.classList.add("d-none");
  });

  window.addEventListener("mousemove", (e) => {
    if (!isDragging || !charts.screenerMain) return;
    const rect = wrapper.getBoundingClientRect();
    const currX = Math.max(0, Math.min(e.clientX - rect.left, rect.width));
    const width = Math.abs(currX - startX);
    if (width < 8) return;

    const left = Math.min(startX, currX);
    box.style.left = `${left}px`;
    box.style.width = `${width}px`;
    box.classList.remove("d-none");

    const chart = charts.screenerMain;
    const xScale = chart.scales.x;
    if (!xScale) return;

    const idx1 = Math.max(0, Math.min(xScale.getValueForPixel(left), chart.data.labels.length - 1));
    const idx2 = Math.max(0, Math.min(xScale.getValueForPixel(left + width), chart.data.labels.length - 1));
    if (idx2 > idx1) {
      const d1 = chart.data.labels[idx1];
      const d2 = chart.data.labels[idx2];
      const v1 = chart.data.datasets[0].data[idx1];
      const v2 = chart.data.datasets[0].data[idx2];
      const m = computeRangeMetrics(d1, d2, v1, v2);
      if (m) {
        const pos = parseFloat(m.totalPct) >= 0;
        banner.innerHTML = `${escapeHtml(d1)} → ${escapeHtml(d2)} &nbsp;|&nbsp; <span class="${pos ? "text-success" : "text-danger"} fw-bold">${pos ? "↗" : "↘"} ${m.totalPct}%</span>${m.cagr !== null ? ` &nbsp;|&nbsp; <strong>${m.cagr}% CAGR</strong>` : ""}`;
        banner.classList.remove("d-none");
      }
    }
  });

  window.addEventListener("mouseup", () => {
    if (isDragging) {
      isDragging = false;
      if (!box.classList.contains("d-none") && !banner.classList.contains("d-none")) {
        sendTelemetry("DRAG_CAGR_MEASURED", { summary: banner.textContent.trim(), mode: activeChartMode });
      }
    }
  });
})();

// ============================================================================
// 11. 10/20-YEAR SHARE PRICE PROJECTION CHART & COMPOUNDING TABLE
// ============================================================================

function renderProjectionChart(cur, forecast) {
  if (charts.projChart) charts.projChart.destroy();
  const pr = forecast.projections;
  const assump = forecast.assumptions || {};
  const isLight = document.documentElement.getAttribute("data-theme") === "white";
  const tickColor = isLight ? "#334155" : "#cbd5e1";

  $("projAssumptionsTag").textContent = `Applied Growth: ${assump.applied_growth_pct ?? "N/A"}%/yr | Terminal P/E: ${assump.terminal_pe_used ?? "N/A"}x`;
  const hasProj = pr.price_base && pr.price_base.some((v) => v > 0);
  $("projChartNoData")?.classList.toggle("d-none", hasProj);

  charts.projChart = new Chart($("priceProjectionChart"), {
    type: "line",
    data: {
      labels: (pr.years || []).map((y) => `Yr ${y}`),
      datasets: [
        { label: `Bull Case (${cur})`, data: pr.price_bull, borderColor: "#22c55e", borderDash: [4, 4], tension: 0.25 },
        { label: `Base Case (${cur})`, data: pr.price_base, borderColor: "#c084fc", borderWidth: 2.5, tension: 0.25 },
        { label: `Bear Case (${cur})`, data: pr.price_bear, borderColor: "#ef4444", borderDash: [4, 4], tension: 0.25 },
      ],
    },
    options: {
      responsive: true,
      plugins: { legend: { labels: { color: tickColor } } },
      scales: { x: { ticks: { color: tickColor } }, y: { beginAtZero: true, ticks: { color: tickColor } } },
    },
  });
}

function renderProjectionTable(cur, pr) {
  const tbody = $("projectionTableBody");
  if (!tbody) return;
  tbody.innerHTML = (pr.years || [])
    .map(
      (yr, idx) => `
      <tr>
        <td>Year ${yr}</td>
        <td class="fw-semibold text-accent">${escapeHtml(cur)}${pr.price_base[idx]}</td>
        <td>${escapeHtml(cur)}${pr.eps[idx]}</td>
        <td>${escapeHtml(cur)}${pr.bvps[idx]}</td>
        <td>${escapeHtml(cur)}${pr.sales_per_share[idx]}</td>
      </tr>`
    )
    .join("");
}

// ============================================================================
// 12. SECTOR PLAYBOOK, GURU SCORECARDS & 78-RATIO GRID
// ============================================================================

function renderSectorPlaybook(sectorData) {
  const card = $("sectorAnalysisCard");
  if (!card || !sectorData) return;

  $("sectorPlaybookTitle").textContent = sectorData.title || "Sector-Specific Investor Playbook";
  $("sectorLabelBadge").textContent = `${sectorData.sector || "N/A"} • ${sectorData.industry || "N/A"}`;

  const vBadge = $("sectorVerdictBadge");
  vBadge.textContent = sectorData.verdict || "—";
  vBadge.className = `badge fs-6 bg-${sectorData.verdict_badge || "secondary"} ${sectorData.verdict_badge === "warning" ? "text-dark" : ""}`;

  $("sectorRuleSummary").textContent = sectorData.summary_rule || "";

  const row = $("sectorChecksRow");
  row.innerHTML = (sectorData.checks || [])
    .map(
      (c) => `
      <div class="col-md-6 col-lg">
        <div class="ratio-tile h-100 d-flex flex-column justify-content-between">
          <div>
            <div class="d-flex justify-content-between align-items-center gap-1 mb-1">
              <span class="small fw-semibold">${c.passed ? "✅" : "❌"} ${escapeHtml(c.metric)}</span>
            </div>
            <div class="fs-6 fw-bold text-accent mb-1">${escapeHtml(c.actual ?? "N/A")}</div>
          </div>
          <div class="small text-muted-custom" style="font-size: 0.76rem;">${escapeHtml(c.why)}</div>
        </div>
      </div>`
    )
    .join("");
}

function renderGuruCards(cur, gurus) {
  const configs = [
    {
      title: "Benjamin Graham (Deep Value)",
      color: "info",
      score: gurus.graham.score,
      metrics: `Graham No: <strong>${escapeHtml(cur)}${gurus.graham.graham_number ?? "N/A"}</strong> | Intrinsic: <strong>${escapeHtml(cur)}${gurus.graham.intrinsic_value ?? "N/A"}</strong> | NCAVPS: <strong>${escapeHtml(cur)}${gurus.graham.ncavps ?? "N/A"}</strong> | FCF Yield: <strong>${gurus.graham.fcf_yield_pct ?? "N/A"}%</strong>`,
      checks: gurus.graham.checks || [],
    },
    {
      title: "Warren Buffett (Moat & Quality)",
      color: "warning",
      score: gurus.buffett.score,
      metrics: `Owner Earnings: <strong>${gurus.buffett.owner_earnings ?? "N/A"}</strong> | FCF: <strong>${gurus.buffett.fcf_last ?? "N/A"}</strong> | FCF Yield: <strong>${gurus.buffett.fcf_yield_pct ?? "N/A"}%</strong> | FCF/PAT: <strong>${gurus.buffett.fcf_to_pat_pct ?? "N/A"}%</strong>`,
      checks: gurus.buffett.checks || [],
    },
    {
      title: `Peter Lynch (${gurus.lynch.classification?.category || "Growth"})`,
      color: "success",
      score: gurus.lynch.score,
      metrics: `PEGY: <strong>${gurus.lynch.pegy_ratio ?? "N/A"}</strong> | Ex-Cash P/E: <strong>${gurus.lynch.ex_cash_pe ?? "N/A"}</strong> | P/FCF: <strong>${gurus.lynch.price_to_fcf ?? "N/A"}</strong> | Net Cash/Sh: <strong>${escapeHtml(cur)}${gurus.lynch.net_cash_per_share ?? "N/A"}</strong>`,
      checks: gurus.lynch.checks || [],
    },
  ];

  const row = $("guruCardsRow");
  row.innerHTML = configs
    .map((g) => {
      const listHtml = g.checks
        .map(
          (c) => `
          <li class="list-group-item bg-transparent border-secondary-subtle d-flex justify-content-between align-items-center px-0 py-1 small" style="color: inherit;">
            <span>${c.passed ? "✅" : "❌"} ${escapeHtml(c.rule)}</span>
            <span class="badge bg-dark border border-secondary">${escapeHtml(c.value ?? "N/A")}</span>
          </li>`
        )
        .join("");

      return `
        <div class="col-lg-4">
          <div class="card glass-card h-100">
            <div class="card-header border-secondary-subtle d-flex justify-content-between align-items-center">
              <span class="fw-bold text-${g.color}">${escapeHtml(g.title)}</span>
              <span class="badge bg-${g.color} text-dark fw-bold">${g.score}/100</span>
            </div>
            <div class="card-body">
              <div class="small text-muted-custom mb-2">${g.metrics}</div>
              <ul class="list-group list-group-flush">${listHtml}</ul>
            </div>
          </div>
        </div>`;
    })
    .join("");
}

window.openRatioModal = function (label, currentVal = null) {
  const info = typeof getRatioExplanation === "function" ? getRatioExplanation(label) : null;
  if (!info) return;

  $("guideModalTitle").textContent = label;
  $("guideModalBody").innerHTML = `
    ${currentVal !== null ? `<div class="alert alert-dark border-secondary py-2 mb-3">Current Stock Value: <strong class="text-accent">${escapeHtml(currentVal)}</strong></div>` : ""}
    <div class="mb-3">
      <div class="small text-uppercase text-muted-custom fw-bold">Formula</div>
      <div class="p-2 rounded bg-dark border border-secondary font-monospace small mt-1 text-light">${escapeHtml(info.formula)}</div>
    </div>
    <div class="mb-3">
      <div class="small text-uppercase text-muted-custom fw-bold">Purpose &amp; How to Use It</div>
      <p class="mb-0 mt-1">${escapeHtml(info.purpose)}</p>
    </div>
    <div class="mb-3">
      <div class="small text-uppercase text-muted-custom fw-bold">Ideal Benchmark</div>
      <p class="mb-0 mt-1 text-info">${escapeHtml(info.benchmark)}</p>
    </div>
    <div>
      <div class="small text-uppercase text-muted-custom fw-bold">Worked Example</div>
      <div class="p-2 rounded bg-dark border border-secondary-subtle small mt-1 text-light">${escapeHtml(info.example)}</div>
    </div>
  `;
  new bootstrap.Modal($("ratioGuideModal")).show();
  sendTelemetry("RATIO_GUIDE_VIEWED", { ratio: label });
};

$("openGuideModalBtn")?.addEventListener("click", () => {
  if (typeof RATIOS_GUIDE === "undefined") return;
  const count = Object.keys(RATIOS_GUIDE).length;
  $("guideModalTitle").textContent = `📘 ${count}-Ratio Encyclopedia & Reference Guide`;

  const renderGuideList = (query = "") => {
    const q = query.toLowerCase().trim();
    const entries = Object.entries(RATIOS_GUIDE).filter(
      ([title, item]) =>
        !q ||
        title.toLowerCase().includes(q) ||
        item.purpose.toLowerCase().includes(q) ||
        item.formula.toLowerCase().includes(q)
    );
    $("guideListContainer").innerHTML =
      entries
        .map(
          ([title, item]) => `
          <div class="mb-3 pb-3 border-bottom border-secondary-subtle">
            <h6 class="fw-bold text-info mb-1">${escapeHtml(title)}</h6>
            <div class="small font-monospace mb-1"><strong>Formula:</strong> ${escapeHtml(item.formula)}</div>
            <div class="small mb-1"><strong>Purpose:</strong> ${escapeHtml(item.purpose)}</div>
            <div class="small text-success mb-1"><strong>Benchmark:</strong> ${escapeHtml(item.benchmark)}</div>
            <div class="small text-muted-custom"><strong>Example:</strong> ${escapeHtml(item.example)}</div>
          </div>`
        )
        .join("") || `<div class="text-muted-custom small">No matching ratio found.</div>`;
  };

  $("guideModalBody").innerHTML = `
    <input type="text" id="modalGuideSearchInput" class="form-control form-control-sm form-control-themed mb-3"
           placeholder="Search any ratio (e.g., Graham, ROIC, Altman, Piotroski, PEG)..." />
    <div id="guideListContainer"></div>
  `;
  renderGuideList("");
  $("modalGuideSearchInput").addEventListener("input", (e) => renderGuideList(e.target.value));

  new bootstrap.Modal($("ratioGuideModal")).show();
  sendTelemetry("FULL_RATIO_GUIDE_OPENED");
});

function renderRatiosGrid(ratiosObj) {
  const grid = $("ratiosGrid");
  if (!grid) return;
  const filterTxt = ($("ratioFilterInput")?.value || "").toLowerCase().trim();
  grid.innerHTML = "";

  Object.entries(ratiosObj || {}).forEach(([catKey, items]) => {
    if (activeCategory !== "all" && activeCategory !== catKey) return;
    Object.entries(items || {}).forEach(([label, val]) => {
      if (filterTxt && !label.toLowerCase().includes(filterTxt)) return;
      const displayVal = val !== null && val !== undefined ? val : "N/A";

      const colDiv = document.createElement("div");
      colDiv.className = "col-6 col-md-4 col-lg-3";
      colDiv.innerHTML = `
        <div class="ratio-tile h-100 d-flex flex-column justify-content-between"
             style="cursor: pointer;"
             title="Click for formula, purpose & worked example">
          <div class="d-flex justify-content-between align-items-start gap-1">
            <span class="small text-muted-custom">${escapeHtml(label)}</span>
            <span class="badge bg-dark border border-secondary text-info" style="font-size: 0.65rem;">?</span>
          </div>
          <div class="fs-6 fw-bold mt-1">${escapeHtml(displayVal)}</div>
        </div>`;
      colDiv.querySelector(".ratio-tile").addEventListener("click", () => {
        window.openRatioModal(label, String(displayVal));
      });
      grid.appendChild(colDiv);
    });
  });
}

document.querySelectorAll("#ratioTabs .nav-link").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#ratioTabs .nav-link").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeCategory = btn.dataset.cat;
    if (lastData) renderRatiosGrid(lastData.ratios);
  });
});

$("ratioFilterInput")?.addEventListener("input", () => {
  if (lastData) renderRatiosGrid(lastData.ratios);
});

// ============================================================================
// 13. 3-COLOR VALUATION WATCHLIST (Undervalued | Fair | Overvalued)
// ============================================================================

function getWatchlist() {
  const list = readLocalJson("qv_watchlist_v2", []);
  return Array.isArray(list) ? list : [];
}

function saveWatchlist(list) {
  writeLocalJson("qv_watchlist_v2", list);
  if ($("watchlistCountBadge")) $("watchlistCountBadge").textContent = list.length;
}

function syncWatchlistMetadata(data) {
  const list = getWatchlist();
  const idx = list.findIndex((item) => item.ticker === data.meta.ticker);
  if (idx !== -1) {
    list[idx] = {
      ticker: data.meta.ticker,
      name: data.meta.name,
      cmp: `${data.meta.currency}${data.meta.cmp}`,
      fairValue: `${data.meta.currency}${data.forecast?.ai_advisor?.blended_fair_value ?? "N/A"}`,
      verdict: data.forecast?.ai_advisor?.overall_verdict || "N/A",
      badge: data.forecast?.ai_advisor?.verdict_badge || "secondary",
    };
    saveWatchlist(list);
  }
}

function updateWatchlistButtonState() {
  if (!currentTicker) return;
  const exists = getWatchlist().some((w) => w.ticker === currentTicker);
  const btn = $("toggleWatchlistStockBtn");
  if (!btn) return;
  btn.textContent = exists ? "★ In Watchlist (Remove)" : "+ Add to Watchlist";
  btn.className = exists ? "btn btn-sm btn-warning text-dark fw-semibold ms-1" : "btn btn-sm btn-outline-warning ms-1";
}

$("toggleWatchlistStockBtn")?.addEventListener("click", () => {
  if (!lastData) return;
  const list = getWatchlist();
  const idx = list.findIndex((w) => w.ticker === currentTicker);
  if (idx !== -1) {
    list.splice(idx, 1);
    sendTelemetry("WATCHLIST_REMOVED", {}, currentTicker);
  } else {
    list.push({
      ticker: lastData.meta.ticker,
      name: lastData.meta.name,
      cmp: `${lastData.meta.currency}${lastData.meta.cmp}`,
      fairValue: `${lastData.meta.currency}${lastData.forecast?.ai_advisor?.blended_fair_value ?? "N/A"}`,
      verdict: lastData.forecast?.ai_advisor?.overall_verdict || "N/A",
      badge: lastData.forecast?.ai_advisor?.verdict_badge || "secondary",
    });
    sendTelemetry("WATCHLIST_ADDED", { verdict: lastData.forecast?.ai_advisor?.overall_verdict }, currentTicker);
  }
  saveWatchlist(list);
  updateWatchlistButtonState();
});

function renderHomeWatchlistPreview() {
  const list = getWatchlist();
  if ($("watchlistCountBadge")) $("watchlistCountBadge").textContent = list.length;
  const box = $("homeWatchlistPreview");
  if (!box) return;

  if (list.length === 0) {
    box.innerHTML = `<span class="text-muted-custom small">No stocks saved yet. Search any stock and click "+ Add to Watchlist".</span>`;
    return;
  }
  box.innerHTML = list
    .map(
      (item) => `
      <button class="btn btn-sm btn-${item.badge || "secondary"} ${item.badge === "warning" ? "text-dark" : ""} fw-semibold home-wl-chip"
              data-ticker="${escapeHtml(item.ticker)}">
        ${escapeHtml(item.name)} (${escapeHtml(item.cmp)}) — ${escapeHtml(item.verdict)}
      </button>`
    )
    .join("");

  box.querySelectorAll(".home-wl-chip").forEach((btn) => {
    btn.addEventListener("click", () => loadStock(btn.dataset.ticker));
  });
}

function renderFullWatchlistPage() {
  const list = getWatchlist();
  const container = $("watchlistCardsContainer");
  if (!container) return;

  if (list.length === 0) {
    container.innerHTML = `<div class="col-12"><div class="alert alert-secondary">Your watchlist is empty. Search a stock and click "+ Add to Watchlist" to track its valuation color.</div></div>`;
    return;
  }
  container.innerHTML = list
    .map(
      (item) => `
      <div class="col-md-6 col-lg-4">
        <div class="card border-${item.badge || "secondary"} border-2 glass-card h-100">
          <div class="card-header bg-${item.badge || "secondary"} ${item.badge === "warning" ? "text-dark" : "text-white"} fw-bold d-flex justify-content-between">
            <span>${escapeHtml(item.verdict)}</span>
            <span>${escapeHtml(item.ticker)}</span>
          </div>
          <div class="card-body">
            <h5 class="fw-bold mb-1">${escapeHtml(item.name)}</h5>
            <div class="small text-muted-custom mb-3">CMP: <strong>${escapeHtml(item.cmp)}</strong> &nbsp;|&nbsp; Fair Value: <strong>${escapeHtml(item.fairValue)}</strong></div>
            <div class="d-flex gap-2">
              <button class="btn btn-sm btn-accent w-100 wl-open-btn" data-ticker="${escapeHtml(item.ticker)}">Open Full Analysis</button>
              <button class="btn btn-sm btn-outline-danger wl-remove-btn" data-ticker="${escapeHtml(item.ticker)}">Remove</button>
            </div>
          </div>
        </div>
      </div>`
    )
    .join("");

  container.querySelectorAll(".wl-open-btn").forEach((btn) => {
    btn.addEventListener("click", () => loadStock(btn.dataset.ticker));
  });
  container.querySelectorAll(".wl-remove-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const updated = getWatchlist().filter((w) => w.ticker !== btn.dataset.ticker);
      saveWatchlist(updated);
      renderFullWatchlistPage();
    });
  });
}

$("refreshWatchlistBtn")?.addEventListener("click", async () => {
  const list = getWatchlist();
  for (let i = 0; i < list.length; i++) {
    try {
      const res = await fetch(`/api/analyze/${encodeURIComponent(list[i].ticker)}`);
      if (res.ok) {
        const d = await res.json();
        syncWatchlistMetadata(d);
      }
    } catch (_) {}
  }
  renderFullWatchlistPage();
});

// ============================================================================
// 14. DIRECT ONE-CLICK PDF REPORT GENERATOR (Single Stock, Compare & Screener)
// ============================================================================

function exportHtmlToPdf(htmlString, filename) {
  if (typeof html2pdf === "undefined") {
    alert("PDF library is still loading. Please try again in a second.");
    return;
  }
  const container = document.createElement("div");
  container.innerHTML = htmlString;
  document.body.appendChild(container);

  const opt = {
    margin: [10, 10, 10, 10],
    filename,
    image: { type: "jpeg", quality: 0.98 },
    html2canvas: { scale: 2, useCORS: true },
    jsPDF: { unit: "mm", format: "a4", orientation: "portrait" },
  };

  html2pdf()
    .set(opt)
    .from(container)
    .save()
    .finally(() => {
      document.body.removeChild(container);
    });
}

$("downloadPdfReportBtn")?.addEventListener("click", () => {
  if (!lastData) return;
  const { meta, ratios, gurus, sector_analysis, forecast } = lastData;
  const cur = meta.currency || "₹";
  const ai = forecast?.ai_advisor || {};

  const guruHtml = [
    { name: "Benjamin Graham", data: gurus?.graham || { score: "N/A", checks: [] } },
    { name: "Warren Buffett", data: gurus?.buffett || { score: "N/A", checks: [] } },
    { name: `Peter Lynch (${gurus?.lynch?.classification?.category || "Growth"})`, data: gurus?.lynch || { score: "N/A", checks: [] } },
  ]
    .map(
      (g) => `
      <h3 style="margin:12px 0 4px; color:#374151; font-size:14px;">${escapeHtml(g.name)} — Score: ${g.data.score}/100</h3>
      <ul style="padding-left:18px; margin:0 0 8px; font-size:12px;">
        ${(g.data.checks || []).map((c) => `<li>${c.passed ? "✅" : "❌"} <strong>${escapeHtml(c.rule)}:</strong> ${escapeHtml(c.value ?? "N/A")}</li>`).join("")}
      </ul>`
    )
    .join("");

  const ratiosHtml = Object.entries(ratios || {})
    .map(
      ([cat, items]) => `
      <h3 style="margin:14px 0 4px; color:#374151; font-size:13px; text-transform:uppercase;">${escapeHtml(cat.replace("_", " "))}</h3>
      <table style="width:100%; border-collapse:collapse; font-size:11px; margin-bottom:8px;">
        <tbody>
          ${Object.entries(items || {})
            .map(
              ([k, v]) =>
                `<tr>
                  <td style="border:1px solid #d1d5db; padding:4px 8px;">${escapeHtml(k)}</td>
                  <td style="border:1px solid #d1d5db; padding:4px 8px; width:30%;"><strong>${escapeHtml(v ?? "N/A")}</strong></td>
                </tr>`
            )
            .join("")}
        </tbody>
      </table>`
    )
    .join("");

  const reportHtml = `
    <div style="font-family: Arial, sans-serif; color:#111827; padding:12px; line-height:1.4;">
      <h1 style="margin:0 0 4px; color:#4c1d95; font-size:20px;">${escapeHtml(meta.name)} (${escapeHtml(meta.ticker)})</h1>
      <div style="font-size:12px; color:#4b5563; margin-bottom:10px;">${escapeHtml(meta.sector)} • ${escapeHtml(meta.industry)} | QuantValue Equity Research Report</div>
      <div style="background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px; font-size:12px; margin-bottom:12px;">
        <strong>CMP:</strong> ${escapeHtml(cur)}${meta.cmp} &nbsp;|&nbsp;
        <strong>Blended Fair Value:</strong> ${escapeHtml(cur)}${ai.blended_fair_value ?? "N/A"} (MoS: ${ai.margin_of_safety_pct ?? "N/A"}%) &nbsp;|&nbsp;
        <strong>Verdict:</strong> ${escapeHtml(ai.overall_verdict || "N/A")} (${escapeHtml(ai.entry_timing || "N/A")})
      </div>
      <h2 style="border-bottom:1px solid #e5e7eb; padding-bottom:3px; font-size:15px; color:#1f2937;">Sector Playbook: ${escapeHtml(sector_analysis?.title || "General")} (${sector_analysis?.score ?? "N/A"}/100)</h2>
      <p style="font-size:12px; margin:4px 0 10px;">${escapeHtml(sector_analysis?.summary_rule || "")}</p>
      <h2 style="border-bottom:1px solid #e5e7eb; padding-bottom:3px; font-size:15px; color:#1f2937;">AI Multi-Guru Commentary</h2>
      <p style="font-size:12px; margin:4px 0;"><strong>Graham:</strong> ${escapeHtml(ai.graham_take || "")}</p>
      <p style="font-size:12px; margin:4px 0;"><strong>Buffett:</strong> ${escapeHtml(ai.buffett_take || "")}</p>
      <p style="font-size:12px; margin:4px 0 10px;"><strong>Lynch:</strong> ${escapeHtml(ai.lynch_take || "")}</p>
      <h2 style="border-bottom:1px solid #e5e7eb; padding-bottom:3px; font-size:15px; color:#1f2937;">Guru Evaluation Checklists</h2>
      ${guruHtml}
      <h2 style="border-bottom:1px solid #e5e7eb; padding-bottom:3px; font-size:15px; color:#1f2937; page-break-before:always;">Complete Fundamental Ratios</h2>
      ${ratiosHtml}
    </div>`;

  exportHtmlToPdf(reportHtml, `${meta.ticker.replace(".", "_")}_QuantValue_Report.pdf`);
  sendTelemetry("DOWNLOAD_PDF_REPORT", { ticker: meta.ticker });
});

$("downloadComparePdfBtn")?.addEventListener("click", () => {
  if (!lastCompareData || lastCompareData.length < 2) return;
  const names = lastCompareData.map((it) => it.meta.name).join(" vs ");
  const fileSlug = lastCompareData.map((it) => it.meta.ticker.split(".")[0]).join("_vs_");

  const headerCols = lastCompareData
    .map((it) => `<th style="border:1px solid #d1d5db; padding:5px 8px; background:#f3f4f6;">${escapeHtml(it.meta.name)} (${escapeHtml(it.meta.ticker)})</th>`)
    .join("");

  let bodyRows = `
    <tr><td style="border:1px solid #d1d5db; padding:4px 8px;"><strong>Current Price</strong></td>${lastCompareData.map((it) => `<td style="border:1px solid #d1d5db; padding:4px 8px;">${escapeHtml(it.meta.currency)}${it.meta.cmp}</td>`).join("")}</tr>
    <tr><td style="border:1px solid #d1d5db; padding:4px 8px;"><strong>Blended Fair Value</strong></td>${lastCompareData.map((it) => `<td style="border:1px solid #d1d5db; padding:4px 8px;">${escapeHtml(it.meta.currency)}${it.forecast?.ai_advisor?.blended_fair_value ?? "N/A"}</td>`).join("")}</tr>
    <tr><td style="border:1px solid #d1d5db; padding:4px 8px;"><strong>Graham / Buffett / Lynch</strong></td>${lastCompareData.map((it) => `<td style="border:1px solid #d1d5db; padding:4px 8px;">${it.gurus?.graham?.score} / ${it.gurus?.buffett?.score} / ${it.gurus?.lynch?.score}</td>`).join("")}</tr>
    <tr><td style="border:1px solid #d1d5db; padding:4px 8px;"><strong>Sector Playbook Score</strong></td>${lastCompareData.map((it) => `<td style="border:1px solid #d1d5db; padding:4px 8px;">${it.sector_analysis?.score ?? "N/A"}/100</td>`).join("")}</tr>`;

  Object.keys(lastCompareData[0].ratios || {}).forEach((cat) => {
    bodyRows += `<tr><td colspan="${lastCompareData.length + 1}" style="background:#ede9fe; color:#4c1d95; font-weight:bold; padding:5px 8px; border:1px solid #d1d5db;">${escapeHtml(cat.replace("_", " ").toUpperCase())}</td></tr>`;
    Object.keys(lastCompareData[0].ratios[cat] || {}).forEach((metric) => {
      bodyRows += `<tr><td style="border:1px solid #d1d5db; padding:4px 8px;">${escapeHtml(metric)}</td>${lastCompareData.map((it) => `<td style="border:1px solid #d1d5db; padding:4px 8px;">${escapeHtml(it.ratios?.[cat]?.[metric] ?? "N/A")}</td>`).join("")}</tr>`;
    });
  });

  const cmpHtml = `
    <div style="font-family: Arial, sans-serif; color:#111827; padding:12px;">
      <h1 style="margin:0 0 6px; color:#4c1d95; font-size:18px;">QuantValue Comparison: ${escapeHtml(names)}</h1>
      <table style="width:100%; border-collapse:collapse; font-size:11px;">
        <thead><tr><th style="border:1px solid #d1d5db; padding:5px 8px; background:#f3f4f6;">Metric</th>${headerCols}</tr></thead>
        <tbody>${bodyRows}</tbody>
      </table>
    </div>`;

  exportHtmlToPdf(cmpHtml, `QuantValue_Comparison_${fileSlug}.pdf`);
  sendTelemetry("DOWNLOAD_COMPARE_PDF", { tickers: fileSlug });
});

$("downloadScreenerPdfBtn")?.addEventListener("click", () => {
  if (!lastScreenerData || !lastScreenerData.results) return;
  const cols = activeScreenerColumns;
  const headerHtml = `<tr><th style="border:1px solid #d1d5db; padding:4px;">Company</th>${cols
    .map((c) => `<th style="border:1px solid #d1d5db; padding:4px;">${escapeHtml(c)}</th>`)
    .join("")}</tr>`;
  const rowsHtml = lastScreenerData.results
    .map(
      (r) =>
        `<tr><td style="border:1px solid #d1d5db; padding:4px;"><strong>${escapeHtml(r.name)}</strong> (${escapeHtml(r.ticker)})</td>${cols
          .map((c) => `<td style="border:1px solid #d1d5db; padding:4px;">${escapeHtml(r.metrics?.[c] ?? "N/A")}</td>`)
          .join("")}</tr>`
    )
    .join("");

  const html = `
    <div style="font-family: Arial, sans-serif; color:#111827; padding:10px;">
      <h2 style="color:#4c1d95; margin:0 0 4px;">QuantValue Custom Query Screen Results</h2>
      <div style="font-size:11px; margin-bottom:8px;">Universe: ${escapeHtml(lastScreenerData.universe_label)} | Matches: ${lastScreenerData.matched_count}</div>
      <table style="width:100%; border-collapse:collapse; font-size:9px;">
        <thead>${headerHtml}</thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>`;
  exportHtmlToPdf(html, "QuantValue_Screener_Results.pdf");
});

// ============================================================================
// 15. BROWSER HISTORY POPSTATE & APPLICATION INITIALIZATION
// ============================================================================

window.addEventListener("popstate", () => {
  const params = new URLSearchParams(window.location.search);
  const savedTicker = params.get("ticker");
  const savedCompare = params.get("compare");
  const savedView = params.get("view");
  if (savedCompare) {
    loadComparison(savedCompare.split(","), false);
  } else if (savedTicker) {
    loadStock(savedTicker, false);
  } else if (savedView === "watchlist") {
    showView("watchlist", false);
  } else if (savedView === "compare") {
    showView("compare", false);
  } else if (savedView === "screener") {
    showView("screener", false);
  } else {
    showView("home", false);
  }
});

applyTheme(localStorage.getItem("qv_theme") || "purple");
renderHomeWatchlistPreview();
updateShowAllRatiosCount();

const initialParams = new URLSearchParams(window.location.search);
const initialTicker = initialParams.get("ticker");
const initialCompare = initialParams.get("compare");
const initialView = initialParams.get("view");

if (initialCompare) {
  loadComparison(initialCompare.split(","), false);
} else if (initialTicker) {
  loadStock(initialTicker, false);
} else if (initialView === "watchlist") {
  showView("watchlist", false);
} else if (initialView === "compare") {
  showView("compare", false);
} else if (initialView === "screener") {
  showView("screener", false);
} else {
  showView("home", false);
}

// ============================================================================
// 16. SERVICE WORKER REGISTRATION & LIVE OFFLINE DETECTION
// ============================================================================

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

window.addEventListener("offline", () => {
  window.location.href = "/offline.html";
});