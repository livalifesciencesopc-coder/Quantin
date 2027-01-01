"""B11 and B12: the exam years for the one frozen rule. Opened on 1 Jan 2027. Rule and guesses in guesses.md.
The first run started on 2 January 2024 by a labelling slip and gave +51.6% against +9.0% for Bitcoin; from 1 January it is what this prints now. The rule did not change."""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

from slow import COST, calm, gain, load, run, skill, stats, votes

S, E = "2024-01-01", "2026-12-31"; c, p = load(E); b = gain(p); w = votes(c).mean(axis=1) * calm(c); x = run(w, p)[S:E]; d = run(w, p, 2 * COST)[S:E]; h = b[S:E]
def line(n, r): g, s, f = stats(r); print(f"{n:28s} {(1 + r).prod() - 1:+6.1%} in all, {g:+6.1%} a year, Sharpe {s:5.2f}, worst fall {f:6.1%}")
line("Bitcoin, held", h); line("frozen rule", x.r); line("frozen rule, costs doubled", d.r); a, t, k = skill(x.r, h); print(f"in the market {x['in'].mean():.0%}, {x.moved.sum() / 3:.1f} full moves a year, {(x.moved > 0).sum()} trades; extra return at equal market risk {a:+.1%} a year (t {t:+.1f}); moves with Bitcoin {k:.2f} to 1")
y = lambda r: (1 + r).groupby(r.index.year).prod() - 1; print((100 * pd.DataFrame({"Bitcoin": y(h), "rule": y(x.r)})).round(1).T.to_string())
R = []
for f in sorted(Path("data/bitcoin/coins").glob("*.csv")):
    q = pd.read_csv(f); z = pd.Series(q.PriceUSD.to_numpy(float), pd.to_datetime(q.time.str[:10])).asfreq("D").ffill()
    if f.stem == "btc" or z.index[-1] < pd.Timestamp("2025-06-01"): continue
    u = z.shift(-1); r = gain(u)[:z.index[-1]]; v = run(votes(z).mean(axis=1) * calm(z), u, .003)[S:z.index[-1]]; R.append((f.stem, (1 + r[S:]).prod() - 1, (1 + v.r).prod() - 1, stats(r[S:])[1], stats(v.r)[1], stats(r[S:])[2], stats(v.r)[2]))
o = pd.DataFrame(R, columns=["coin", "hold", "rule", "hold_sh", "rule_sh", "hold_dd", "rule_dd"]).set_index("coin"); print("\nother coins, 1 Jan 2024 to 23 May 2026"); print(o.round(2).to_string()); print(f"{len(o)} coins: made money holding {(o.hold > 0).sum()}, rule {(o['rule'] > 0).sum()}; rule better on Sharpe in {(o.rule_sh > o.hold_sh).sum()}; middle result {o.hold.median():+.0%} held, {o['rule'].median():+.0%} rule; middle worst fall {o.hold_dd.median():.0%} held, {o.rule_dd.median():.0%} rule")
