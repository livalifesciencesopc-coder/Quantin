"""Core v6 (frozen rule), current holdings: the 30 Sep 2026 check, with weights moved to the latest price date. No rule changes. Mac only."""
import duckdb
src=open("research/sandbox/core_v6_exam.py").read(); exec(src.split("bounds = DATES + [END]; S0")[0])
FROZEN = dict(roc=.30, years=5, strictness="every year", cash_rule=True, debt_x=2, excl_heavy=True, largest=100, sell_after=4, gamble=True)
good = B["base"] & rocpass(.30,5,"every year") & CASH[True] & DEBT[2] & HEAVY[True]; gam = GROW & DEBT[2] & B["base"]
V, nh, log = sim(good, UNI[100], True, 4, gam, trace=True)
w=log[-1][2]; held=[(TK[j],w[j]) for j in np.flatnonzero(w>0)]; D=DATES[-1]
con=duckdb.connect(); tl="','".join(t for t,_ in held)
px=con.execute(f"SELECT ticker, arg_max(closeadj,date) c1, max(date) d1 FROM 'data/sharadar/stocks.parquet' WHERE ticker IN ('{tl}') GROUP BY 1").df().set_index("ticker")
p0=con.execute(f"SELECT ticker, arg_max(closeadj,date) c0 FROM 'data/sharadar/stocks.parquet' WHERE ticker IN ('{tl}') AND date <= DATE '{D}' GROUP BY 1").df().set_index("ticker")
nm=con.execute(f"SELECT ticker, name, sector, industry FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' AND ticker IN ('{tl}') QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY isdelisted, lastpricedate DESC)=1").df().set_index("ticker")
X=pd.DataFrame(held,columns=["t","w0"]).set_index("t").join(p0).join(px).join(nm); X["chg"]=X.c1/X.c0-1; X["w1"]=X.w0*(1+X.chg); X["w1"]/=X.w1.sum()
fails={}; # how many checks in a row each holding has failed the entry test (gamble rule counted)
for t in X.index:
    j=TK.index(t); k=0
    for i in range(n-1,-1,-1):
        if good[i,j] or gam[i,j]: break
        k+=1
    X.loc[t,"failed_in_row"]=k; X.loc[t,"passes_now"]=bool(good[n-1,j])
X=X.sort_values("w1",ascending=False)
print(f"Last check {D}; prices to {X.d1.max().date() if hasattr(X.d1.max(),'date') else X.d1.max()}; {len(X)} holdings")
for t,r in X.iterrows(): print(f"{t:6s}|{str(r['name'])[:34]:34s}|{str(r.industry)[:30]:30s}|{r.w0:.1%}|{r.w1:.1%}|{r.chg:+.0%}|{'passes' if r.passes_now else 'kept by gamble rule' if r.failed_in_row==0 else f'failed {int(r.failed_in_row)} in a row'}")
print("bought at the last check:", [TK[j] for j in log[-1][0]], "sold:", [TK[j] for j in log[-1][1]])
print("sector weights now:", X.groupby("sector").w1.sum().sort_values(ascending=False).round(3).to_dict())
X.to_csv("data/sandbox/core_v6_current_holdings.csv")
