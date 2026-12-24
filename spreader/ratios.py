"""Credit ratios, trends and covenant tests."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .spread import Spread

RATIO_LABELS = {
    "revenue_growth": "Revenue growth (YoY)",
    "gross_margin": "Gross margin",
    "ebitda_margin": "EBITDA margin",
    "operating_margin": "Operating (EBIT) margin",
    "net_margin": "Net margin",
    "ebitda": "EBITDA (USD)",
    "current_ratio": "Current ratio (x)",
    "quick_ratio": "Quick ratio (x)",
    "debt_to_equity": "Debt / equity (x)",
    "debt_to_ebitda": "Debt / EBITDA (x)",
    "interest_coverage": "Interest coverage, EBIT / interest (x)",
    "dscr": "DSCR, EBITDA / (interest + current debt) (x)",
    "roa": "Return on average assets",
    "roe": "Return on average equity",
}
PERCENT_RATIOS = {"revenue_growth", "gross_margin", "ebitda_margin", "operating_margin",
                  "net_margin", "roa", "roe"}


def safe_div(a: float, b: float) -> float:
    if b is None or b == 0 or (isinstance(b, float) and math.isnan(b)):
        return float("nan")
    return a / b


def compute_ratios(s: Spread) -> dict[str, dict[int, float]]:
    out: dict[str, dict[int, float]] = {k: {} for k in RATIO_LABELS}
    years = sorted(s.years)
    for i, y in enumerate(years):
        g = lambda c, yy=y: s.get(c, yy)  # noqa: E731
        rev = g("IS.REV")
        ebitda = g("IS.EBIT") + g("IS.DA")
        debt = g("BS.STD") + g("BS.LTD")
        prev = years[i - 1] if i > 0 else None
        out["revenue_growth"][y] = safe_div(rev - g("IS.REV", prev), g("IS.REV", prev)) if prev else float("nan")
        out["gross_margin"][y] = safe_div(g("IS.GP"), rev)
        out["ebitda_margin"][y] = safe_div(ebitda, rev)
        out["operating_margin"][y] = safe_div(g("IS.EBIT"), rev)
        out["net_margin"][y] = safe_div(g("IS.NI"), rev)
        out["ebitda"][y] = ebitda
        out["current_ratio"][y] = safe_div(g("BS.TCA"), g("BS.TCL"))
        out["quick_ratio"][y] = safe_div(g("BS.CASH") + g("BS.AR"), g("BS.TCL"))
        te = g("BS.TE")
        out["debt_to_equity"][y] = safe_div(debt, te) if te > 0 else float("nan")
        out["debt_to_ebitda"][y] = safe_div(debt, ebitda) if ebitda > 0 else float("nan")
        out["interest_coverage"][y] = safe_div(g("IS.EBIT"), g("IS.INT"))
        out["dscr"][y] = safe_div(ebitda, g("IS.INT") + g("BS.STD"))
        avg_ta = (g("BS.TA") + g("BS.TA", prev)) / 2 if prev else g("BS.TA")
        avg_te = (te + g("BS.TE", prev)) / 2 if prev else te
        out["roa"][y] = safe_div(g("IS.NI"), avg_ta)
        out["roe"][y] = safe_div(g("IS.NI"), avg_te) if avg_te > 0 else float("nan")
    return out


@dataclass(frozen=True)
class Covenant:
    name: str
    metric: str
    op: str  # ">=" or "<="
    threshold: float


NORTHWIND_COVENANTS = [
    Covenant("Minimum DSCR", "dscr", ">=", 1.25),
    Covenant("Minimum current ratio", "current_ratio", ">=", 1.20),
    Covenant("Maximum debt / equity", "debt_to_equity", "<=", 2.50),
    Covenant("Maximum debt / EBITDA", "debt_to_ebitda", "<=", 3.50),
    Covenant("Minimum interest coverage", "interest_coverage", ">=", 2.50),
]


@dataclass
class CovenantResult:
    covenant: Covenant
    year: int
    value: float
    status: str  # PASS / WATCH / BREACH
    headroom: float  # signed % distance from threshold (positive = inside covenant)


def check_covenants(ratios: dict[str, dict[int, float]], covenants=NORTHWIND_COVENANTS,
                   watch_band: float = 0.10) -> list[CovenantResult]:
    results = []
    for cov in covenants:
        for y, v in sorted(ratios[cov.metric].items()):
            if math.isnan(v):
                # undefined ratio (negative equity / EBITDA, zero denominator) = breach
                results.append(CovenantResult(cov, y, v, "BREACH", float("nan")))
                continue
            if cov.op == ">=":
                headroom = (v - cov.threshold) / cov.threshold
            else:
                headroom = (cov.threshold - v) / cov.threshold
            status = "BREACH" if headroom < 0 else ("WATCH" if headroom < watch_band else "PASS")
            results.append(CovenantResult(cov, y, v, status, headroom))
    return results


def trend_flags(ratios: dict[str, dict[int, float]]) -> list[str]:
    """Flag metrics that worsened in every year of the window."""
    worse_if_lower = ["dscr", "current_ratio", "interest_coverage", "gross_margin", "net_margin"]
    worse_if_higher = ["debt_to_equity", "debt_to_ebitda"]
    flags = []
    for m in worse_if_lower + worse_if_higher:
        vals = [v for _, v in sorted(ratios[m].items()) if not math.isnan(v)]
        if len(vals) < 3:
            continue
        steps = [b - a for a, b in zip(vals, vals[1:])]
        if m in worse_if_lower and all(d < 0 for d in steps):
            flags.append(f"{RATIO_LABELS[m]} declined every year ({vals[0]:.2f} -> {vals[-1]:.2f})")
        if m in worse_if_higher and all(d > 0 for d in steps):
            flags.append(f"{RATIO_LABELS[m]} rose every year ({vals[0]:.2f} -> {vals[-1]:.2f})")
    return flags
