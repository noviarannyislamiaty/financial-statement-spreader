import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from spreader.api import app
from spreader.cli import main
from spreader.export import write_workbook
from spreader.pipeline import cell_accuracy, process_pdf, run_demo
from spreader.synth import DEFAULT_COMPANIES, generate_financials


def test_every_spread_cell_matches_ground_truth(generated):
    for g in generated:
        ok, total = cell_accuracy(process_pdf(g["pdf"]), g["fin"])
        assert ok == total, g["spec"].name


def test_missing_gross_profit_is_derived(generated):
    g = next(x for x in generated if x["spec"].layout == "C")
    sp = process_pdf(g["pdf"])["spread"]
    assert "IS.GP" in sp.derived
    assert sp.get("IS.GP", 2025) == g["fin"].get("IS.GP", 2025)


def test_service_company_has_zero_inventory(generated):
    g = next(x for x in generated if not x["spec"].has_inventory)
    sp = process_pdf(g["pdf"])["spread"]
    assert all(sp.get("BS.INV", y) == 0 for y in sp.years)


def test_pdf_to_excel(generated, tmp_path):
    results = [process_pdf(g["pdf"]) for g in generated]
    out = write_workbook(results, tmp_path / "spread.xlsx")
    wb = load_workbook(out)
    assert {"Summary", "Covenants", "Checks", "Mapping audit"} <= set(wb.sheetnames)
    assert len(wb.sheetnames) == 4 + len(generated)
    ws = wb[wb.sheetnames[1]]  # first borrower sheet
    rows = {r[0]: r for r in ws.iter_rows(min_row=5, values_only=True) if r[0]}
    fin = generated[0]["fin"]
    assert rows["IS.REV"][2:5] == tuple(fin.get("IS.REV", y) for y in (2023, 2024, 2025))
    assert rows["BS.TA"][4] == fin.get("BS.TA", 2025)
    statuses = {r[8] for r in wb["Covenants"].iter_rows(min_row=2, values_only=True)}
    assert statuses <= {"PASS", "WATCH", "BREACH"}


def test_stressed_borrowers_breach_and_healthy_ones_do_not(generated):
    latest = {}
    for g in generated:
        res = process_pdf(g["pdf"])
        latest[g["spec"].name] = [c for c in res["covenants"] if c.year == 2025 and c.status == "BREACH"]
    assert latest["Saltmarsh Logistics Group (fictional)"]
    assert latest["Copperleaf Home Goods LLC (fictional)"]
    assert not latest["Quillmere Software Inc. (fictional)"]
    assert not latest["Bluefinch Tooling Co. (fictional)"]


def test_generation_is_deterministic():
    a = generate_financials(DEFAULT_COMPANIES[3])
    b = generate_financials(DEFAULT_COMPANIES[3])
    assert a.values == b.values


def test_generated_statements_balance():
    for spec in DEFAULT_COMPANIES:
        fin = generate_financials(spec)
        for y in fin.years:
            assert fin.get("BS.TA", y) == fin.get("BS.TL", y) + fin.get("BS.TE", y)


def test_cli_spread(generated, tmp_path, capsys):
    out = tmp_path / "cli.xlsx"
    assert main(["spread", str(generated[0]["pdf"]), "--out", str(out)]) == 0
    assert out.exists()
    assert "DSCR" in capsys.readouterr().out


def test_cli_eval(capsys):
    assert main(["eval"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["blind_v2/rules"] > data["blind_v2/fuzzy"]


def test_api_health_and_spread(generated):
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    body = generated[1]["pdf"].read_bytes()
    r = client.post("/spread", content=body, headers={"Content-Type": "application/pdf"})
    assert r.status_code == 200
    data = r.json()
    assert data["company"] == generated[1]["spec"].name
    assert data["spread"]["IS.REV"]["2025"] == generated[1]["fin"].get("IS.REV", 2025)
    assert not [f for f in data["findings"] if f["severity"] == "error"]


def test_api_rejects_non_pdf():
    r = TestClient(app).post("/spread", content=b"hello", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415


@pytest.mark.slow
def test_full_demo_run(tmp_path):
    m = run_demo(tmp_path)
    assert m["pdfs_processed"] == 6
    assert m["spread_cell_accuracy"] == 1.0
    assert m["planted_error_caught"] is True
    for name in ("dscr_by_borrower.png", "leverage_trend.png", "mapping_accuracy.png"):
        assert (tmp_path / "docs" / name).stat().st_size > 10_000
    assert (tmp_path / "outputs" / "spread_workbook.xlsx").exists()
