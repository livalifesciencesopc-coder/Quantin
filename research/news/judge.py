"""Second round: how good must a judge of bad news be? Reads the shocks saved by shocks.py. (offline)"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quantin import core, paper
from shocks import END, stat

e = pd.read_csv("data/news_shocks.csv", parse_dates=["day"]); k = e[e.fate.notna()].copy()
p = pd.read_csv(core.PANEL, usecols=["cik", "fy_end", "decided", "ebit"], parse_dates=["fy_end", "decided"]).dropna(subset=["ebit"]).sort_values("decided").drop_duplicates(["cik", "fy_end"]); g = {c: x for c, x in p.groupby("cik")}


def severe(d, c) -> bool:
    x = g[c]; a = x[x.decided <= d].sort_values("fy_end").tail(1).ebit.iloc[0]; b = x[(x.fy_end >= d + pd.Timedelta(days=270)) & (x.fy_end < d + pd.Timedelta(days=640)) & (x.decided <= END)].sort_values("fy_end").head(1).ebit.iloc[0]
    return b < a - .5 * abs(a)


k["severe"] = [severe(d, c) for d, c in zip(k.day, k.cik)]; per = (("2012-19", ~k.late), ("2020-23", k.late), ("all", k.late | True))
px = core.daily_prices(sorted(e.ticker.unique()), "2012-01-03", END); spy = paper._spy().reindex(px.index).ffill(); ix = {d: i for i, d in enumerate(px.index)}
k["day1"] = [px[t].iloc[ix[d] + 1] / px[t].iloc[ix[d]] - spy.iloc[ix[d] + 1] / spy.iloc[ix[d]] for d, t in zip(k.day, k.ticker)]
top2 = set(e.groupby("ticker").rel252.max().nlargest(2).index); print("two largest winners left out below:", sorted(top2))
line = lambda x, c: f"n {x[c].notna().sum():3d}, mean {100 * x[c].mean():+6.1f}, without them {100 * x[~x.ticker.isin(top2)][c].mean():+6.1f}, median {100 * x[c].median():+6.1f}, beat S&P {(x[c].dropna() > 0).mean():.0%}"
for c, h in (("rel126", "6 months"), ("rel252", "12 months")):
    print(f"\nN9/N10 {h}, stock minus S&P")
    for n, q in per:
        for name, m in (("panic", k.fate == "panic"), ("problem", k.fate == "problem"), ("severe", k.severe)): print(f"  {n:8s} {name:8s} {line(k[q & m], c)}")
print("\nN11 the day after the shock, stock minus S&P:", " | ".join(f"{f} {100 * k[k.fate == f].day1.mean():+.2f}" for f in ("panic", "between", "problem")), f"| severe {100 * k[k.severe].day1.mean():+.2f} | all {100 * k.day1.mean():+.2f}")
y = k[k.fate.isin(["panic", "problem"]) & k.rel126.notna()]
for cut, x in (("as they are", y), ("each trade capped at +/-50 points", y.assign(rel126=y.rel126.clip(-.5, .5)))):
    good, bad = x[x.fate == "panic"].rel126.mean(), x[x.fate == "problem"].rel126.mean(); q = (x.fate == "panic").mean(); print(f"\nN12 6 months, {cut}: panic {100 * good:+.1f}, problem {100 * bad:+.1f}, {q:.0%} are panics\n  judge right | buy when it says panic | short when it says problem (against the S&P, after 0.35 points of costs)")
    for a in (.5, .6, .7, .8, .9, 1.0):
        u, v = q * a / (q * a + (1 - q) * (1 - a)), (1 - q) * a / ((1 - q) * a + q * (1 - a)); print(f"  {a:10.0%}  | {100 * (u * good + (1 - u) * bad) - .1:+6.1f}                 | {-100 * (v * bad + (1 - v) * good) - .35:+6.1f}")
d, t = stat(y.rel126.to_numpy(), y.month.to_numpy(), (y.fate == "panic").to_numpy()); print(f"\npanic minus problem at 6 months: {100 * d:+.1f} (t {t:+.1f})"); print("shocks a year in the 200 largest:", round(len(e) / 11.75), "| most in one month:", e.groupby("month").size().max())
short = k[k.fate == "problem"]; print("plain dollars, 6 months: shorting real problems", f"{100 * (-short.abs126.mean() - .0035):+.1f}", "| severe ones", f"{100 * (-k[k.severe].abs126.mean() - .0035):+.1f}", "| buying panics", f"{100 * (k[k.fate == 'panic'].abs126.mean() - .001):+.1f}")
