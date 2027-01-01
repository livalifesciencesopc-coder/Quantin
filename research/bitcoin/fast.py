"""B1 to B7: the post's hourly breakout and its 180 versions, its other three families, and the day version of a volatility breakout. Guesses in guesses.md.
The engine is written from his description: signal on a closed hour, buy at the next open, stop first if stop and target fall in the same hour, 0.10% fee and 0.05% slippage
a side, 0.5% of the account at risk, at most 30% of it in the market. His target is filled without slippage, as in his own code."""
import sys

import numpy as np
import pandas as pd

P = {"2013-18": ("2013-01-01", "2018-12-31 23:00"), "2019-23": ("2019-01-01", "2023-12-31 23:00")}; HIS = ("2023-12-30", "2026-12-30 23:00")
H = pd.read_csv("data/bitcoin/hours.csv", index_col=0, parse_dates=True)


def atr(h, l, c, n=14):
    """Wilder's average true range."""
    pc = np.r_[np.nan, c[:-1]]; tr = np.fmax(h - l, np.fmax(abs(h - pc), abs(l - pc))); out = np.full(len(c), np.nan); out[n] = tr[1:n + 1].mean()
    for i in range(n + 1, len(c)): out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def prior(x, n, f):
    """Highest or lowest of the n hours before each hour, that hour itself left out."""
    return getattr(pd.Series(x).rolling(n), f)().shift(1).to_numpy()


def trade(sig, dist, o, h, l, c, tp=2.0, hold=None, out_sig=None, fee=.001, slip=.0005, risk=.005, cap=.30, start=10_000.0, first=200):
    """Every trade in order: (hour in, hour out, price in, price out, size, profit)."""
    eq, pos, T, n = start, None, [], len(c); S = np.flatnonzero(sig).tolist(); k = 0; o, h, l, d = o.tolist(), h.tolist(), l.tolist(), dist.tolist(); xs = out_sig.tolist() if out_sig is not None else None; i = first
    while i < n:
        if pos is None:
            while k < len(S) and S[k] < i - 1: k += 1
            if k == len(S): break
            i = max(i, S[k] + 1)
            if i >= n: break
            x = d[i - 1]; e = o[i] * (1 + slip)
            if not x > 0 or e - x <= 0: k += 1; i += 1; continue
            st = e - x; size = min(eq * risk / (x + fee * (e + st) + slip * st), eq * cap / e); pos = (i, e, st, e + tp * x if tp else None, size)
        t0, e, st, goal, size = pos; out = None
        if l[i] <= st: out = min(st, o[i]) * (1 - slip)
        elif goal is not None and h[i] >= goal: out = max(goal, o[i])
        elif i + 1 < n and ((hold and i + 1 - t0 >= hold) or (xs and xs[i])): out = o[i + 1] * (1 - slip)
        if out is not None: p = size * (out - e) - fee * size * (out + e); eq += p; T.append((t0, i, e, out, size, p)); pos = None; k += 1
        i += 1
    return T


def score(T, fee=.001, slip=.0005, start=10_000.0):
    if not T: return dict(n=0, end=start, win=np.nan, pf=np.nan, dd=0.0, gross=np.nan, net=np.nan, t=np.nan)
    a = np.array(T, float); p = a[:, 5]; eq = start + np.r_[0, p.cumsum()]; net = a[:, 5] / (a[:, 4] * a[:, 2]); w = p > 0
    return dict(n=len(T), end=eq[-1], win=w.mean(), pf=p[w].sum() / max(-p[~w].sum(), 1e-9), dd=(1 - eq / np.maximum.accumulate(eq)).max(), net=1e4 * net.mean(), t=net.mean() / net.std(ddof=1) * len(T) ** .5 if len(T) > 2 else np.nan)


def cut(a, b, warm=720):
    """The hours of a period with a warm-up in front, and where the period starts."""
    i = H.index.searchsorted(pd.Timestamp(a)); j = H.index.searchsorted(pd.Timestamp(b), side="right"); s = max(i - warm, 0); return H.iloc[s:j], i - s


def show(name, rows): print(f"  {name:44s}" + " | ".join(f"{r['n']:5d} trades, ends ${r['end']:7,.0f}, wins {r['win']:4.0%}, PF {r['pf']:4.2f}, fall {r['dd']:4.0%}, a trade {r['net']:+6.0f} bp (t {r['t']:+.1f})" for r in rows))


if __name__ == "__main__":
    what = sys.argv[1:] or ["B1", "B2", "B3", "B4", "B5", "B6", "B7"]
    G30 = [(lb, sl, 2) for lb in (24, 48, 96, 168, 336, 480) for sl in (1, 2, 3, 5, 8)]; G150 = [(lb, sl, tp) for lb in (12, 24, 36, 48, 72, 96, 168, 240, 336, 480) for sl in (1, 2, 3, 5, 8) for tp in (1, 3, 5)]
    if "B1" in what:
        x, first = cut(*HIS, warm=0); o, h, l, c = (x[k].to_numpy() for k in ("open", "high", "low", "close")); a = atr(h, l, c); print(f"B1. His three years, {len(x):,} hours ({x.index[0]} to {x.index[-1]}). His numbers: 343 trades, $7,622, 32.9%, 0.73, 26.4%; no costs $9,976")
        sig = lambda n: c > np.nan_to_num(prior(h, n, "max"), nan=np.inf); show("baseline", [score(trade(sig(48), 2 * a, o, h, l, c))]); show("without costs", [score(trade(sig(48), 2 * a, o, h, l, c, fee=0, slip=0))]); show("target 8R", [score(trade(sig(48), 2 * a, o, h, l, c, tp=8))])
        his = {24: (4944, 6627, 8759, 9505, 10324), 48: (6041, 7622, 8210, 9438, 10311), 96: (7028, 7916, 9075, 10146, 9762), 168: (7990, 8576, 9874, 10252, 10243), 336: (8273, 8850, 10140, 9980, 10315), 480: (8663, 9024, 10357, 10613, 10317)}; E = []
        for lb, sl, tp in G30: e = score(trade(sig(lb), sl * a, o, h, l, c, tp=tp))["end"]; E.append((lb, sl, e, his[lb][(1, 2, 3, 5, 8).index(sl)]))
        d = pd.DataFrame(E, columns=["look", "stop", "ours", "his"]); print(d.assign(ours=d.ours.round(0)).pivot(index="look", columns="stop").to_string()); print(f"  gap to his: middle {(d.ours / d.his - 1).abs().median():.1%}, largest {(d.ours / d.his - 1).abs().max():.1%}")
    Q = {}
    for n, (s, e) in P.items():
        x, first = cut(s, e); o, h, l, c = (x[k].to_numpy() for k in ("open", "high", "low", "close")); Q[n] = (o, h, l, c, atr(h, l, c), first); print(f"{n}: Bitcoin {c[-1] / o[first] - 1:+.0%}")
    def both(f, **k): return [score(f(*Q[n], **k)) for n in P]
    brk = lambda o, h, l, c, a, first, lb=48, sl=2, tp=2, hold=None, **k: trade(c > np.nan_to_num(prior(h, lb, "max"), nan=np.inf), sl * a, o, h, l, c, tp=tp, hold=hold, first=first, **k)
    if "B2" in what:
        print("\nB2. His rule on the years before"); show("baseline", both(brk)); show("without costs", both(brk, fee=0, slip=0)); show("costs doubled", both(brk, fee=.002, slip=.001)); R = []
        for lb, sl, tp in G30 + G150: u, v = both(brk, lb=lb, sl=sl, tp=tp); R.append(dict(look=lb, stop=sl, target=tp, n1=u["n"], end1=u["end"], dd1=u["dd"], n2=v["n"], end2=v["end"], dd2=v["dd"]))
        r = pd.DataFrame(R); r.to_csv("data/bitcoin/his_versions.csv", index=False); g1, g2 = r.end1 > 10_000, r.end2 > 10_000; print(f"  {len(r)} versions: {g1.mean():.0%} made money in 2013-18, {g2.mean():.0%} in 2019-23, {(g1 & g2).mean():.0%} in both. Middle end {r.end1.median():,.0f} and {r.end2.median():,.0f}")
        top = r.nlargest(10, "end1"); print("  ten best of 2013-18 and what they did next:"); print(top.round({"end1": 0, "end2": 0, "dd1": 2, "dd2": 2}).to_string(index=False)); b = r[g1 & g2].assign(year2=lambda d: (d.end2 / 1e4) ** .2 - 1).sort_values("end2", ascending=False); print(f"  best in 2019-23 of those that made money in both: {b.year2.head(3).map('{:.1%}'.format).tolist()} a year")
    if "B3" in what: print("\nB3. Same entry, no target, out after 72 hours"); show("with the 2 ATR stop", both(brk, tp=None, hold=72)); show("  before costs", both(brk, tp=None, hold=72, fee=0, slip=0)); show("without a stop", both(brk, sl=50, tp=None, hold=72)); show("  before costs", both(brk, sl=50, tp=None, hold=72, fee=0, slip=0))
    if "B4" in what:
        print("\nB4. Buying dips")
        def dip(o, h, l, c, a, first, n=20, k=2.0, **kw): s = pd.Series(c); m, d = s.rolling(n).mean().to_numpy(), s.rolling(n).std().to_numpy(); return trade(np.nan_to_num(c - (m - k * d), nan=1) < 0, 3 * a, o, h, l, c, tp=None, out_sig=c >= m, first=first, **kw)
        for n in (20, 48, 96):
            for k in (2.0, 2.5, 3.0): show(f"{n} hours, {k} deviations", both(dip, n=n, k=k)); show("  before costs", both(dip, n=n, k=k, fee=0, slip=0))
    if "B5" in what:
        print("\nB5. False breakouts")
        def sweep(o, h, l, c, a, first, n=24, hold=None, tp=2, **kw): lo = prior(l, n, "min"); s = (l < lo) & (c > lo); return trade(s, c - l + .1 * a, o, h, l, c, tp=tp, hold=hold, first=first, **kw)
        for n in (24, 48, 168):
            for nm, kw in (("target 2R", dict(tp=2)), ("72 hours", dict(tp=None, hold=72))): show(f"{n} hours, {nm}", both(sweep, n=n, **kw)); show("  before costs", both(sweep, n=n, fee=0, slip=0, **kw))
    if "B6" in what:
        print("\nB6. Volatility jumps")
        def jump(o, h, l, c, a, first, m=2, calm=False, hold=24, **kw):
            pa = np.r_[np.nan, a[:-1]]; s = (h - l >= m * pa) & (c >= h - .25 * (h - l))
            if calm: q = pd.Series(a / c); s &= np.r_[False, (q <= q.rolling(720, min_periods=300).quantile(1 / 3)).to_numpy()[:-1]]
            return trade(s, 2 * a, o, h, l, c, tp=None, hold=hold, first=first, **kw)
        for m in (2, 3):
            for calm in (False, True):
                for hold in (24, 72): show(f"{m}x usual, {'after calm' if calm else 'any time'}, out after {hold}h", both(jump, m=m, calm=calm, hold=hold)); show("  before costs", both(jump, m=m, calm=calm, hold=hold, fee=0, slip=0))
    if "B7" in what:
        print("\nB7. Day version: in at today's open plus k times yesterday's range, out at the end of the day, all in")
        d = pd.read_csv("data/bitcoin/days.csv", index_col=0, parse_dates=True); rng = (d.high - d.low).shift(1)
        for k in (.3, .5, .7):
            lvl = d.open + k * rng; on = d.high >= lvl; L = []
            for cost in (.0015, .003, 0):
                r = (d.close * (1 - cost) / (np.maximum(lvl, d.open) * (1 + cost)) - 1).where(on, 0.0)
                for s, e in P.values(): z = r[s:e[:10]]; v = (1 + z).cumprod(); L.append(f"{v.iloc[-1] ** (365 / len(z)) - 1:+5.0%} a year, Sharpe {z.mean() / z.std() * 365 ** .5:5.2f}, fall {(1 - v / v.cummax()).max():4.0%}")
            print(f"  k {k}: his costs " + " / ".join(L[:2]) + " | doubled " + " / ".join(L[2:4]) + " | none " + " / ".join(L[4:]) + f" | in on {on[P['2013-18'][0]:].mean():.0%} of days")
