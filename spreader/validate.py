"""Integrity checks on a spread: balance, subtotals, signs, completeness."""
from __future__ import annotations

from dataclasses import dataclass

from .coa import BY_CODE, SUBTOTALS
from .spread import Spread


@dataclass
class Finding:
    check: str
    severity: str  # "error" / "warning"
    year: int | None
    message: str
    difference: float = 0.0


def validate(spread: Spread, tolerance: float = 0.0001, abs_tol: float = 2_000.0) -> list[Finding]:
    """Return findings. ``tolerance`` is relative; ``abs_tol`` absorbs rounding
    (up to two units in a statement presented in thousands)."""
    out: list[Finding] = []

    def close(a: float, b: float) -> bool:
        return abs(a - b) <= max(abs_tol, tolerance * max(abs(a), abs(b)))

    for y in spread.years:
        # 1. balance sheet equation
        ta, tl, te = spread.get("BS.TA", y), spread.get("BS.TL", y), spread.get("BS.TE", y)
        if not close(ta, tl + te):
            out.append(Finding("balance", "error", y,
                               f"Assets {ta:,.0f} != liabilities + equity {tl + te:,.0f}",
                               ta - (tl + te)))
        if spread.has("BS.TLE") and not close(ta, spread.get("BS.TLE", y)):
            out.append(Finding("balance", "error", y,
                               f"Total assets {ta:,.0f} != reported total liabilities & equity "
                               f"{spread.get('BS.TLE', y):,.0f}", ta - spread.get("BS.TLE", y)))
        # 2. reported subtotals vs sum of their components
        for code, parts in SUBTOTALS.items():
            if code not in spread.reported or code in spread.derived:
                continue
            calc = sum(sg * spread.get(p, y) for p, sg in parts)
            rep = spread.reported[code].get(y, 0.0)
            if not close(calc, rep):
                out.append(Finding("subtotal", "error", y,
                                   f"{BY_CODE[code].name}: reported {rep:,.0f}, components sum "
                                   f"to {calc:,.0f}", rep - calc))
        # 3. sign checks
        for code in ("IS.REV", "BS.TA", "BS.CASH", "BS.AR", "BS.INV", "BS.PPE", "BS.AP",
                     "BS.STD", "BS.LTD", "IS.COGS", "IS.INT"):
            v = spread.get(code, y)
            if v < 0:
                out.append(Finding("sign", "error", y, f"{BY_CODE[code].name} is negative ({v:,.0f})", v))
        if spread.get("BS.TE", y) < 0:
            out.append(Finding("sign", "warning", y, "Negative equity (balance-sheet insolvency)",
                               spread.get("BS.TE", y)))
        rev = spread.get("IS.REV", y)
        if rev > 0 and spread.get("IS.COGS", y) > rev:
            out.append(Finding("sign", "warning", y, "Cost of goods sold exceeds revenue"))
    # 4. completeness
    for code in ("IS.REV", "IS.NI", "BS.TA", "BS.TL", "BS.TE"):
        if code in spread.derived and code not in spread.reported:
            out.append(Finding("completeness", "warning", None,
                               f"{BY_CODE[code].name} not found in document; derived or zero"))
    unmapped = [r for r in spread.audit if r["needs_review"]]
    if unmapped:
        out.append(Finding("mapping", "warning", None,
                           f"{len(unmapped)} line(s) need analyst review: "
                           + "; ".join(r["raw_label"] for r in unmapped[:5])))
    return out


def has_errors(findings: list[Finding]) -> bool:
    return any(f.severity == "error" for f in findings)
