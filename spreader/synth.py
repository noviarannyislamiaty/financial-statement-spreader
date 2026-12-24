"""Synthetic borrower financials and PDF rendering.

Generates internally consistent three-year income statements and balance
sheets for fictional companies, then renders them to PDFs in three different
layouts with varied line-item wording, unit conventions, year order and sign
conventions - the kind of variety a credit analyst sees in real packages.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .coa import BY_CODE, SUBTOTALS

YEARS = [2023, 2024, 2025]

IS_ORDER = ["IS.REV", "IS.COGS", "IS.GP", "IS.SGA", "IS.DA", "IS.EBIT", "IS.INT",
            "IS.EBT", "IS.TAX", "IS.NI"]
BS_ASSETS = ["BS.CASH", "BS.AR", "BS.INV", "BS.OCA", "BS.TCA", "BS.PPE", "BS.ONCA", "BS.TA"]
BS_LIABS = ["BS.AP", "BS.STD", "BS.ACCR", "BS.TCL", "BS.LTD", "BS.ONCL", "BS.TL"]
BS_EQUITY = ["BS.SC", "BS.RE", "BS.TE", "BS.TLE"]


@dataclass
class CompanySpec:
    name: str
    industry: str
    revenue0: float  # first-year revenue in USD
    growth: float
    gross_margin: float
    sga_pct: float
    equity_share: float  # equity / total assets in year 1
    rate: float
    layout: str  # "A", "B" or "C"
    seed: int
    has_inventory: bool = True
    margin_drift: float = 0.0  # change in gross margin per year
    equity_drift: float = 0.0  # change in equity share per year
    heldout_share: float = 0.3  # share of line labels drawn from held-out wording


DEFAULT_COMPANIES: list[CompanySpec] = [
    CompanySpec("Bluefinch Tooling Co. (fictional)", "Industrial manufacturing",
                42_000_000, 0.07, 0.34, 0.16, 0.45, 0.065, "A", 11),
    CompanySpec("Harrowgate Fresh Foods Ltd. (fictional)", "Food distribution",
                88_000_000, 0.04, 0.21, 0.13, 0.50, 0.060, "B", 12),
    CompanySpec("Quillmere Software Inc. (fictional)", "B2B software",
                19_000_000, 0.18, 0.71, 0.48, 0.60, 0.080, "C", 13, has_inventory=False),
    CompanySpec("Saltmarsh Logistics Group (fictional)", "Freight & logistics",
                61_000_000, 0.02, 0.27, 0.12, 0.32, 0.072, "A", 14,
                margin_drift=-0.02, equity_drift=-0.06),
    CompanySpec("Copperleaf Home Goods LLC (fictional)", "Consumer retail",
                33_000_000, -0.03, 0.43, 0.29, 0.38, 0.085, "B", 15,
                margin_drift=-0.015, equity_drift=-0.05),
    CompanySpec("Emberline Clinics Partners (fictional)", "Outpatient healthcare",
                27_000_000, 0.10, 0.45, 0.30, 0.36, 0.070, "C", 16, has_inventory=False),
]


@dataclass
class CompanyFinancials:
    spec: CompanySpec
    years: list[int]
    values: dict[str, dict[int, int]] = field(default_factory=dict)  # code -> year -> USD

    def get(self, code: str, year: int) -> int:
        return self.values[code][year]


def _k(x: float) -> int:
    """Round to whole thousands (so 'in thousands' layouts are exact)."""
    return int(round(x / 1000.0)) * 1000


def generate_financials(spec: CompanySpec, years: list[int] = YEARS) -> CompanyFinancials:
    rng = random.Random(spec.seed)
    vals: dict[str, dict[int, int]] = {c: {} for c in BY_CODE}
    share_capital = _k(spec.revenue0 * rng.uniform(0.08, 0.15))
    for t, y in enumerate(years):
        rev = spec.revenue0 * (1 + spec.growth) ** t * rng.uniform(0.98, 1.02)
        gm = spec.gross_margin + spec.margin_drift * t
        v = {}
        v["IS.REV"] = _k(rev)
        v["IS.COGS"] = _k(rev * (1 - gm))
        v["IS.SGA"] = _k(rev * spec.sga_pct * rng.uniform(0.97, 1.03))
        cogs = v["IS.COGS"]
        # assets
        v["BS.CASH"] = _k(rev * rng.uniform(0.04, 0.10))
        v["BS.AR"] = _k(rev * rng.uniform(40, 65) / 365)
        v["BS.INV"] = _k(cogs * rng.uniform(45, 80) / 365) if spec.has_inventory else 0
        v["BS.OCA"] = _k(rev * rng.uniform(0.01, 0.03))
        v["BS.PPE"] = _k(rev * rng.uniform(0.30, 0.40))
        v["BS.ONCA"] = _k(rev * rng.uniform(0.03, 0.08))
        v["IS.DA"] = _k(v["BS.PPE"] * 0.10)
        # operating liabilities
        v["BS.AP"] = _k(cogs * rng.uniform(30, 55) / 365)
        v["BS.ACCR"] = _k(rev * rng.uniform(0.02, 0.04))
        v["BS.ONCL"] = _k(rev * rng.uniform(0.01, 0.03))
        v["BS.SC"] = share_capital
        for code in ["BS.TCA", "BS.TA"]:
            v[code] = sum(sgn * v[c] for c, sgn in SUBTOTALS[code])
        # equity is a target share of assets; interest-bearing debt fills the gap
        equity = _k(v["BS.TA"] * (spec.equity_share + spec.equity_drift * t))
        debt = max(v["BS.TA"] - equity - v["BS.AP"] - v["BS.ACCR"] - v["BS.ONCL"], 1000)
        v["BS.STD"] = _k(debt * 0.18)
        v["BS.LTD"] = debt - v["BS.STD"]
        v["IS.INT"] = _k(debt * spec.rate)
        v["IS.GP"] = v["IS.REV"] - v["IS.COGS"]
        v["IS.EBIT"] = v["IS.GP"] - v["IS.SGA"] - v["IS.DA"]
        v["IS.EBT"] = v["IS.EBIT"] - v["IS.INT"]
        v["IS.TAX"] = _k(max(0.0, v["IS.EBT"] * 0.22))
        v["IS.NI"] = v["IS.EBT"] - v["IS.TAX"]
        for code in ["BS.TCL", "BS.TL"]:
            v[code] = sum(sgn * v[c] for c, sgn in SUBTOTALS[code])
        v["BS.RE"] = v["BS.TA"] - v["BS.TL"] - share_capital
        v["BS.TE"] = v["BS.SC"] + v["BS.RE"]
        v["BS.TLE"] = v["BS.TL"] + v["BS.TE"]
        for code, amount in v.items():
            vals[code][y] = int(amount)
    return CompanyFinancials(spec, list(years), vals)


# ---------------------------------------------------------------- rendering
LAYOUTS = {
    # unit divisor, unit caption, years descending?, expenses in parentheses?,
    # note column?, section headers?, zero glyph, statement titles
    "A": dict(div=1000, unit="(in thousands of US dollars)", desc=False, parens=True,
              note=False, sections=True, zero="-",
              titles=("Statement of Income", "Balance Sheet")),
    "B": dict(div=1000, unit="USD '000", desc=True, parens=False, note=True,
              sections=True, zero="-",
              titles=("Statement of Profit or Loss", "Statement of Financial Position")),
    "C": dict(div=1, unit="Amounts in US dollars", desc=False, parens=False, note=False,
              sections=False, zero="-",
              titles=("Consolidated Statements of Operations",
                      "Consolidated Statements of Financial Condition")),
}


def choose_labels(spec: CompanySpec) -> dict[str, str]:
    """Pick one wording per account; some come from the held-out list."""
    rng = random.Random(spec.seed * 7 + 1)
    labels = {}
    for code, acc in BY_CODE.items():
        if acc.heldout and rng.random() < spec.heldout_share:
            labels[code] = rng.choice(acc.heldout)
        else:
            labels[code] = rng.choice(acc.train)
    return labels


def _fmt(amount: int, div: int, negative: bool, parens: bool, zero: str) -> str:
    x = amount // div if div > 1 else amount
    if x == 0:
        return zero
    neg = (x < 0) != negative  # displayed sign
    s = f"{abs(x):,}"
    if neg:
        return f"({s})" if parens else f"-{s}"
    return s


def render_pdf(fin: CompanyFinancials, path: str | Path, labels: dict[str, str] | None = None,
               overrides: dict[tuple[str, int], int] | None = None) -> dict[str, str]:
    """Render both statements to ``path``. ``overrides`` lets tests plant errors
    (code, year) -> displayed USD amount without touching the ground truth."""
    spec = fin.spec
    lay = LAYOUTS[spec.layout]
    labels = labels or choose_labels(spec)
    overrides = overrides or {}
    years = sorted(fin.years, reverse=lay["desc"])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"{spec.name} - financial statements")
    width, height = A4
    col_x = [400, 470, 540]
    note_x = 330

    def header(title: str) -> float:
        y = height - 60
        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, y, spec.name)
        y -= 18
        c.setFont("Helvetica-Bold", 11)
        c.drawString(50, y, title)
        y -= 14
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, y, f"For the years ended December 31 - {lay['unit']}")
        y -= 24
        c.setFont("Helvetica-Bold", 9)
        if lay["note"]:
            c.drawString(note_x, y, "Note")
        for x, yr in zip(col_x, years):
            c.drawRightString(x, y, f"FY{yr}" if spec.layout == "B" else str(yr))
        return y - 18

    def row(y: float, code: str, note: int | None = None) -> float:
        acc = BY_CODE[code]
        bold = acc.kind == "subtotal"
        c.setFont("Helvetica-Bold" if bold else "Helvetica", 9)
        label = labels[code]
        if spec.layout == "C" and bold:
            label = label.upper()
        c.drawString(60 if not bold else 50, y, label)
        if note is not None:
            c.setFont("Helvetica", 8)
            c.drawString(note_x + 5, y, str(note))
            c.setFont("Helvetica-Bold" if bold else "Helvetica", 9)
        show_neg = acc.kind == "expense" and lay["parens"]
        for x, yr in zip(col_x, years):
            amount = overrides.get((code, yr), fin.get(code, yr))
            c.drawRightString(x, y, _fmt(amount, lay["div"], show_neg, lay["parens"], lay["zero"]))
        return y - (16 if bold else 13)

    def section(y: float, text: str) -> float:
        if not lay["sections"]:
            return y
        c.setFont("Helvetica-BoldOblique", 9)
        c.drawString(50, y, text)
        return y - 13

    # Income statement
    y = header(lay["titles"][0])
    for i, code in enumerate(IS_ORDER):
        if spec.layout == "C" and code == "IS.GP":
            continue  # some borrowers do not present gross profit
        y = row(y, code, note=(i + 3) if lay["note"] and code in ("IS.REV", "IS.INT", "IS.TAX") else None)
    c.showPage()

    # Balance sheet
    y = header(lay["titles"][1])
    y = section(y, "Assets")
    y = section(y, "Current assets:")
    for code in BS_ASSETS:
        if code == "BS.PPE":
            y = section(y, "Non-current assets:")
        y = row(y, code, note=8 if lay["note"] and code == "BS.PPE" else None)
    y -= 6
    y = section(y, "Liabilities and equity")
    y = section(y, "Current liabilities:")
    for code in BS_LIABS:
        if code == "BS.LTD":
            y = section(y, "Non-current liabilities:")
        y = row(y, code, note=12 if lay["note"] and code == "BS.LTD" else None)
    y -= 6
    y = section(y, "Equity:")
    for code in BS_EQUITY:
        y = row(y, code)
    c.setFont("Helvetica-Oblique", 7)
    c.drawString(50, 40, "Synthetic statement generated for a portfolio demo. Not real company data.")
    c.showPage()
    c.save()
    return labels
