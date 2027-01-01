"""The numbers the news desk uses, from the saved shocks: three outcomes, 6 months, stock minus S&P 500. (offline)"""
import numpy as np
import pandas as pd

from judge import k, e
from shocks import stat

k["what"] = np.where(k.fate == "panic", "scare", np.where(k.severe, "problem", "dent")); k[["ticker", "day", "what", "rel126", "month", "late"]].to_csv("data/news_truth.csv", index=False)
y = k[k.rel126.notna()].copy(); y["cap"] = y.rel126.clip(-.5, .5)
print("\n=== three outcomes, 6 months, stock minus S&P: mean | each trade capped at 50 points | median | beat the S&P")
for n, q in (("2012-19", ~y.late), ("2020-23", y.late), ("all", y.late | True)):
    for w in ("scare", "dent", "problem"):
        x = y[q & (y.what == w)]; m, t = stat(x.cap.to_numpy(), x.month.to_numpy()); print(f"  {n:8s} {w:8s} n {len(x):3d} ({len(x) / q.sum():.0%}) | {100 * x.rel126.mean():+6.1f} | {100 * m:+6.1f} (t {t:+.1f}) | {100 * x.rel126.median():+6.1f} | {(x.rel126 > 0).mean():.0%}")
d, t = stat(y[y.what != "dent"].cap.to_numpy(), y[y.what != "dent"].month.to_numpy(), (y[y.what != "dent"].what == "scare").to_numpy()); print(f"  scare minus problem, capped: {100 * d:+.1f} (t {t:+.1f})")
S, D, P = (y[y.what == w].cap.mean() for w in ("scare", "dent", "problem")); s, d, p = (float((y.what == w).mean()) for w in ("scare", "dent", "problem"))
print("  share of its calls that are right | buy when it says scare | short when it says problem   (the wrong ones spread like the base rates; costs taken off)")
for a in (.5, .6, .7, .8, .9): print(f"  {a:.0%} | {100 * (a * S + (1 - a) * (D * d + P * p) / (d + p) - .001):+5.1f} | {-100 * (a * P + (1 - a) * (S * s + D * d) / (s + d)) - .35:+5.1f}")
print("  plain dollars:", {w: f"{100 * y[y.what == w].abs126.mean():+.1f}" for w in ("scare", "dent", "problem")}, "| all shocks", len(e), "| with known profit a year later", len(k))
