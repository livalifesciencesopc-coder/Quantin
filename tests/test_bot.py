"""The Bitcoin bot: same rule as the research, honest fills, and limits that hold. No internet, made-up prices."""
import importlib.util
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantin import bot

spec = importlib.util.spec_from_file_location("slow", Path(__file__).parents[1] / "research/bitcoin/slow.py"); slow = importlib.util.module_from_spec(spec); spec.loader.exec_module(slow)
D = pd.date_range("2024-01-01", periods=1400)


def walk(seed=3, vol=.03): return pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(.001, vol, len(D)))), D)


def source(c, now=None, today=None):
    """A price source as the bot sees it: closes by day, and today's running price."""
    today = today or (c.index[-1] + pd.Timedelta(days=1)).date(); s = {d.date(): float(x) for d, x in c.items() if d.date() < today}; s[today] = float(now or c.iloc[-1]); return lambda: dict(s)


def test_the_rule_is_the_one_that_was_tested():
    c = walk(); v = slow.votes(c); w = v.mean(axis=1) * slow.calm(c)
    assert (slow.AVG, slow.HIGH, slow.UP) == (bot.AVG, bot.HIGH, bot.UP) and (bot.SWING, bot.DAYS, bot.BAND, bot.COST) == (.40, 60, .10, .003)
    for k in range(1000, 1400, 7):
        want, q, s = bot.wanted(c.iloc[:k + 1]); assert list(q.values()) == [bool(x) for x in v.iloc[k]] and want == pytest.approx(w.iloc[k])


def test_the_account_grows_like_the_test_account():
    c = walk(5); p = c * np.exp(np.random.default_rng(1).normal(0, .01, len(c))); w = slow.votes(c).mean(axis=1) * slow.calm(c); x = slow.run(w.iloc[999:], p.iloc[999:], .003, .10)
    st = bot.new_account("", float(p.iloc[999])); v, n = [], 0
    for k in range(999, 1400): t, _ = bot.step(st, c.iloc[:k + 1], float(p.iloc[k])); n += t is not None; v.append(st["cash"] + st["coins"] * p.iloc[k]); assert st["cash"] >= -1e-6 and st["coins"] >= 0
    assert n == (x.moved > 0).sum() and n > 5 and v[-1] / bot.CASH == pytest.approx((1 + x.r.iloc[:-1]).prod(), rel=.01)          # same trades, same money


def test_one_decision_a_day_and_nothing_without_a_second_source(tmp_path):
    c = walk(); day = str(c.index[-1])[:10]; now = datetime.combine(c.index[-1].date() + timedelta(days=1), datetime.min.time(), timezone.utc) + timedelta(hours=2, minutes=43)
    alone = bot.run(tmp_path, now, {"A": source(c)}); assert alone["trade"] is None and "second source" in alone["note"] and alone["value"] == bot.CASH
    assert bot.run(tmp_path, now, {"A": source(c), "B": source(c)})["note"] == "already decided on that close" and len(pd.read_csv(tmp_path / "bot/history.csv")) == 1
    far = bot.run(tmp_path / "2", now, {"A": source(c), "B": source(c, now=c.iloc[-1] * 1.02)}); assert far["trade"] is None
    ok = bot.run(tmp_path / "3", now, {"A": source(c), "B": source(c * 1.005)}); want = bot.wanted(c)[0]; assert want > .1 and ok["trade"]["side"] == "buy" and ok["share"] == pytest.approx(want, abs=.002) and ok["day"] == day
    assert ok["value"] == pytest.approx(bot.CASH * (1 - want * bot.COST)) and "bought" in (tmp_path / "3/bot/report.md").read_text() and ok["trade"]["cost"] == pytest.approx(want * bot.CASH * bot.COST, abs=.01)


def test_old_or_broken_prices_stop_it():
    c = walk(); today = c.index[-1].date() + timedelta(days=1)
    def dead(): raise OSError("no route")
    with pytest.raises(RuntimeError, match="no route"): bot.market(today, {"A": dead})
    with pytest.raises(RuntimeError, match="incomplete"): bot.market(today + timedelta(days=1), {"A": source(c, today=today)})                     # yesterday's close is missing
    with pytest.raises(RuntimeError, match="incomplete"): bot.market(today, {"A": source(c.drop(c.index[-50]))})
    m = bot.market(today, {"A": dead, "B": source(c), "C": source(c)}); assert m["source"] == "B" and m["agree"] == ["C"] and len(m["closes"]) == len(c) and "A" in m["failed"]


def test_it_stops_itself_after_a_fall_of_40_percent_and_the_lock_only_blocks_buying(tmp_path):
    c = walk(); px = float(c.iloc[-1]); st = bot.new_account("", px); st.update(cash=0.0, coins=5900 / px, peak=10_000.0)
    t, _ = bot.step(st, c, px); assert t["side"] == "sell" and st["coins"] == 0 and "stopped itself" in st["locked"]
    t, note = bot.step(st, c, px); assert t is None and note.startswith("no buying")
    bot.save(st, tmp_path); bot.lock(False, tmp_path); st = bot.load(tmp_path); t, _ = bot.step(st, c, px); assert t["side"] == "buy"
    bot.save(st, tmp_path); bot.lock(True, tmp_path); st = bot.load(tmp_path); down = pd.concat([c, pd.Series(np.linspace(px, px * .4, 120), pd.date_range(c.index[-1] + pd.Timedelta(days=1), periods=120))])
    t, _ = bot.step(st, down, px); assert t["side"] == "sell" and st["coins"] == 0                                                                    # every answer is no: out, lock or not


def test_what_the_exchanges_send_is_read_correctly(monkeypatch):
    says = {"bitstamp": {"data": {"pair": "BTC/USD", "ohlc": [{"timestamp": "1798675200", "open": "49963.07", "high": "51648.12", "low": "48820.00", "close": "49319.82", "volume": "1771.5"}, {"timestamp": "1798761600", "open": "49316.39", "high": "49590.99", "low": "48580.00", "close": "48938.08", "volume": "487.7"}]}},
            "kraken": {"error": [], "result": {"XXBTZUSD": [[1798675200, "49960.1", "51650.0", "48811.0", "49322.1", "50000.0", "1500.1", 30000], [1798761600, "49322.1", "49600.0", "48570.0", "48940.0", "49000.0", "400.1", 9000]], "last": 1798675200}},
            "coinbase": [[1798761600, 48575.1, 49599.9, 49320.0, 48939.5, 2000.5], [1798675200, 48815.0, 51650.5, 49961.0, 49320.5, 9000.1]]}
    monkeypatch.setattr(bot, "_get", lambda url: next(v for k, v in says.items() if k in url)); a, b = date(2026, 12, 31), date(2027, 1, 1)
    assert bot.bitstamp() == {a: 49319.82, b: 48938.08} and bot.kraken() == {a: 49322.1, b: 48940.0} and bot.coinbase() == {a: 49320.5, b: 48939.5}
