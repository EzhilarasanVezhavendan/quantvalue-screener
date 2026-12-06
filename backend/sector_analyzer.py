def _match_sector_profile(sector: str, industry: str) -> str:
    """Maps Screener/Yahoo sector & industry strings into a standardized sector playbook key."""
    text = f"{sector or ''} {industry or ''}".lower()

    if any(k in text for k in ["bank", "financial", "nbfc", "finance", "insurance", "microfinance", "broking"]):
        return "banking_finance"
    if any(k in text for k in ["software", "it ", "it-", "technology", "information technology", "consulting", "internet", "saas"]):
        return "it_software"
    if any(k in text for k in ["fmcg", "consumer defensive", "consumer staples", "beverage", "food", "household", "personal products", "tobacco"]):
        return "fmcg_consumer"
    if any(k in text for k in ["pharma", "healthcare", "hospital", "biotech", "drug", "medical", "diagnostic"]):
        return "pharma_healthcare"
    if any(k in text for k in ["auto", "vehicle", "tyre", "tire", "two wheeler", "three wheeler", "tractor"]):
        return "auto_ancillary"
    if any(k in text for k in ["metal", "steel", "mining", "oil", "gas", "energy", "chemical", "basic materials", "refiner", "petrochemical"]):
        return "commodities_energy"
    if any(k in text for k in ["industrial", "capital goods", "engineering", "cement", "power", "construction", "infrastructure", "logistics", "aerospace"]):
        return "industrials_infra"
    return "general"


def analyze_sector(bundle: dict, internals: dict, ratios: dict) -> dict:
    """
    Evaluates a stock using sector-specific financial rules and generates
    a beginner-friendly investor playbook displayed above the Multi-Guru Advisor.
    """
    sector = bundle.get("sector") or "N/A"
    industry = bundle.get("industry") or "N/A"
    cur = bundle.get("currency") or "₹"
    profile = _match_sector_profile(sector, industry)

    cmp = internals.get("cmp") or 0.0
    pb = internals.get("pb")
    pe = internals.get("pe")
    peg = internals.get("peg")
    roe = internals.get("roe")
    roce = internals.get("roce")
    opm = internals.get("opm")
    de = internals.get("de_ratio")
    int_cov = internals.get("int_cov")
    fcf_yield = internals.get("fcf_yield")
    fcf_to_pat = internals.get("fcf_to_pat")
    graham_num = internals.get("graham_number")
    eps_g5 = internals.get("eps_g5")
    sales_g5 = internals.get("sales_g5")
    ccc = internals.get("ccc")
    inv_days = internals.get("inv_days")

    prof_dict = ratios.get("profitability") or {}
    val_dict = ratios.get("valuation") or {}
    roa = prof_dict.get("Return on Assets - ROA (%)")
    ev_ebitda = val_dict.get("EV / EBITDA")

    if profile == "banking_finance":
        title = "Banking & Financial Services Lens"
        badge_color = "info"
        summary_rule = (
            "Banks & NBFCs use customer deposits and borrowings as raw material, so standard Debt-to-Equity "
            "and Free Cash Flow do not apply. Focus on Price-to-Book (P/B < 1.5x–2.0x), Return on Assets "
            "(ROA > 1.2% is healthy; > 1.6% is top-tier), and ROE > 14%."
        )
        checks = [
            {
                "metric": "Price-to-Book (P/B < 1.8x)",
                "actual": f"{pb}x" if pb is not None else "N/A",
                "passed": pb is not None and 0 < pb <= 1.8,
                "why": "P/B < 1.0x–1.8x signals attractive valuation relative to net loan book value.",
            },
            {
                "metric": "Return on Assets (ROA ≥ 1.2%)",
                "actual": f"{roa}%" if roa is not None else "N/A",
                "passed": roa is not None and roa >= 1.2,
                "why": "Gold standard for bank profitability regardless of leverage.",
            },
            {
                "metric": "Return on Equity (ROE ≥ 14%)",
                "actual": f"{roe}%" if roe is not None else "N/A",
                "passed": roe is not None and roe >= 14.0,
                "why": "Shows strong compounding on shareholder equity without excessive dilution.",
            },
            {
                "metric": "PEG Ratio (< 1.0)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.0,
                "why": "Confirms earnings growth justifies the current P/E multiple.",
            },
            {
                "metric": "Price vs. Graham Number",
                "actual": f"{cur}{cmp} vs {cur}{graham_num}" if graham_num else "N/A",
                "passed": graham_num is not None and cmp <= graham_num,
                "why": "Ensures a margin of safety below Graham's asset-earnings ceiling.",
            },
        ]

    elif profile == "it_software":
        title = "IT Services & Software Lens"
        badge_color = "primary"
        summary_rule = (
            "IT and software companies are asset-light cash generators. Look for high ROCE (> 20%), "
            "strong Operating Margins (OPM > 18%), zero debt, Free Cash Flow conversion > 80% of Net Profit, "
            "and a reasonable PEG ratio (< 1.2)."
        )
        checks = [
            {
                "metric": "ROCE (≥ 20%)",
                "actual": f"{roce}%" if roce is not None else "N/A",
                "passed": roce is not None and roce >= 20.0,
                "why": "Asset-light talent businesses should earn high returns on capital.",
            },
            {
                "metric": "Operating Margin (OPM ≥ 18%)",
                "actual": f"{opm}%" if opm is not None else "N/A",
                "passed": opm is not None and opm >= 18.0,
                "why": "Reflects pricing power, utilization, and offshore delivery leverage.",
            },
            {
                "metric": "FCF / Net Profit Conversion (≥ 80%)",
                "actual": f"{fcf_to_pat}%" if fcf_to_pat is not None else "N/A",
                "passed": fcf_to_pat is not None and fcf_to_pat >= 80.0,
                "why": "Verifies accounting profits actually turn into free cash.",
            },
            {
                "metric": "Virtually Debt-Free (D/E ≤ 0.2)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.2,
                "why": "Software firms rarely need debt to grow.",
            },
            {
                "metric": "PEG Ratio (≤ 1.2)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.2,
                "why": "Avoids overpaying for slowing revenue growth.",
            },
        ]

    elif profile == "fmcg_consumer":
        title = "FMCG & Consumer Staples Lens"
        badge_color = "success"
        summary_rule = (
            "Consumer brands command premium P/E multiples due to repeat demand. Validate the moat via "
            "ROCE (> 22%), ROE (> 20%), fast inventory turnover, and strong Free Cash Flow conversion."
        )
        checks = [
            {
                "metric": "ROCE (≥ 22%)",
                "actual": f"{roce}%" if roce is not None else "N/A",
                "passed": roce is not None and roce >= 22.0,
                "why": "Brand loyalty and distribution scale produce high capital efficiency.",
            },
            {
                "metric": "ROE (≥ 20%)",
                "actual": f"{roe}%" if roe is not None else "N/A",
                "passed": roe is not None and roe >= 20.0,
                "why": "Indicates durable pricing power against inflation.",
            },
            {
                "metric": "FCF / Net Profit Conversion (≥ 80%)",
                "actual": f"{fcf_to_pat}%" if fcf_to_pat is not None else "N/A",
                "passed": fcf_to_pat is not None and fcf_to_pat >= 80.0,
                "why": "Healthy FMCG brands convert working capital rapidly into cash.",
            },
            {
                "metric": "Low Leverage (D/E ≤ 0.3)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.3,
                "why": "Consumer cash flows should self-fund expansion and dividends.",
            },
            {
                "metric": "PEG Ratio (≤ 1.5)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.5,
                "why": "Balances quality brand premium against earnings growth.",
            },
        ]

    elif profile == "pharma_healthcare":
        title = "Pharma & Healthcare Lens"
        badge_color = "info"
        summary_rule = (
            "Pharma & hospitals balance heavy R&D / facility CapEx with regulatory approvals. Look for "
            "ROCE > 15%, OPM > 18%, low debt (D/E < 0.4), and valuations near or below Graham Number."
        )
        checks = [
            {
                "metric": "ROCE (≥ 15%)",
                "actual": f"{roce}%" if roce is not None else "N/A",
                "passed": roce is not None and roce >= 15.0,
                "why": "Shows R&D and plant investments are generating strong returns.",
            },
            {
                "metric": "Operating Margin (OPM ≥ 18%)",
                "actual": f"{opm}%" if opm is not None else "N/A",
                "passed": opm is not None and opm >= 18.0,
                "why": "Specialty formulations and chronic therapies sustain higher margins.",
            },
            {
                "metric": "Conservative Debt (D/E ≤ 0.4)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.4,
                "why": "Protects the balance sheet during patent cliffs or regulatory delays.",
            },
            {
                "metric": "PEG Ratio (≤ 1.0)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.0,
                "why": "Ensures pipeline growth is reasonably priced.",
            },
            {
                "metric": "Price vs. Graham Number",
                "actual": f"{cur}{cmp} vs {cur}{graham_num}" if graham_num else "N/A",
                "passed": graham_num is not None and cmp <= graham_num,
                "why": "Provides downside protection on tangible book and earnings.",
            },
        ]

    elif profile == "auto_ancillary":
        title = "Auto & Auto Ancillaries Lens"
        badge_color = "warning"
        summary_rule = (
            "Auto is cyclical and capital-intensive. Avoid buying at peak margins with high P/E; look for "
            "ROCE > 15%, PEG < 1.0 during upcycles, low debt (D/E < 0.5), and positive Free Cash Flow."
        )
        checks = [
            {
                "metric": "ROCE (≥ 15%)",
                "actual": f"{roce}%" if roce is not None else "N/A",
                "passed": roce is not None and roce >= 15.0,
                "why": "Confirms high plant capacity utilization.",
            },
            {
                "metric": "Operating Margin (OPM ≥ 12%)",
                "actual": f"{opm}%" if opm is not None else "N/A",
                "passed": opm is not None and opm >= 12.0,
                "why": "Reflects product mix strength and raw material pass-through.",
            },
            {
                "metric": "PEG Ratio (< 1.0)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.0,
                "why": "Captures earnings recovery at a reasonable multiple.",
            },
            {
                "metric": "Low Debt (D/E ≤ 0.5)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.5,
                "why": "Helps survive cyclical downturns and EV transition CapEx.",
            },
            {
                "metric": "Positive Free Cash Flow Yield (≥ 3%)",
                "actual": f"{fcf_yield}%" if fcf_yield is not None else "N/A",
                "passed": fcf_yield is not None and fcf_yield >= 3.0,
                "why": "Shows CapEx is covered by internal operating cash.",
            },
        ]

    elif profile == "commodities_energy":
        title = "Metals, Oil & Gas & Chemicals Lens"
        badge_color = "secondary"
        summary_rule = (
            "Commodity businesses look cheapest at cycle peaks (low P/E) and expensive at troughs. "
            "Rely on Price-to-Book (P/B < 1.5x), EV/EBITDA (< 8x), low debt (D/E < 0.6), and ROA (> 8%)."
        )
        checks = [
            {
                "metric": "Price-to-Book (P/B ≤ 1.5x)",
                "actual": f"{pb}x" if pb is not None else "N/A",
                "passed": pb is not None and 0 < pb <= 1.5,
                "why": "Asset-based valuation avoids cyclical P/E traps.",
            },
            {
                "metric": "EV / EBITDA (≤ 8.0x)",
                "actual": f"{ev_ebitda}x" if ev_ebitda is not None else "N/A",
                "passed": ev_ebitda is not None and 0 < ev_ebitda <= 8.0,
                "why": "Accounts for debt load alongside operating cash earnings.",
            },
            {
                "metric": "Return on Assets (ROA ≥ 8%)",
                "actual": f"{roa}%" if roa is not None else "N/A",
                "passed": roa is not None and roa >= 8.0,
                "why": "Measures profit extracted per rupee of heavy plant assets.",
            },
            {
                "metric": "Manageable Debt (D/E ≤ 0.6)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.6,
                "why": "High leverage can wipe out equity during commodity price slumps.",
            },
            {
                "metric": "Price vs. Graham Number",
                "actual": f"{cur}{cmp} vs {cur}{graham_num}" if graham_num else "N/A",
                "passed": graham_num is not None and cmp <= graham_num,
                "why": "Ensures deep value protection on book value.",
            },
        ]

    elif profile == "industrials_infra":
        title = "Capital Goods, Power & Infra Lens"
        badge_color = "warning"
        summary_rule = (
            "Infrastructure and engineering companies require heavy fixed assets and working capital. "
            "Check ROCE (> 15%), Interest Coverage (> 4x), ROA (> 7%), and controlled debt (D/E < 0.7)."
        )
        checks = [
            {
                "metric": "ROCE (≥ 15%)",
                "actual": f"{roce}%" if roce is not None else "N/A",
                "passed": roce is not None and roce >= 15.0,
                "why": "Ensures project returns exceed borrowing costs.",
            },
            {
                "metric": "Interest Coverage (≥ 4.0x)",
                "actual": f"{int_cov}x" if int_cov is not None else "N/A",
                "passed": int_cov is not None and int_cov >= 4.0,
                "why": "Confirms operating profits comfortably service project debt.",
            },
            {
                "metric": "Return on Assets (ROA ≥ 7%)",
                "actual": f"{roa}%" if roa is not None else "N/A",
                "passed": roa is not None and roa >= 7.0,
                "why": "Tracks asset utilization across heavy machinery and plants.",
            },
            {
                "metric": "Debt-to-Equity (≤ 0.7)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.7,
                "why": "Prevents balance-sheet stress if receivables stretch.",
            },
            {
                "metric": "PEG Ratio (≤ 1.2)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.2,
                "why": "Checks whether order-book growth is already priced in.",
            },
        ]

    else:
        title = "General Equity Quality & Value Lens"
        badge_color = "primary"
        summary_rule = (
            "Across most businesses, strong long-term compounders combine ROE > 15%, ROCE > 15%, "
            "low debt (D/E < 0.5), a PEG ratio < 1.0, and a share price near or below the Graham Number."
        )
        checks = [
            {
                "metric": "ROE (≥ 15%)",
                "actual": f"{roe}%" if roe is not None else "N/A",
                "passed": roe is not None and roe >= 15.0,
                "why": "Measures net profit generated on shareholders' equity.",
            },
            {
                "metric": "ROCE (≥ 15%)",
                "actual": f"{roce}%" if roce is not None else "N/A",
                "passed": roce is not None and roce >= 15.0,
                "why": "Measures pre-tax return on total capital employed.",
            },
            {
                "metric": "PEG Ratio (< 1.0)",
                "actual": f"{peg}" if peg is not None else "N/A",
                "passed": peg is not None and 0 < peg <= 1.0,
                "why": "Peter Lynch's benchmark for growth at a reasonable price.",
            },
            {
                "metric": "Price vs. Graham Number",
                "actual": f"{cur}{cmp} vs {cur}{graham_num}" if graham_num else "N/A",
                "passed": graham_num is not None and cmp <= graham_num,
                "why": "Benjamin Graham's defensive ceiling combining EPS and Book Value.",
            },
            {
                "metric": "Low Debt (D/E ≤ 0.5)",
                "actual": f"{de}" if de is not None else "N/A",
                "passed": de is not None and de <= 0.5,
                "why": "Keeps financial risk low across market cycles.",
            },
        ]

    passed_count = sum(1 for c in checks if c["passed"])
    score = round((passed_count / len(checks)) * 100) if checks else 0

    if score >= 80:
        verdict = f"Strong {title.replace(' Lens', '')} Fit ({passed_count}/{len(checks)})"
        verdict_badge = "success"
    elif score >= 50:
        verdict = f"Moderate Sector Fit ({passed_count}/{len(checks)})"
        verdict_badge = "warning"
    else:
        verdict = f"Weak Sector Fit ({passed_count}/{len(checks)})"
        verdict_badge = "danger"

    return {
        "profile": profile,
        "title": title,
        "sector": sector,
        "industry": industry,
        "badge_color": badge_color,
        "score": score,
        "verdict": verdict,
        "verdict_badge": verdict_badge,
        "summary_rule": summary_rule,
        "checks": checks,
    }   