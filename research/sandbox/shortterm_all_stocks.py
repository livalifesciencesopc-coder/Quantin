"""Stock-level short-term rules on the 1,000 most-traded US stocks priced $5+. 1999-2023 test, 2024-Nov 2026 extra check. Mac only."""
import csv, duckdb, pandas as pd, numpy as np, pickle
c=duckdb.connect(); c.execute("SET threads=4")
c.execute("""CREATE TABLE u AS WITH mu AS (SELECT ticker, m, px, sum(dollar_volume) OVER w dv12, count(*) OVER w n FROM 'data/_work/monthly_sep.parquet' WINDOW w AS (PARTITION BY ticker ORDER BY m ROWS 11 PRECEDING))
  SELECT ticker, m FROM mu WHERE n=12 AND px>=5 QUALIFY rank() OVER (PARTITION BY m ORDER BY dv12 DESC) <= 1000""")
c.execute("COPY u TO '/tmp/st_universe.parquet' (FORMAT parquet)")
out={}
# weekly reversal: universe = membership at the previous month-end
wk=c.execute("""WITH w AS (SELECT ticker, wk, last_day, adj/lag(adj) OVER t - 1 r, lag(wk) OVER t pwk, lead(adj) OVER t / adj - 1 nxt, lead(wk) OVER t nwk FROM 'data/_work/weekly_sep26.parquet' WINDOW t AS (PARTITION BY ticker ORDER BY wk))
  SELECT w.wk, w.ticker, w.r, CASE WHEN nwk IS NOT NULL AND nwk <= wk + 14 THEN nxt ELSE 0 END nxt FROM w JOIN u ON u.ticker=w.ticker AND u.m = date_trunc('month', w.last_day) - INTERVAL 1 MONTH
  WHERE pwk = wk - 7 AND r IS NOT NULL AND w.wk >= DATE '1998-12-21' AND w.wk < DATE '2026-11-09' ORDER BY 1""").df()
rows={}; prev={"lo":set(),"hi":set()}
for k,x in wk.groupby("wk"):
    n=len(x)//10; row={}
    for nm,q in (("lo",x.nsmallest(n,"r")),("hi",x.nlargest(n,"r"))):
        tset=set(q.ticker); to=len(tset-prev[nm])/max(n,1); prev[nm]=tset; row[nm]=q.nxt.mean(); row[nm+"_t"]=2*to
    rows[pd.Timestamp(k)+pd.Timedelta(days=11)]=row
W=pd.DataFrame(rows).T
out["17 Weekly reversal: last week's worst tenth (1990)"]=(W.lo,W.lo_t,"stocks")
out["18 Weekly momentum: last week's best tenth (contrast)"]=(W.hi,W.hi_t,"stocks")
# monthly rules
m=c.execute("SELECT s.ticker, s.m, s.adj, (u.ticker IS NOT NULL) inu FROM 'data/_work/monthly_sep.parquet' s LEFT JOIN u USING (ticker, m) ORDER BY ticker, m").df()
m["p"]=pd.to_datetime(m.m).dt.to_period("M"); g=m.groupby("ticker",sort=False)
m["r1"]=m.adj/g.adj.shift(1)-1; m["r6"]=m.adj/g.adj.shift(6)-1; m["r12_1"]=g.adj.shift(1)/g.adj.shift(12)-1
m["nxt"]=g.adj.shift(-1)/m.adj-1; m.loc[(g.p.shift(-1)-m.p).apply(lambda q: getattr(q,"n",99))!=1,"nxt"]=0.0
R=m.pivot(index="p",columns="ticker",values="nxt").fillna(0.0); U=m[m.inu]
P=pd.period_range("1998-12","2026-10",freq="M")
def run(col,top,hold):
    coh={}; ret={}; turn={}
    for p in P:
        x=U[(U.p==p)&U[col].notna()]; n=len(x)//10
        if n==0: continue
        coh[p]=list((x.nlargest(n,col) if top else x.nsmallest(n,col)).ticker)
        live=[coh[q] for q in pd.period_range(p-(hold-1),p,freq="M") if q in coh]; prv=coh.get(p-hold)
        to=1.0 if prv is None else len(set(coh[p])-set(prv))/len(coh[p])
        ret[p+1]=np.mean([R.loc[p,t].mean() for t in live]); turn[p+1]=2*to/hold
    return pd.Series(ret), pd.Series(turn)
out["19 Monthly reversal: last month's worst tenth (1990)"]=(*run("r1",False,1),"stocks_m")
out["20 Momentum 12-1, best tenth, monthly (1993/1997)"]=(*run("r12_1",True,1),"stocks_m")
out["21 Momentum 6/6, best tenth (Jegadeesh-Titman 1993)"]=(*run("r6",True,6),"stocks_m")
pickle.dump(out,open("/tmp/st_stocks.pkl","wb")); print("done", {k:len(v[0]) for k,v in out.items()})
