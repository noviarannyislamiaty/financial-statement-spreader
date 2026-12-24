import math

import pytest

from spreader.ratios import (NORTHWIND_COVENANTS, Covenant, check_covenants, compute_ratios,
                             trend_flags)
from spreader.spread import Spread


def make_spread(years_vals):
    """years_vals: {year: {code: value}}"""
    values = {}
    for y, d in years_vals.items():
        for c, v in d.items():
            values.setdefault(c, {})[y] = v
    return Spread("Hand Calc Co (fictional)", sorted(years_vals), values, {})


BASE = {
    "IS.REV": 1000, "IS.COGS": 600, "IS.GP": 400, "IS.SGA": 150, "IS.DA": 50, "IS.EBIT": 200,
    "IS.INT": 40, "IS.EBT": 160, "IS.TAX": 40, "IS.NI": 120,
    "BS.CASH": 100, "BS.AR": 150, "BS.INV": 200, "BS.OCA": 50, "BS.TCA": 500,
    "BS.PPE": 400, "BS.ONCA": 100, "BS.TA": 1000,
    "BS.AP": 120, "BS.STD": 60, "BS.ACCR": 70, "BS.TCL": 250, "BS.LTD": 340, "BS.ONCL": 10,
    "BS.TL": 600, "BS.SC": 100, "BS.RE": 300, "BS.TE": 400, "BS.TLE": 1000,
}


@pytest.fixture
def one_year():
    return compute_ratios(make_spread({2025: BASE}))


def test_liquidity_ratios(one_year):
    assert one_year["current_ratio"][2025] == pytest.approx(500 / 250)
    assert one_year["quick_ratio"][2025] == pytest.approx((100 + 150) / 250)


def test_leverage_ratios(one_year):
    assert one_year["debt_to_equity"][2025] == pytest.approx((60 + 340) / 400)
    assert one_year["debt_to_ebitda"][2025] == pytest.approx(400 / 250)


def test_coverage_ratios(one_year):
    assert one_year["ebitda"][2025] == 250
    assert one_year["dscr"][2025] == pytest.approx(250 / (40 + 60))
    assert one_year["interest_coverage"][2025] == pytest.approx(200 / 40)


def test_margins(one_year):
    assert one_year["gross_margin"][2025] == pytest.approx(0.40)
    assert one_year["ebitda_margin"][2025] == pytest.approx(0.25)
    assert one_year["operating_margin"][2025] == pytest.approx(0.20)
    assert one_year["net_margin"][2025] == pytest.approx(0.12)


def test_single_year_returns_use_ending_balances(one_year):
    assert one_year["roa"][2025] == pytest.approx(120 / 1000)
    assert one_year["roe"][2025] == pytest.approx(120 / 400)
    assert math.isnan(one_year["revenue_growth"][2025])


def test_multi_year_returns_use_average_balances():
    y2 = dict(BASE, **{"IS.REV": 1100, "IS.NI": 150, "BS.TA": 1200, "BS.TE": 500})
    r = compute_ratios(make_spread({2024: BASE, 2025: y2}))
    assert r["revenue_growth"][2025] == pytest.approx(0.10)
    assert r["roa"][2025] == pytest.approx(150 / 1100)
    assert r["roe"][2025] == pytest.approx(150 / 450)


def test_zero_denominators_give_nan():
    r = compute_ratios(make_spread({2025: dict(BASE, **{"BS.TCL": 0, "IS.INT": 0, "BS.STD": 0})}))
    assert math.isnan(r["current_ratio"][2025])
    assert math.isnan(r["interest_coverage"][2025])
    assert math.isnan(r["dscr"][2025])


def test_negative_equity_is_undefined_and_breaches():
    r = compute_ratios(make_spread({2025: dict(BASE, **{"BS.TE": -50})}))
    assert math.isnan(r["debt_to_equity"][2025])
    res = [c for c in check_covenants(r) if c.covenant.metric == "debt_to_equity"]
    assert res[0].status == "BREACH"


@pytest.mark.parametrize("value,status", [(1.60, "PASS"), (1.30, "WATCH"), (1.25, "WATCH"),
                                          (1.20, "BREACH")])
def test_minimum_covenant_status(value, status):
    cov = Covenant("Min DSCR", "dscr", ">=", 1.25)
    out = check_covenants({"dscr": {2025: value}}, [cov])
    assert out[0].status == status


@pytest.mark.parametrize("value,status", [(2.0, "PASS"), (3.3, "WATCH"), (3.6, "BREACH")])
def test_maximum_covenant_status(value, status):
    cov = Covenant("Max lev", "debt_to_ebitda", "<=", 3.5)
    assert check_covenants({"debt_to_ebitda": {2025: value}}, [cov])[0].status == status


def test_headroom_sign():
    cov = Covenant("Max lev", "debt_to_ebitda", "<=", 4.0)
    r = check_covenants({"debt_to_ebitda": {2025: 3.0}}, [cov])[0]
    assert r.headroom == pytest.approx(0.25)


def test_default_covenant_set_covers_all_years(one_year):
    assert len(check_covenants(one_year)) == len(NORTHWIND_COVENANTS)


def test_trend_flags_detect_steady_decline():
    ratios = {k: {} for k in ("dscr", "current_ratio", "interest_coverage", "gross_margin",
                              "net_margin", "debt_to_equity", "debt_to_ebitda")}
    for y, d, lev in ((2023, 2.0, 2.0), (2024, 1.6, 2.8), (2025, 1.1, 3.9)):
        ratios["dscr"][y] = d
        ratios["debt_to_ebitda"][y] = lev
        for k in ("current_ratio", "interest_coverage", "gross_margin", "net_margin", "debt_to_equity"):
            ratios[k][y] = 1.0
    flags = trend_flags(ratios)
    assert len(flags) == 2
    assert any("DSCR" in f for f in flags) and any("EBITDA" in f for f in flags)
