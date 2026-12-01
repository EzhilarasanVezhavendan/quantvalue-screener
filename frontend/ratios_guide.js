/**
 * Structured 78-Ratio Reference Guide (Formula, Purpose, Benchmark & Worked Example)
 * Used by the interactive Ratio Info Modal inside QuantValue.
 */
const RATIOS_GUIDE = {
  "1. Market Capitalization": {
    formula: "Current Share Price × Total Outstanding Shares",
    purpose: "Measures total equity market value and classifies company size (Large, Mid, or Small Cap).",
    benchmark: "Large Cap: > ₹20,000 Cr ($10B+) | Mid Cap: ₹5,000–20,000 Cr | Small Cap: < ₹5,000 Cr",
    example: "If a company has 10 Cr shares trading at ₹500 each, Market Cap = ₹5,000 Cr."
  },
  "4. Price-to-Earnings (P/E)": {
    formula: "Current Market Price (CMP) ÷ Earnings Per Share (EPS)",
    purpose: "Shows how many years of current earnings you are paying for one share.",
    benchmark: "Value: < 15x | Fair: 15x–25x | Growth/Expensive: > 25x (compare against sector median)",
    example: "Stock at ₹300 with EPS of ₹20 has a P/E of 15.0x."
  },
  "5. Price-to-Book (P/B)": {
    formula: "CMP ÷ Book Value Per Share (Net Worth ÷ Shares)",
    purpose: "Compares market price against net accounting asset value; essential for banks and NBFCs.",
    benchmark: "Graham defensive threshold: ≤ 1.5x (or P/E × P/B ≤ 22.5)",
    example: "Share price ₹180 and BVPS ₹120 gives P/B = 1.50x."
  },
  "7. PEG Ratio": {
    formula: "P/E Ratio ÷ 5-Year Annual EPS Growth Rate (%)",
    purpose: "Peter Lynch's core metric to check whether a stock's P/E is justified by its earnings growth.",
    benchmark: "< 1.0 = Undervalued GARP | 1.0 = Fairly Priced | > 2.0 = Expensive",
    example: "P/E of 18x with 20% annual EPS growth gives PEG = 0.90 (attractive)."
  },
  "9. EV / EBITDA": {
    formula: "(Market Cap + Total Debt − Cash) ÷ Operating Profit before Depreciation",
    purpose: "Capital-structure-neutral valuation multiple used to compare companies with different debt loads.",
    benchmark: "< 10x = Attractive | > 18x = Rich valuation",
    example: "EV of ₹1,200 Cr and EBITDA of ₹150 Cr yields EV/EBITDA = 8.0x."
  },
  "16. Intrinsic Value (Graham Formula)": {
    formula: "[EPS × (8.5 + 2g) × 4.4] ÷ AAA Corporate Bond Yield (%)",
    purpose: "Estimates fair intrinsic share value based on normalized earnings power and expected growth (g).",
    benchmark: "Buy when CMP offers a 25%–35% Margin of Safety below Intrinsic Value.",
    example: "EPS ₹25, growth 10%, yield 7%: [25 × (8.5 + 20) × 4.4] ÷ 7 = ₹447.86."
  },
  "17. Graham Number": {
    formula: "√(22.5 × EPS × Book Value Per Share)",
    purpose: "Benjamin Graham's defensive upper price ceiling combining earnings and asset backing.",
    benchmark: "CMP ≤ Graham Number signals defensive undervaluation.",
    example: "EPS ₹20 and BVPS ₹100 → √(22.5 × 20 × 100) = ₹212.13."
  },
  "19. Return on Equity - ROE (%)": {
    formula: "(Net Profit ÷ Shareholders' Equity) × 100",
    purpose: "Measures how efficiently management compounds shareholders' capital.",
    benchmark: "Consistent ROE > 15%–20% over 5+ years indicates a strong business franchise.",
    example: "Net Profit ₹180 Cr on Net Worth ₹900 Cr = 20.0% ROE."
  },
  "20. Return on Capital Employed - ROCE (%)": {
    formula: "(EBIT ÷ [Total Debt + Shareholders' Equity]) × 100",
    purpose: "Evaluates pre-tax operating return across all debt and equity capital deployed.",
    benchmark: "ROCE > 18% and comfortably above cost of borrowing (~9%–11%).",
    example: "EBIT ₹250 Cr on Capital Employed ₹1,000 Cr = 25.0% ROCE."
  },
  "21. Return on Invested Capital - ROIC (%)": {
    formula: "(NOPAT ÷ [Net Worth + Total Debt − Cash]) × 100",
    purpose: "Warren Buffett's primary moat test—measures true cash return on core operating assets.",
    benchmark: "Sustained ROIC > 15% signals a durable competitive advantage.",
    example: "NOPAT ₹160 Cr on Invested Capital ₹800 Cr = 20.0% ROIC."
  },
  "47. Debt-to-Equity Ratio": {
    formula: "Total Borrowings ÷ Shareholders' Net Worth",
    purpose: "Measures financial leverage and balance-sheet resilience during downturns.",
    benchmark: "< 0.5x = Conservative | 0.5x–1.0x = Moderate | > 1.5x = High Leverage (ex-Banks)",
    example: "Debt ₹200 Cr and Net Worth ₹800 Cr = 0.25x D/E."
  },
  "56. Altman Z-Score": {
    formula: "1.2(WC/TA) + 1.4(RE/TA) + 3.3(EBIT/TA) + 0.6(MCap/TL) + 1.0(Sales/TA)",
    purpose: "Forensic bankruptcy-risk model predicting corporate financial distress within 2 years.",
    benchmark: "> 2.99 = Safe Zone | 1.81–2.99 = Grey Zone | < 1.81 = Distress Risk",
    example: "A score of 4.2 indicates a fortress balance sheet with minimal insolvency risk."
  },
  "77. Piotroski F-Score (0-9)": {
    formula: "Sum of 9 binary accounting checks (Profitability, Leverage/Liquidity, Operating Efficiency)",
    purpose: "Separates genuine value turnarounds from cheap value traps.",
    benchmark: "8–9 = Very Strong Fundamentals | 5–7 = Average | 0–3 = Weak/Deteriorating",
    example: "Positive ROA, CFO > Net Profit, falling Debt/Assets, and rising OPM yield 8/9."
  },
  "78. G Factor / Mohanram Score (0-8)": {
    formula: "Sum of 8 growth-quality & earnings-stability checks",
    purpose: "Tests whether high-growth stocks are backed by real cash flows and low earnings volatility.",
    benchmark: "6–8 = High-Quality Compounder | < 4 = Speculative Growth",
    example: "High ROA, CFO > PAT, steady 5Y sales growth, and >12% OPM score 7/8."
  }
};

/**
 * Fallback generator so every single one of the 78 ratios displays a structured
 * explanation even if not explicitly listed in RATIOS_GUIDE above.
 */
function getRatioExplanation(label) {
  if (RATIOS_GUIDE[label]) return RATIOS_GUIDE[label];
  return {
    formula: "Computed directly from audited P&L, Balance Sheet, Cash Flow, and live market price.",
    purpose: `Evaluates ${label.replace(/^\d+\.\s*/, "")} to benchmark valuation, profitability, growth consistency, or balance-sheet safety.`,
    benchmark: "Compare against the company's 5-year historical median and sector peers.",
    example: "Click the '?' icon on any metric tile while analyzing a stock to inspect its live value alongside this benchmark."
  };
}