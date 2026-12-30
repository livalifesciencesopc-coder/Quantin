"""The paper fund adds one deposit a week, however often it is run."""
import pandas as pd

from quantin import paper


def test_one_deposit_is_due_per_calendar_week():
    due = lambda d: paper.deposits_due("2026-11-16", pd.Timestamp(d))            # started on a Monday
    assert [due(d) for d in ("2026-11-16", "2026-11-20", "2026-11-27", "2026-12-04", "2026-12-11", "2026-12-18")] == [1, 1, 2, 3, 4, 5]
    assert due("2026-12-24") == 6 and due("2026-12-31") == 7 and due("2027-01-08") == 8 and due("2027-01-15") == 9


def test_a_week_is_complete_on_friday_or_once_the_next_week_has_traded():
    days = lambda *x: pd.DatetimeIndex(x)
    ok = paper._complete
    assert not ok(pd.Timestamp("2026-12-16"), days("2026-12-15", "2026-12-16"))              # a Wednesday, week still open
    assert ok(pd.Timestamp("2026-12-18"), days("2026-12-17", "2026-12-18"))                  # a Friday
    assert not ok(pd.Timestamp("2026-12-24"), days("2026-12-23", "2026-12-24"))              # Thursday before a Friday holiday: not yet known
    assert ok(pd.Timestamp("2026-12-24"), days("2026-12-24", "2026-12-28"))                  # known once Monday has traded
    assert ok(pd.Timestamp("2026-12-31"), days("2026-12-31", "2027-01-04"))                  # across the year end
