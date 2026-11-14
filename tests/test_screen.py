from datetime import date
from decimal import Decimal

import pytest

from quantin import measures, screen, store
from tests.factories import balance_sheet, companyfacts, fact, merge, submission

AS_OF = date(2024, 6, 1)
M = 1_000_000


def add_company(con, cik, ticker, *, sic=3571, country="NY", extra_us=None, extra_dei=None,
                end="2024-03-31", filed="2024-05-10", form="10-Q", **bs):
    us, dei = balance_sheet(end, filed, f"acc{cik}", form=form, **bs)
    if extra_us:
        us = merge(us, extra_us)
    if extra_dei:
        dei = merge(dei, extra_dei)
    store.load_companyfacts_doc(con, companyfacts(cik, us, dei, name=f"Co {ticker}"))
    store.load_submission_doc(con, submission(cik, f"Co {ticker}", sic, [ticker], country))


REVENUE = {"Revenues": {"USD": [fact(30 * M, "2023-12-31", "2024-03-01", "k",
                                     start="2023-01-01")]}}


@pytest.fixture
def con():
    return store.connect(":memory:")


def test_measures_arithmetic(con):
    add_company(con, 1, "AAA", current_assets=100 * M, liabilities=20 * M, cash=60 * M,
                shares=10 * M, preferred=5 * M, sti=4 * M, debt=8 * M)
    m = measures.compute(con, 1, AS_OF)
    assert m.ncav == 75 * M             # 100 - 20 - 5
    assert m.net_cash == 56 * M         # 60 + 4 - 8
    assert isinstance(m.ncav, Decimal)


def test_liabilities_fallback_and_same_period_rule(con):
    us = {
        "AssetsCurrent": {"USD": [fact(100 * M, "2024-03-31", "2024-05-10", "q", "10-Q")]},
        "LiabilitiesAndStockholdersEquity": {"USD": [fact(150 * M, "2024-03-31", "2024-05-10", "q", "10-Q")]},
        "StockholdersEquity": {"USD": [fact(110 * M, "2024-03-31", "2024-05-10", "q", "10-Q")]},
        # An older total-liabilities figure must NOT be mixed with the newer balance sheet.
        "Liabilities": {"USD": [fact(5 * M, "2023-12-31", "2024-03-01", "k")]},
    }
    store.load_companyfacts_doc(con, companyfacts(2, us))
    m = measures.compute(con, 2, AS_OF)
    assert m.liabilities == 40 * M
    assert any("derived" in n for n in m.notes)


def test_screen_includes_net_net_and_excludes_fair_value(con):
    add_company(con, 1, "CHEAP", current_assets=100 * M, liabilities=20 * M, cash=60 * M,
                shares=10 * M, extra_us=REVENUE)
    add_company(con, 2, "FAIR", current_assets=100 * M, liabilities=20 * M, cash=60 * M,
                shares=10 * M, extra_us=REVENUE)
    prices = {"CHEAP": screen.Price(Decimal(5), Decimal(500_000)),    # cap 50M vs NCAV 80M
              "FAIR": screen.Price(Decimal(10), Decimal(500_000))}    # cap 100M
    rows = screen.run(con, AS_OF, prices)
    assert [r.ticker for r in rows] == ["CHEAP"]
    r = rows[0]
    assert r.passes == "2/3 NCAV + net cash"
    assert r.price_to_ncav == Decimal(50) / Decimal(80)


def test_boundary_exactly_two_thirds_passes(con):
    add_company(con, 1, "EDGE", current_assets=90 * M, liabilities=0, cash=0, shares=10 * M,
                extra_us=REVENUE)
    rows = screen.run(con, AS_OF, {"EDGE": screen.Price(Decimal(6), Decimal(10**6))})  # 60M = 2/3 of 90M
    assert len(rows) == 1


def test_cheap_but_not_cheap_enough_is_excluded(con):
    """Market value at 0.8x NCAV, with net cash below market value: no margin of safety."""
    add_company(con, 1, "MEH", current_assets=100 * M, liabilities=20 * M, cash=30 * M,
                shares=10 * M, extra_us=REVENUE)
    assert screen.run(con, AS_OF, {"MEH": screen.Price(Decimal("6.4"), Decimal(10**6))}) == []


def test_excludes_banks_stale_and_tiny(con):
    kw = dict(current_assets=100 * M, liabilities=20 * M, cash=60 * M, shares=10 * M)
    add_company(con, 1, "BANK", sic=6022, **kw)
    add_company(con, 2, "STALE", end="2023-06-30", filed="2023-08-10", **kw)
    add_company(con, 3, "TINY", current_assets=10 * M, liabilities=1 * M, cash=6 * M, shares=1 * M)
    prices = {t: screen.Price(Decimal(5), Decimal(10**6)) for t in ("BANK", "STALE", "TINY")}
    assert screen.run(con, AS_OF, prices) == []


def test_flags_are_shown_not_used_to_exclude(con):
    burn = {"NetCashProvidedByUsedInOperatingActivities": {"USD": [
        fact(-40 * M, "2023-12-31", "2024-03-01", "k", start="2023-01-01")]}}
    old_shares = {"EntityCommonStockSharesOutstanding": {"shares": [
        fact(5 * M, "2022-03-31", "2022-05-10", "old", "10-Q")]}}
    add_company(con, 1, "BURN", current_assets=100 * M, liabilities=20 * M, cash=60 * M,
                shares=10 * M, country="F4", extra_us=burn, extra_dei=old_shares)
    rows = screen.run(con, AS_OF, {"BURN": screen.Price(Decimal(5), None)})
    assert len(rows) == 1
    flags = " | ".join(rows[0].flags)
    assert "cash burn 50% of NCAV" in flags
    assert "shares up 100%" in flags
    assert "no revenue" in flags
    assert "outside US" in flags
    assert "volume unknown" in flags


def test_screen_uses_only_knowable_balance_sheet(con):
    """A great-looking balance sheet filed after the as-of date must not qualify a company."""
    us_old, dei_old = balance_sheet("2023-12-31", "2024-03-01", "old", current_assets=10 * M,
                                    liabilities=9 * M, cash=1 * M, shares=10 * M)
    us_new, dei_new = balance_sheet("2024-03-31", "2024-06-20", "new", form="10-Q",
                                    current_assets=500 * M, liabilities=0, cash=400 * M,
                                    shares=10 * M)
    store.load_companyfacts_doc(con, companyfacts(9, merge(us_old, us_new), merge(dei_old, dei_new)))
    store.load_submission_doc(con, submission(9, "Future Co", 3571, ["FUT"]))
    assert screen.run(con, AS_OF, {"FUT": screen.Price(Decimal(2), Decimal(10**6))}) == []
    assert len(screen.run(con, date(2024, 6, 25), {"FUT": screen.Price(Decimal(2), Decimal(10**6))})) == 1
