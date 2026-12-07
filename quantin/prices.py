"""Today's prices for the live screen.

Uses the free `yfinance` library. Free sources drop delisted companies, which
is fine for a live screen and wrong for history: never backtest on these.

Yahoo rate-limits large requests, so tickers are fetched in small batches with
pauses, rate-limited batches are retried after a longer wait, and results are
cached in the CSV: a second run only fetches tickers still missing.
"""

from __future__ import annotations

import csv
import time
from decimal import Decimal
from pathlib import Path


def read_cache(path: Path) -> dict[str, tuple[str, str]]:
    if not path.exists():
        return {}
    with open(path, newline="") as f:
        return {r["ticker"]: (r["price"], r.get("avg_daily_dollar_volume", ""))
                for r in csv.DictReader(f)}


def write_cache(path: Path, got: dict[str, tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker", "price", "avg_daily_dollar_volume"])
        w.writerows((t, p, v) for t, (p, v) in sorted(got.items()))
    tmp.replace(path)


def _download_batch(yf, tickers: list[str]) -> tuple[dict[str, tuple[str, str]], bool]:
    """Returns (prices found, whether Yahoo rate-limited us)."""
    chunk = [t.replace(".", "-") for t in tickers]           # BRK.B -> BRK-B on Yahoo
    data = yf.download(chunk, period="1mo", interval="1d", group_by="ticker",
                       auto_adjust=False, progress=False, threads=False)
    limited = False
    try:
        errors = getattr(yf.shared, "_ERRORS", {}) or {}
        limited = any("RateLimit" in str(e) or "Too Many Requests" in str(e) for e in errors.values())
    except Exception:
        pass
    out = {}
    for orig, t in zip(tickers, chunk):
        try:
            df = data[t] if len(chunk) > 1 else data
            df = df.dropna(subset=["Close"])
            if df.empty:
                continue
            close = Decimal(str(round(float(df["Close"].iloc[-1]), 4)))
            dollar_vol = (df["Close"] * df["Volume"]).tail(20).mean()
            out[orig] = (str(close), str(Decimal(str(round(float(dollar_vol), 0)))))
        except (KeyError, IndexError, ValueError, TypeError):
            continue
    return out, limited


def fetch_to_csv(tickers: list[str], out: Path, batch: int = 50, pause: float = 2.0,
                 rounds: int = 4, backoff: float = 60.0) -> int:
    """Fetch prices for `tickers` not already in `out`; returns how many are cached in total."""
    import yfinance as yf  # optional dependency, imported only when used

    got = read_cache(out)
    todo = [t for t in tickers if t not in got]
    if got:
        print(f"  {len(got):,} prices already saved; fetching {len(todo):,} more")
    for rnd in range(rounds):
        if not todo:
            break
        if rnd:
            print(f"  retrying {len(todo):,} tickers after {backoff:.0f}s (round {rnd + 1}/{rounds})")
            time.sleep(backoff)
            backoff *= 2
        retry = []
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            found, limited = _download_batch(yf, chunk)
            got.update(found)
            missing = [t for t in chunk if t not in found]
            if not found and len(chunk) >= 5:
                limited = True                 # a whole batch empty is a refusal, not 50 delistings
            if limited:
                retry.extend(missing)          # refused, not necessarily delisted
                time.sleep(pause * 5)
            write_cache(out, got)
            time.sleep(pause)
            done = min(i + batch, len(todo))
            if done % 500 < batch:
                print(f"  prices {done:,}/{len(todo):,} this round, {len(got):,} saved")
        todo = retry
    if todo:
        print(f"  {len(todo):,} tickers still refused by Yahoo; run screen again later to fill them")
    return len(got)
