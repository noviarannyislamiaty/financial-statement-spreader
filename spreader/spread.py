"""Build a standardised spread (account x year) from an extracted document."""
from __future__ import annotations

from dataclasses import dataclass, field

from .coa import BY_CODE, EXPENSE_CODES, SUBTOTALS
from .extract import ExtractedDoc
from .mapping import UNMAPPED, LLMMapper, Mapper, Mapping


@dataclass
class Spread:
    company: str
    years: list[int]
    values: dict[str, dict[int, float]]  # code -> year -> USD
    reported: dict[str, dict[int, float]]  # values exactly as reported (normalised sign)
    derived: set[str] = field(default_factory=set)  # codes filled by calculation
    audit: list[dict] = field(default_factory=list)  # one row per raw line

    def get(self, code: str, year: int, default: float = 0.0) -> float:
        return self.values.get(code, {}).get(year, default)

    def has(self, code: str) -> bool:
        return code in self.values


# order in which missing subtotals can be derived
DERIVE_ORDER = ["IS.GP", "IS.EBIT", "IS.EBT", "IS.NI", "BS.TCA", "BS.TA", "BS.TCL",
                "BS.TL", "BS.TE", "BS.TLE"]


def build_spread(doc: ExtractedDoc, mapper: Mapper | LLMMapper | None = None) -> Spread:
    mapper = mapper or Mapper()
    items = [(ln.label, ln.statement, ln.section) for ln in doc.lines]
    if isinstance(mapper, LLMMapper):
        maps: list[Mapping] = mapper.map_many(items)
    else:
        maps = [mapper.map(*it) for it in items]

    reported: dict[str, dict[int, float]] = {}
    audit = []
    for ln, m in zip(doc.lines, maps):
        row = {"page": ln.page, "statement": ln.statement, "section": ln.section,
               "raw_label": ln.label, "code": m.code,
               "standard_name": BY_CODE[m.code].name if m.code in BY_CODE else "",
               "method": m.method, "confidence": round(m.confidence, 3),
               "needs_review": m.needs_review, "note": ""}
        if m.code != UNMAPPED:
            vals = dict(ln.values)
            if m.code in EXPENSE_CODES:
                # expenses may be printed as (1,234) or 1,234 - store as positive cost
                vals = {y: abs(v) for y, v in vals.items()}
            if m.code in reported:
                row["note"] = "duplicate mapping - amounts added"
                for y, v in vals.items():
                    reported[m.code][y] = reported[m.code].get(y, 0.0) + v
            else:
                reported[m.code] = vals
        audit.append(row)

    values = {c: dict(v) for c, v in reported.items()}
    derived: set[str] = set()
    for code in DERIVE_ORDER:
        if code in values:
            continue
        parts = SUBTOTALS[code]
        if all(p in values for p, _ in parts):
            values[code] = {y: sum(sg * values[p].get(y, 0.0) for p, sg in parts) for y in doc.years}
            derived.add(code)
    # leaf accounts that are simply absent (e.g. no inventory) count as zero
    for code, acc in BY_CODE.items():
        if code not in values and acc.kind != "subtotal":
            values[code] = {y: 0.0 for y in doc.years}
            derived.add(code)
    return Spread(doc.company, list(doc.years), values, reported, derived, audit)
