"""B13 to B15: the frozen rule with real fees, with fewer trades, and after Indian tax. B14 is judged on 2013-2023 only."""
import numpy as np
import pandas as pd

from slow import P, calm, load, run, skill, stats, votes

c, p = load("2026-12-31"); p.iloc[-1] = c.iloc[-1]; b = (p.shift(-1) / p - 1).fillna(0); w = votes(c).mean(axis=1) * calm(c); E = {**P, "2024-26": ("2024-01-01", "2026-12-31")}
print("B13. Costs a side: growth a year, Sharpe, worst fall"); [print(f"  {k:.2%}  " + " | ".join("{:+6.1%} {:5.2f} {:6.1%}".format(*stats(run(w, p, k).r[s:e])) for s, e in E.values())) for k in (.0015, .003, .0045, .0085)]
print("\nB14. At 0.30% a side, trade only when this far from the wanted share (2013-18 | 2019-23 decide; 2024-26 only shown)")
for band in (.05, .10, .15, .20): x = run(w, p, .003, band); print(f"  {band:.0%}  " + " | ".join("{:+6.1%} {:5.2f} {:6.1%}".format(*stats(x.r[s:e])) + f" {(x.moved[s:e] > 0).sum() / (len(x[s:e]) / 365):4.0f} trades a year" for s, e in E.values()))


def taxed(s, e, cost=.003, rate=.312, offset=False):
    """Account after tax, average-cost method. Tax is taken at each sale. Losses count only if offset."""
    x = run(w, p, cost)[s:e]; q = p.reindex(x.index); cash, coins, basis, paid, sales, pool = 1.0, 0.0, 0.0, 0.0, 0.0, 0.0
    for d, a in w[s:e].fillna(0).items():
        px = q[d]; v = cash + coins * px; have = coins * px / v
        if abs(a - have) > .05 or (a == 0 and coins > 0):
            t = (a - have) * v
            if t > 0: coins += t * (1 - cost) / px; basis += t; cash -= t
            else:
                n = min(-t / px, coins); cut = n / coins; gain = n * px * (1 - cost) - basis * cut; cash += n * px * (1 - cost); basis *= 1 - cut; coins -= n; sales += n * px
                if offset: pool += gain
                elif gain > 0: cash -= rate * gain; paid += rate * gain
    v = cash + coins * q.iloc[-1]; return v - (rate * max(pool, 0) if offset else 0) - 1, paid, sales


a = taxed("2024-01-01", "2026-12-31", rate=0); i = taxed("2024-01-01", "2026-12-31"); u = taxed("2024-01-01", "2026-12-31", rate=.24, offset=True)
print(f"\nB15. 2024-26 at 0.30% a side: before tax {a[0]:+.1%}; Indian rule (31.2% of each gain, losses ignored) {i[0]:+.1%}, tax paid {i[1]:.1%} of the starting money; for comparison a 24% tax on the net gain at the end {u[0]:+.1%}. Sales in three years: {a[2]:.1f} times the starting money, so the 1% withheld on each sale adds up to {a[2] * .01:.0%} of it, returned only with the tax return")
