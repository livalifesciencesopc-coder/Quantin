"""P1: let a machine learn from prices which stocks do best next (after Gu, Kelly and Xiu, 2020). Guesses in guesses.md. (offline, about ten minutes)

Each month-end: the 1,000 most traded US companies at $5+, 22 facts from past prices and trading, ranked against each other. Learned every January on all earlier
months, then used for the year. Nothing from a later month is ever used. No return after Dec 2023 is read.
"""
from __future__ import annotations

import time
import warnings
from pathlib import Path

import duckdb
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from quantin import core, paper

warnings.filterwarnings("ignore"); N, COST, FIRST, LAST = 1000, .001, 2005, 2023


def load() -> tuple[dict[str, pd.DataFrame], pd.Series]:
    c = duckdb.connect(); c.execute("SET memory_limit='1500MB'; SET threads=3")
    d = c.execute("""SELECT s.ticker, s.m, s.adj, s.px, s.hi, s.dollar_volume dv, s.ssq, s.nd FROM 'data/_work/monthly_sep.parquet' s
      JOIN (SELECT ticker FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP' AND category ILIKE 'Domestic Common%' GROUP BY 1) USING (ticker) WHERE s.m <= DATE '2023-12-01' AND s.adj > 0""").df(); d["m"] = pd.to_datetime(d.m)
    big = d.groupby("ticker").dv.max(); d = d[d.ticker.isin(big[big > 2e7].index)]                      # never liquid enough to matter: saves memory
    w = {k: d.pivot(index="m", columns="ticker", values=k).astype("float32") for k in ("adj", "px", "hi", "dv", "ssq", "nd")}
    ind = c.execute("""SELECT ticker, any_value(industry) i FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP' GROUP BY 1""").df().set_index("ticker").i.reindex(w["adj"].columns).fillna("none"); return w, ind


def facts(w: dict, ind: pd.Series) -> tuple[dict, pd.DataFrame]:
    a, r = w["adj"], w["adj"] / w["adj"].shift(1) - 1; back = lambda i, j: a.shift(i) / a.shift(j) - 1; dv12 = w["dv"].rolling(12, min_periods=12).sum(); v1 = (w["ssq"] / w["nd"]) ** .5; v12 = (w["ssq"].rolling(12, min_periods=9).sum() / w["nd"].rolling(12, min_periods=9).sum()) ** .5
    ok = (w["px"] >= 5) & (w["nd"] >= 15) & dv12.notna(); uni = dv12.where(ok).rank(axis=1, ascending=False) <= N; mk = r.where(uni).mean(axis=1); cov = r.mul(mk, axis=0).rolling(36, min_periods=18).mean() - r.rolling(36, min_periods=18).mean().mul(mk.rolling(36, min_periods=18).mean(), axis=0)
    beta = cov.div(mk.rolling(36, min_periods=18).var(ddof=0), axis=0); res = (r.rolling(36, min_periods=18).var(ddof=0) - beta ** 2 * 0 - cov.mul(beta)).clip(lower=0) ** .5; group = lambda x: x.where(uni).T.groupby(ind).transform("mean").T; m12 = back(1, 12); n = a.notna().cumsum()
    F = dict(last_month=r, months_2_6=back(1, 6), months_7_12=back(6, 12), months_2_12=m12, years_2_3=back(12, 36), last_3=back(0, 3), near_high=a / w["hi"].rolling(12, min_periods=9).max(), wild_month=v1, wild_year=v12, wild_change=v1 / v12, size=dv12, trading_change=w["dv"] / dv12,
             thin=r.abs() / w["dv"], price=w["px"], age=n.where(a.notna()).astype(float), same_month_last_year=back(11, 12), beta=beta, own_noise=res, industry_12=group(m12), industry_1=group(r), against_industry=m12 - group(m12), above_average=a / a.rolling(10, min_periods=8).mean())
    return {k: (x.where(uni).rank(axis=1, pct=True) * 2 - 1).astype("float32") for k, x in F.items()}, uni


def wealth(r: pd.Series) -> dict:
    v = (1 + r).cumprod(); return dict(growth=v.iloc[-1] ** (12 / len(r)) - 1, sharpe=r.mean() / r.std() * 12 ** .5, fall=(v / v.cummax().clip(lower=1) - 1).min())


SAVE = Path.home() / "ml"                            # scratch: the work is cut into steps because one command may only run three minutes here


def prepare() -> None:
    w, ind = load(); F, uni = facts(w, ind); a = w["adj"]; filled = a.ffill(limit=3); M = a.index; names = list(F); print(f"{a.shape[1]:,} stocks, {len(M)} months, {len(names)} facts; {int(uni.loc['2005':].sum(axis=1).median())} a month", flush=True)
    U = uni.to_numpy(); rows = [(i, j) for i in range(12, len(M)) for j in np.flatnonzero(U[i])]; I, J = (np.array(z) for z in zip(*rows)); XX = np.nan_to_num(np.stack([F[k].to_numpy()[I, J] for k in names], -1)); fwd = {h: filled.shift(-h) / a - 1 for h in (1, 3)}
    Y = {h: (fwd[h].where(uni).rank(axis=1, pct=True) * 2 - 1).to_numpy()[I, J].astype("float32") for h in (1, 3)}; dv = w["dv"].rolling(12).sum()
    np.savez(SAVE / "x.npz", XX=XX, I=I, J=J, y1=Y[1], y3=Y[3], nxt=fwd[1].fillna(0).to_numpy()[I, J].astype("float32"), dv=dv.to_numpy()[I, J].astype("float64"), M=M.to_numpy(), names=np.array(names), stocks=np.array(a.columns))


def learn(seconds: float = 150) -> bool:
    """Train what is still missing, until time is up. True when everything is there."""
    t0 = time.time(); z = np.load(SAVE / "x.npz", allow_pickle=True); XX, I, M = z["XX"], z["I"], pd.DatetimeIndex(z["M"])
    for h in (1, 3):
        y = z[f"y{h}"]
        for Y in range(FIRST, LAST + 1):
            f = SAVE / f"p_{h}_{Y}.npz"
            if f.exists(): continue
            if time.time() - t0 > seconds: return False
            jan = np.searchsorted(M, pd.Timestamp(f"{Y}-01-01")); tr = (I + h < jan) & ~np.isnan(y); te = np.flatnonzero((I >= jan - 1) & (I < jan + 11))
            g = lgb.LGBMRegressor(n_estimators=300, learning_rate=.05, num_leaves=31, min_child_samples=2000, subsample=.7, subsample_freq=1, colsample_bytree=.6, reg_lambda=10, random_state=1, n_jobs=4, verbose=-1).fit(XX[tr], y[tr])
            np.savez(f, te=te, trees=g.predict(XX[te]), line=Ridge(alpha=1000).fit(XX[tr], y[tr]).predict(XX[te]), use=g.feature_importances_); print(f"  {h} month(s), {Y}: learned from {tr.sum():,} cases, {time.time() - t0:.0f}s", flush=True)
    return True


def judge() -> None:
    z = np.load(SAVE / "x.npz", allow_pickle=True); I, J, M, nx, dvv = z["I"], z["J"], pd.DatetimeIndex(z["M"]), z["nxt"].astype(float), z["dv"]; names = z["names"]
    span = np.flatnonzero((M >= f"{FIRST - 1}-12-01") & (M <= f"{LAST}-11-01")); after = M[span + 1]; at = {i: np.flatnonzero(I == i) for i in span}; per = (("2005-11", "2005", "2011"), ("2012-19", "2012", "2019"), ("2020-23", "2020", "2023"))
    month = lambda s: s.set_axis(s.index.to_period("M").to_timestamp()).reindex(after); S = month(paper._spy().resample("ME").last().pct_change()); V = month(core.daily_value(core.run(core.build("2023-12-29")), "2023-12-29").resample("ME").last().pct_change())
    out = {"S&P 500": S, "v6": V, "all 1,000 equal": pd.Series([nx[at[i]].mean() for i in span], index=after)}
    for h in (1, 3):
        P = {k: np.full(len(I), np.nan) for k in ("trees", "line")}; use = 0
        for Y in range(FIRST, LAST + 1):
            q = np.load(SAVE / f"p_{h}_{Y}.npz"); use = use + q["use"] / q["use"].sum()
            for k in P: P[k][q["te"]] = q[k]
        print(f"learned on {h} month(s), what the trees used most: " + ", ".join(f"{names[i]} {100 * use[i] / (LAST - FIRST + 1):.0f}%" for i in np.argsort(-use)[:8]))
        for k, p in P.items():
            order = {i: at[i][np.argsort(p[at[i]])] for i in span}; sp = pd.Series([nx[order[i][-100:]].mean() - nx[order[i][:100]].mean() for i in span], index=after)
            print(f"  P1a {k}: best 100 minus worst 100, a year before costs: " + " | ".join(f"{n} {1200 * sp[x:y].mean():+.1f} (t {sp[x:y].mean() / sp[x:y].std() * len(sp[x:y]) ** .5:+.1f})" for n, x, y in per))
            for what in ("50 equal", "100 by trading"):
                old, hist, r, turn = {}, [], [], []
                for i in span:
                    sel = order[i][-50:] if what == "50 equal" else order[i][-100:]; wt = np.full(len(sel), 1 / len(sel)) if what == "50 equal" else dvv[sel] / dvv[sel].sum(); hist = (hist + [dict(zip(J[sel], wt))])[-h:]; new: dict = {}
                    for x in hist:
                        for j, b in x.items(): new[j] = new.get(j, 0) + b / len(hist)
                    g = dict(zip(J[at[i]], nx[at[i]])); t = sum(abs(new.get(j, 0) - old.get(j, 0)) for j in set(new) | set(old)); ret = sum(b * g.get(j, 0.0) for j, b in new.items()); r.append((1 + ret) * (1 - COST * t) - 1); turn.append(t); old = {j: b * (1 + g.get(j, 0.0)) / (1 + ret) for j, b in new.items()}
                out[f"{k}, {h}m, {what}"] = pd.Series(r, index=after); print(f"     {what}: traded {6 * np.mean(turn):.1f} times its size a year")
    print("\ngrowth a year / Sharpe / worst fall (monthly)"); print(f"{'':28s}" + "".join(f"{n:>26s}" for n, _, _ in per))
    for k, r in out.items():
        L = []
        for n, x, y in per: q = r[x:y].dropna(); s = wealth(q) if len(q) > 12 else None; L.append(f"{s['growth']:8.1%} {s['sharpe']:6.2f} {s['fall']:8.1%}" if s else "")
        print(f"{k:28s}" + "".join(f"{x:>26s}" for x in L))
    pd.DataFrame(out).to_csv("data/papers_learn.csv")


if __name__ == "__main__":
    SAVE.mkdir(exist_ok=True)
    if not (SAVE / "x.npz").exists(): prepare()
    elif learn(): judge()
    else: print("not finished: run it again")
