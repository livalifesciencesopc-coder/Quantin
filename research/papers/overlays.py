"""P2: step aside when the trend turns or markets get wild. 60 years of Ken French's data and v6. Guesses in guesses.md. (offline)"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "research/sandbox"); sys.argv = ["x", "data/french"]
import contextlib, io  # noqa: E401, E402
with contextlib.redirect_stdout(io.StringIO()): import long_history as lh  # noqa: E402
from quantin import core, paper  # noqa: E402

SW = .0005                                                                     # cost of moving all of it, each way


def stats(r, rf, k):
    r = r.dropna(); rf = rf.reindex(r.index).fillna(0); v = (1 + r).cumprod(); x = r - rf; return f"{v.iloc[-1] ** (k / len(r)) - 1:6.1%} a year, Sharpe {x.mean() / x.std() * k ** .5:4.2f}, worst fall {(v / v.cummax().clip(lower=1) - 1).min():6.1%}"


def trend(r, mk, rf):
    """In next month if the market beat bills over the past 12 months."""
    on = ((1 + mk).rolling(12).apply(np.prod, raw=True) > (1 + rf).rolling(12).apply(np.prod, raw=True)).astype(float).where(mk.rolling(12).count() == 12).shift(1); return (on * r + (1 - on) * rf - SW * on.diff().abs().fillna(0)).where(on.notna()), on


best, mk, rf = lh.best, lh.mk, lh.rf; t, on = trend(best, mk, rf); tm, _ = trend(mk, mk, rf)
for n, a, b in (("1964-2011", "1964-07", "2011-12"), ("2012-2023", "2012-01", "2023-12"), ("1964-2023", "1964-07", "2023-12")):
    print(f"\n{n}, monthly"); print("  US market, held       ", stats(mk[a:b], rf, 12)); print("  US market, trend      ", stats(tm[a:b], rf, 12)); print("  big profitable, held  ", stats(best[a:b], rf, 12)); print("  big profitable, trend ", stats(t[a:b], rf, 12), f"| invested {on[a:b].mean():.0%} of months, {int(on[a:b].diff().abs().sum())} moves")
v = core.daily_value(core.run(core.build("2023-12-29")), "2023-12-29").pct_change().dropna(); spy = paper._spy().pct_change().dropna()[:"2023-12-29"]; bill = rf.reindex(pd.date_range(rf.index[0], rf.index[-1], freq="ME")).ffill()
daily = lambda ix: pd.Series(bill.reindex(ix + pd.offsets.MonthEnd(0)).to_numpy() / 21, index=ix)
P = [("2012-2023", "2012-04-02", "2023-12-29"), ("2012-19", "2012-04-02", "2019-12-31"), ("2020-23", "2020-01-02", "2023-12-29")]


def by_month(weight, r):
    """A monthly weight, known at the end of the month before, on daily returns."""
    w = weight.shift(1).reindex(r.index + pd.offsets.MonthEnd(0)).to_numpy(); w = pd.Series(w, index=r.index); return (w * r + (1 - w) * daily(r.index) - SW * w.diff().abs().fillna(0)).where(w.notna()), w


me = lambda r: (1 + r).resample("ME").prod() - 1; ms = me(spy); sig = ((1 + ms).rolling(12).apply(np.prod, raw=True) > (1 + bill.reindex(ms.index)).rolling(12).apply(np.prod, raw=True)).astype(float).where(ms.rolling(12).count() == 12)
var = lambda r: r.pow(2).resample("ME").mean(); calm = lambda r: (var(r).expanding(12).median() / var(r)).clip(upper=1.0)
print("\nv6 and the S&P 500, daily"); S = {"S&P 500 held": spy, "S&P 500 trend": by_month(sig, spy)[0], "S&P 500 less when wild": by_month(calm(spy), spy)[0], "v6 held": v, "v6 trend": by_month(sig, v)[0], "v6 less when wild": by_month(calm(spy), v)[0]}
for n, a, b in P: print(f" {n}"); [print(f"  {k:24s}", stats(r[a:b], daily(r[a:b].index), 252)) for k, r in S.items()]
w1, w2 = by_month(sig, v)[1], by_month(calm(spy), v)[1]; print("share invested on average, 2012-23: trend", f"{w1['2012-04':].mean():.0%},", "less when wild", f"{w2['2012-04':].mean():.0%}"); k = S["S&P 500 less when wild"]["1994-06":"2011-12"]; print("S&P 500 1994-2011: held", stats(spy["1994-06":"2011-12"], daily(spy["1994-06":"2011-12"].index), 252), "| less when wild", stats(k, daily(k.index), 252), "| trend", stats(S["S&P 500 trend"]["1994-06":"2011-12"], daily(k.index), 252))

# ---- P2d, P2e: the same rule scaled up. Borrowing at bills + 1%, idle cash earns bills.
w0 = by_month(calm(spy), spy)[1]; K = 1 / w0["1994-06":"2011-12"].mean(); print(f"\nscale from 1994-2011: {K:.2f}")


def scaled(k, r):
    w = k * by_month(calm(spy), r)[1]; d = daily(r.index); return w * r + (1 - w) * d - (w - 1).clip(lower=0) * .01 / 252 - SW * w.diff().abs().fillna(0), w


for name, k in (("same money at work", K), ("twice the size", 2.0)):
    for who, r, per in (("S&P 500", spy, [("1994-2011", "1994-06", "2011-12")] + P), ("v6", v, P)):
        x, w = scaled(k, r)
        for n, a, b in per: print(f"  {who:8s} {name:18s} {n}: {stats(x[a:b], daily(x[a:b].index), 252)} | invested {w[a:b].mean():.0%} on average, at most {w[a:b].max():.0%}   (held: {stats(r[a:b], daily(r[a:b].index), 252)})")
x, w = scaled(K, v); y = lambda s: (1 + s).groupby(s.index.year).prod() - 1; print("\nby year, %:"); print((100 * pd.DataFrame({"v6": y(v), "v6 steady": y(x), "S&P 500": y(spy["2012-04":])})).round(1).T.to_string()); print("lowest months invested:", {str(k)[:7]: round(float(z), 2) for k, z in w.resample("ME").last().nsmallest(6).items()}); x.to_csv("data/papers_steady.csv")
