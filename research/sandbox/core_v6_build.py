"""Builds the arrays for the rule sweep (core_v6_sweep.py): one row per half-yearly check, one column per company, 2012-2023 only. 2024-26 not read. Mac only."""
import sys, os, pickle, time, duckdb, pandas as pd, numpy as np
t0 = time.time(); src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
R = [('ocf, debt,', 'ocf, debt, cash cashbal, CASE WHEN equity IS NULL OR ebit IS NULL THEN NULL WHEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN ebit / (coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0)) WHEN ebit > 0 THEN 9.99 ELSE -9.99 END rocx,'),
     ('ebit/ic roc, lag(ebit/ic,1) OVER w r1, lag(ebit/ic,2) OVER w r2, lag(ebit/ic,3) OVER w r3', 'rocx roc, lag(rocx,1) OVER w r1, lag(rocx,2) OVER w r2, lag(rocx,3) OVER w r3'),
     ('lag(fy_end,3) OVER w fy3,', 'lag(fy_end,3) OVER w fy3, lag(rocx,4) OVER w r4, lag(fy_end,4) OVER w fy4,'),
     ('d = k.merge(p.drop(columns=["fy_end", "decided"])', 'p.loc[~days("fy4").between(1370, 1560), ["r4"]] = np.nan\n    d = k.merge(p.drop(columns=["fy_end", "decided"])'),
     ('k = key.merge(scr[["id", "sector", "size", "sales_growth_1y"]], on="id")', 'k = key.merge(scr[["id", "sector", "size", "sales_growth_1y", "op_margin"]], on="id")'),
     ('return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")',
      'd["nonfin"] = ~fin\n    return d[d.ticker != "GOOG"][["ticker", "cik", "mcap", "base", "heavy", "nonfin", "sales_growth_1y", "roc", "r1", "r2", "r3", "r4", "ebit", "ni", "n1", "n2", "ocf", "o1", "o2", "debt", "cashbal"]].drop_duplicates("ticker").drop_duplicates("cik")')]
for a, b in R:
    assert src.count(a) == 1, a
    src = src.replace(a, b)
exec(src)
bounds = DATES + [END]; G = {D: good(D).set_index("ticker") for D in DATES}; P = {D: at(D) for D in bounds}; print("built", round(time.time() - t0), "s")
mm = duckdb.connect().execute("SELECT ticker, m, sum(dollar_volume) OVER (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING) dv12 FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01'").df(); mm["m"] = pd.to_datetime(mm.m)
TK = sorted(set().union(*[set(g.index) for g in G.values()])); N = len(TK); n = len(DATES); acc = {}; pend = {}
A = {k: np.full((n, N), np.nan) for k in ("ret", "cap", "capr", "mcap", "r0", "r1", "r2", "r3", "r4", "ebit", "n3", "o3", "ocf", "o1", "netdebt", "sg")}; B = {k: np.zeros((n, N), bool) for k in ("present", "base", "heavy", "nonfin")}
for i, D in enumerate(DATES):
    g = G[D].reindex(TK); px = P[D].c.reindex(TK); dt = pd.to_datetime(P[D].dt.reindex(TK)); fresh = px.notna() & ((pd.Timestamp(D) - dt).dt.days <= 10) & G[D].mcap.reindex(TK).notna()
    nx = P[bounds[i + 1]].c.reindex(TK); A["ret"][i] = (nx / px - 1).fillna(0.0).values; sh = (g.mcap / px); caps = {}
    for t, s in sh.dropna().items():
        if t not in acc: acc[t] = s
        elif .6 <= s / acc[t] <= 1.6: acc[t] = s; pend.pop(t, None)
        elif t in pend and .9 <= s / pend[t] <= 1.1: acc[t] = s; pend.pop(t)
        else: pend[t] = s
        caps[t] = acc[t] * px[t]
    cap = pd.Series(caps).reindex(TK); dv = mm[mm.m == pd.Timestamp(D[:8] + "01")].set_index("ticker").dv12.reindex(TK); cap = cap.where(dv >= .15 * cap)
    nonfin = g.nonfin.fillna(False).astype(bool); A["cap"][i] = cap.values; A["capr"][i] = cap.where(nonfin).rank(ascending=False).values; A["mcap"][i] = g.mcap.values
    for k, c in (("r0", "roc"), ("r1", "r1"), ("r2", "r2"), ("r3", "r3"), ("r4", "r4"), ("ebit", "ebit"), ("ocf", "ocf"), ("o1", "o1"), ("sg", "sales_growth_1y")): A[k][i] = g[c].astype(float).values
    A["n3"][i] = (g.ni + g.n1 + g.n2).astype(float).values; A["o3"][i] = (g.ocf + g.o1 + g.o2).astype(float).values; A["netdebt"][i] = (g.debt.fillna(0) - g.cashbal.fillna(0)).astype(float).values
    B["present"][i] = fresh.values; B["base"][i] = g.base.fillna(False).astype(bool).values; B["heavy"][i] = g.heavy.fillna(False).astype(bool).values; B["nonfin"][i] = nonfin.values
sys.path.insert(0, "research/sandbox"); from spx import spy_level
spv = [spy_level(D) for D in bounds]; pickle.dump(dict(TK=TK, A=A, B=B, DATES=DATES, END=END, spv=spv), open("/tmp/core_v6_arrays.pkl", "wb"))
print("companies", N, "checks", n, "present per check", B["present"].sum(1)[[0, 8, 16, 23]], round(time.time() - t0), "s")
