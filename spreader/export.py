"""Excel spread workbook and PNG charts."""
from __future__ import annotations

import math
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .coa import ACCOUNTS, BY_CODE
from .ratios import PERCENT_RATIOS, RATIO_LABELS

HEADER_FILL = PatternFill("solid", fgColor="1B3A5C")
HEADER_FONT = Font(bold=True, color="FFFFFF")
SUBTOTAL_FILL = PatternFill("solid", fgColor="EEF3F8")
STATUS_FILL = {"PASS": PatternFill("solid", fgColor="D9F2DD"),
               "WATCH": PatternFill("solid", fgColor="FFF1C2"),
               "BREACH": PatternFill("solid", fgColor="F8D0D0")}
THIN = Side(style="thin", color="C2C2C2")
NUM = '#,##0;(#,##0);"-"'


def _sheet_title(name: str) -> str:
    bad = '[]:*?/\\'
    clean = "".join(ch for ch in name if ch not in bad).replace("(fictional)", "").strip()
    return clean[:31]


def _header(ws, row: int, values: list) -> None:
    for j, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=j, value=v)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _autowidth(ws, widths: dict[int, int]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def write_workbook(results: list[dict], path: str | Path) -> Path:
    """``results`` items come from :func:`spreader.pipeline.process_pdf`."""
    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"
    summary["A1"] = "Northwind Ridge Capital (fictional) - borrower spread summary"
    summary["A1"].font = Font(bold=True, size=13)
    summary["A2"] = "Synthetic demo data. All companies are fictional."
    summary["A2"].font = Font(italic=True, color="666666")
    cols = ["Company", "Latest FY", "Revenue (USD)", "EBITDA (USD)", "DSCR (x)",
            "Debt/EBITDA (x)", "Current ratio (x)", "Validation errors", "Lines for review",
            "Covenant breaches", "Covenant watch", "Overall"]
    _header(summary, 4, cols)
    r = 5
    for res in results:
        sp, ratios = res["spread"], res["ratios"]
        y = max(sp.years)
        latest = [c for c in res["covenants"] if c.year == y]
        breaches = sum(c.status == "BREACH" for c in latest)
        watch = sum(c.status == "WATCH" for c in latest)
        errors = sum(f.severity == "error" for f in res["findings"])
        review = sum(1 for a in sp.audit if a["needs_review"])
        overall = "BREACH" if breaches else ("WATCH" if watch or errors or review else "PASS")
        row = [sp.company, y, sp.get("IS.REV", y), ratios["ebitda"][y], ratios["dscr"][y],
               ratios["debt_to_ebitda"][y], ratios["current_ratio"][y], errors, review,
               breaches, watch, overall]
        for j, v in enumerate(row, start=1):
            if isinstance(v, float) and math.isnan(v):
                v = "n/a"
            c = summary.cell(row=r, column=j, value=v)
            if j in (3, 4):
                c.number_format = NUM
            elif j in (5, 6, 7):
                c.number_format = "0.00"
        summary.cell(row=r, column=12).fill = STATUS_FILL[overall]
        r += 1
    _autowidth(summary, {1: 40, 2: 10, 3: 16, 4: 16, 5: 10, 6: 14, 7: 14, 8: 12, 9: 12,
                         10: 12, 11: 12, 12: 10})
    summary.freeze_panes = "B5"

    for res in results:
        sp = res["spread"]
        ws = wb.create_sheet(_sheet_title(sp.company))
        ws["A1"] = sp.company
        ws["A1"].font = Font(bold=True, size=12)
        ws["A2"] = f"Source: {res['source']} | units in source x{res['unit']:,.0f} | spread in USD"
        ws["A2"].font = Font(italic=True, color="666666")
        years = sorted(sp.years)
        _header(ws, 4, ["Code", "Standard account"] + [f"FY{y}" for y in years] + ["Source"])
        r = 5
        for stmt, title in (("IS", "INCOME STATEMENT"), ("BS", "BALANCE SHEET")):
            ws.cell(row=r, column=1, value=title).font = Font(bold=True, color="1B3A5C")
            r += 1
            for acc in [a for a in ACCOUNTS if a.statement == stmt]:
                ws.cell(row=r, column=1, value=acc.code)
                ws.cell(row=r, column=2, value=acc.name)
                for j, y in enumerate(years, start=3):
                    c = ws.cell(row=r, column=j, value=sp.get(acc.code, y))
                    c.number_format = NUM
                ws.cell(row=r, column=3 + len(years),
                        value="derived" if acc.code in sp.derived else "reported")
                if acc.kind == "subtotal":
                    for j in range(1, 4 + len(years)):
                        ws.cell(row=r, column=j).fill = SUBTOTAL_FILL
                        ws.cell(row=r, column=j).font = Font(bold=True)
                        ws.cell(row=r, column=j).border = Border(top=THIN)
                r += 1
            r += 1
        ws.cell(row=r, column=1, value="RATIOS").font = Font(bold=True, color="1B3A5C")
        r += 1
        for key, label in RATIO_LABELS.items():
            ws.cell(row=r, column=2, value=label)
            for j, y in enumerate(years, start=3):
                v = res["ratios"][key][y]
                c = ws.cell(row=r, column=j, value=None if math.isnan(v) else v)
                c.number_format = "0.0%" if key in PERCENT_RATIOS else (NUM if key == "ebitda" else "0.00")
            r += 1
        _autowidth(ws, {1: 10, 2: 44, 3: 15, 4: 15, 5: 15, 6: 10})
        ws.freeze_panes = "C5"

    cov = wb.create_sheet("Covenants")
    _header(cov, 1, ["Company", "Covenant", "Metric", "Test", "Threshold", "FY", "Actual",
                     "Headroom", "Status"])
    r = 2
    for res in results:
        for cr in res["covenants"]:
            vals = [res["spread"].company, cr.covenant.name, cr.covenant.metric, cr.covenant.op,
                    cr.covenant.threshold, cr.year,
                    None if math.isnan(cr.value) else cr.value,
                    None if math.isnan(cr.headroom) else cr.headroom, cr.status]
            for j, v in enumerate(vals, start=1):
                c = cov.cell(row=r, column=j, value=v)
                if j in (5, 7):
                    c.number_format = "0.00"
                if j == 8:
                    c.number_format = "0.0%"
            cov.cell(row=r, column=9).fill = STATUS_FILL[cr.status]
            r += 1
    _autowidth(cov, {1: 40, 2: 28, 3: 18, 4: 6, 5: 10, 6: 8, 7: 10, 8: 10, 9: 10})
    cov.auto_filter.ref = f"A1:I{r - 1}"

    chk = wb.create_sheet("Checks")
    _header(chk, 1, ["Company", "Check", "Severity", "FY", "Message"])
    r = 2
    for res in results:
        for f in res["findings"]:
            for j, v in enumerate([res["spread"].company, f.check, f.severity, f.year, f.message], 1):
                chk.cell(row=r, column=j, value=v)
            r += 1
        for flag in res["trend_flags"]:
            for j, v in enumerate([res["spread"].company, "trend", "warning", None, flag], 1):
                chk.cell(row=r, column=j, value=v)
            r += 1
    if r == 2:
        chk.cell(row=2, column=1, value="No findings")
    _autowidth(chk, {1: 40, 2: 12, 3: 10, 4: 8, 5: 90})

    aud = wb.create_sheet("Mapping audit")
    _header(aud, 1, ["Company", "Page", "Statement", "Section", "Raw label", "Mapped code",
                     "Standard account", "Method", "Confidence", "Needs review", "Note"])
    r = 2
    for res in results:
        for a in res["spread"].audit:
            vals = [res["spread"].company, a["page"], a["statement"], a["section"], a["raw_label"],
                    a["code"], a["standard_name"], a["method"], a["confidence"],
                    "YES" if a["needs_review"] else "", a["note"]]
            for j, v in enumerate(vals, start=1):
                aud.cell(row=r, column=j, value=v)
            if a["needs_review"]:
                aud.cell(row=r, column=10).fill = STATUS_FILL["WATCH"]
            r += 1
    _autowidth(aud, {1: 36, 2: 6, 3: 9, 4: 11, 5: 44, 6: 11, 7: 34, 8: 8, 9: 11, 10: 12, 11: 28})
    aud.auto_filter.ref = f"A1:K{r - 1}"

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ------------------------------------------------------------------ charts
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
CRITICAL, GOOD = "#dc3c3d", "#257de0"


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _short(name: str) -> str:
    return name.replace(" (fictional)", "").split(" ")[0]


def chart_dscr(results: list[dict], path: str | Path, threshold: float = 1.25) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names, vals = [], []
    for res in results:
        y = max(res["spread"].years)
        names.append(_short(res["spread"].company))
        vals.append(res["ratios"]["dscr"][y])
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    names = [names[i] for i in order]
    vals = [vals[i] for i in order]
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    colors = [CRITICAL if v < threshold else GOOD for v in vals]
    bars = ax.barh(names, vals, color=colors, height=0.55, edgecolor="white", linewidth=2)
    ax.axvline(threshold, color=INK, linestyle="--", linewidth=1.2)
    ax.text(threshold, -0.62, f"  covenant min {threshold:.2f}x", color=INK,
            fontsize=9, va="center")
    for b, v in zip(bars, vals):
        tag = "BREACH" if v < threshold else ("WATCH" if v < threshold * 1.10 else "")
        ax.text(v + 0.05, b.get_y() + b.get_height() / 2, f"{v:.2f}x  {tag}", va="center",
                fontsize=9, color=INK)
    _style(ax)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_xlabel("DSCR = EBITDA / (interest + current debt), latest fiscal year", color=INK2, fontsize=9)
    ax.set_title("Debt service coverage by borrower (FY latest)", loc="left", color=INK,
                 fontsize=12, fontweight="bold")
    ax.set_xlim(0, max(vals) * 1.25)
    ax.set_ylim(-0.9, len(vals) - 0.5)
    fig.text(0.01, 0.01, "Synthetic data - fictional borrowers", color=INK2, fontsize=7)
    fig.tight_layout()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def chart_leverage_trend(results: list[dict], path: str | Path, threshold: float = 3.5) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 4.4), dpi=150)
    for i, res in enumerate(results):
        r = res["ratios"]["debt_to_ebitda"]
        ys = sorted(r)
        vals = [r[y] for y in ys]
        ax.plot(ys, vals, color=SERIES[i % len(SERIES)], linewidth=2, marker="o", markersize=6,
                markeredgecolor="white", markeredgewidth=1.5, label=_short(res["spread"].company))
    ax.axhline(threshold, color=INK, linestyle="--", linewidth=1.2)
    ax.text(ax.get_xlim()[0], threshold, f" covenant max {threshold:.1f}x", color=INK,
            fontsize=9, va="bottom")
    _style(ax)
    ax.set_xticks(sorted(results[0]["spread"].years))
    ax.set_ylabel("Debt / EBITDA (x)", color=INK2, fontsize=9)
    ax.set_title("Leverage trend, debt / EBITDA by borrower", loc="left", color=INK,
                 fontsize=12, fontweight="bold")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper left", bbox_to_anchor=(0, -0.12))
    fig.text(0.01, 0.01, "Synthetic data - fictional borrowers", color=INK2, fontsize=7)
    fig.tight_layout()
    path = Path(path)
    fig.savefig(path)
    plt.close(fig)
    return path


def chart_mapping_accuracy(stats: dict[str, float], path: str | Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = list(stats)
    vals = [stats[k] * 100 for k in labels]
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    bars = ax.barh(labels, vals, color=SERIES[0], height=0.5, edgecolor="white", linewidth=2)
    for b, v in zip(bars, vals):
        ax.text(v + 1, b.get_y() + b.get_height() / 2, f"{v:.1f}%", va="center", fontsize=9, color=INK)
    _style(ax)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_xlim(0, 110)
    ax.invert_yaxis()
    ax.set_xlabel("Labels mapped to the correct standard account (%)", color=INK2, fontsize=9)
    ax.set_title("Label-mapping accuracy on wording the mapper never saw", loc="left",
                 color=INK, fontsize=12, fontweight="bold")
    fig.text(0.01, 0.01, "* keyword rules were written while the v1 list was visible; "
             "v2 was written after the rules were frozen (the honest number).",
             color=INK2, fontsize=7)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path = Path(path)
    fig.savefig(path)
    plt.close(fig)
    return path
