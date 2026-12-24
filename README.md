# Financial Statement Spreader & Ratio Analyzer

Turns borrower financial-statement PDFs into a standardised credit spread, checks that the numbers hold together, computes lending ratios and covenant tests, and writes an analyst-ready Excel workbook.

> **All data is synthetic.** Northwind Ridge Capital and every borrower in this repo are fictional. Statements are generated in code with `reportlab`.

## The client problem

Northwind Ridge Capital (fictional), a mid-market lender, receives annual statements from borrowers as PDFs. Every borrower words its line items differently ("Turnover", "Revenue from contracts with customers", "Net sales"), uses different units (dollars or thousands), puts years in different orders, shows expenses as `(1,234)` or `1,234`, and sometimes leaves out subtotals such as gross profit. Analysts re-key these numbers into a spreadsheet by hand. That costs about an hour per borrower and introduces typos that nobody notices until a covenant test comes out wrong.

## The solution

A Python pipeline that:

1. **Extracts** every numeric line from the PDF text (pdfplumber, with a pypdf fallback). It detects the statement type, the year header (ascending or descending, `2025` or `FY2025`), the unit caption, note-reference columns, parentheses and dash-for-zero.
2. **Maps** each raw label to a 29-account standard chart of accounts in three layers: exact match, then ordered accounting keyword rules that use statement and section context, then fuzzy string/token similarity. An optional **LLM adapter** gives a second opinion on low-confidence lines. It accepts any `complete(prompt) -> str` client, and its answers are checked against the chart of accounts before they are used. Without a client, everything runs offline and gives the same output every time.
3. **Validates** the spread: assets = liabilities + equity, every reported subtotal against the sum of its components, sign checks, completeness, and lines that need review.
4. **Computes ratios**: current, quick, debt/equity, debt/EBITDA, DSCR, interest coverage, gross/EBITDA/operating/net margins, ROA/ROE on average balances, and revenue growth. It also flags multi-year deteriorating trends.
5. **Tests covenants** (min DSCR 1.25x, min current ratio 1.20x, max D/E 2.5x, max debt/EBITDA 3.5x, min interest coverage 2.5x) with PASS / WATCH (within 10 %) / BREACH.
6. **Exports** a formatted Excel workbook (summary, one spread sheet per borrower, covenants, checks, mapping audit trail), CSVs and PNG charts. An optional **FastAPI** endpoint returns the same result as JSON.

## Architecture

```mermaid
flowchart LR
    A[Borrower PDF] --> B[extract.py<br/>lines, years, units, sections]
    B --> C[mapping.py<br/>exact -> rules -> fuzzy]
    C -. low confidence .-> L[LLMMapper<br/>optional, validated]
    L -.-> C
    C --> D[spread.py<br/>standard spread, derive missing subtotals]
    D --> E[validate.py<br/>balance, subtotal, sign checks]
    D --> F[ratios.py<br/>ratios, trends, covenants]
    E --> G[export.py<br/>Excel + PNG charts]
    F --> G
    D --> H[api.py<br/>FastAPI /spread]
```

```
spreader/
  coa.py        standard chart of accounts, known + held-out label wording, subtotal rules
  synth.py      synthetic company financials + PDF rendering in 3 layouts
  extract.py    PDF text -> raw lines
  mapping.py    Mapper (exact/rule/fuzzy), LLMMapper adapter, evaluation helpers
  blindset.py   second held-out label set written after the rules were frozen
  spread.py     build the standardised spread + mapping audit trail
  validate.py   integrity checks
  ratios.py     ratios, trend flags, covenant tests
  export.py     Excel workbook and charts
  pipeline.py   end-to-end processing and the demo
  cli.py        python -m spreader demo | spread | eval
  api.py        optional FastAPI service
```

## How to run

```bash
python3 -m pip install -r requirements.txt
python3 -m spreader demo                 # generate PDFs, spread them, write Excel + charts
python3 -m spreader spread data/pdfs/*.pdf --out outputs/my_spread.xlsx
python3 -m spreader eval                 # label-mapping accuracy
python3 -m pytest -q                     # 81 tests
uvicorn spreader.api:app --port 8000     # optional API
curl -X POST --data-binary @data/pdfs/bluefinch-tooling-co.pdf \
     -H 'Content-Type: application/pdf' localhost:8000/spread
```

To use an LLM for low-confidence lines, pass any client object that has a `complete(prompt)` method:

```python
from spreader.mapping import LLMMapper
from spreader.pipeline import process_pdf
result = process_pdf("statement.pdf", mapper=LLMMapper(my_client))
```

## Measured results (from `python3 -m spreader demo`)

Six fictional borrowers, three fiscal years each (2023 to 2025), across three PDF layouts. 51 of the 174 line labels in the PDFs use held-out wording that is not in the mapper's known list.

| Metric | Result |
|---|---|
| PDFs processed | 6 (plus 1 with a planted error) |
| Raw lines extracted | 172, 0 flagged for review |
| Spread cells equal to ground truth (29 accounts x 3 years x 6 borrowers) | **522 / 522 (100 %)** |
| Planted error (total assets overstated by USD 250,000 in FY2025) | **caught**: 3 error findings, all in FY2025 |
| Label mapping, held-out list v1 (100 labels): rules + fuzzy / fuzzy only | 98.0 % / 65.0 % |
| Label mapping, blind list v2 (36 labels): rules + fuzzy / fuzzy only | **83.3 %** / 72.2 % |
| Runtime (extract + map + check, 6 PDFs) | about 0.5 s |

Latest-year covenant picture produced by the demo:

| Borrower (fictional) | DSCR | Debt/EBITDA | Result |
|---|---|---|---|
| Quillmere Software | 4.63x | 0.83x | pass |
| Bluefinch Tooling | 2.78x | 1.47x | pass |
| Emberline Clinics | 2.18x | 1.83x | pass; current ratio falling 3 years in a row |
| Harrowgate Fresh Foods | 1.26x | 3.30x | WATCH on DSCR, leverage and interest cover |
| Saltmarsh Logistics | 1.01x | 3.92x | BREACH on 4 covenants, 7 deteriorating trends |
| Copperleaf Home Goods | 1.01x | 3.75x | BREACH on 3 covenants, 7 deteriorating trends |

![DSCR by borrower](docs/dscr_by_borrower.png)
![Leverage trend](docs/leverage_trend.png)
![Mapping accuracy](docs/mapping_accuracy.png)

Outputs: `outputs/spread_workbook.xlsx`, `outputs/spread_long.csv`, `outputs/ratios.csv`, `outputs/demo_metrics.json`. Inputs and ground truth: `data/pdfs/*.pdf`, `data/ground_truth.csv`, `data/pdf_labels_used.csv`, `data/mapping_eval_labels.csv`.

### Read the accuracy numbers honestly

- The keyword rules were written while the v1 held-out list was visible, so **98 % on v1 is optimistic**. The v2 "blind" list was written after the rules were frozen, and **83.3 % is the realistic figure** for new wording. Two of its six misses fall below the confidence threshold and are flagged for review. The other four are confident mistakes.
- Confident mistakes are what the validation layer is for. One test feeds the known miss "Trade debtors" (read as debt) into a PDF, and the subtotal checks catch it. A mismapping that moves an amount between accounts that roll up into the same subtotal would **not** be caught.
- 100 % cell accuracy reflects clean, digitally generated PDFs. Scanned documents would need OCR, which is not included.

## What is tested / what is not

**Tested (81 pytest tests, all passing):**
- Number parsing (parentheses, minus signs, dashes, decimals), unit detection, note-column handling, section detection, ascending and descending year columns.
- Mapping: 100 % on known wording, accuracy floors on both held-out lists, no overlap between the training and held-out sets, and 12 tricky labels (for example "Earnings before interest and taxes" goes to EBIT, not pre-tax income, and "Provisions" goes to the balance sheet while "Provision for taxes" goes to the income statement).
- LLM adapter with a **fake client**: fixes an unmapped line, rejects unknown or wrong-statement codes, survives non-JSON replies, accepts fenced JSON, and is not called when every line is confident.
- Validation: clean statements pass, rounding is tolerated, planted balance, subtotal, income-statement and sign errors are caught, and a mapping mistake is caught.
- Ratio math against hand calculations, average-balance returns, NaN on zero denominators, negative equity counted as a breach, covenant PASS/WATCH/BREACH boundaries, trend flags.
- End to end: PDF to spread equals ground truth for every borrower, PDF to Excel values, CLI, FastAPI endpoints, and the full demo run.

**Not tested:**
- **No real LLM is called.** The adapter has only been exercised with a stub client, and no API key is used anywhere.
- Real-world borrower PDFs, scanned or image-only PDFs, multi-column or rotated layouts, statements split across pages, and non-English statements.
- Cash-flow statements. DSCR uses `EBITDA / (interest + current portion of debt)` as a proxy for scheduled debt service, because no loan amortisation schedule is available.
- The API has no authentication or rate limiting. It is a demo endpoint.
