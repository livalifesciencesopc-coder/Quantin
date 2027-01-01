"""Minutes to hours and days (UTC). Needs a clone of github.com/ff137/bitstamp-btcusd-minute-data.

    python research/bitcoin/prices.py <clone>      writes data/bitcoin/hours.csv, days.csv and at_0243.csv
at_0243.csv: the price at 02:43 UTC each day, when Quantin's nightly job runs in winter (01:43 in summer, close enough).
"""
import sys
from pathlib import Path

import pandas as pd

OUT = Path("data/bitcoin")


def candles(m: pd.DataFrame, freq: str) -> pd.DataFrame:
    g = m.resample(freq); return pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last(), "volume": g.volume.sum(), "minutes": g.close.count()})


if __name__ == "__main__":
    src = Path(sys.argv[1]) / "data"; OUT.mkdir(parents=True, exist_ok=True)
    m = pd.concat([pd.read_csv(src / "historical/btcusd_bitstamp_1min_2012-2025.csv.gz"), pd.read_csv(src / "updates/btcusd_bitstamp_1min_latest.csv")]); m.index = pd.to_datetime(m.pop("timestamp"), unit="s")
    print(f"{len(m):,} minutes, {m.index[0]} to {m.index[-1]}; doubles {m.index.duplicated().sum()}, out of order {(m.index.to_series().diff() < pd.Timedelta(0)).sum()}, missing {int((m.index[-1] - m.index[0]).total_seconds() / 60) + 1 - len(m)}, empty prices {int(m.close.isna().sum())}, without a trade {(m.volume == 0).mean():.0%}")
    h, d = candles(m, "1h"), candles(m, "1D"); h, d = h[h.minutes == 60], d[d.minutes == 1440]; h.to_csv(OUT / "hours.csv"); d.to_csv(OUT / "days.csv")
    m[(m.index.hour == 2) & (m.index.minute == 43)].open.rename("price").to_csv(OUT / "at_0243.csv")
    bad = h[(h.high < h[["open", "close"]].max(axis=1)) | (h.low > h[["open", "close"]].min(axis=1)) | (h.low <= 0)]; r = h.close.pct_change(); print(f"{len(h):,} hours, {len(d):,} days; impossible candles {len(bad)}; largest hourly moves since 2013: {r['2013':].nlargest(3).round(3).to_dict()} {r['2013':].nsmallest(3).round(3).to_dict()}")
