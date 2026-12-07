"""IBS on the Nifty 50: rule unchanged from the US test (buy when IBS < 0.2, sell when IBS > 0.8). Never tested on Indian data before. Mac only."""
import pandas as pd, numpy as np
d=pd.read_csv("data/reference/nifty.csv",header=[0,1],index_col=0); d.index=pd.to_datetime(d.index,errors="coerce"); d=d[d.index.notna()]
s=pd.DataFrame({k:pd.to_numeric(d[(k.capitalize(),"^NSEI")],errors="coerce") for k in ("close","high","low","open")}).dropna(); s.columns=["c","h","l","o"]
s=s[(s.h>s.l)]
print(f"Nifty data {s.index[0].date()} to {s.index[-1].date()}, {len(s)} days; days where open equals previous close: {(abs(s.o/s.c.shift()-1)<1e-6).mean():.0%}")
yr0=s.groupby(s.index.year).apply(lambda x:(abs(x.o/x.c.shift()-1)<1e-6).mean()); print("  by year:", " ".join(f"{y}:{v:.0%}" for y,v in yr0.items()))
ibs=(s.c-s.l)/(s.h-s.l); r=s.c.pct_change().fillna(0)
pos=np.zeros(len(s)); h=0
for i in range(len(s)):
    if not h and ibs.iloc[i]<.2: h=1
    elif h and ibs.iloc[i]>.8: h=0
    pos[i]=h
p=pd.Series(pos,index=s.index)
def series(mode,cost,cash):
    if mode=="close": q=p.shift().fillna(0); g=q*r; t=p.diff().abs().fillna(0)
    else:
        q=p.shift().fillna(0); g=(1+q.shift().fillna(0)*(s.o/s.c.shift()-1))*(1+q*(s.c/s.o-1))-1; g=g.fillna(0); t=q.diff().abs().fillna(0)
    out=(1-q)*cash/252 if mode=="close" else (1-q.shift().fillna(0))*cash/252
    return g+out-t*cost
def ev(x,a,b):
    x=x[(x.index>=a)&(x.index<=b)]; m=(1+x).groupby(x.index.to_period("M")).prod()-1; n=len(m)/12; v=(1+m).cumprod()
    return v.iloc[-1]**(1/n)-1, m.mean()/m.std()*np.sqrt(12), (v/v.cummax()-1).min()
W=[("2007-09-01","2026-11-30"),("2007-09-01","2016-12-31"),("2017-01-01","2026-11-30"),("2024-01-01","2026-11-30")]
def show(lab,x): print(f"{lab:52s} "+" | ".join(f"{ev(x,a,b)[0]:6.1%} (Sh {ev(x,a,b)[1]:.2f}, worst {ev(x,a,b)[2]:.0%})" for a,b in W))
print(f"\n{'':52s} {'whole period':>28s} | {'2007-2016':>26s} | {'2017-2026':>26s} | {'2024-26':>26s}")
show("Nifty 50 buy and hold (price only, no dividends)", r)
for mode in ("close","next open"):
    for lab,c,cash in (("no cost, cash earns 0%",0,0),("ETF cost 2 bp a side, cash 0%",2e-4,0),("ETF cost 2 bp a side, cash earns 6% a year",2e-4,.06)):
        show(f"IBS at {mode}: {lab}", series(mode,c,cash))
g=series("next open",2e-4,0); yr=(1+g).groupby(g.index.year).prod()-1; ys=(1+r).groupby(r.index.year).prod()-1
print("\nby year, IBS next open (2 bp, cash 0%) vs Nifty: "+" ".join(f"{y}:{yr[y]:+.0%}/{ys[y]:+.0%}" for y in yr.index))
print(f"in the market {p.mean():.0%} of days; trades {int((p.diff()==1).sum())} ({(p.diff()==1).sum()/(len(s)/252):.0f} a year)")
