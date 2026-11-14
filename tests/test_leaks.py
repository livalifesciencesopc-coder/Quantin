"""Look-ahead leak tests. Each plants a fact that must stay invisible.

These guard the one property everything else depends on: an "as of D"
question sees only what was public before D.
"""

from datetime import date
from decimal import Decimal

import pytest

from quantin import store
from quantin.dates import parse_date
from tests.factories import companyfacts, fact


@pytest.fixture
def con():
    return store.connect(":memory:")


def load(con, us):
    store.load_companyfacts_doc(con, companyfacts(1, us))


def test_future_filing_is_invisible(con):
    load(con, {"AssetsCurrent": {"USD": [
        fact(100, "2022-12-31", "2023-03-01", "a1"),
        fact(999, "2023-12-31", "2024-03-01", "a2"),   # filed after as-of
    ]}})
    v = store.latest_instant(con, 1, "AssetsCurrent", date(2024, 1, 15))
    assert v[0] == Decimal(100)


def test_filing_not_usable_on_its_own_filing_day(con):
    """A 10-K filed on 1 March can't drive a decision made on 1 March."""
    load(con, {"AssetsCurrent": {"USD": [
        fact(100, "2022-12-31", "2023-03-01", "a1"),
        fact(200, "2023-12-31", "2024-03-01", "a2"),
    ]}})
    assert store.latest_instant(con, 1, "AssetsCurrent", date(2024, 3, 1))[0] == 100
    assert store.latest_instant(con, 1, "AssetsCurrent", date(2024, 3, 2))[0] == 200


def test_unpadded_dates_are_not_compared_as_text(con):
    """'2023-9-5' sorts after '2023-10-01' as text. It must not here."""
    load(con, {"AssetsCurrent": {"USD": [
        fact(100, "2023-6-30", "2023-8-5", "a1", form="10-Q"),
        fact(999, "2023-9-30", "2023-11-5", "a2", form="10-Q"),  # after as-of
    ]}})
    assert store.latest_instant(con, 1, "AssetsCurrent", date(2023, 10, 1))[0] == 100
    assert parse_date("2023-9-5") == date(2023, 9, 5)


def test_restatement_filed_later_does_not_rewrite_history(con):
    load(con, {"AssetsCurrent": {"USD": [
        fact(100, "2022-12-31", "2023-03-01", "orig"),
        fact(60, "2022-12-31", "2024-03-01", "restated"),  # same period, restated later
    ]}})
    before = store.latest_instant(con, 1, "AssetsCurrent", date(2023, 6, 1))
    after = store.latest_instant(con, 1, "AssetsCurrent", date(2024, 6, 1))
    assert before[0] == 100 and before[3] == "orig"
    assert after[0] == 60 and after[3] == "restated"


def test_prior_period_comparative_does_not_mask_latest_period(con):
    """A 10-K repeats last year's balance sheet. The newest period must win."""
    load(con, {"AssetsCurrent": {"USD": [
        fact(100, "2022-12-31", "2023-03-01", "k22"),
        fact(150, "2023-12-31", "2024-03-01", "k23"),
        fact(100, "2022-12-31", "2024-03-01", "k23"),  # comparative column in the 2023 10-K
    ]}})
    v = store.latest_instant(con, 1, "AssetsCurrent", date(2024, 6, 1))
    assert v[0] == 150 and v[1] == date(2023, 12, 31)


def test_annual_flow_ignores_future_and_quarterly(con):
    load(con, {"NetCashProvidedByUsedInOperatingActivities": {"USD": [
        fact(-50, "2022-12-31", "2023-03-01", "a1", start="2022-01-01"),
        fact(-5, "2023-03-31", "2023-05-01", "q1", start="2023-01-01", form="10-Q", fp="Q1"),
        fact(-80, "2023-12-31", "2024-03-01", "a2", start="2023-01-01"),
    ]}})
    v = store.latest_annual_duration(con, 1, "NetCashProvidedByUsedInOperatingActivities",
                                     date(2023, 12, 1))
    assert v[0] == -50


def test_values_are_exact_decimals(con):
    store.load_companyfacts_doc(con, store._load_json(
        b'{"cik": 1, "facts": {"us-gaap": {"AssetsCurrent": {"units": {"USD": ['
        b'{"val": 0.1, "end": "2022-12-31", "filed": "2023-03-01", "accn": "a"}]}}}}}'))
    v = store.latest_instant(con, 1, "AssetsCurrent", date(2024, 1, 1))
    assert v[0] == Decimal("0.1")
