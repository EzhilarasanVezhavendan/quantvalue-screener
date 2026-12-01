/* ============================================================================
   QuantValue — Frontend SPA Controller (frontend/app.js)
   Features:
   - Defensive null/NaN currency & number formatters (prevents "₹null" in prod)
   - SPA URL persistence (?ticker=...) with F5 reload & Back/Forward support
   - Interactive Chart.js with vertical crosshair, drag-to-measure CAGR & timeframes
   - Graham / Buffett / Lynch Guru Scorecards + 78+ Ratios + Bear/Base/Bull Forecaster
   - 3-Color Valuation Watchlist (Green/Yellow/Red) & 3 Themes in localStorage
   - 78-Ratio Encyclopedia Modal & Service Worker Offline Registration
   ============================================================================ */

"use strict";

// ----------------------------------------------------------------------------
// 1. Global State & Defensive Formatters
// ----------------------------------------------------------------------------
const APP_STATE = {
  currentData: null,
  ticker: "ITC.NS",
  timeframe: "MAX",
  showMedian: true,
  chartInstance: null,
  dragStartIdx: null,
  dragCurrentIdx: null,
  isDragging: false,
};

const STORAGE_KEYS = {
  WATCHLIST: "quantvalue_watchlist_v1",
  THEME: "quantvalue_theme_v1",
};

function isFiniteNumber(val) {
  if (val === null || val === undefined || val === "" || typeof val === "boolean") {
    return false;
  }
  const num = Number(val);
  return Number.isFinite(num);
}

function formatPriceSafe(value, currencySymbol = "₹") {
  if (!isFiniteNumber(value)) return "N/A";
  const num = Number(value);
  const locale = currencySymbol === "₹" ? "en-IN" : "en-US";
  return `${currencySymbol}${num.toLocaleString(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function formatNumberSafe(value, suffix = "", decimals = 2) {
  if (!isFiniteNumber(value)) return "N/A";
  return `${Number(value).toFixed(decimals)}${suffix}`;
}

function formatCapSafe(value, currencySymbol = "₹") {
  if (!isFiniteNumber(value)) return "N/A";
  const num = Number(value);
  if (currencySymbol === "₹") {
    return `₹${num.toLocaleString("en-IN", { maximumFractionDigits: 0 })} Cr`;
  }
  if (num >= 1e6) return `$${(num / 1e6).toFixed(2)}T`;
  if (num >= 1e3) return `$${(num / 1e3).toFixed(2)}B`;
  return `$${num.toFixed(2)}M`;
}

function resolveCurrencySymbol(data) {
  if (data && data.currency_symbol) return data.currency_symbol;
  const t = (data && data.ticker ? data.ticker : APP_STATE.ticker || "").toUpperCase();
  return t.endsWith(".NS") || t.endsWith(".BO") ? "₹" : "$";
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

// ----------------------------------------------------------------------------
// 2. Theme & Watchlist Persistence (localStorage)
// ----------------------------------------------------------------------------
function applyTheme(themeName) {
  const validThemes = ["obsidian", "midnight", "light"];
  const chosen = validThemes.includes(themeName) ? themeName : "obsidian";
  document.documentElement.setAttribute("data-theme", chosen);
  localStorage.setItem(STORAGE_KEYS.THEME, chosen);

  document.querySelectorAll("[data-theme-btn]").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-theme-btn") === chosen);
  });
}

function getWatchlist() {
  try {
    const raw = localStorage.getItem(STORAGE_KEYS.WATCHLIST);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveWatchlist(list) {
  try {
    localStorage.setItem(STORAGE_KEYS.WATCHLIST, JSON.stringify(list));
  } catch (err) {
    console.warn("Unable to persist watchlist:", err);
  }
}

function upsertWatchlistItem(ticker, name, price, tagColor = "green") {
  const cleanTicker = ticker.trim().toUpperCase();
  const list = getWatchlist();
  const idx = list.findIndex((item) => item.ticker === cleanTicker);
  const entry = {
    ticker: cleanTicker,
    name: name || cleanTicker,
    price: isFiniteNumber(price) ? Number(price) : null,
    tag: tagColor, // "green" (Undervalued), "yellow" (Fair/Watch), "red" (Overvalued)
    updatedAt: new Date().toISOString(),
  };

  if (idx >= 0) {
    list[idx] = entry;
  } else {
    list.unshift(entry);
  }
  saveWatchlist(list);
  renderWatchlist();
  updateWatchlistButtonState();
}

function removeWatchlistItem(ticker) {
  const cleanTicker = ticker.trim().toUpperCase();
  const list = getWatchlist().filter((item) => item.ticker !== cleanTicker);
  saveWatchlist(list);
  renderWatchlist();
  updateWatchlistButtonState();
}

function updateWatchlistButtonState() {
  const btn = document.getElementById("watchlistToggleBtn");
  if (!btn || !APP_STATE.currentData) return;
  const currentTicker = (APP_STATE.currentData.ticker || APP_STATE.ticker).toUpperCase();
  const existing = getWatchlist().find((item) => item.ticker === currentTicker);

  if (existing) {
    btn.textContent = `★ Watchlisted (${existing.tag.toUpperCase()})`;
    btn.classList.add("active");
  } else {
    btn.textContent = "+ Add to Watchlist";
    btn.classList.remove("active");
  }
}

function renderWatchlist() {
  const container = document.getElementById("watchlistContainer");
  if (!container) return;
  const list = getWatchlist();

  if (!list.length) {
    container.innerHTML = `<div class="text-muted small">No stocks in watchlist yet.</div>`;
    return;
  }

  const badgeColors = {
    green: "#22c55e",
    yellow: "#eab308",
    red: "#ef4444",
  };

  container.innerHTML = list
    .map((item) => {
      const sym = item.ticker.endsWith(".NS") || item.ticker.endsWith(".BO") ? "₹" : "$";
      const dotColor = badgeColors[item.tag] || badgeColors.green;
      return `
        <div class="watchlist-pill d-inline-flex align-items-center gap-2 px-2 py-1 rounded border me-2 mb-2" style="cursor:pointer;" data-wl-ticker="${escapeHtml(item.ticker)}">
          <span style="width:9px;height:9px;border-radius:50%;background:${dotColor};display:inline-block;"></span>
          <strong>${escapeHtml(item.ticker)}</strong>
          <span class="small opacity-75">${formatPriceSafe(item.price, sym)}</span>
          <select class="form-select form-select-sm py-0 px-1 wl-tag-select" style="width:auto;font-size:0.72rem;" data-wl-tag="${escapeHtml(item.ticker)}" title="Valuation Tag">
            <option value="green" ${item.tag === "green" ? "selected" : ""}>Green</option>
            <option value="yellow" ${item.tag === "yellow" ? "selected" : ""}>Yellow</option>
            <option value="red" ${item.tag === "red" ? "selected" : ""}>Red</option>
          </select>
          <button type="button" class="btn-close btn-close-white btn-sm" style="font-size:0.6rem;" data-wl-remove="${escapeHtml(item.ticker)}" aria-label="Remove"></button>
        </div>
      `;
    })
    .join("");
}

// ----------------------------------------------------------------------------
// 3. SPA Routing & Backend API Fetch
// ----------------------------------------------------------------------------
function syncUrlTicker(ticker, push = true) {
  const url = new URL(window.location.href);
  url.searchParams.set("ticker", ticker.toUpperCase());
  if (push) {
    window.history.pushState({ ticker: ticker.toUpperCase() }, "", url.toString());
  } else {
    window.history.replaceState({ ticker: ticker.toUpperCase() }, "", url.toString());
  }
}

function getInitialTickerFromUrl() {
  const params = new URLSearchParams(window.location.search);
  const t = params.get("ticker");
  return t && t.trim() ? t.trim().toUpperCase() : "ITC.NS";
}

function setLoadingState(isLoading, message = "Fetching fundamentals & price history...") {
  const loader = document.getElementById("loadingOverlay");
  const statusEl = document.getElementById("loadingText");
  if (statusEl) statusEl.textContent = message;
  if (loader) loader.classList.toggle("d-none", !isLoading);
}

function showErrorBanner(msg) {
  const banner = document.getElementById("errorBanner");
  if (!banner) return;
  if (!msg) {
    banner.classList.add("d-none");
    banner.textContent = "";
    return;
  }
  banner.textContent = msg;
  banner.classList.remove("d-none");
}

async function analyzeStock(rawTicker, pushHistory = true) {
  const ticker = (rawTicker || "").trim().toUpperCase();
  if (!ticker) return;

  APP_STATE.ticker = ticker;
  const searchInput = document.getElementById("tickerInput");
  if (searchInput) searchInput.value = ticker;

  if (pushHistory) {
    syncUrlTicker(ticker, true);
  }

  const grahamMult = Number(document.getElementById("grahamMultInput")?.value || 22.5);
  const horizon = Number(document.getElementById("forecastHorizonInput")?.value || 10);
  const bondYield = Number(document.getElementById("bondYieldInput")?.value || 7.0);

  showErrorBanner(null);
  setLoadingState(true, `Analyzing ${ticker}...`);

  try {
    const query = new URLSearchParams({
      graham_mult: String(grahamMult),
      horizon: String(horizon),
      bond_yield: String(bondYield),
    });

    const response = await fetch(`/api/analyze/${encodeURIComponent(ticker)}?${query.toString()}`);
    if (!response.ok) {
      let detail = `Server returned HTTP ${response.status}`;
      try {
        const errJson = await response.json();
        if (errJson.detail) detail = errJson.detail;
      } catch {
        // ignore non-JSON error body
      }
      throw new Error(detail);
    }

    const data = await response.json();
    APP_STATE.currentData = data;
    renderDashboard(data);
  } catch (err) {
    console.error("Analysis failed:", err);
    showErrorBanner(`Unable to load data for ${ticker}: ${err.message}`);
  } finally {
    setLoadingState(false);
  }
}

// ----------------------------------------------------------------------------
// 4. Dashboard Rendering (Header, Gurus, Ratios, Forecaster, Statements)
// ----------------------------------------------------------------------------
function renderDashboard(data) {
  if (!data) return;
  const sym = resolveCurrencySymbol(data);

  // Header Identity & Safe Price Rendering (Never prints "₹null")
  const nameEl = document.getElementById("companyName");
  if (nameEl) nameEl.textContent = data.company_name || data.ticker || APP_STATE.ticker;

  const tickerBadge = document.getElementById("companyTickerBadge");
  if (tickerBadge) tickerBadge.textContent = data.ticker || APP_STATE.ticker;

  const sectorEl = document.getElementById("companySector");
  if (sectorEl) {
    const sec = data.sector || "N/A";
    const ind = data.industry || "N/A";
    sectorEl.textContent = `${sec} • ${ind}`;
  }

  const lynchBadge = document.getElementById("lynchCategoryBadge");
  if (lynchBadge) {
    const category = data.gurus?.lynch?.category || data.lynch_category || "Unclassified";
    lynchBadge.textContent = `Lynch Type: ${category}`;
  }

  const valuationBadge = document.getElementById("valuationStatusBadge");
  if (valuationBadge) {
    const statusText = data.valuation_summary || data.verdict || "DATA LOADED";
    valuationBadge.textContent = statusText;
  }

  const priceEl = document.getElementById("stockPrice");
  if (priceEl) {
    priceEl.textContent = formatPriceSafe(data.current_price, sym);
  }

  const rangeEl = document.getElementById("stockRange");
  if (rangeEl) {
    const highTxt = formatPriceSafe(data.high_52w, sym);
    const lowTxt = formatPriceSafe(data.low_52w, sym);
    rangeEl.textContent = `52W High: ${highTxt} | 52W Low: ${lowTxt}`;
  }

  // Update watchlist price if ticker is already saved
  const wl = getWatchlist();
  const wlIdx = wl.findIndex((w) => w.ticker === (data.ticker || "").toUpperCase());
  if (wlIdx >= 0 && isFiniteNumber(data.current_price)) {
    wl[wlIdx].price = Number(data.current_price);
    saveWatchlist(wl);
    renderWatchlist();
  }
  updateWatchlistButtonState();

  // Render Sub-sections
  renderKeyHighlights(data, sym);
  renderGuruCards(data, sym);
  renderRatiosGrid(data, sym);
  renderForecastSection(data, sym);
  renderPriceChart(data, sym);
  renderFinancialStatements(data);
}

function renderKeyHighlights(data, sym) {
  const container = document.getElementById("topMetricsGrid");
  if (!container) return;

  const r = data.ratios || {};
  const cards = [
    { label: "Market Cap", value: formatCapSafe(data.market_cap ?? r.market_cap, sym) },
    { label: "Stock P/E", value: formatNumberSafe(data.pe_ratio ?? r.pe_ratio, "x") },
    { label: "Book Value", value: formatPriceSafe(data.book_value ?? r.book_value, sym) },
    { label: "Dividend Yield", value: formatNumberSafe(data.dividend_yield ?? r.dividend_yield, "%") },
    { label: "ROCE", value: formatNumberSafe(data.roce ?? r.roce, "%") },
    { label: "ROE", value: formatNumberSafe(data.roe ?? r.roe, "%") },
    { label: "Piotroski F-Score", value: isFiniteNumber(r.piotroski_score) ? `${r.piotroski_score} / 9` : "N/A" },
    { label: "Altman Z-Score", value: formatNumberSafe(r.altman_z_score, "") },
  ];

  container.innerHTML = cards
    .map(
      (c) => `
      <div class="col-6 col-md-3 mb-2">
        <div class="metric-box p-2 rounded border h-100">
          <div class="small opacity-75">${escapeHtml(c.label)}</div>
          <div class="fw-bold fs-6">${escapeHtml(c.value)}</div>
        </div>
      </div>
    `
    )
    .join("");
}

function renderGuruCards(data, sym) {
  const container = document.getElementById("guruCardsContainer");
  if (!container) return;

  const gurus = data.gurus || {};
  const blocks = [
    {
      title: "Benjamin Graham",
      subtitle: "Defensive Intrinsic Value",
      info: gurus.graham || {},
      fairValue: gurus.graham?.graham_number ?? gurus.graham?.intrinsic_value,
    },
    {
      title: "Warren Buffett",
      subtitle: "Quality Moat & Owner Earnings",
      info: gurus.buffett || {},
      fairValue: gurus.buffett?.intrinsic_value,
    },
    {
      title: "Peter Lynch",
      subtitle: "GARP & PEG Valuation",
      info: gurus.lynch || {},
      fairValue: gurus.lynch?.fair_value,
    },
  ];

  container.innerHTML = blocks
    .map((g) => {
      const score = isFiniteNumber(g.info.score) ? `${g.info.score}/${g.info.max_score || 10}` : "N/A";
      const verdict = g.info.verdict || "Evaluated";
      const checks = Array.isArray(g.info.checks) ? g.info.checks : [];
      return `
        <div class="col-md-4 mb-3">
          <div class="card guru-card h-100 p-3">
            <div class="d-flex justify-content-between align-items-start mb-2">
              <div>
                <h6 class="mb-0 fw-bold">${escapeHtml(g.title)}</h6>
                <small class="opacity-75">${escapeHtml(g.subtitle)}</small>
              </div>
              <span class="badge bg-primary">${escapeHtml(score)}</span>
            </div>
            <div class="mb-2">
              <span class="small opacity-75">Est. Fair Value:</span>
              <strong>${formatPriceSafe(g.fairValue, sym)}</strong>
            </div>
            <div class="small mb-2"><strong>Verdict:</strong> ${escapeHtml(verdict)}</div>
            <ul class="list-unstyled small mb-0">
              ${checks
                .slice(0, 5)
                .map(
                  (chk) => `
                  <li class="mb-1">
                    ${chk.passed ? "✅" : "⚠️"} ${escapeHtml(chk.label || chk.name || "")}
                  </li>
                `
                )
                .join("")}
            </ul>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderRatiosGrid(data, sym) {
  const container = document.getElementById("allRatiosContainer");
  if (!container) return;

  const ratios = data.ratios || {};
  const entries = Object.entries(ratios).filter(([, v]) => typeof v !== "object");

  if (!entries.length) {
    container.innerHTML = `<div class="text-muted small">No fundamental ratio entries available.</div>`;
    return;
  }

  container.innerHTML = entries
    .map(([key, val]) => {
      const label = key
        .replace(/_/g, " ")
        .replace(/\b\w/g, (ch) => ch.toUpperCase());
      let displayVal = "N/A";
      if (isFiniteNumber(val)) {
        if (key.includes("price") || key.includes("ncav") || key.includes("graham_number")) {
          displayVal = formatPriceSafe(val, sym);
        } else if (
          key.includes("pct") ||
          key.includes("margin") ||
          key.includes("roe") ||
          key.includes("roce") ||
          key.includes("roic") ||
          key.includes("yield") ||
          key.includes("cagr") ||
          key.includes("growth")
        ) {
          displayVal = formatNumberSafe(val, "%");
        } else {
          displayVal = formatNumberSafe(val, "");
        }
      } else if (typeof val === "string" && val.trim()) {
        displayVal = val;
      }

      return `
        <div class="col-6 col-md-4 col-lg-3 mb-2 ratio-item-card" data-ratio-name="${escapeHtml(label.toLowerCase())}">
          <div class="p-2 rounded border h-100 d-flex flex-column justify-content-between">
            <div class="small opacity-75">${escapeHtml(label)}</div>
            <div class="fw-semibold">${escapeHtml(displayVal)}</div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderForecastSection(data, sym) {
  const container = document.getElementById("forecastContainer");
  if (!container) return;

  const fc = data.forecast || {};
  const scenarios = [
    { key: "bear", title: "Bear Case", badge: "danger" },
    { key: "base", title: "Base Case", badge: "warning" },
    { key: "bull", title: "Bull Case", badge: "success" },
  ];

  container.innerHTML = scenarios
    .map((sc) => {
      const item = fc[sc.key] || {};
      return `
        <div class="col-md-4 mb-2">
          <div class="p-3 rounded border h-100">
            <div class="d-flex justify-content-between align-items-center mb-1">
              <strong>${sc.title}</strong>
              <span class="badge bg-${sc.badge}">${formatNumberSafe(item.cagr, "% CAGR")}</span>
            </div>
            <div class="fs-5 fw-bold">${formatPriceSafe(item.target_price, sym)}</div>
            <div class="small opacity-75">Projected EPS: ${formatPriceSafe(item.projected_eps, sym)} | Exit P/E: ${formatNumberSafe(item.exit_pe, "x")}</div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderFinancialStatements(data) {
  const container = document.getElementById("statementsContainer");
  if (!container) return;

  const stmts = data.statements || {};
  const pnl = stmts.pnl || {};
  const rows = Object.entries(pnl);

  if (!rows.length) {
    container.innerHTML = `<div class="text-muted small">Historical P&L statement rows unavailable for this ticker.</div>`;
    return;
  }

  const allCols = Object.keys(rows[0][1] || {});
  const recentCols = allCols.slice(-8);

  const headerHtml = recentCols.map((c) => `<th class="text-end">${escapeHtml(c)}</th>`).join("");
  const bodyHtml = rows
    .slice(0, 12)
    .map(([rowName, series]) => {
      const cells = recentCols
        .map((c) => `<td class="text-end">${isFiniteNumber(series[c]) ? Number(series[c]).toLocaleString("en-IN") : "-"}</td>`)
        .join("");
      return `<tr><td class="fw-medium">${escapeHtml(rowName)}</td>${cells}</tr>`;
    })
    .join("");

  container.innerHTML = `
    <div class="table-responsive">
      <table class="table table-sm table-hover align-middle mb-0">
        <thead><tr><th>Profit & Loss</th>${headerHtml}</tr></thead>
        <tbody>${bodyHtml}</tbody>
      </table>
    </div>
  `;
}

// ----------------------------------------------------------------------------
// 5. Interactive Chart.js (Crosshair + Drag-to-Measure CAGR + Timeframes)
// ----------------------------------------------------------------------------
function sliceSeriesByTimeframe(dates, closes, timeframe) {
  if (!Array.isArray(dates) || !Array.isArray(closes) || !dates.length) {
    return { dates: [], closes: [] };
  }
  const tradingDaysMap = {
    "1M": 22,
    "6M": 126,
    "1Y": 252,
    "3Y": 756,
    "5Y": 1260,
    "10Y": 2520,
    MAX: dates.length,
  };
  const count = tradingDaysMap[timeframe] || dates.length;
  return {
    dates: dates.slice(-count),
    closes: closes.slice(-count),
  };
}

function computeMedian(arr) {
  const nums = arr.filter(isFiniteNumber).map(Number).sort((a, b) => a - b);
  if (!nums.length) return null;
  const mid = Math.floor(nums.length / 2);
  return nums.length % 2 === 0 ? (nums[mid - 1] + nums[mid]) / 2 : nums[mid];
}

const crosshairAndDragPlugin = {
  id: "crosshairAndDragPlugin",
  afterDatasetsDraw(chart) {
    const { ctx, chartArea } = chart;
    if (!chartArea) return;

    // Draw vertical hover crosshair
    const active = chart.getActiveElements();
    if (active && active.length > 0) {
      const x = active[0].element.x;
      ctx.save();
      ctx.beginPath();
      ctx.setLineDash([4, 4]);
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(192, 132, 252, 0.75)";
      ctx.moveTo(x, chartArea.top);
      ctx.lineTo(x, chartArea.bottom);
      ctx.stroke();
      ctx.restore();
    }

    // Draw click-and-drag CAGR selection window
    if (
      APP_STATE.isDragging &&
      APP_STATE.dragStartIdx !== null &&
      APP_STATE.dragCurrentIdx !== null &&
      APP_STATE.dragStartIdx !== APP_STATE.dragCurrentIdx
    ) {
      const meta = chart.getDatasetMeta(0);
      const p1 = meta.data[APP_STATE.dragStartIdx];
      const p2 = meta.data[APP_STATE.dragCurrentIdx];
      if (p1 && p2) {
        const leftX = Math.min(p1.x, p2.x);
        const width = Math.abs(p2.x - p1.x);
        ctx.save();
        ctx.fillStyle = "rgba(168, 85, 247, 0.18)";
        ctx.fillRect(leftX, chartArea.top, width, chartArea.bottom - chartArea.top);
        ctx.restore();
      }
    }
  },
};

function updateDragMeasurementBanner(dates, closes, startIdx, endIdx, sym) {
  const infoEl = document.getElementById("chartDragSummary");
  if (!infoEl) return;

  const i1 = Math.min(startIdx, endIdx);
  const i2 = Math.max(startIdx, endIdx);
  if (i1 === i2 || !isFiniteNumber(closes[i1]) || !isFiniteNumber(closes[i2])) {
    infoEl.textContent = "Tip: Click and drag across the chart to measure return & CAGR between any two dates.";
    return;
  }

  const p1 = Number(closes[i1]);
  const p2 = Number(closes[i2]);
  const absPct = ((p2 - p1) / p1) * 100;

  const d1 = new Date(dates[i1]);
  const d2 = new Date(dates[i2]);
  const years = Math.max((d2 - d1) / (1000 * 60 * 60 * 24 * 365.25), 1 / 365.25);
  const cagr = (Math.pow(p2 / p1, 1 / years) - 1) * 100;

  infoEl.textContent = `${dates[i1]} (${formatPriceSafe(p1, sym)}) → ${dates[i2]} (${formatPriceSafe(p2, sym)}) | Return: ${absPct >= 0 ? "+" : ""}${absPct.toFixed(2)}% | CAGR: ${cagr >= 0 ? "+" : ""}${cagr.toFixed(2)}%`;
}

function renderPriceChart(data, sym) {
  const canvas = document.getElementById("priceChartCanvas");
  if (!canvas || typeof Chart === "undefined") return;

  const rawDates = data.price_history?.dates || [];
  const rawCloses = data.price_history?.closes || [];
  const sliced = sliceSeriesByTimeframe(rawDates, rawCloses, APP_STATE.timeframe);

  if (APP_STATE.chartInstance) {
    APP_STATE.chartInstance.destroy();
    APP_STATE.chartInstance = null;
  }

  if (!sliced.dates.length) return;

  const medianVal = computeMedian(sliced.closes);
  const datasets = [
    {
      label: `${data.ticker || APP_STATE.ticker} Price (${sym})`,
      data: sliced.closes,
      borderColor: "#a855f7",
      backgroundColor: "rgba(168, 85, 247, 0.12)",
      borderWidth: 2,
      pointRadius: sliced.closes.length === 1 ? 5 : 0,
      pointHoverRadius: 4,
      fill: true,
      tension: 0.15,
    },
  ];

  if (APP_STATE.showMedian && isFiniteNumber(medianVal)) {
    datasets.push({
      label: `Median (${formatPriceSafe(medianVal, sym)})`,
      data: sliced.dates.map(() => medianVal),
      borderColor: "#fbbf24",
      borderDash: [6, 6],
      borderWidth: 1.5,
      pointRadius: 0,
      fill: false,
    });
  }

  APP_STATE.chartInstance = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      labels: sliced.dates,
      datasets,
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: true },
        tooltip: {
          callbacks: {
            label(ctx) {
              return `${ctx.dataset.label}: ${formatPriceSafe(ctx.parsed.y, sym)}`;
            },
          },
        },
      },
      scales: {
        x: { ticks: { maxTicksLimit: 8 } },
        y: {
          ticks: {
            callback(val) {
              return formatPriceSafe(val, sym);
            },
          },
        },
      },
    },
    plugins: [crosshairAndDragPlugin],
  });

  // Attach click-and-drag listeners once per canvas
  canvas.onmousedown = (evt) => {
    if (!APP_STATE.chartInstance) return;
    const pts = APP_STATE.chartInstance.getElementsAtEventForMode(evt, "index", { intersect: false }, false);
    if (pts.length) {
      APP_STATE.isDragging = true;
      APP_STATE.dragStartIdx = pts[0].index;
      APP_STATE.dragCurrentIdx = pts[0].index;
    }
  };

  canvas.onmousemove = (evt) => {
    if (!APP_STATE.isDragging || !APP_STATE.chartInstance) return;
    const pts = APP_STATE.chartInstance.getElementsAtEventForMode(evt, "index", { intersect: false }, false);
    if (pts.length) {
      APP_STATE.dragCurrentIdx = pts[0].index;
      updateDragMeasurementBanner(sliced.dates, sliced.closes, APP_STATE.dragStartIdx, APP_STATE.dragCurrentIdx, sym);
      APP_STATE.chartInstance.draw();
    }
  };

  window.onmouseup = () => {
    if (APP_STATE.isDragging) {
      APP_STATE.isDragging = false;
      if (APP_STATE.chartInstance) APP_STATE.chartInstance.draw();
    }
  };
}

// ----------------------------------------------------------------------------
// 6. Ratio Encyclopedia Modal & Event Wiring
// ----------------------------------------------------------------------------
function renderRatioEncyclopedia(filterQuery = "") {
  const listEl = document.getElementById("ratioGuideList");
  if (!listEl) return;

  const catalog = Array.isArray(window.RATIOS_GUIDE) ? window.RATIOS_GUIDE : [];
  const q = filterQuery.trim().toLowerCase();
  const filtered = q
    ? catalog.filter(
        (item) =>
          (item.name && item.name.toLowerCase().includes(q)) ||
          (item.category && item.category.toLowerCase().includes(q)) ||
          (item.formula && item.formula.toLowerCase().includes(q))
      )
    : catalog;

  if (!filtered.length) {
    listEl.innerHTML = `<div class="text-muted small">No matching ratios found.</div>`;
    return;
  }

  listEl.innerHTML = filtered
    .map(
      (item) => `
      <div class="p-2 mb-2 rounded border">
        <div class="d-flex justify-content-between">
          <strong>${escapeHtml(item.name)}</strong>
          <span class="badge bg-secondary">${escapeHtml(item.category || "Metric")}</span>
        </div>
        <div class="small text-info my-1"><code>${escapeHtml(item.formula || "")}</code></div>
        <div class="small opacity-85">${escapeHtml(item.meaning || item.description || "")}</div>
      </div>
    `
    )
    .join("");
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch((err) => {
      console.warn("Service worker registration skipped:", err);
    });
  }
}

document.addEventListener("DOMContentLoaded", () => {
  // Initialize Theme & Watchlist
  applyTheme(localStorage.getItem(STORAGE_KEYS.THEME) || "obsidian");
  renderWatchlist();
  renderRatioEncyclopedia("");
  registerServiceWorker();

  // Search form submit
  const searchForm = document.getElementById("searchForm");
  if (searchForm) {
    searchForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const input = document.getElementById("tickerInput");
      if (input && input.value.trim()) {
        analyzeStock(input.value.trim(), true);
      }
    });
  }

  // Quick preset ticker pills
  document.querySelectorAll("[data-preset-ticker]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const t = btn.getAttribute("data-preset-ticker");
      if (t) analyzeStock(t, true);
    });
  });

  // Recalculate button (Graham mult / Forecast horizon / Bond yield)
  const recalcBtn = document.getElementById("recalcParamsBtn");
  if (recalcBtn) {
    recalcBtn.addEventListener("click", () => {
      analyzeStock(APP_STATE.ticker, false);
    });
  }

  // Timeframe buttons
  document.querySelectorAll("[data-timeframe]").forEach((btn) => {
    btn.addEventListener("click", () => {
      APP_STATE.timeframe = btn.getAttribute("data-timeframe") || "MAX";
      document.querySelectorAll("[data-timeframe]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      if (APP_STATE.currentData) {
        renderPriceChart(APP_STATE.currentData, resolveCurrencySymbol(APP_STATE.currentData));
      }
    });
  });

  // Median line toggle
  const medianToggle = document.getElementById("toggleMedianBtn");
  if (medianToggle) {
    medianToggle.addEventListener("click", () => {
      APP_STATE.showMedian = !APP_STATE.showMedian;
      medianToggle.classList.toggle("active", APP_STATE.showMedian);
      if (APP_STATE.currentData) {
        renderPriceChart(APP_STATE.currentData, resolveCurrencySymbol(APP_STATE.currentData));
      }
    });
  }

  // Watchlist toggle button
  const wlBtn = document.getElementById("watchlistToggleBtn");
  if (wlBtn) {
    wlBtn.addEventListener("click", () => {
      if (!APP_STATE.currentData) return;
      const t = (APP_STATE.currentData.ticker || APP_STATE.ticker).toUpperCase();
      const exists = getWatchlist().some((w) => w.ticker === t);
      if (exists) {
        removeWatchlistItem(t);
      } else {
        upsertWatchlistItem(
          t,
          APP_STATE.currentData.company_name,
          APP_STATE.currentData.current_price,
          "green"
        );
      }
    });
  }

  // Watchlist delegated click / tag change
  const wlContainer = document.getElementById("watchlistContainer");
  if (wlContainer) {
    wlContainer.addEventListener("click", (e) => {
      const removeBtn = e.target.closest("[data-wl-remove]");
      if (removeBtn) {
        e.stopPropagation();
        removeWatchlistItem(removeBtn.getAttribute("data-wl-remove"));
        return;
      }
      if (e.target.closest(".wl-tag-select")) return;
      const pill = e.target.closest("[data-wl-ticker]");
      if (pill) {
        analyzeStock(pill.getAttribute("data-wl-ticker"), true);
      }
    });

    wlContainer.addEventListener("change", (e) => {
      const sel = e.target.closest("[data-wl-tag]");
      if (!sel) return;
      const t = sel.getAttribute("data-wl-tag");
      const item = getWatchlist().find((w) => w.ticker === t);
      if (item) {
        upsertWatchlistItem(item.ticker, item.name, item.price, sel.value);
      }
    });
  }

  // Theme switcher buttons
  document.querySelectorAll("[data-theme-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyTheme(btn.getAttribute("data-theme-btn"));
    });
  });

  // Ratio filter & Encyclopedia search
  const ratioSearchInput = document.getElementById("ratioSearchInput");
  if (ratioSearchInput) {
    ratioSearchInput.addEventListener("input", (e) => {
      const q = e.target.value.trim().toLowerCase();
      document.querySelectorAll(".ratio-item-card").forEach((card) => {
        const name = card.getAttribute("data-ratio-name") || "";
        card.classList.toggle("d-none", q && !name.includes(q));
      });
    });
  }

  const guideSearchInput = document.getElementById("ratioGuideSearch");
  if (guideSearchInput) {
    guideSearchInput.addEventListener("input", (e) => {
      renderRatioEncyclopedia(e.target.value);
    });
  }

  // Browser Back / Forward navigation
  window.addEventListener("popstate", (event) => {
    const t = event.state?.ticker || getInitialTickerFromUrl();
    analyzeStock(t, false);
  });

  // Initial load from URL (?ticker=...) or default ITC.NS
  const initialTicker = getInitialTickerFromUrl();
  syncUrlTicker(initialTicker, false);
  analyzeStock(initialTicker, false);
});