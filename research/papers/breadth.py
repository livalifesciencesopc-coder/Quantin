"""P3: would the news desk find more, and as good, chances among smaller companies? The test of research/news by size. Guesses in guesses.md. (offline)"""
import sys

import numpy as np
import pandas as pd

sys.path[:0] = ["research/news", "."]
import shocks  # noqa: E402
from quantin import core  # noqa: E402

G = ((0, 200), (200, 500), (500, 1000)); keep = shocks.TOP; shocks.TOP = 1000
e = shocks.events(); e["fate"] = shocks.hindsight(e); p = pd.read_csv(core.PANEL, usecols=["cik", "fy_end", "decided", "ebit"], parse_dates=["fy_end", "decided"]).dropna(subset=["ebit"]).sort_values("decided").drop_duplicates(["cik", "fy_end"]); g = {c: x for c, x in p.groupby("cik")}


def severe(d, c):
    x = g[c]; a = x[x.decided <= d].sort_values("fy_end").tail(1).ebit.iloc[0]; b = x[(x.fy_end >= d + pd.Timedelta(days=270)) & (x.fy_end < d + pd.Timedelta(days=640)) & (x.decided <= shocks.END)].sort_values("fy_end").head(1).ebit.iloc[0]; return b < a - .5 * abs(a)


k = e.fate.notna(); e.loc[k, "what"] = np.where(e[k].fate == "panic", "scare", np.where([severe(d, c) for d, c in zip(e[k].day, e[k].cik)], "problem", "dent")); e["cap"] = e.rel126.clip(-.5, .5); e.to_csv("data/news_shocks_1000.csv", index=False)
for lo, hi in G:
    x = e[(e["rank"] > lo) & (e["rank"] <= hi)]; print(f"\nranks {lo + 1}-{hi}: {len(x)} falls, {len(x) / 11.75:.0f} a year, busiest month {x.groupby('month').size().max()}")
    for n, q in (("2012-19", ~x.late), ("2020-23", x.late), ("all", x.late | True)):
        y = x[q & x.rel126.notna()]; m, t = shocks.stat(y.cap.to_numpy(), y.month.to_numpy()); L = [f"all {100 * m:+5.1f} (t {t:+.1f}), beat S&P {(y.rel126 > 0).mean():.0%}"]; z = y[y.what.notna()]
        for w in ("scare", "dent", "problem"): u = z[z.what == w]; m, t = shocks.stat(u.cap.to_numpy(), u.month.to_numpy()); L.append(f"{w} {len(u) / max(len(z), 1):.0%}: {100 * m:+5.1f} (t {t:+.1f})")
        d, t = shocks.stat(z[z.what != "dent"].cap.to_numpy(), z[z.what != "dent"].month.to_numpy(), (z[z.what != "dent"].what == "scare").to_numpy()); print(f"  {n:8s} " + " | ".join(L) + f" | scare minus problem {100 * d:+.1f} (t {t:+.1f})")
    z = x[x.what.notna() & x.rel126.notna()]; S, D, P = (z[z.what == w].cap.mean() for w in ("scare", "dent", "problem")); s, d, q = (float((z.what == w).mean()) for w in ("scare", "dent", "problem"))
    print("  right 6 / 7 / 8 times in 10, after costs of 0.2 points (0.1 for the largest): buys " + " / ".join(f"{100 * (a * S + (1 - a) * (D * d + P * q) / (d + q) - (.001 if hi == 200 else .002)):+.1f}" for a in (.6, .7, .8)) + "; shorts " + " / ".join(f"{-100 * (a * P + (1 - a) * (S * s + D * d) / (s + d)) - (.35 if hi == 200 else .7):+.1f}" for a in (.6, .7, .8)))

# ---- what the news desk now covers: the 500 largest together. Saved for the blind test (research/news/releases.py --500, blind.py --500)
x = e[e["rank"] <= 500]; x[["ticker", "day", "cik", "drop", "rank", "what", "rel126", "month", "late"]].to_csv("data/news_shocks_500.csv", index=False); z = x[x.what.notna() & x.rel126.notna()]
print(f"\nthe 500 largest: {len(x)} falls, {len(x) / 11.75:.0f} a year, {len(z)} with a known outcome; months: middle one {x.groupby('month').size().median():.0f}, busiest {x.groupby('month').size().max()}")
for w in ("scare", "dent", "problem"): u = z[z.what == w]; m, t = shocks.stat(u.cap.to_numpy(), u.month.to_numpy()); print(f"  {w} {len(u) / len(z):.0%}: {100 * m:+.1f} (t {t:+.1f}), middle one {100 * u.rel126.median():+.1f}, beat the S&P {(u.rel126 > 0).mean():.0%}")
