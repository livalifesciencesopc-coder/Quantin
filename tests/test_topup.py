"""Free price top-up: joining Yahoo's days to Sharadar's last value. Offline, made-up prices."""
import datetime as dt

import duckdb
import numpy as np
import pandas as pd
import pytest

from quantin import topup

DAYS = pd.bdate_range("2026-11-23", "2026-12-24")
D0 = pd.Timestamp("2026-12-16")


def yahoo_frame(close, div=None, split=None):
    """close: what the stock really traded at. Returns the frame Yahoo would give (split-adjusted close, fully adjusted close)."""
    close = pd.Series(close, index=DAYS, dtype=float); div = pd.Series(div or {}, dtype=float); split = pd.Series(split or {}, dtype=float)
    div.index = pd.to_datetime(div.index); split.index = pd.to_datetime(split.index)
    r = pd.Series(1.0, index=DAYS); r.loc[split.index] = split.values
    later = r[::-1].cumprod()[::-1] / r
    c = close / later; adj = c.copy(); f = 1.0
    for d in reversed(range(1, len(DAYS))):
        cash = div.get(DAYS[d], 0.0)
        if cash: f *= 1 - cash / close.iloc[d - 1]
        adj.iloc[d - 1] = c.iloc[d - 1] * f
    s = pd.Series(0.0, index=DAYS); s.loc[split.index] = split.values
    return pd.DataFrame({"Close": c, "Adj Close": adj, "Volume": 1000.0 * later, "Stock Splits": s})


def sharadar_rows(close, scale=1.0):
    s = pd.Series(close, index=DAYS, dtype=float)[:D0]
    return pd.DataFrame({"closeunadj": s, "closeadj": s * scale})


FLAT = [100.0] * len(DAYS)


def test_growth_continues_from_sharadars_own_value():
    px = [100 + i for i in range(len(DAYS))]
    rows, why = topup.join("AAA", yahoo_frame(px), sharadar_rows(px, 0.5), dt.date(2026, 12, 31))
    assert why == "" and rows.date.min() == D0 + pd.offsets.BDay(1)
    end = px[-1]; start = px[list(DAYS).index(D0)]
    assert rows.closeunadj.iloc[-1] == pytest.approx(end)
    assert rows.closeadj.iloc[-1] == pytest.approx(0.5 * start * end / start)


def test_a_dividend_counts_as_return():
    px = list(FLAT); k = list(DAYS).index(pd.Timestamp("2026-12-21"))
    for i in range(k, len(px)): px[i] = 98.0                  # falls by the $2 it pays out
    rows, _ = topup.join("AAA", yahoo_frame(px, div={"2026-12-21": 2.0}), sharadar_rows(px), dt.date(2026, 12, 31))
    assert rows.closeadj.iloc[-1] == pytest.approx(100.0) and rows.closeunadj.iloc[-1] == pytest.approx(98.0)


def test_a_split_after_the_join_changes_nothing_but_the_traded_price():
    px = list(FLAT); k = list(DAYS).index(pd.Timestamp("2026-12-21"))
    for i in range(k, len(px)): px[i] = 25.0                  # 4-for-1
    rows, why = topup.join("AAA", yahoo_frame(px, split={"2026-12-21": 4.0}), sharadar_rows(px), dt.date(2026, 12, 31))
    assert why == "" and rows.closeadj.iloc[-1] == pytest.approx(100.0)
    assert list(rows.closeunadj.round(2))[:2] == [100.0, 100.0] and rows.closeunadj.iloc[-1] == pytest.approx(25.0)


def test_wrong_company_is_left_out():
    rows, why = topup.join("AAA", yahoo_frame([50.0] * len(DAYS)), sharadar_rows(FLAT), dt.date(2026, 12, 31))
    assert rows is None and "differ" in why


def test_unconfirmed_jump_waits_and_confirmed_jump_counts():
    px = list(FLAT); px[-1] = 300.0
    rows, why = topup.join("AAA", yahoo_frame(px), sharadar_rows(FLAT), dt.date(2026, 12, 31))
    assert rows.closeunadj.max() == 100.0 and "confirmation" in why
    px[-2] = 290.0
    rows, why = topup.join("AAA", yahoo_frame(px), sharadar_rows(FLAT), dt.date(2026, 12, 31))
    assert rows.closeunadj.iloc[-1] == 300.0 and why == ""


def test_todays_bar_is_ignored_until_the_close():
    before = dt.datetime(2026, 12, 29, 18, 0, tzinfo=dt.timezone.utc); after = dt.datetime(2026, 12, 29, 22, 0, tzinfo=dt.timezone.utc)
    assert topup.market_day_over(before) == dt.date(2026, 12, 28) and topup.market_day_over(after) == dt.date(2026, 12, 29)


def test_build_and_union(tmp_path, monkeypatch):
    con = duckdb.connect(); rng = np.random.default_rng(1); px = {f"T{i}": 50 + 10 * i + np.cumsum(rng.normal(0, .5, len(DAYS))) for i in range(6)}
    own = pd.concat([pd.DataFrame({"ticker": t, "date": DAYS[DAYS <= D0], "close": p[DAYS <= D0], "volume": 10.0, "closeadj": p[DAYS <= D0], "closeunadj": p[DAYS <= D0]}) for t, p in px.items()])
    con.register("own", own); f = tmp_path / "stocks.parquet"; con.execute(f"COPY (SELECT * REPLACE (date::DATE AS date) FROM own) TO '{f}' (FORMAT PARQUET)")
    monkeypatch.setattr(topup, "STOCKS", str(f)); monkeypatch.setattr(topup, "FILE", tmp_path / "topup" / "prices.parquet")
    r = topup.build(list(px), fetch=lambda t, start: {x: yahoo_frame(px[x]) for x in t if x != "T5"}, now=dt.datetime(2026, 12, 26, 12, tzinfo=dt.timezone.utc))
    assert r["stocks"] == 5 and r["to"] == "2026-12-24" and r["problems"] == {"T5": "Yahoo has no data"}
    u = con.execute(topup.union_sql("ticker, date, closeadj, closeunadj, close, volume")).df()
    assert u.groupby("ticker").date.max().astype(str).to_dict() == {**{f"T{i}": "2026-12-24" for i in range(5)}, "T5": "2026-12-16"}
    assert not u.duplicated(["ticker", "date"]).any() and np.allclose(u[(u.ticker == "T1") & (pd.to_datetime(u.date) == DAYS[-1])].close, px["T1"][-1])


def test_too_few_answers_keeps_the_old_file(tmp_path, monkeypatch):
    test_build_and_union(tmp_path, monkeypatch); before = topup.FILE.read_bytes()
    with pytest.raises(RuntimeError):
        topup.build([f"T{i}" for i in range(6)], fetch=lambda t, start: {}, now=dt.datetime(2026, 12, 26, 12, tzinfo=dt.timezone.utc))
    assert topup.FILE.read_bytes() == before
