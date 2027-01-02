"""T1 to T7: the Bitcoin bot's twelve questions, unchanged, on 25 other markets. Guesses in guesses.md. Runs on the Mac, offline.

    python research/trend/markets.py            2008 to 2023
    python research/trend/markets.py --exam     adds 2024 to 2026; to be run once
A close decides, the next close trades, the day after that earns. Money not in a market earns Treasury bills; what is borrowed costs bills + 1%; shorts cost 0.5% a year."""
import sys

import numpy as np
import pandas as pd

sys.path[:0] = [".", "research/bitcoin", "research/trend"]
from fetch import MARKETS  # noqa: E402
from slow import votes  # noqa: E402

EXAM = "--exam" in sys.argv; END = "2026-12-31" if EXAM else "2023-12-31"; X = {"2024-26": ("2024", "2026")} if EXAM else {}
P = {"2008-15": ("2008", "2015"), "2016-23": ("2016", "2023")} | X; PV = {"2012-19": ("2012-04", "2019"), "2020-23": ("2020", "2023")} | X
p = pd.read_csv("data/trend/prices.csv", index_col=0, parse_dates=True)[:END]; p = p[p.SPY.notna()][list(MARKETS)]; btc = pd.read_csv("data/bitcoin/days.csv", index_col=0, parse_dates=True).close
bil = pd.read_csv("data/reference/bil_full.csv", header=None, skiprows=3); bil = pd.Series(bil[1].to_numpy(float), pd.to_datetime(bil[0])); BILLS = bil.reindex(p.index).pct_change().fillna(0.0)
FEE = {"ETH-USD": .003, "BTC": .003}


def ask(p):
    """Share of yeses and yearly swing of each market, from its 250th close on."""
    V, S = {}, {}
    for m in p:
        c = p[m].dropna(); ok = np.arange(len(c)) >= 250; V[m] = votes(c).mean(axis=1).where(ok); S[m] = (c.pct_change().rolling(60).std() * 252 ** .5).where(ok)
    return pd.DataFrame(V).reindex(p.index), pd.DataFrame(S).reindex(p.index)


def account(W, full, p, fee=1.0, band=.10):
    """Daily growth of an account that wants weights W, decided at each close and traded at the next one, when a market is more than 10% of its full size `full` away or should be zero."""
    R = p.pct_change(fill_method=None).fillna(0).to_numpy(); w, f = W.fillna(0).to_numpy(), full.fillna(0).to_numpy(); cost = fee * np.array([FEE.get(m, .0005) for m in p]); b = BILLS.to_numpy(); have = np.zeros(p.shape[1]); out, inn, moved = [], [], []
    for t in range(len(p)):
        s = have.sum(); g = have @ R[t] + (1 - s) * b[t] - max(s - 1, 0) * .01 / 252 - np.maximum(-have, 0).sum() * .005 / 252; now = have * (1 + R[t]) / (1 + g); inn.append(np.abs(have).sum())
        if t: want = w[t - 1]; go = (np.abs(want - now) > band * f[t - 1]) | ((want == 0) & (now != 0)); move = np.where(go, want - now, 0.0); g -= np.abs(move) @ cost; have = now + move; moved.append(np.abs(move).sum())
        out.append(g)
    return pd.DataFrame({"r": out, "in": inn, "moved": [0.0] + moved}, p.index)


def stats(r): v = (1 + r).cumprod(); e = r - BILLS.reindex(r.index); return v.iloc[-1] ** (252 / len(r)) - 1, e.mean() / e.std() * 252 ** .5 if e.std() > 0 else np.nan, (v / v.cummax().clip(lower=1) - 1).min()


def extra(r, m):
    """Extra return a year at equal market risk, and its t from monthly sums."""
    b = BILLS.reindex(r.index); x, y = m - b, r - b; k = np.polyfit(x, y, 1)[0]; z = (y - k * x).resample("ME").sum(); return 12 * z.mean(), z.mean() / z.std() * len(z) ** .5


def line(n, r, per=P, x=None): print(f"  {n:44s}" + " | ".join("{:+6.1%} {:5.2f} {:6.1%}".format(*stats(r[a:b])) + (f", {x['in'][a:b].mean():4.0%} in, {x.moved[a:b].sum() / (len(r[a:b]) / 252):4.1f} moved" if x is not None else "") for a, b in per.values()))


if __name__ == "__main__":
    first = p.apply(lambda c: c.first_valid_index()); print(f"{len(p)} days to {p.index[-1].date()}; first prices: " + ", ".join(f"{m} {str(d)[:7]}" for m, d in first.items())); jump = p.pct_change(fill_method=None).abs().max(); print("largest one-day moves:", jump.nlargest(6).round(2).to_dict()); print("gaps inside a series:", {m: int(p[m].loc[first[m]:].isna().sum()) for m in p if p[m].loc[first[m]:].isna().any()})
    V, S = ask(p); spy = p.SPY.pct_change(fill_method=None).fillna(0); print("\nT1. Each market alone, after costs: growth, Sharpe over bills, worst fall. " + " | ".join(P)); T = []
    for m in p:
        q = p[[m]]; one = V[[m]].notna().astype(float).where(V[[m]].notna()); a = account(V[[m]], one, q); h = account(one, one, q); R = [m]
        for n, (s, e) in P.items():
            if V[m][s:e].notna().sum() < 500: R += [np.nan] * 6; continue
            k = V[m][s:e].first_valid_index(); u, v = stats(a.r[k:e]), stats(h.r[k:e]); z = extra(a.r[k:e], h.r[k:e]); R += [v[0], u[0], v[1], u[1], *z]
        T.append(R)
    T = pd.DataFrame(T, columns=["market"] + [f"{x} {n}" for n in P for x in ("hold", "rule", "hold_sh", "rule_sh", "extra", "t")]).set_index("market"); pc = [c for c in T if c.split()[0] in ("hold", "rule", "extra")]; U = T.copy(); U[pc] *= 100; U.index = [f"{m} {MARKETS[m]}"[:30] for m in U.index]; print(U.round(1).to_string())
    for n in P: x = T[f"extra {n}"].dropna(); print(f"  {n}: extra return above zero in {(x > 0).sum()} of {len(x)}, middle {x.median():+.1%}, average {x.mean():+.1%} a year; better Sharpe in {(T[f'rule_sh {n}'] > T[f'hold_sh {n}']).sum()}; made money {(T[f'rule {n}'] > 0).sum()}, held {(T[f'hold {n}'] > 0).sum()}")
    size = lambda S: (1 / S).div((1 / S).sum(axis=1), axis=0); s = size(S); print("\nT2 to T4. All together: growth, Sharpe over bills, worst fall. " + " | ".join(P)); line("S&P 500", spy); line("bills", BILLS)
    hold = account(s, s, p); bot = account(V * s, s, p); line("always in, equal swing each", hold.r, x=hold); line("T2 times the vote", bot.r, x=bot); line("   costs doubled", account(V * s, s, p, 2).r)
    for n, (a, b) in P.items(): z = extra(bot.r[a:b], hold.r[a:b]); print(f"     {n}: extra over the mix {z[0]:+.1%} a year (t {z[1]:+.1f}); moves with the S&P 500 {np.corrcoef(bot.r[a:b], spy[a:b])[0, 1]:+.2f}")
    ls = account((2 * V - 1) * s, s, p); line("T3 also short", ls.r, x=ls); k = (V >= 10 / 12 - 1e-9); eq = k.div(k.sum(axis=1).clip(lower=5), axis=0); st = account(eq, eq.where(k, .2), p); line("T4 only strong trends, 20% each at most", st.r, x=st); flat = V.notna().div(V.notna().sum(axis=1).clip(lower=1), axis=0); em = account(flat, flat, p); line("   equal money in all, always", em.r); ev = account(V * flat, flat, p); line("   equal money times the vote", ev.r, x=ev)
    from quantin import core
    v = core.daily_value(core.run(core.build(END)), END); r6 = v.pct_change().reindex(p.index)["2012-04":].fillna(0); t = bot.r.reindex(r6.index); b = BILLS.reindex(r6.index); print("\nT5, T6. Next to v6: growth, Sharpe over bills, worst fall. " + " | ".join(PV)); line("S&P 500", spy.reindex(r6.index), PV); line("v6", r6, PV)
    for x in (.2, .3): line(f"T5 {x:.0%} of the fund in the trend bot", (1 - x) * r6 + x * t, PV)
    line("   20% in bills instead", .8 * r6 + .2 * b, PV); line("T6 v6 + 50% trend bot on credit", r6 + .5 * (t - b - .01 / 252), PV); line("   v6 + 100% on credit", r6 + t - b - .01 / 252, PV); print("  daily correlation of the trend bot with v6: " + ", ".join(f"{n} {t[a:z].corr(r6[a:z]):+.2f}" for n, (a, z) in PV.items()))
    q = p.assign(BTC=btc.reindex(p.index)["2014":]); V2, S2 = ask(q); s2 = size(S2); w2 = account(V2 * s2, s2, q); print("\nT7. With Bitcoin as the 26th market. " + " | ".join(P)); line("T2 with Bitcoin", w2.r, x=w2)
