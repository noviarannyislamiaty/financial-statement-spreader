"""End-to-end pipeline: PDF -> extracted lines -> mapped spread -> checks -> ratios."""
from __future__ import annotations

import csv
import json
import math
import re
import time
from pathlib import Path

from .blindset import BLIND_CASES
from .coa import BY_CODE
from .export import chart_dscr, chart_leverage_trend, chart_mapping_accuracy, write_workbook
from .extract import extract_pdf
from .mapping import Mapper, evaluate, heldout_cases
from .ratios import NORTHWIND_COVENANTS, check_covenants, compute_ratios, trend_flags
from .spread import build_spread
from .synth import DEFAULT_COMPANIES, generate_financials, render_pdf
from .validate import validate


def process_pdf(path: str | Path, mapper=None, covenants=NORTHWIND_COVENANTS) -> dict:
    path = Path(path)
    doc = extract_pdf(path)
    sp = build_spread(doc, mapper)
    ratios = compute_ratios(sp)
    return {
        "source": path.name,
        "unit": doc.unit_multiplier,
        "extract_warnings": doc.warnings,
        "spread": sp,
        "findings": validate(sp),
        "ratios": ratios,
        "covenants": check_covenants(ratios, covenants),
        "trend_flags": trend_flags(ratios),
    }


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("(fictional)", "")).strip("-")


def generate_dataset(out_dir: str | Path) -> list[dict]:
    """Write one PDF per fictional company plus ground-truth CSVs."""
    out_dir = Path(out_dir)
    (out_dir / "pdfs").mkdir(parents=True, exist_ok=True)
    meta = []
    truth_rows = []
    label_rows = []
    for spec in DEFAULT_COMPANIES:
        fin = generate_financials(spec)
        pdf = out_dir / "pdfs" / f"{slugify(spec.name)}.pdf"
        labels = render_pdf(fin, pdf)
        meta.append({"company": spec.name, "pdf": pdf, "financials": fin, "labels": labels})
        for code, by_year in fin.values.items():
            for y, v in by_year.items():
                truth_rows.append([spec.name, code, BY_CODE[code].name, y, v])
        for code, lbl in labels.items():
            heldout = lbl in BY_CODE[code].heldout
            label_rows.append([spec.name, spec.layout, code, lbl, "heldout" if heldout else "known"])
    with open(out_dir / "ground_truth.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["company", "code", "account", "year", "value_usd"])
        w.writerows(truth_rows)
    with open(out_dir / "pdf_labels_used.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["company", "layout", "code", "label_in_pdf", "label_set"])
        w.writerows(label_rows)
    with open(out_dir / "mapping_eval_labels.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["set", "label", "statement", "section", "expected_code"])
        for c in heldout_cases():
            w.writerow(["heldout_v1", *c])
        for c in BLIND_CASES:
            w.writerow(["blind_v2", *c])
    return meta


def cell_accuracy(result: dict, fin) -> tuple[int, int]:
    """Count account-year cells in the spread that equal ground truth (+/- 1 USD)."""
    sp = result["spread"]
    ok = total = 0
    for code, by_year in fin.values.items():
        for y, v in by_year.items():
            total += 1
            ok += int(abs(sp.get(code, y, float("nan")) - v) <= 1)
    return ok, total


def run_demo(root: str | Path = ".") -> dict:
    root = Path(root)
    data_dir, out_dir, docs_dir = root / "data", root / "outputs", root / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    meta = generate_dataset(data_dir)
    t1 = time.perf_counter()

    results, ok_cells, all_cells, lines, review = [], 0, 0, 0, 0
    for m in meta:
        res = process_pdf(m["pdf"])
        results.append(res)
        ok, tot = cell_accuracy(res, m["financials"])
        ok_cells, all_cells = ok_cells + ok, all_cells + tot
        lines += len(res["spread"].audit)
        review += sum(a["needs_review"] for a in res["spread"].audit)
    t2 = time.perf_counter()

    # planted error: misstate total assets in one year of the first borrower
    first = meta[0]["financials"]
    y = max(first.years)
    bad_pdf = data_dir / "pdfs" / "planted-error-bluefinch.pdf"
    render_pdf(first, bad_pdf, labels=meta[0]["labels"],
               overrides={("BS.TA", y): first.get("BS.TA", y) + 250_000})
    bad = process_pdf(bad_pdf)
    planted_caught = [f.message for f in bad["findings"] if f.severity == "error" and f.year == y]

    write_workbook(results, out_dir / "spread_workbook.xlsx")
    _write_long_csv(results, out_dir)

    heldout = {"rules": evaluate(Mapper(), heldout_cases()),
               "fuzzy": evaluate(Mapper(use_rules=False), heldout_cases())}
    blind = {"rules": evaluate(Mapper(), BLIND_CASES),
             "fuzzy": evaluate(Mapper(use_rules=False), BLIND_CASES)}
    chart_dscr(results, docs_dir / "dscr_by_borrower.png")
    chart_leverage_trend(results, docs_dir / "leverage_trend.png")
    chart_mapping_accuracy({
        "Fuzzy only, held-out v1": heldout["fuzzy"]["accuracy"],
        "Rules + fuzzy, held-out v1*": heldout["rules"]["accuracy"],
        "Fuzzy only, blind v2": blind["fuzzy"]["accuracy"],
        "Rules + fuzzy, blind v2": blind["rules"]["accuracy"],
    }, docs_dir / "mapping_accuracy.png")
    t3 = time.perf_counter()

    borrowers = []
    for res in results:
        sp = res["spread"]
        ly = max(sp.years)
        latest = [c for c in res["covenants"] if c.year == ly]
        borrowers.append({
            "company": sp.company,
            "dscr": _r(res["ratios"]["dscr"][ly]),
            "debt_to_ebitda": _r(res["ratios"]["debt_to_ebitda"][ly]),
            "current_ratio": _r(res["ratios"]["current_ratio"][ly]),
            "breaches": [c.covenant.name for c in latest if c.status == "BREACH"],
            "watch": [c.covenant.name for c in latest if c.status == "WATCH"],
            "validation_errors": sum(f.severity == "error" for f in res["findings"]),
            "trend_flags": res["trend_flags"],
        })
    metrics = {
        "pdfs_processed": len(results),
        "raw_lines_extracted": lines,
        "lines_flagged_for_review": review,
        "spread_cells_matching_ground_truth": f"{ok_cells}/{all_cells}",
        "spread_cell_accuracy": round(ok_cells / all_cells, 4),
        "planted_error_caught": bool(planted_caught),
        "planted_error_findings": planted_caught,
        "mapping_heldout_v1": {k: _eval_summary(v) for k, v in heldout.items()},
        "mapping_blind_v2": {k: _eval_summary(v) for k, v in blind.items()},
        "borrowers": borrowers,
        "seconds": {"generate_pdfs": round(t1 - t0, 2), "extract_map_check": round(t2 - t1, 2),
                    "export_and_charts": round(t3 - t2, 2)},
    }
    (out_dir / "demo_metrics.json").write_text(json.dumps(metrics, indent=2))
    return metrics


def _r(x: float, nd: int = 2):
    return None if math.isnan(x) else round(x, nd)


def _eval_summary(e: dict) -> dict:
    return {"n": e["n"], "correct": e["correct"], "accuracy": round(e["accuracy"], 4),
            "errors_flagged_for_review": e["errors_flagged_for_review"],
            "errors": [list(x) for x in e["errors"]]}


def _write_long_csv(results: list[dict], out_dir: Path) -> None:
    with open(out_dir / "spread_long.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["company", "code", "account", "year", "value_usd", "source"])
        for res in results:
            sp = res["spread"]
            for code in BY_CODE:
                for y in sorted(sp.years):
                    w.writerow([sp.company, code, BY_CODE[code].name, y, round(sp.get(code, y), 2),
                                "derived" if code in sp.derived else "reported"])
    with open(out_dir / "ratios.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["company", "ratio", "year", "value"])
        for res in results:
            for k, by_year in res["ratios"].items():
                for y, v in sorted(by_year.items()):
                    w.writerow([res["spread"].company, k, y, "" if math.isnan(v) else round(v, 4)])
