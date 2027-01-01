"""B8 to B10: slow trend rules on Bitcoin, one decision a day. Guesses in guesses.md.
A rule looks at closes up to 00:00 UTC and trades at the price of 02:43 UTC, when Quantin's nightly job runs. 0.15% a side on what moves. Idle money earns nothing.
The exam years are cut off when prices are loaded; exam.py is the only script that opens them.
Returns are labelled by the day they were earned. Until the review of 1 Jan 2027 they carried the day before, which left 1 and 2 January 2024 out of every test."""
import sys

import numpy as np
import pandas as pd

END = "2023-12-31"; P = {"2013-18": ("2013-01-01", "2018-12-31"), "2019-23": ("2019-01-01", "2023-12-31")}; COST = .0015
AVG, HIGH, UP = (50, 100, 150, 200), (20, 55, 100, 200), (28, 90, 180, 365)


def load(end=END):
    """Closes (day ends 00:00 UTC) and the price at 02:43 UTC of the day after, both indexed by the day that closed."""
    c = pd.read_csv("data/bitcoin/days.csv", index_col=0, parse_dates=True).close[:end]; p = pd.read_csv("data/bitcoin/at_0243.csv", index_col=0, parse_dates=True).price; p.index = p.index.normalize() - pd.Timedelta(days=1); return c, p.reindex(c.index)


def channel(c, n):
    """In at the highest close of n days, out at the lowest close of n/2 days."""
    up, dn = (c >= c.rolling(n).max()).to_numpy(), (c <= c.rolling(n // 2).min()).to_numpy(); ok = c.rolling(n).count().to_numpy() == n; on, out = 0.0, []
    for a, b, k in zip(up, dn, ok): on = 1.0 if (a and k) else 0.0 if b else on; out.append(on if k else np.nan)
    return pd.Series(out, c.index)


def votes(c):
    v = {f"above {n}-day average": (c > c.rolling(n).mean()).astype(float).where(c.rolling(n).count() == n) for n in AVG}
    v |= {f"{n}-day high": channel(c, n) for n in HIGH}; v |= {f"up over {n} days": (c > c.shift(n)).astype(float).where(c.shift(n).notna()) for n in UP}; return pd.DataFrame(v)


def calm(c, target=.40, days=60): return (target / (c.pct_change().rolling(days).std() * 365 ** .5)).clip(upper=1.0)


def gain(p):
    """Bitcoin's own return from one 02:43 to the next, labelled by the day it starts."""
    r = (p.shift(-1) / p - 1).fillna(0); r.index = r.index + pd.Timedelta(days=1); return r


def run(w, p, cost=COST, band=.05):
    """Daily growth of an account that wants share w (known at the close) in Bitcoin. It trades when it is more than `band` away from that share, or wants to be fully out."""
    r = p.shift(-1) / p - 1; have, R, X, M = 0.0, [], [], []
    for a, b in zip(w.fillna(0).to_numpy(), r.to_numpy()):
        move = a - have if abs(a - have) > band or (a == 0 and have > 0) else 0.0; have += move; g = -cost * abs(move); b = 0.0 if np.isnan(b) else b; R.append((1 + g) * (1 + have * b) - 1); X.append(have); M.append(abs(move)); have = have * (1 + b) / (1 + have * b)
    return pd.DataFrame({"r": R, "in": X, "moved": M}, w.index + pd.Timedelta(days=1))


def stats(r): v = (1 + r).cumprod(); return v.iloc[-1] ** (365 / len(r)) - 1, r.mean() / r.std() * 365 ** .5 if r.std() > 0 else 0.0, (v / v.cummax().clip(lower=1) - 1).min()


def skill(r, b):
    """Extra return a year over holding the same market risk, with a t from monthly sums."""
    k = np.polyfit(b, r, 1)[0]; m = (r - k * b).resample("ME").sum(); return 12 * m.mean(), m.mean() / m.std() * len(m) ** .5, k


def luck(x, p, n=2000, seed=1):
    """Share of accounts with the same holdings on shuffled dates (the whole series moved round by a random number of days) that did as well per unit of risk."""
    r = gain(p).reindex(x.index).to_numpy(); w = x["in"].to_numpy(); c = COST * x.moved.to_numpy(); s = lambda w, c: (lambda z: z.mean() / z.std())(w * r - c); mine = s(w, c); g = np.random.default_rng(seed).integers(30, len(w) - 30, n); return float(np.mean([s(np.roll(w, k), np.roll(c, k)) >= mine for k in g]))


def line(name, x, b):
    out = []
    for s, e in P.values(): y = x[s:e]; g, sh, dd = stats(y.r); a, t, _ = skill(y.r, b[s:e]); out.append(f"{g:+5.0%} {sh:5.2f} {dd:5.0%}  in {y['in'].mean():3.0%}, {y.moved.sum() / (len(y) / 365):4.1f} moves, extra {a:+4.0%} (t {t:+.1f})")
    print(f"  {name:34s}" + " | ".join(out))


if __name__ == "__main__":
    c, p = load(); b = gain(p); hold = pd.DataFrame({"r": b, "in": 1.0, "moved": 0.0}); V = votes(c); print("growth a year, Sharpe, worst fall, share of the time in, full moves a year, extra return at equal market risk. 2013-18 | 2019-23"); line("hold Bitcoin", hold, b)
    print("\nB8. Twelve rules, all in or all out"); H = {s: stats(b[slice(*P[s])]) for s in P}; ok = 0
    for k in V: x = run(V[k], p); line(k, x, b); z = {s: stats(x.r[slice(*P[s])]) for s in P}; ok += all(z[s][0] > 0 and z[s][1] > H[s][1] and z[s][2] > H[s][2] for s in P)
    print(f"  {ok} of {V.shape[1]} make money, beat holding on Sharpe and have a smaller worst fall in both periods")
    print("\nB9. The vote of all twelve"); W = V.mean(axis=1).where(V.notna().all(axis=1), V.mean(axis=1)); A = {"vote": W, "vote, less when wild": W * calm(c)}
    for n, w in A.items():
        x = run(w, p); line(n, x, b); line("  costs doubled", run(w, p, 2 * COST), b); print(f"  {'  same holdings on shuffled dates':34s}" + " | ".join(f"{luck(x[s:e], p):.1%} did as well per unit of risk" for s, e in P.values()))
    print("\nneighbours of the vote"); [line(n, run(w, p), b) for n, w in {"averages only": V.iloc[:, :4].mean(axis=1), "highs only": V.iloc[:, 4:8].mean(axis=1), "up-over only": V.iloc[:, 8:].mean(axis=1), "six fastest": V.iloc[:, [0, 1, 4, 5, 8, 9]].mean(axis=1), "six slowest": V.iloc[:, [2, 3, 6, 7, 10, 11]].mean(axis=1), "majority: all in above half": (W > .5).astype(float), "wild: 30% a year": W * calm(c, .3), "wild: 50% a year": W * calm(c, .5), "wild: 30 days": W * calm(c, days=30), "wild: 90 days": W * calm(c, days=90)}.items()]
    print("\nwhen the job only runs Tuesday to Saturday"); q = W.copy(); q[q.index.dayofweek >= 5] = np.nan; q = q.ffill(); line("vote", run(q, p), b); q2 = (W * calm(c)).copy(); q2[q2.index.dayofweek >= 5] = np.nan; line("vote, less when wild", run(q2.ffill(), p), b)
    y = lambda r: ((1 + r).groupby(r.index.year).prod() - 1); print("\nby year, %"); print((100 * pd.DataFrame({"hold": y(b), **{n: y(run(w, p).r) for n, w in A.items()}})).loc[2013:2023].round(0).astype(int).T.to_string())
