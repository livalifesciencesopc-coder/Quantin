from datetime import date
from decimal import Decimal

import pytest

from quantin import decisions, store

THESIS = ("It trades at half of net current assets. The cash pile alone exceeds the market value. "
          "The loss came from a one-off write-down. Management is buying shares. "
          "Downside is limited by the cash.")


@pytest.fixture
def con():
    c = store.connect(":memory:")
    decisions.init(c)
    return c


def make(**kw):
    base = dict(decided_on=date(2024, 6, 1), cik=1, ticker="AAA", verdict="buy_below",
                thesis=THESIS, sell_conditions="Sell at NCAV. Wrong if cash burn exceeds $5M a year.",
                action="paper", rulebook_version="v0-charter", conservative_value=Decimal(8),
                buy_below=Decimal("5.33"), probabilities={"survives": 0.9, "profitable": 0.4})
    base.update(kw)
    return decisions.Decision(**base)


def test_record_and_settle_then_score(con):
    i = decisions.record(con, make())
    assert decisions.due_for_settlement(con, date(2026, 5, 31)) == []
    assert [r[0] for r in decisions.due_for_settlement(con, date(2026, 6, 1))] == [i]
    decisions.settle(con, i, date(2026, 6, 1), survived=True, profitable=False)
    s = decisions.brier_scores(con)
    assert s["survived"] == pytest.approx(0.01)     # (0.9 - 1)^2
    assert s["profitable"] == pytest.approx(0.16)   # (0.4 - 0)^2
    assert decisions.due_for_settlement(con, date(2027, 1, 1)) == []


def test_cannot_settle_twice(con):
    i = decisions.record(con, make())
    decisions.settle(con, i, date(2026, 6, 1), survived=True)
    with pytest.raises(ValueError, match="append-only"):
        decisions.settle(con, i, date(2026, 6, 2), survived=False)


@pytest.mark.parametrize("bad, msg", [
    (dict(thesis=THESIS + " One more. And another."), "five sentences"),
    (dict(sell_conditions="  "), "sell conditions"),
    (dict(buy_below=None), "buy-below"),
    (dict(verdict="maybe"), "verdict"),
    (dict(probabilities={"survives": 1.2}), "between 0 and 1"),
])
def test_rejects_incomplete_decisions(con, bad, msg):
    with pytest.raises(ValueError, match=msg):
        decisions.record(con, make(**bad))
