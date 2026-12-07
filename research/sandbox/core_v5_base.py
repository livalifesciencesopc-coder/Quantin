"""Core v5 base: screen v4 with three fixes, shared by the core and sleeve tests. 31 Mar 2012 to 29 Dec 2023 only; 2024-26 not read. Mac only.
Fix 1: debt rule counts debt after subtracting cash (was gross debt).  Fix 2: a profitable company whose capital (equity + debt - cash) is zero or negative passes the return-on-capital rule (was excluded).
Fix 3: market values. A value is trusted only if the last 12 months' trading was at least 15% of it; and a jump of more than 40% in the implied share count is ignored until the next check confirms it."""
import sys, os, pickle, duckdb, pandas as pd, numpy as np
src = open("research/sandbox/good_business_sim.py").read().split("V = {")[0]
R = [('ocf, debt,', 'ocf, debt, cash cashbal, CASE WHEN equity IS NULL OR ebit IS NULL THEN NULL WHEN coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0) > 0 THEN ebit / (coalesce(equity,0)+coalesce(debt,0)-coalesce(cash,0)) WHEN ebit > 0 THEN 9.99 ELSE -9.99 END rocx,'),
     ('ebit/ic roc, lag(ebit/ic,1) OVER w r1, lag(ebit/ic,2) OVER w r2, lag(ebit/ic,3) OVER w r3', 'rocx roc, lag(rocx,1) OVER w r1, lag(rocx,2) OVER w r2, lag(rocx,3) OVER w r3'),
     ('d["lowdebt"] = d.debt.fillna(0) <= 3 * d.ebit', 'd["lowdebt"] = (d.debt.fillna(0) - d.cashbal.fillna(0)) <= 3 * d.ebit; d["lowdebt_old"] = d.debt.fillna(0) <= 3 * d.ebit'),
     ('k = key.merge(scr[["id", "sector", "size", "sales_growth_1y"]], on="id")', 'k = key.merge(scr[["id", "sector", "size", "sales_growth_1y", "op_margin", "price_vs_3y_high", "net_cash_pct_of_mcap", "price_change_1y"]], on="id")'),
     ('return d[["ticker", "size", "base", "GOOD", "GOODnc", "grades", "tech", "heavy", "roc25"]].drop_duplicates("ticker")',
      'd["nonfin"] = ~fin; d["biotech"] = ind.str.contains("Biotech")\n    return d[d.ticker != "GOOG"][["ticker", "cik", "co_name", "mcap", "base", "GOOD", "grades", "heavy", "nonfin", "biotech", "tech", "sales_growth_1y", "op_margin", "price_vs_3y_high", "net_cash_pct_of_mcap", "price_change_1y", "industry", "roc", "roc15", "cash", "lowdebt", "lowdebt_old"]].drop_duplicates("ticker").drop_duplicates("cik")')]
for a, b in R:
    assert src.count(a) == 1, a
    src = src.replace(a, b)
exec(src)
bounds = DATES + [END]; T = (pd.Timestamp(END) - pd.Timestamp(DATES[0])).days / 365.25; MID = "2018-03-31"; iM = DATES.index(MID); T1 = 6.0; T2 = T - 6.0
CACHE = "/tmp/core_v5.pkl"
if os.path.exists(CACHE): G, P = pickle.load(open(CACHE, "rb"))
else:
    G = {D: good(D).set_index("ticker") for D in DATES}; P = {D: at(D) for D in bounds}
    mm = duckdb.connect().execute("SELECT ticker, m, sum(dollar_volume) OVER (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING) dv12 FROM 'data/_work/monthly_sep.parquet' WHERE m <= DATE '2023-12-01'").df(); mm["m"] = pd.to_datetime(mm.m)
    acc = {}; pend = {}
    for D in DATES:
        g = G[D]; px = P[D].c.reindex(g.index); sh = (g.mcap / px).dropna(); caps = {}
        for t, s in sh.items():
            if t not in acc: acc[t] = s
            elif .6 <= s / acc[t] <= 1.6: acc[t] = s; pend.pop(t, None)
            elif t in pend and .9 <= s / pend[t] <= 1.1: acc[t] = s; pend.pop(t)
            else: pend[t] = s
            caps[t] = acc[t] * px[t]
        cap = pd.Series(caps).reindex(g.index); dv = mm[mm.m == pd.Timestamp(D[:8] + "01")].set_index("ticker").dv12.reindex(g.index)
        g["cap"] = cap.where(dv >= .15 * cap); g["capr"] = g.cap.where(g.nonfin).rank(ascending=False)
    pickle.dump((G, P), open(CACHE, "wb"))
fresh = lambda D, t: (t in P[D].index) and (pd.Timestamp(D) - pd.Timestamp(P[D].dt[t])).days <= 10
s0, sm, s1 = spy_level(DATES[0]), spy_level(MID), spy_level(END); SP = dict(g=(s1 / s0) ** (1 / T) - 1, g1=(sm / s0) ** (1 / T1) - 1, g2=(s1 / sm) ** (1 / T2) - 1)
spv = [spy_level(D) for D in bounds]; SP["worst"] = min(spv[i + 1] / spv[i] - 1 for i in range(len(spv) - 1))
def core_weights():
    """Rule: enter when it passes the screen and is among the 100 largest non-financial companies; leave only after failing the screen at two checks in a row; size weights."""
    M = set(); fails = {}; W = {}; log = []
    for D in DATES:
        g = G[D]; enter = {t for t in g.index[(g.GOOD & (g.capr <= 100)).fillna(False)] if fresh(D, t)}; keep = set()
        for t in M:
            if not fresh(D, t) or t not in g.index: log.append((D[:7], t, "gone")); continue
            fails[t] = fails.get(t, 0) + 1 if not bool(g.GOOD.get(t, False)) else 0
            if fails[t] < 2: keep.add(t)
            else: log.append((D[:7], t, "sold"))
        for t in enter - M: log.append((D[:7], t, "bought"))
        M = keep | enter; cap = pd.Series({t: (g.cap.get(t) if pd.notna(g.cap.get(t)) else g.mcap.get(t)) for t in M}); W[D] = cap / cap.sum()
    return W, log
def path(W):
    V = [1.0]
    for i, D in enumerate(DATES):
        w = W[D]; r = pd.Series({t: P[bounds[i + 1]].c.get(t, np.nan) / P[D].c[t] - 1 for t in w.index}).fillna(0.0); V.append(V[-1] * (1 + float((w * r).sum())))
    return V
def summ(V): return dict(g=V[-1] ** (1 / T) - 1, g1=V[iM] ** (1 / T1) - 1, g2=(V[-1] / V[iM]) ** (1 / T2) - 1, worst=min(V[i + 1] / V[i] - 1 for i in range(len(V) - 1)), fin=V[-1])
