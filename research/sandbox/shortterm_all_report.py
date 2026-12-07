"""Scores the stock-level rules (17-21) and post-earnings drift (22) the same way as the SPY rules. Mac only."""
import pickle, pandas as pd, numpy as np
P,r=pickle.load(open("/tmp/st_spy.pkl","rb")); S=pickle.load(open("/tmp/st_stocks.pkl","rb")); E=pickle.load(open("/tmp/st_pead.pkl","rb"))
def mon(x): 
    if isinstance(x.index,pd.PeriodIndex): x=x.copy(); x.index=x.index.to_timestamp(how="end")
    return (1+x).groupby(x.index.to_period("M")).prod()-1
def ev(m):
    n=len(m)/12; v=(1+m).cumprod(); return v.iloc[-1]**(1/n)-1, (m.mean()/m.std()*np.sqrt(12) if m.std()>0 else 0.0), (v/v.cummax()-1).min()
sl=lambda m,a,b: m[(m.index>=pd.Period(a,"M"))&(m.index<=pd.Period(b,"M"))]
spm=mon(r)
def line(k,g,t,c1,start="1999-01"):
    W=[(start,"2014-12"),("2015-01","2023-12"),("2024-01","2026-10")]; full=(start,"2023-12")
    m0=mon(g); m1=mon(g-t*c1); m2=mon(g-t*12e-4)
    B=[ev(sl(spm,a,b)) for a,b in W]; bf=ev(sl(spm,*full))
    f0,f1,f2=ev(sl(m0,*full)),ev(sl(m1,*full)),ev(sl(m2,*full)); H=[ev(sl(m1,a,b)) for a,b in W]
    ok=[(H[i][0]>B[i][0],H[i][1]>B[i][1]) for i in (0,1)]
    v="VALIDATED" if all(a and b for a,b in ok) else ("TRADE-OFF" if all(a or b for a,b in ok) else "NO EDGE")
    print(f"{k:52s} | {f0[0]:7.1%} {f1[0]:8.1%} {f2[0]:6.1%} | {f1[1]:6.2f} {f1[2]:6.0%} | {H[0][0]:7.1%} {H[1][0]:7.1%} {H[2][0]:7.1%} | S&P {bf[0]:.1%}, {B[0][0]:.1%} / {B[1][0]:.1%} / {B[2][0]:.1%} | {v}")
print(f"{'rule':52s} | {'no cost':>7s} {'2bp/10bp':>8s} {'India':>6s} | {'Sharpe':>6s} {'worst':>6s} | {'half 1':>7s} {'2015-23':>7s} {'2024-26':>7s} | S&P same periods | verdict")
for k,(g,t,kind) in S.items(): line(k,g,t,10e-4); 
nm={"win":"22 Post-earnings drift: buy +5% reactions, hold 60 days","lose":"23 Post-earnings drift: -5% reactions (contrast)","all":"24 Every earnings release, hold 60 days (contrast)"}
for key,d in E.items():
    g=d.r.fillna(0); t=(d.entries+d.exits)/d.n
    line(nm[key],g,t,10e-4,start="2004-09")
    print(f"{'':52s}   average positions held {d.n.mean():.0f}; trades a year about {(d.entries.sum()/((d.index[-1]-d.index[0]).days/365.25)):.0f} buys")
