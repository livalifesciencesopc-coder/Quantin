"""Today's prices for the live screen.

Uses the free `yfinance` library. Free sources drop delisted companies, which
is fine for a live screen and wrong for history: never backtest on these.
Not yet verified end to end (Yahoo is unreachable from the build machine);
check the first run's numbers against a quote site by hand.
"""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path


def fetch_to_csv(tickers: list[str], out: Path, batch: int = 200) -> int:
    import yfinance as yf  # optional dependency, imported only when used

    rows = []
    for i in range(0, len(tickers), batch):
        chunk = [t.replace(".", "-") for t in tickers[i:i + batch]]   # BRK.B -> BRK-B on Yahoo
        data = yf.download(chunk, period="1mo", interval="1d", group_by="ticker",
                           auto_adjust=False, progress=False, threads=True)
        for orig, t in zip(tickers[i:i + batch], chunk):
            try:
                df = data[t] if len(chunk) > 1 else data
                df = df.dropna(subset=["Close"])
                if df.empty:
                    continue
                close = Decimal(str(round(float(df["Close"].iloc[-1]), 4)))
                dollar_vol = (df["Close"] * df["Volume"]).tail(20).mean()
                rows.append((orig, close, Decimal(str(round(float(dollar_vol), 0)))))
            except (KeyError, IndexError, ValueError):
                continue
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker", "price", "avg_daily_dollar_volume"])
        w.writerows(rows)
    return len(rows)
