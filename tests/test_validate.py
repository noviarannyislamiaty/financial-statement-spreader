from spreader.extract import extract_pdf
from spreader.spread import build_spread
from spreader.validate import has_errors, validate


def _findings(pdf):
    return validate(build_spread(extract_pdf(pdf)))


def test_clean_statements_pass(generated):
    for g in generated:
        assert not has_errors(_findings(g["pdf"])), g["spec"].name


def test_planted_total_assets_error_is_caught(make_pdf):
    fin, _ = make_pdf(0, name="a.pdf")
    ta = fin.get("BS.TA", 2025)
    fin, pdf = make_pdf(0, overrides={("BS.TA", 2025): ta + 250_000}, name="bad.pdf")
    f = _findings(pdf)
    errs = [x for x in f if x.severity == "error"]
    assert errs and all(x.year == 2025 for x in errs)
    assert any(x.check == "balance" for x in errs)


def test_planted_subtotal_error_is_caught(make_pdf):
    fin, _ = make_pdf(1, name="a.pdf")
    tca = fin.get("BS.TCA", 2024)
    _, pdf = make_pdf(1, overrides={("BS.TCA", 2024): tca - 9_000}, name="b.pdf")
    errs = [x for x in _findings(pdf) if x.severity == "error"]
    assert any(x.check == "subtotal" and x.year == 2024 and "current assets" in x.message.lower()
               for x in errs)


def test_planted_income_statement_error_is_caught(make_pdf):
    fin, _ = make_pdf(2, name="a.pdf")
    _, pdf = make_pdf(2, overrides={("IS.NI", 2023): fin.get("IS.NI", 2023) + 500_000}, name="b.pdf")
    errs = [x for x in _findings(pdf) if x.severity == "error"]
    assert any(x.check == "subtotal" and x.year == 2023 and "Net income" in x.message for x in errs)


def test_rounding_within_tolerance_is_not_an_error(make_pdf):
    fin, _ = make_pdf(0, name="a.pdf")
    # one unit off in a statement presented in thousands = rounding
    _, pdf = make_pdf(0, overrides={("BS.TA", 2023): fin.get("BS.TA", 2023) + 1_000}, name="b.pdf")
    assert not has_errors(_findings(pdf))


def test_negative_revenue_fails_sign_check(make_pdf):
    fin, _ = make_pdf(1, name="a.pdf")  # layout B prints negatives with a minus sign
    rev = fin.get("IS.REV", 2025)
    _, pdf = make_pdf(1, overrides={("IS.REV", 2025): -rev, ("IS.GP", 2025): -rev - fin.get("IS.COGS", 2025)},
                      name="b.pdf")
    assert any(x.check == "sign" and "Revenue" in x.message for x in _findings(pdf))


def test_validation_catches_a_mapping_mistake(tmp_path):
    """'Trade debtors' is a known mapper miss (read as debt). The subtotal
    checks must surface it instead of letting a wrong spread through."""
    from spreader.synth import DEFAULT_COMPANIES, choose_labels, generate_financials, render_pdf

    spec = DEFAULT_COMPANIES[0]
    labels = choose_labels(spec)
    labels["BS.AR"] = "Trade debtors"
    pdf = tmp_path / "miss.pdf"
    render_pdf(generate_financials(spec), pdf, labels=labels)
    f = _findings(pdf)
    assert has_errors(f)
    assert any(x.check == "subtotal" for x in f)
