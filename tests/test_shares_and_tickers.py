"""Share counts must be current, and only the common stock gets priced."""
from datetime import date
from decimal import Decimal

import pytest

from quantin import edgar_source, measures, screen, store, tickers
from tests.factories import balance_sheet, companyfacts, fact, merge, submission

AS_OF = date(2024, 6, 1)
M = 1_000_000


@pytest.fixture
def con():
    return store.connect(":memory:")


def _company(con, cik, ticker_list, dei_shares_end, shares=10 * M):
    us, dei = balance_sheet("2024-03-31", "2024-05-10", f"acc{cik}", form="10-Q",
                            current_assets=100 * M, liabilities=20 * M, cash=60 * M, shares=shares)
    dei = {"EntityCommonStockSharesOutstanding": {"shares": [
        fact(shares, dei_shares_end, "2024-05-10" if dei_shares_end >= "2024-01-01" else "2021-03-01",
             f"acc{cik}", "10-Q")]}}
    store.load_companyfacts_doc(con, companyfacts(cik, us, dei, name=f"Co {cik}"))
    store.load_submission_doc(con, submission(cik, f"Co {cik}", 3571, ticker_list, "NY"))


def test_stale_share_count_is_not_used(con):
    """A dual-class company: companyfacts only has a share count from 2021."""
    _company(con, 1, ["DUAL"], "2021-02-01", shares=1 * M)
    m = measures.compute(con, 1, AS_OF)
    assert m.shares is None
    assert m.shares_stale_since == date(2021, 2, 1)
    unvalued = []
    rows = screen.run(con, AS_OF, {"DUAL": screen.Price(Decimal(5), Decimal(10**6))}, unvalued=unvalued)
    assert rows == []                                  # not falsely shown as a 0.06x net-net
    assert unvalued and unvalued[0][2] == "DUAL"


def test_all_classes_fact_fixes_it(con):
    _company(con, 1, ["DUAL"], "2021-02-01", shares=1 * M)
    store.insert_facts(con, [store.Fact(1, "quantin", measures.ALL_CLASSES_TAG, "shares", None,
                                        date(2024, 4, 30), Decimal(30 * M), "10-Q", None, "",
                                        "acc1", date(2024, 5, 10))])
    m = measures.compute(con, 1, AS_OF)
    assert m.shares == 30 * M


def test_all_classes_fact_respects_filing_date(con):
    """Point-in-time: a share count filed after the decision date can't be used."""
    _company(con, 1, ["DUAL"], "2021-02-01", shares=1 * M)
    store.insert_facts(con, [store.Fact(1, "quantin", measures.ALL_CLASSES_TAG, "shares", None,
                                        date(2024, 4, 30), Decimal(30 * M), "10-Q", None, "",
                                        "acc1", date(2024, 7, 1))])
    assert measures.compute(con, 1, AS_OF).shares is None


def test_current_share_count_is_used(con):
    _company(con, 1, ["ONE"], "2024-05-01")
    assert measures.compute(con, 1, AS_OF).shares == 10 * M


@pytest.mark.parametrize("tick,listed,expected", [
    ("SOUN,SOUNW", None, "SOUN"),
    ("NIOBW,NB", None, "NB"),
    ("NPWR,NPWR-WT", None, "NPWR"),
    ("BRK-B,BRK-A", None, "BRK-B"),
    ("RIBB,RIBBR,RIBBU", None, "RIBB"),
    ("ZNOGW", None, "ZNOGW"),        # only ticker: keep it rather than lose the company
    ("ORCL-PD", None, None),
])
def test_primary_ticker(tick, listed, expected):
    assert tickers.primary(tick) == expected


def test_screen_never_prices_a_warrant(con):
    _company(con, 1, ["NIOBW", "NB"], "2024-05-01")
    prices = {"NIOBW": screen.Price(Decimal("0.5"), Decimal(10**6))}   # only the warrant priced
    assert screen.run(con, AS_OF, prices) == []


def test_sum_cover_shares_adds_classes():
    facts = [
        {"concept": "dei:EntityCommonStockSharesOutstanding", "period_instant": "2024-10-31",
         "numeric_value": 120_000_000, "dim_us-gaap_StatementClassOfStockAxis": "us-gaap:CommonClassAMember"},
        {"concept": "dei:EntityCommonStockSharesOutstanding", "period_instant": "2024-10-31",
         "numeric_value": 3_500_000, "dim_us-gaap_StatementClassOfStockAxis": "aic:CommonClassBMember"},
        {"concept": "dei:EntityCommonStockSharesOutstanding", "period_instant": "2023-10-31",
         "numeric_value": 1, "dim_us-gaap_StatementClassOfStockAxis": "us-gaap:CommonClassAMember"},
        {"concept": "dei:EntityRegistrantName", "value": "X"},
    ]
    assert edgar_source.sum_cover_shares(facts) == (Decimal(123_500_000), date(2024, 10, 31))


def test_sum_cover_shares_single_class():
    facts = [{"concept": "dei:EntityCommonStockSharesOutstanding", "period_instant": "2024-10-31",
              "numeric_value": 5_000_000}]
    assert edgar_source.sum_cover_shares(facts) == (Decimal(5_000_000), date(2024, 10, 31))


def test_halted_stock_is_not_a_bargain(con):
    """A stock with no trades has a stale price: can't be bought, can't be judged cheap."""
    _company(con, 1, ["HALT"], "2024-05-01")
    unvalued = []
    rows = screen.run(con, AS_OF, {"HALT": screen.Price(Decimal(1), Decimal(0))}, unvalued=unvalued)
    assert rows == [] and "no trades" in unvalued[0][3]


def test_insert_after_reads_on_same_connection(con):
    """The Mac crash: screen reads facts, then saves a share count on the same
    connection. DuckDB 2.0 refuses that if any read left a result half-fetched."""
    _company(con, 1, ["DUAL"], "2021-02-01", shares=1 * M)
    unvalued = []
    screen.run(con, AS_OF, {"DUAL": screen.Price(Decimal(5), Decimal(10**6))}, unvalued=unvalued)
    measures.compute(con, 1, AS_OF)
    assert store.latest_instant(con, 1, "AssetsCurrent", AS_OF) is not None   # last read returns a row
    store.insert_facts(con, [store.Fact(1, "quantin", measures.ALL_CLASSES_TAG, "shares", None,
                                        date(2024, 4, 30), Decimal(30 * M), "10-Q", None, "",
                                        "acc1", date(2024, 5, 10))])
    assert measures.compute(con, 1, AS_OF).shares == 30 * M
