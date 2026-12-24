"""Map raw statement labels to the standard chart of accounts.

Three layers, cheapest first:

1. **exact** - normalised label equals a known wording (confidence 1.0)
2. **rule** - ordered keyword rules written from accounting domain knowledge
3. **fuzzy** - best string/token similarity against all known wordings

An optional :class:`LLMMapper` can re-map lines the deterministic layers are
unsure about. It takes any ``complete(prompt) -> str`` client; without one,
the pipeline is fully offline and deterministic.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Callable, Iterable, Protocol

from .coa import ACCOUNTS, BY_CODE

UNMAPPED = "UNMAPPED"
REVIEW_THRESHOLD = 0.6


def normalize(label: str) -> str:
    s = label.lower().replace("&", " and ").replace("’", "'")
    s = s.replace("amortisation", "amortization").replace("non current", "non-current")
    s = re.sub(r"[^a-z0-9' -]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _stem(tok: str) -> str:
    for suf in ("ies", "es", "s"):
        if tok.endswith(suf) and len(tok) > len(suf) + 3:
            return tok[: -len(suf)] + ("y" if suf == "ies" else "")
    return tok


STOP = {"and", "of", "the", "for", "net", "total", "other", "to", "from", "in", "on", "a"}


def tokens(label: str) -> set[str]:
    return {_stem(t) for t in normalize(label).replace("-", " ").split() if t not in STOP}


@dataclass
class Mapping:
    label: str
    code: str
    confidence: float
    method: str  # exact / rule / fuzzy / llm

    @property
    def needs_review(self) -> bool:
        return self.code == UNMAPPED or self.confidence < REVIEW_THRESHOLD


# --------------------------------------------------------------- rule layer
def _has(s: str, *words: str) -> bool:
    return any(w in s for w in words)


def rule_map(label: str, statement: str, section: str = "") -> str | None:
    """Ordered domain rules. Returns an account code or None."""
    s = normalize(label)
    total = "total" in s or s.startswith(("sum of", "aggregate"))
    if statement == "IS":
        if _has(s, "gross profit", "gross margin", "gross income"):
            return "IS.GP"
        if _has(s, "before interest"):
            return "IS.EBIT"
        if _has(s, "pretax", "pre-tax") or ("before" in s and "tax" in s):
            return "IS.EBT"
        if _has(s, "net income", "net profit", "net earnings", "profit for the",
                "earnings for the", "profit after tax", "net loss"):
            return "IS.NI"
        if "tax" in s:
            return "IS.TAX"
        if "interest" in s or ("financ" in s and _has(s, "cost", "expense", "charge")):
            return "IS.INT"
        if s.startswith(("depreciation", "amortization")) or _has(s, "depreciation", "amortization"):
            return "IS.DA"
        if _has(s, "operating income", "operating profit", "operating result",
                "from operations", "ebit"):
            return "IS.EBIT"
        if _has(s, "cogs", "production cost", "direct cost") or (
                "cost" in s and _has(s, "sales", "goods", "revenue", "merchandise", "products")):
            return "IS.COGS"
        if _has(s, "admin", "general", "selling", "overhead", "distribution",
                "operating expense", "sg and a"):
            return "IS.SGA"
        if _has(s, "revenue", "sales", "turnover"):
            return "IS.REV"
        return None

    # ---- balance sheet
    if total:
        if "liabilit" in s and _has(s, "equity", "stockholder", "shareholder", "capital"):
            return "BS.TLE"
        if s == "total funding":
            return "BS.TLE"
        if "current assets" in s and "non" not in s:
            return "BS.TCA"
        if "current liabilit" in s and "non" not in s:
            return "BS.TCL"
        if "asset" in s:
            return "BS.TA"
        if "liabilit" in s:
            return "BS.TL"
        if _has(s, "equity", "net worth"):
            return "BS.TE"
    if "liabilit" in s and "equity" in s:
        return "BS.TLE"
    if _has(s, "loan", "borrowing", "debt", "notes payable", "overdraft"):
        if _has(s, "net of current", "non-current", "after one year", "after twelve"):
            return "BS.LTD"
        if _has(s, "current portion", "current maturit", "short-term", "within one year",
                "overdraft", ", current") or s.endswith(" current"):
            return "BS.STD"
        if section == "current" and "long-term" not in s:
            return "BS.STD"
        return "BS.LTD"
    if _has(s, "receivab", "debtor"):
        return "BS.AR"
    if _has(s, "retained", "accumulated", "undistributed", "reserve", "surplus"):
        return "BS.RE"
    if _has(s, "share capital", "common stock", "capital stock", "paid-in", "ordinary share",
            "issued capital") or ("capital" in s and "working" not in s):
        return "BS.SC"
    if _has(s, "equity", "net worth"):
        return "BS.TE"
    if _has(s, "payabl", "creditor", "owed to supplier"):
        return "BS.AP"
    if _has(s, "accru", "deferred income") or ("liabilit" in s and _has(s, "current", "short-term")
                                              and "non" not in s):
        return "BS.ACCR"
    if _has(s, "deferred tax", "provision") or ("liabilit" in s and _has(s, "non-current",
                                                                         "long-term", "noncurrent")):
        return "BS.ONCL"
    if _has(s, "inventor", "stock in trade", "goods held", "raw material", "finished goods") or s == "stock":
        return "BS.INV"
    if _has(s, "cash", "bank"):
        return "BS.CASH"
    if _has(s, "property", "plant", "equipment", "machinery", "pp and e", "fixed asset",
            "buildings"):
        return "BS.PPE"
    if _has(s, "prepa", "deposit") or ("asset" in s and _has(s, "short-term")) or s == "other current assets":
        return "BS.OCA"
    if _has(s, "intangible", "goodwill", "investment") or ("asset" in s and _has(
            s, "non-current", "noncurrent", "long-term")):
        return "BS.ONCA"
    if "asset" in s and section in ("current", "noncurrent"):
        return "BS.OCA" if section == "current" else "BS.ONCA"
    return None


# -------------------------------------------------------------- fuzzy layer
def _reference(statement: str) -> list[tuple[str, str]]:
    return [(normalize(lbl), a.code) for a in ACCOUNTS if a.statement == statement
            for lbl in (a.name,) + a.train]


def similarity(a: str, b: str) -> float:
    seq = SequenceMatcher(None, normalize(a), normalize(b)).ratio()
    ta, tb = tokens(a), tokens(b)
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    return max(seq, jac)


def fuzzy_map(label: str, statement: str, section: str = "") -> tuple[str, float]:
    best_code, best = UNMAPPED, 0.0
    for ref, code in _reference(statement):
        score = similarity(label, ref)
        acc_section = BY_CODE[code].section
        if section and acc_section == section:
            score += 0.03  # small tie-breaker from section context
        if score > best:
            best, best_code = score, code
    return best_code, min(best, 1.0)


# ------------------------------------------------------------ combined map
class Mapper:
    """Deterministic mapper: exact -> rule -> fuzzy."""

    def __init__(self, use_rules: bool = True, min_fuzzy: float = 0.35):
        self.use_rules = use_rules
        self.min_fuzzy = min_fuzzy
        self._exact = {}
        for a in ACCOUNTS:
            for lbl in (a.name,) + a.train:
                self._exact[(a.statement, normalize(lbl))] = a.code

    def map(self, label: str, statement: str, section: str = "") -> Mapping:
        key = (statement, normalize(label))
        if key in self._exact:
            return Mapping(label, self._exact[key], 1.0, "exact")
        if self.use_rules:
            code = rule_map(label, statement, section)
            if code:
                return Mapping(label, code, 0.9, "rule")
        code, score = fuzzy_map(label, statement, section)
        if score < self.min_fuzzy:
            return Mapping(label, UNMAPPED, score, "fuzzy")
        return Mapping(label, code, round(score, 3), "fuzzy")


# --------------------------------------------------------------- LLM layer
class LLMClient(Protocol):
    def complete(self, prompt: str) -> str: ...


def build_prompt(items: Iterable[tuple[str, str, str]]) -> str:
    accounts = "\n".join(f"- {a.code}: {a.name} ({a.statement})" for a in ACCOUNTS)
    rows = "\n".join(f"- {lbl!r} (statement={st}, section={sec or 'n/a'})" for lbl, st, sec in items)
    return (
        "You map financial statement line labels to a standard chart of accounts.\n"
        f"Accounts:\n{accounts}\n\nLabels:\n{rows}\n\n"
        "Answer with JSON only: an object mapping each label string to one account code, "
        f"or \"{UNMAPPED}\" if none fits."
    )


class LLMMapper:
    """Second-opinion mapper for low-confidence lines.

    The client is any object with ``complete(prompt) -> str``. Answers are
    validated: unknown codes or codes from the wrong statement are ignored and
    the deterministic mapping is kept.
    """

    def __init__(self, client: LLMClient | Callable[[str], str], base: Mapper | None = None,
                 threshold: float = REVIEW_THRESHOLD):
        self.client = client
        self.base = base or Mapper()
        self.threshold = threshold

    def _complete(self, prompt: str) -> str:
        if hasattr(self.client, "complete"):
            return self.client.complete(prompt)
        return self.client(prompt)

    def map_many(self, items: list[tuple[str, str, str]]) -> list[Mapping]:
        base = [self.base.map(*it) for it in items]
        unsure = [(i, it) for i, (it, m) in enumerate(zip(items, base))
                  if m.code == UNMAPPED or m.confidence < self.threshold]
        if not unsure:
            return base
        try:
            answer = json.loads(_strip_fence(self._complete(build_prompt(it for _, it in unsure))))
        except (ValueError, TypeError):
            return base
        if not isinstance(answer, dict):
            return base
        for i, (label, statement, _sec) in unsure:
            code = answer.get(label)
            if isinstance(code, str) and code in BY_CODE and BY_CODE[code].statement == statement:
                base[i] = Mapping(label, code, 0.8, "llm")
        return base


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\n?", "", t)
        t = t.rsplit("```", 1)[0]
    return t


def evaluate(mapper: Mapper, cases: list[tuple[str, str, str, str]]) -> dict:
    """cases: (label, statement, section, expected_code). Returns accuracy stats."""
    errors = []
    correct = 0
    flagged_errors = 0
    for label, st, sec, expected in cases:
        got = mapper.map(label, st, sec)
        if got.code == expected:
            correct += 1
        else:
            errors.append((label, expected, got.code, got.method))
            flagged_errors += int(got.needs_review)
    n = len(cases)
    return {"n": n, "correct": correct, "accuracy": correct / n if n else 0.0,
            "errors": errors, "errors_flagged_for_review": flagged_errors}


def heldout_cases() -> list[tuple[str, str, str, str]]:
    return [(lbl, a.statement, a.section, a.code) for a in ACCOUNTS for lbl in a.heldout]


def train_cases() -> list[tuple[str, str, str, str]]:
    return [(lbl, a.statement, a.section, a.code) for a in ACCOUNTS for lbl in a.train]
