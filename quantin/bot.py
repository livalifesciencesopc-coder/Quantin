"""The Bitcoin bot: $10,000 of paper money that follows Bitcoin's trend. One decision a night.

Siddharth asked for it on 1 Jan 2027, after a post about a Bitcoin bot. That bot loses money after costs, and so do the dip-buying and false-breakout bots its author
names (research/bitcoin/fast.py). This slower rule made money after costs in 2013-18, 2019-23 and 2024-26 (research/bitcoin/slow.py, exam.py, replay.py).
How far to trust that: a separate reviewer rebuilt it and found no error that matters, but nearly all of the 2024-26 profit came from one position opened in January 2023,
and the edge has been shrinking for years. Its estimate from here: about 7% a year, with one chance in three of a loss over three years.

Every night, from Bitcoin's daily closes (the day ends at 00:00 UTC)
  1. Twelve yes-or-no questions: is it above its average of the last 50, 100, 150 and 200 days; was its last signal a highest close of 20, 55, 100 and 200 days rather
     than a lowest close of half as many; is it higher than 28, 90, 180 and 365 days ago.
  2. Share wanted in Bitcoin = share of yeses x (40% / its yearly swing over the last 60 days), never above 100%. The rest is cash.
  3. It trades when it is more than 10 points from that share, or when every answer is no. Otherwise it sits still.
Costs: 0.30% a side (a 0.25% fee at this size and 0.05% slippage).

Limits, fixed here and not open to any AI: no borrowing and no shorting; no trade unless a second source agrees on the price within 1% and yesterday's close is there; one
decision a day; if the account falls 40% from its best day it sells everything and stays out until Siddharth unlocks it. `lock` stops buying at any time. Selling always works.

Files (bot/, kept in git): history.csv, one row a day; trades.csv, every trade; state.json; report.md.
By hand: python -m quantin bot [run | lock | unlock]
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

AVG, HIGH, UP = (50, 100, 150, 200), (20, 55, 100, 200), (28, 90, 180, 365)
SWING, DAYS, BAND, COST = .40, 60, .10, .003                # yearly swing aimed at, days to measure it, points off before it trades, cost a side
CASH, FLOOR, AGREE, NEED = 10_000.0, .60, .01, 400          # start, where it stops for good, how close two sources must be, days of closes needed
HISTORY_F = ["day", "time", "price", "value", "share", "yes", "swing", "wanted", "held", "source", "note"]
TRADE_F = ["id", "time", "day", "side", "dollars", "price", "coins", "cost", "share_before", "share_after", "yes", "swing", "why"]


# ---------------------------------------------------------------- the rule
def broke_up(c: pd.Series, n: int) -> bool:
    """Was the last signal a highest close of n days, rather than a lowest close of half as many?"""
    up = np.flatnonzero((c >= c.rolling(n).max()).to_numpy()); down = np.flatnonzero((c <= c.rolling(n // 2).min()).to_numpy())
    return bool(len(up)) and (not len(down) or up[-1] >= down[-1])


def questions(c: pd.Series) -> dict[str, bool]:
    """The twelve answers on the last day of `c` (daily closes)."""
    x = float(c.iloc[-1]); q = {f"Is it above its {n}-day average?": x > float(c.tail(n).mean()) for n in AVG}
    q |= {f"Was its last signal a {n}-day high, not a {n // 2}-day low?": broke_up(c, n) for n in HIGH}
    q |= {f"Is it higher than {n} days ago?": x > float(c.iloc[-1 - n]) for n in UP}; return {k: bool(v) for k, v in q.items()}


def wanted(c: pd.Series) -> tuple[float, dict[str, bool], float]:
    """(share wanted in Bitcoin, the answers, yearly swing)."""
    q = questions(c); s = float(c.pct_change().tail(DAYS).std() * 365 ** .5); return sum(q.values()) / len(q) * min(1.0, SWING / s), q, s


# ---------------------------------------------------------------- prices
def _get(url: str):
    import urllib.request

    from .net import open_url
    with open_url(urllib.request.Request(url, headers={"User-Agent": "Quantin"}), timeout=30) as r: return json.loads(r.read())


def _day(seconds) -> date: return datetime.fromtimestamp(int(seconds), timezone.utc).date()


def bitstamp() -> dict[date, float]: return {_day(x["timestamp"]): float(x["close"]) for x in _get("https://www.bitstamp.net/api/v2/ohlc/btcusd/?step=86400&limit=1000")["data"]["ohlc"]}


def kraken() -> dict[date, float]: return {_day(x[0]): float(x[4]) for k, v in _get("https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1440")["result"].items() if k != "last" for x in v}


def coinbase() -> dict[date, float]: return {_day(x[0]): float(x[4]) for x in _get("https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=86400")}


def yahoo() -> dict[date, float]:
    import yfinance as yf
    s = yf.download("BTC-USD", start=(date.today() - timedelta(days=1000)).isoformat(), auto_adjust=True, progress=False)["Close"]; s = s.iloc[:, 0] if s.ndim == 2 else s
    return {pd.Timestamp(d).date(): float(p) for d, p in s.dropna().items()}


SOURCES = {"Bitstamp": bitstamp, "Kraken": kraken, "Coinbase": coinbase, "Yahoo": yahoo}       # the day that is still running carries the price now


def market(today: date, sources: dict | None = None) -> dict:
    """Closes up to yesterday and the price now, from the first source with a full record, and which other sources agree."""
    got, failed = {}, {}; y = today - timedelta(days=1)
    for name, f in (sources or SOURCES).items():
        try: got[name] = f()
        except Exception as x: failed[name] = f"{type(x).__name__}: {str(x)[:80]}"
    full = [n for n, s in got.items() if s.get(today, 0) > 0 and all(s.get(y - timedelta(days=k), 0) > 0 for k in range(NEED))]
    if not full: raise RuntimeError("no source has yesterday's close, the price now and a full record (" + "; ".join([f"{n} {w}" for n, w in failed.items()] + [f"{n} incomplete" for n in got]) + ")")
    s = got[full[0]]; near = [n for n, o in got.items() if n != full[0] and all(abs(o.get(d, 0) / s[d] - 1) <= AGREE for d in (y, today))]
    return dict(closes=pd.Series({pd.Timestamp(d): p for d, p in s.items() if d <= y}).sort_index(), price=s[today], source=full[0], agree=near, failed=failed)


# ---------------------------------------------------------------- the account
def new_account(day: str, price: float) -> dict: return dict(started=day, price0=price, cash=CASH, coins=0.0, peak=CASH, last="", locked="", trades=0)


def step(st: dict, c: pd.Series, price: float, agreed: bool = True) -> tuple[dict | None, str]:
    """One decision. Changes the account and returns (the trade or None, a note). `c` ends with yesterday's close."""
    want, q, s = wanted(c); yes = sum(q.values()); value = st["cash"] + st["coins"] * price; share = st["coins"] * price / value; st["peak"] = max(st["peak"], value); target, why, note = share, "", ""
    if not agreed: note = "no trade: no second source agrees on the price"
    elif value <= FLOOR * st["peak"] and st["coins"] > 0: target, why = 0.0, f"the account fell {1 - value / st['peak']:.0%} from its best day"; st["locked"] = st["locked"] or f"stopped itself on {str(c.index[-1])[:10]}"
    elif abs(want - share) > BAND or (yes == 0 and share > 0): target, why = want, f"{yes} of {len(q)} say yes, yearly swing {s:.0%}"
    if target > share and st["locked"]: target, why, note = share, "", f"no buying: {st['locked']}"
    st.update(answers=q, swing=round(s, 4), wanted=round(want, 4)); move = (target - share) * value
    if abs(move) < 1: return None, note
    if move > 0: n = move * (1 - COST) / price; st["cash"] -= move; st["coins"] += n
    else: n = st["coins"] if target == 0 else -move / price; st["cash"] += n * price * (1 - COST); st["coins"] = 0.0 if target == 0 else st["coins"] - n
    st["trades"] += 1; after = st["coins"] * price / (st["cash"] + st["coins"] * price)
    return dict(id=f"B{st['trades']:03d}", side="buy" if move > 0 else "sell", dollars=round(abs(move), 2), price=round(price, 2), coins=round(n, 8), cost=round(abs(move) * COST, 2), share_before=round(share, 4), share_after=round(after, 4), yes=yes, swing=round(s, 4), why=why), note


def _append(f: Path, fields: list[str], row: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True); new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new: w.writeheader()
        w.writerow(row)


def load(root: Path = Path(".")) -> dict | None:
    f = root / "bot/state.json"; return json.loads(f.read_text()) if f.exists() else None


def save(st: dict, root: Path = Path(".")) -> None: f = root / "bot/state.json"; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(st, indent=1) + "\n")


def run(root: Path = Path("."), now: datetime | None = None, sources: dict | None = None) -> dict:
    """Look at the market and decide, once per day. Returns what happened."""
    now = now or datetime.now(timezone.utc); m = market(now.date(), sources); c, price = m["closes"], m["price"]; day = str(c.index[-1])[:10]; st = load(root) or new_account(day, price)
    if st["last"] == day: return dict(day=day, trade=None, note="already decided on that close", value=st["cash"] + st["coins"] * price, price=price, share=st["coins"] * price / (st["cash"] + st["coins"] * price), failed=m["failed"])
    t, note = step(st, c, price, bool(m["agree"])); value = st["cash"] + st["coins"] * price; share = st["coins"] * price / value; st["last"] = day; when = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if t: _append(root / "bot/trades.csv", TRADE_F, dict(t, time=when, day=day))
    _append(root / "bot/history.csv", HISTORY_F, dict(day=day, time=when, price=round(price, 2), value=round(value, 2), share=round(share, 4), yes=sum(st["answers"].values()), swing=st["swing"], wanted=st["wanted"], held=round(CASH * price / st["price0"], 2), source=f"{m['source']}, agrees: {', '.join(m['agree']) or 'none'}", note=note))
    save(st, root); (root / "bot/report.md").write_text(report(root)); return dict(day=day, trade=t, note=note, value=value, price=price, share=share, failed=m["failed"])


def lock(on: bool, root: Path = Path(".")) -> str:
    """Siddharth's switch. Locked: it may sell but not buy."""
    st = load(root)
    if not st: return "The bot has not started yet."
    st["locked"] = f"locked by hand on {date.today().isoformat()}" if on else ""
    if not on: st["peak"] = 0.0                                                                    # start measuring falls afresh
    save(st, root); return "Locked: it will not buy until you unlock it." if on else "Unlocked."


def report(root: Path = Path(".")) -> str:
    st = load(root)
    if not st: return "# Bitcoin bot\n\nIt starts at the next refresh.\n"
    read = lambda n: list(csv.DictReader(open(root / f"bot/{n}.csv"))) if (root / f"bot/{n}.csv").exists() else []; h, t = read("history")[-1], read("trades"); v = float(h["value"])
    L = ["# Bitcoin bot", "", f"Paper money. ${CASH:,.0f} since {st['started']} is now ${v:,.0f} ({v / CASH - 1:+.1%}). Bitcoin held all the time: ${float(h['held']):,.0f}. Last look: {h['time'][:16].replace('T', ' ')} UTC at ${float(h['price']):,.0f}.",
         f"In Bitcoin now: {float(h['share']):.0%}. Wanted: {float(h['wanted']):.0%} ({h['yes']} of {len(st['answers'])} say yes, yearly swing {float(h['swing']):.0%})." + (f" {st['locked'].capitalize()}." if st["locked"] else "") + (f" Last note: {h['note']}." if h["note"] else ""), "", "| Question | Now |", "|---|---|"]
    L += [f"| {q} | {'yes' if a else 'no'} |" for q, a in st["answers"].items()] + ["", f"## Trades ({len(t)})", ""]
    return "\n".join(L + ([f"- {x['time'][:10]} {x['id']}: {'bought' if x['side'] == 'buy' else 'sold'} ${float(x['dollars']):,.0f} at ${float(x['price']):,.0f}, {float(x['share_after']):.0%} in Bitcoin after. {x['why'].capitalize()}." for x in t[::-1][:40]] or ["None yet."])) + "\n"
