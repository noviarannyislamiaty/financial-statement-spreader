"""Command line: ``python -m spreader demo | spread <pdf...> | eval``."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="spreader", description="Financial statement spreader")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="generate synthetic PDFs, spread them, write Excel + charts")
    d.add_argument("--root", default=".", help="project root for data/, outputs/, docs/")
    s = sub.add_parser("spread", help="spread one or more statement PDFs")
    s.add_argument("pdfs", nargs="+")
    s.add_argument("--out", default="outputs/spread.xlsx")
    sub.add_parser("eval", help="label-mapping accuracy on held-out wording")
    a = p.parse_args(argv)

    if a.cmd == "demo":
        from .pipeline import run_demo

        m = run_demo(a.root)
        print(f"PDFs processed            : {m['pdfs_processed']}")
        print(f"Raw lines extracted       : {m['raw_lines_extracted']} "
              f"({m['lines_flagged_for_review']} flagged for review)")
        print(f"Spread cells = truth      : {m['spread_cells_matching_ground_truth']} "
              f"({m['spread_cell_accuracy']:.2%})")
        print(f"Planted error caught      : {m['planted_error_caught']}")
        for k in ("mapping_heldout_v1", "mapping_blind_v2"):
            r, f = m[k]["rules"], m[k]["fuzzy"]
            print(f"{k:26s}: rules+fuzzy {r['accuracy']:.1%} ({r['correct']}/{r['n']}), "
                  f"fuzzy only {f['accuracy']:.1%}")
        print("Borrowers (latest FY):")
        for b in m["borrowers"]:
            br = ", ".join(b["breaches"]) or "none"
            print(f"  {b['company'][:42]:42s} DSCR {b['dscr']}  Debt/EBITDA {b['debt_to_ebitda']}"
                  f"  breaches: {br}")
        print("Wrote outputs/spread_workbook.xlsx, outputs/demo_metrics.json, docs/*.png")
        return 0

    if a.cmd == "spread":
        from .export import write_workbook
        from .pipeline import process_pdf

        results = [process_pdf(x) for x in a.pdfs]
        out = write_workbook(results, a.out)
        for res in results:
            sp = res["spread"]
            y = max(sp.years)
            errs = [f.message for f in res["findings"] if f.severity == "error"]
            dscr = res["ratios"]["dscr"][y]
            print(f"{sp.company}: FY{y} DSCR {'n/a' if math.isnan(dscr) else f'{dscr:.2f}'}"
                  f", errors: {len(errs)}")
            for e in errs:
                print(f"   ! {e}")
        print(f"Wrote {out}")
        return 0

    if a.cmd == "eval":
        from .blindset import BLIND_CASES
        from .mapping import Mapper, evaluate, heldout_cases

        out = {}
        for name, cases in (("heldout_v1", heldout_cases()), ("blind_v2", BLIND_CASES)):
            for mode, mapper in (("rules", Mapper()), ("fuzzy", Mapper(use_rules=False))):
                e = evaluate(mapper, cases)
                out[f"{name}/{mode}"] = round(e["accuracy"], 4)
        print(json.dumps(out, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
