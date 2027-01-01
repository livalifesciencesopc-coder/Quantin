"""Third round (N13): does a stop help shorts? Short at the close after the shock, 126 trading days, result against the S&P after costs. (offline)"""
import numpy as np
import pandas as pd

from quantin import core, paper
from shocks import END

e = pd.read_csv("data/news_shocks.csv", parse_dates=["day"]); k = e[e.fate.isin(["panic", "problem"]) & e.rel126.notna()]
px = core.daily_prices(sorted(k.ticker.unique()), "2012-01-03", END); spy = paper._spy().reindex(px.index).ffill(); ix = {d: i for i, d in enumerate(px.index)}


def short(t, d, stop):
    a = ix[d] + 1; s = (px[t].iloc[a:a + 127] / px[t].iloc[a]).to_numpy(); m = (spy.iloc[a:a + 127] / spy.iloc[a]).to_numpy(); hit = np.flatnonzero(s >= 1 + stop) if stop else []
    z = min(hit[0] + 1, 126) if len(hit) else 126                     # seen at one close, covered at the next
    return m[z] - s[z] - .0035, len(hit) > 0


print("short result against the S&P, points | share stopped out | worst single trade")
for stop in (None, .25, .5):
    for name, q in (("real problem", k.fate == "problem"), ("wrong: a panic", k.fate == "panic")):
        r = [short(t, d, stop) for t, d in zip(k[q].ticker, k[q].day)]; x = np.array([a for a, _ in r]); late = k[q].late.to_numpy()
        print(f"stop {stop or 'none':>5} | {name:15s} | all {100 * x.mean():+6.1f} (2012-19 {100 * x[~late].mean():+6.1f}, 2020-23 {100 * x[late].mean():+6.1f}) | {np.mean([b for _, b in r]):.0%} | {100 * x.min():+.0f}")
