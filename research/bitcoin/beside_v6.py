"""B16 and B17: the Bitcoin rule next to v6. Runs on the Mac only, because v6 needs the paid prices there.

    PYTHONPATH=.:research/bitcoin python research/bitcoin/beside_v6.py
v6's day ends at 21:00 UTC; the bot is valued at 02:43 UTC that night. Weekend moves of Bitcoin land on Monday."""
import numpy as np
import pandas as pd

from quantin import core, paper
from slow import calm, load, votes

COST, BAND = .003, .10; c, p = load("2026-12-31"); p.iloc[-1] = c.iloc[-1]; w = (votes(c).mean(axis=1) * calm(c)).fillna(0)
end = "2026-12-31"; v = core.daily_value(core.run(core.build(end)), end); spy = paper._spy(); days = v.index[v.index >= "2013-01-02"]; sp = spy.reindex(days).ffill().pct_change().fillna(0); r6 = v.reindex(days).pct_change().fillna(0); q = p.reindex(days, method="ffill"); rb = q.pct_change().fillna(0); w = w.reindex(days, method="ffill")
E = {"2013-18": ("2013", "2018"), "2019-23": ("2019", "2023"), "2024-26 (seen)": ("2024", "2026")}


def mix(x):
    """Fund with up to x in Bitcoin, paid for out of v6 and given back to it. Decided each night, traded when more than 10% of x away."""
    have, R = 0.0, []
    for t, (a, b, s) in enumerate(zip(w.shift(1).fillna(0) * x, rb, r6)): move = a - have if abs(a - have) > BAND * x or (a == 0 and have > 0) else 0.0; have += move; g = have * b + (1 - have) * s - (COST + .0005) * abs(move); R.append(g); have = have * (1 + b) / (1 + g)
    return pd.Series(R, days)


def st(r): k = (1 + r).cumprod(); return f"{k.iloc[-1] ** (252 / len(r)) - 1:+6.1%} {r.mean() / r.std() * 252 ** .5:5.2f} {(k / k.cummax().clip(lower=1) - 1).min():6.1%}"


bot = mix(1.0) - 0                                                      # all of the bot's idle money in v6: only for the correlation of the parts
alone = (w.shift(1).fillna(0) * rb); print("growth a year, Sharpe, worst fall: " + " | ".join(E)); print(f"{'S&P 500':28s}" + " | ".join(st(sp[a:b]) for a, b in E.values())); print(f"{'v6':28s}" + " | ".join(st(r6[a:b]) for a, b in E.values()))
M = {x: mix(x) for x in (.05, .10, .20, .30)}
for x, r in M.items(): print(f"{f'v6, up to {x:.0%} in the bot':28s}" + " | ".join(st(r[a:b]) for a, b in E.values()))
print(f"{'v6, 20% Bitcoin always':28s}" + " | ".join(st((.2 * rb + .8 * r6)[a:b]) for a, b in E.values()))
print("\ndaily correlation of the bot with v6: " + ", ".join(f"{n} {alone[a:b].corr(r6[a:b]):.2f}" for n, (a, b) in E.items())); m = lambda r: (1 + r).resample("ME").prod() - 1; print("monthly: " + ", ".join(f"{n} {m(alone[a:b]).corr(m(r6[a:b])):.2f}" for n, (a, b) in E.items()))
y = lambda r: (100 * ((1 + r).groupby(r.index.year).prod() - 1)).round(0).astype(int); print(pd.DataFrame({"S&P 500": y(sp), "v6": y(r6), "v6 + 20%": y(M[.2]), "v6 + 30%": y(M[.3])}).T.to_string()); print("average share in Bitcoin at 20%:", ", ".join(f"{n} {.2 * w[a:b].mean():.1%}" for n, (a, b) in E.items()))
