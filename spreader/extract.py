"""Turn statement PDFs into raw line items.

The extractor reads page text line by line (pdfplumber, with pypdf's layout
mode as a fallback), finds the year header, the unit caption and the statement
type, and returns every line that ends in numbers as a :class:`RawLine`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

YEAR_RE = re.compile(r"\b(?:FY\s?)?(20\d{2})\b")
NUM_RE = re.compile(r"^\(?-?[\d,]+(?:\.\d+)?\)?$")
DASHES = {"-", "\u2013", "\u2014", "nil"}

IS_KEYWORDS = ("income", "operations", "profit or loss", "profit and loss", "earnings")
BS_KEYWORDS = ("balance sheet", "financial position", "financial condition")


@dataclass
class RawLine:
    statement: str  # "IS" / "BS"
    section: str  # "current" / "noncurrent" / "equity" / ""
    label: str
    values: dict[int, float]
    page: int
    raw_text: str


@dataclass
class ExtractedDoc:
    company: str
    unit_multiplier: float
    years: list[int]
    lines: list[RawLine] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_number(tok: str) -> float | None:
    """'1,234' -> 1234 ; '(1,234)' -> -1234 ; '-' -> 0 ; otherwise None."""
    t = tok.strip()
    if t.lower() in DASHES:
        return 0.0
    if not NUM_RE.match(t):
        return None
    neg = t.startswith("(") and t.endswith(")") or t.startswith("-")
    digits = t.strip("()").lstrip("-").replace(",", "")
    if not digits:
        return None
    v = float(digits)
    return -v if neg else v


def detect_unit(text: str) -> float:
    t = text.lower()
    if re.search(r"in millions|usd ?m\b|'000,000|\$m\b", t):
        return 1_000_000.0
    if re.search(r"in thousands|'000|usd ?k\b|\(000s?\)|000s", t):
        return 1_000.0
    return 1.0


def split_line(text: str, n_years: int) -> tuple[str, list[float]] | None:
    """Peel numeric tokens off the right-hand side of a text line."""
    toks = text.split()
    nums: list[float] = []
    while toks:
        v = parse_number(toks[-1])
        if v is None:
            break
        nums.append(v)
        toks.pop()
    if not nums or not toks:
        return None
    nums.reverse()
    if len(nums) < n_years:
        return None
    # extra leading numbers are note references - keep the last n_years
    return " ".join(toks), nums[-n_years:]


def _page_texts(path: Path) -> list[str]:
    try:
        import pdfplumber

        with pdfplumber.open(str(path)) as pdf:
            return [p.extract_text() or "" for p in pdf.pages]
    except ImportError:  # pragma: no cover - fallback path
        from pypdf import PdfReader

        return [p.extract_text(extraction_mode="layout") or "" for p in PdfReader(str(path)).pages]


def _section_of(text: str, current: str) -> str:
    t = text.lower()
    if "non-current" in t or "noncurrent" in t or "long-term" in t:
        return "noncurrent"
    if "current" in t:
        return "current"
    if "equity" in t and "liabilit" not in t:
        return "equity"
    if t.strip(" :") in ("assets", "liabilities and equity", "liabilities"):
        return ""
    return current


def extract_text_pages(pages: list[str]) -> ExtractedDoc:
    company = ""
    unit = 1.0
    years: list[int] = []
    lines: list[RawLine] = []
    warnings: list[str] = []
    for pno, text in enumerate(pages, start=1):
        statement = ""
        section = ""
        page_years: list[int] = []
        rows = [r.strip() for r in text.splitlines() if r.strip()]
        if rows and not company:
            company = rows[0]
        for r in rows[:6]:
            low = r.lower()
            if not statement:
                if any(k in low for k in BS_KEYWORDS):
                    statement = "BS"
                elif any(k in low for k in IS_KEYWORDS):
                    statement = "IS"
            u = detect_unit(r)
            if u != 1.0:
                unit = u
        for r in rows:
            ys = [int(y) for y in YEAR_RE.findall(r)]
            if not page_years and len(ys) >= 2 and len(r.split()) <= len(ys) + 2:
                page_years = ys
                continue
            if not page_years:
                continue
            parsed = split_line(r, len(page_years))
            if parsed is None:
                section = _section_of(r, section)
                continue
            label, nums = parsed
            lines.append(RawLine(statement, section, label,
                                 {y: v * unit for y, v in zip(page_years, nums)}, pno, r))
        if not statement:
            warnings.append(f"page {pno}: statement type not recognised")
        if not page_years:
            warnings.append(f"page {pno}: no year header found")
        years = sorted(set(years) | set(page_years))
    return ExtractedDoc(company, unit, years, lines, warnings)


def extract_pdf(path: str | Path) -> ExtractedDoc:
    return extract_text_pages(_page_texts(Path(path)))
