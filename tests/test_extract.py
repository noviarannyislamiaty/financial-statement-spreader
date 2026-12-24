import pytest

from spreader.extract import detect_unit, extract_pdf, extract_text_pages, parse_number, split_line


@pytest.mark.parametrize("tok,expected", [
    ("1,234", 1234.0), ("(1,234)", -1234.0), ("-56", -56.0), ("-", 0.0),
    ("\u2014", 0.0), ("12.5", 12.5), ("FY2025", None), ("Revenue", None),
])
def test_parse_number(tok, expected):
    assert parse_number(tok) == expected


@pytest.mark.parametrize("text,mult", [
    ("(in thousands of US dollars)", 1000.0), ("USD '000", 1000.0),
    ("Amounts in US dollars", 1.0), ("(in millions)", 1_000_000.0),
])
def test_detect_unit(text, mult):
    assert detect_unit(text) == mult


def test_split_line_drops_note_reference():
    label, nums = split_line("Long-term borrowings 12 16,840 16,276 15,975", 3)
    assert label == "Long-term borrowings"
    assert nums == [16840, 16276, 15975]


def test_split_line_keeps_commas_in_label():
    label, nums = split_line("Property, plant and equipment, net 1 2 3", 3)
    assert label == "Property, plant and equipment, net"


def test_split_line_rejects_section_header():
    assert split_line("Current assets:", 3) is None


def test_split_line_rejects_too_few_numbers():
    assert split_line("Revenue 100", 3) is None


def test_extract_years_units_and_statements(generated):
    for g in generated:
        doc = extract_pdf(g["pdf"])
        assert doc.years == [2023, 2024, 2025]
        assert {ln.statement for ln in doc.lines} == {"IS", "BS"}
        assert doc.warnings == []
        expected_unit = 1.0 if g["spec"].layout == "C" else 1000.0
        assert doc.unit_multiplier == expected_unit
        assert doc.company == g["spec"].name


def test_descending_year_columns_are_aligned(generated):
    g = next(x for x in generated if x["spec"].layout == "B")
    doc = extract_pdf(g["pdf"])
    first = doc.lines[0]  # revenue line
    for y in (2023, 2024, 2025):
        assert first.values[y] == g["fin"].get("IS.REV", y)


def test_sections_detected(generated):
    g = next(x for x in generated if x["spec"].layout == "A")
    doc = extract_pdf(g["pdf"])
    sections = {ln.section for ln in doc.lines if ln.statement == "BS"}
    assert {"current", "noncurrent", "equity"} <= sections


def test_page_without_year_header_warns():
    doc = extract_text_pages(["Some Co\nBalance Sheet\nCash 1 2 3"])
    assert any("no year header" in w for w in doc.warnings)
    assert doc.lines == []
