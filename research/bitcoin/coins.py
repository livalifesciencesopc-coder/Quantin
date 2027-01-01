"""B10: the same twelve-rule vote, unchanged, on other coins. Daily prices from Coin Metrics' public files. Stops at the end of 2023."""
from pathlib import Path

import numpy as np
import pandas as pd

from slow import calm, run, skill, votes

END, R = "2023-12-31", []; book = {}
for f in sorted(Path("data/bitcoin/coins").glob("*.csv")):
    d = pd.read_csv(f); c = pd.Series(d.PriceUSD.to_numpy(float), pd.to_datetime(d.time.str[:10])).asfreq("D").ffill()[:END]; p = c.shift(-1); b = (p.shift(-1) / p - 1).fillna(0); V = votes(c).mean(axis=1); s = c.index[0] + pd.Timedelta(days=365); s = max(s, pd.Timestamp("2013-01-01")) if f.stem == "btc" else s
    st = lambda r: ((1 + r).prod() ** (365 / len(r)) - 1, r.mean() / r.std() * 365 ** .5, ((1 + r).cumprod() / (1 + r).cumprod().cummax() - 1).min()); x, y = run(V, p, .003)[s:], run(V * calm(c), p, .003)[s:]; h, a, z = st(b[s:]), st(x.r), st(y.r); k = skill(y.r, b[s:]); book[f.stem] = pd.DataFrame({"hold": b[s:], "rule": y.r})
    R.append(dict(coin=f.stem, since=str(s)[:7], hold=h[0], hold_sh=h[1], hold_dd=h[2], vote=a[0], vote_sh=a[1], vote_dd=a[2], calm=z[0], calm_sh=z[1], calm_dd=z[2], extra=k[0], t=k[1]))
r = pd.DataFrame(R).set_index("coin"); print((r.drop(columns="since") * [100, 1, 100, 100, 1, 100, 100, 1, 100, 100, 1]).round({"hold_sh": 2, "vote_sh": 2, "calm_sh": 2, "t": 1}).round({c: 0 for c in ("hold", "hold_dd", "vote", "vote_dd", "calm", "calm_dd", "extra")}).assign(since=r.since).to_string())
o = r.drop("btc"); print(f"\n{len(o)} other coins: the vote beats holding on Sharpe in {(o.vote_sh > o.hold_sh).sum()}, with less in wild times in {(o.calm_sh > o.hold_sh).sum()}; made money: holding {(o.hold > 0).sum()}, vote {(o.vote > 0).sum()}, less when wild {(o.calm > 0).sum()}; extra at equal risk above 0 in {(o.extra > 0).sum()}, middle {o.extra.median():+.0%} a year")
for who, k in (("other coins", [x for x in book if x != "btc"]),):
    for col in ("hold", "rule"):
        z = pd.DataFrame({x: book[x][col] for x in k})["2017":].mean(axis=1); v = (1 + z).cumprod(); print(f"  equal parts of all {who}, reset daily, 2017-23, {col}: {v.iloc[-1] ** (365 / len(z)) - 1:+.0%} a year, Sharpe {z.mean() / z.std() * 365 ** .5:.2f}, worst fall {(v / v.cummax() - 1).min():.0%}")
    for s, e in (("2019", "2023"),): z = pd.DataFrame({x: book[x]["rule"] for x in k})[s:e].mean(axis=1); h = pd.DataFrame({x: book[x]["hold"] for x in k})[s:e].mean(axis=1); print(f"  2019-23: rule Sharpe {z.mean() / z.std() * 365 ** .5:.2f}, holding {h.mean() / h.std() * 365 ** .5:.2f}")
