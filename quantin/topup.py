"""Free prices for the days after Sharadar's last file, so the paper fund keeps moving when the paid plan lapses.

Source: Yahoo (through yfinance). Only the stocks Quantin needs are fetched: everything the paper portfolios,
the forward lab, the desks and the watch list hold or follow, the companies the news desk covers, plus the 400 largest.

How the two sources are joined, stock by stock:
  - Yahoo is fetched from about four weeks before Sharadar's last day, so the two overlap.
  - On the overlapping days the prices must agree (typical gap under 1%). If they don't, the stock is left out and listed.
  - Growth after Sharadar's last day comes from Yahoo's dividend- and split-adjusted close, attached to Sharadar's own last value.
  - The whole period is fetched again each time, so later dividends and splits are always counted.
  - A one-day jump of more than 60% with no split is dropped unless the next day confirms it.
  - Today's bar is ignored until the US market has closed.
As soon as Sharadar covers a day again, its price is used and Yahoo's is ignored (see refresh.derived).

Output: data/topup/prices.parquet with ticker, date, closeunadj, closeadj, volume (same meaning as Sharadar's columns).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

FILE = Path("data/topup/prices.parquet")
STOCKS = "data/sharadar/stocks.parquet"
OVERLAP_DAYS = 28
MAX_GAP = 0.01          # typical (median) price difference allowed on the overlapping days
MAX_JUMP = 0.60
EMPTY = {"ticker": "str", "date": "datetime64[ns]", "closeunadj": "float64", "closeadj": "float64", "volume": "float64"}


def yahoo(ticker: str) -> str:
    return ticker.replace(".", "-")


def last_sharadar_day() -> dt.date:
    return pd.Timestamp(duckdb.connect().execute(f"SELECT max(date) FROM '{STOCKS}'").fetchone()[0]).date()


def needed(largest: int = 400) -> list[str]:
    """Every stock some part of Quantin values or follows."""
    out: set[str] = set()
    for f in (Path("paper/state.json"), Path("lab/state.json")):
        if f.exists():
            for name, port in json.loads(f.read_text()).get("ports", {}).items():
                if name not in ("brake", "withbot"): out |= set(port.get("weights", {}))       # those two hold v6 plus Treasury bills or Bitcoin
    for f in (Path("desk/calls.csv"), Path("desk/candidates.csv")):
        if f.exists():
            out |= {r["ticker"].strip().upper() for r in csv.DictReader(open(f)) if r.get("ticker")}
    if Path("desk/watchlist.txt").exists():
        out |= {line.split("#")[0].strip().upper() for line in Path("desk/watchlist.txt").read_text().splitlines()}
    from . import core
    checks = core.check_dates(dt.date.today().isoformat())
    if checks:
        k = pd.read_csv(core.SCREENS / checks[-1] / "key.csv", usecols=["ticker", "mcap"]).dropna().sort_values("mcap", ascending=False)
        out |= set(k.ticker.head(largest))
    from . import news
    return sorted(t for t in out | news.covered() if t and t != "SPY")


def market_day_over(now: dt.datetime | None = None) -> dt.date:
    """The latest date whose US session is certainly over."""
    from zoneinfo import ZoneInfo
    ny = (now or dt.datetime.now(dt.timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    return ny.date() if (ny.hour, ny.minute) >= (16, 45) else ny.date() - dt.timedelta(days=1)


def download(tickers: list[str], start: dt.date, batch: int = 80) -> dict[str, pd.DataFrame]:
    """{our ticker: frame with Close (split-adjusted), Adj Close, Volume, Stock Splits}. Missing stocks are simply absent."""
    import time

    import yfinance as yf
    out: dict[str, pd.DataFrame] = {}
    todo = list(tickers)
    for attempt in range(2):                     # a second pass picks up what Yahoo dropped the first time
        for i in range(0, len(todo), batch):
            part = todo[i:i + batch]
            try:
                df = yf.download([yahoo(t) for t in part], start=start.isoformat(), auto_adjust=False, actions=True,
                                 group_by="ticker", threads=True, progress=False)
            except Exception as e:
                print(f"  Yahoo batch failed ({type(e).__name__}: {e})", flush=True); time.sleep(5); continue
            if df is None or not len(df):
                continue
            for t in part:
                y = yahoo(t)
                try:
                    one = df[y] if isinstance(df.columns, pd.MultiIndex) else df
                except KeyError:
                    continue
                one = one.dropna(subset=["Close", "Adj Close"])
                if len(one):
                    out[t] = one
            time.sleep(1)
        todo = [t for t in todo if t not in out]
        if not todo:
            break
    return out


def join(ticker: str, y: pd.DataFrame, own: pd.DataFrame, cutoff: dt.date) -> tuple[pd.DataFrame | None, str]:
    """Attach Yahoo's days to Sharadar's last value for one stock.
    own: Sharadar rows (date index; closeunadj, closeadj) over the overlap. Returns (new rows, problem or '')."""
    y = y.copy(); y.index = pd.to_datetime(y.index).tz_localize(None).normalize()
    y = y[~y.index.duplicated(keep="last")].sort_index(); y = y[y.index <= pd.Timestamp(cutoff)]
    if own.empty or y.empty:
        return None, "no data"
    splits = y["Stock Splits"].fillna(0.0) if "Stock Splits" in y else pd.Series(0.0, index=y.index)
    ratio = splits.where(splits > 0, 1.0)
    later = ratio[::-1].cumprod()[::-1] / ratio              # product of the splits that happen after each day
    unadj = y["Close"] * later; vol = y["Volume"].fillna(0.0) / later; adj = y["Adj Close"]
    d0 = own.index.max(); both = own.index.intersection(y.index)
    if d0 not in y.index or len(both) < 3:
        return None, "too few overlapping days"
    gap = float((unadj[both] / own.closeunadj[both] - 1).abs().median())
    if not np.isfinite(gap) or gap > MAX_GAP:
        return None, f"prices differ from Sharadar's by {gap:.1%}"
    new = y.index[y.index > d0]
    if not len(new):
        return None, ""
    level = adj / adj[d0]
    keep, prev = [], 1.0
    days = list(new)
    for i, d in enumerate(days):
        r = level[d] / prev - 1
        if abs(r) > MAX_JUMP:
            confirmed = i + 1 < len(days) and abs(level[days[i + 1]] / level[d] - 1) < 0.25
            if not confirmed:
                continue                                      # wait for the next day before believing it
        keep.append(d); prev = level[d]
    k = pd.DatetimeIndex(keep)
    rows = pd.DataFrame({"ticker": ticker, "date": k, "closeunadj": unadj[k].astype(float).values,
                         "closeadj": (float(own.closeadj[d0]) * level[k]).astype(float).values, "volume": vol[k].astype(float).values})
    return rows, "" if len(keep) == len(days) else "a price jump is waiting for confirmation"


def build(tickers: list[str] | None = None, fetch=download, now: dt.datetime | None = None) -> dict:
    """Fetch, check and save. Returns {'days', 'stocks', 'to', 'problems'}; writes nothing if Sharadar is up to date."""
    d0 = last_sharadar_day(); cutoff = market_day_over(now)
    if (cutoff - d0).days <= 0:
        FILE.unlink(missing_ok=True)
        return dict(stocks=0, to=str(d0), problems={}, note="Sharadar is up to date")
    tickers = tickers or needed(); start = d0 - dt.timedelta(days=OVERLAP_DAYS)
    con = duckdb.connect(); con.register("t", pd.DataFrame({"ticker": pd.Series(tickers, dtype="str")}))
    own = con.execute(f"""SELECT ticker, date, closeunadj, closeadj FROM '{STOCKS}' JOIN t USING (ticker)
        WHERE date >= DATE '{start}' AND closeadj > 0 ORDER BY 1, 2""").df()
    own["date"] = pd.to_datetime(own.date); own = {t: g.set_index("date") for t, g in own.groupby("ticker")}
    live = [t for t in tickers if t in own and (d0 - own[t].index.max().date()).days <= 0]
    got = fetch(live, start); frames, problems = [], {}
    for t in live:
        if t not in got:
            problems[t] = "Yahoo has no data"; continue
        rows, why = join(t, got[t], own[t], cutoff)
        if why: problems[t] = why
        if rows is not None and len(rows): frames.append(rows)
    if len(frames) < 0.5 * len(live):
        raise RuntimeError(f"only {len(frames)} of {len(live)} stocks came back from Yahoo; kept the previous file")
    out = pd.concat(frames, ignore_index=True)
    # a day counts only when most stocks have it (guards against half-published days)
    n = out.groupby("date").ticker.nunique(); good = n.index[n >= 0.6 * len(frames)]; out = out[out.date.isin(good)]
    if out.empty:
        return dict(stocks=0, to=str(d0), problems=problems, note="no complete day after Sharadar's last one")
    FILE.parent.mkdir(parents=True, exist_ok=True); tmp = FILE.with_suffix(".part")
    con.register("o", out); con.execute(f"COPY (SELECT ticker, date::DATE date, closeunadj, closeadj, volume FROM o ORDER BY 1, 2) TO '{tmp}' (FORMAT PARQUET)")
    tmp.replace(FILE)
    return dict(stocks=out.ticker.nunique(), to=str(out.date.max())[:10], problems=problems, note="")


def union_sql(columns: str) -> str:
    """SQL for Sharadar's daily rows plus the free ones for days Sharadar doesn't have, stock by stock.
    columns: a comma-separated subset of ticker, date, closeunadj, closeadj, close, volume."""
    base = f"SELECT {columns} FROM '{STOCKS}'"
    if not FILE.exists():
        return base
    extra = columns.replace("close,", "closeunadj AS close,") if "close," in columns.replace(" ", "") else columns
    return f"""{base} UNION ALL SELECT {extra} FROM (SELECT p.* FROM '{FILE}' p
        LEFT JOIN (SELECT ticker, max(date) last FROM '{STOCKS}' GROUP BY 1) s USING (ticker) WHERE s.last IS NULL OR p.date > s.last)"""
