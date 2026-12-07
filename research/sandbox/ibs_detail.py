"""IBS detail: trade statistics, a realistic execution check (act at the next open instead of the same close), and year by year. Rule unchanged. Mac only."""
import csv, pandas as pd, numpy as np
rows=[r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r)>4 and len(r[0])>=10 and r[0][4]=="-" and r[1]]
s=pd.DataFrame([(r[0][:10],*map(float,r[1:5])) for r in rows],columns=["d","c","h","l","o"]); s["d"]=pd.to_datetime(s.d); s=s.set_index("d"); s=s[s.index>="1998-01-01"]
ibs=(s.c-s.l)/(s.h-s.l)
def trades(mode):
    out=[]; h=False
    for i in range(len(s)-1):
        if not h and ibs.iloc[i]<.2: h=True; ei=i; ep=s.c.iloc[i] if mode=="close" else s.o.iloc[i+1]
        elif h and ibs.iloc[i]>.8: h=False; xp=s.c.iloc[i] if mode=="close" else s.o.iloc[i+1]; out.append((s.index[ei], s.index[i], xp/ep-1, i-ei))
    return pd.DataFrame(out,columns=["entry","exit","ret","days"])
def daily(mode):
    pos=np.zeros(len(s)); h=0
    for i in range(len(s)):
        if not h and ibs.iloc[i]<.2: h=1
        elif h and ibs.iloc[i]>.8: h=0
        pos[i]=h
    p=pd.Series(pos,index=s.index)
    if mode=="close": g=p.shift().fillna(0)*s.c.pct_change(); t=p.diff().abs().fillna(0)
    else:
        q=p.shift().fillna(0)   # signal at close t, act at open t+1
        g=q.shift().fillna(0)*(s.o/s.c.shift()-1)+q*(s.c/s.o-1)
        g=(1+q.shift().fillna(0)*(s.o/s.c.shift()-1))*(1+q*(s.c/s.o-1))-1; t=q.diff().abs().fillna(0)
    return g.fillna(0), t, p
spy=s.c.pct_change().fillna(0)
def ev(x,a,b):
    x=x[(x.index>=a)&(x.index<=b)]; m=(1+x).groupby(x.index.to_period("M")).prod()-1; n=len(m)/12; v=(1+m).cumprod()
    return v.iloc[-1]**(1/n)-1, m.mean()/m.std()*np.sqrt(12), (v/v.cummax()-1).min()
for mode in ("close","next open"):
    g,t,p=daily(mode); T=trades(mode); T=T[(T.entry>="1999-01-01")&(T.entry<="2023-12-31")]
    print(f"\n== act at {mode} ==")
    print(f"1999-2023: {len(T)} trades ({len(T)/25:.0f} a year), won {(T.ret>0).mean():.0%}, average {T.ret.mean():.2%}, median hold {T.days.median():.0f} days, in the market {p['1999':'2023'].mean():.0%} of days; best {T.ret.max():.1%}, worst {T.ret.min():.1%}")
    for lab,c in (("no cost",0),("2 bp a side",2e-4),("India ~12 bp a side",12e-4)):
        n=g-t*c; f=ev(n,"1999-01-01","2023-12-31"); a=ev(n,"1999-01-01","2014-12-31"); b=ev(n,"2015-01-01","2023-12-31"); z=ev(n,"2024-01-01","2026-11-30")
        print(f"  {lab:20s} {f[0]:6.1%} a year, Sharpe {f[1]:.2f}, worst {f[2]:.0%} | 1999-2014 {a[0]:.1%} (Sharpe {a[1]:.2f}) | 2015-2023 {b[0]:.1%} (Sharpe {b[1]:.2f}) | 2024-26 {z[0]:.1%}")
    n=g-t*2e-4; yr=(1+n).groupby(n.index.year).prod()-1; ys=(1+spy).groupby(spy.index.year).prod()-1
    print("  by year vs S&P: "+" ".join(f"{y}:{yr[y]:+.0%}/{ys[y]:+.0%}" for y in range(1999,2027)))
    print(f"  years ahead of the S&P: {(yr.loc[1999:2023]>ys.loc[1999:2023]).sum()} of 25; ahead in falling years: {((yr>ys)&(ys<0)).loc[1999:2023].sum()} of {(ys<0).loc[1999:2023].sum()}")
for a,b in (("1999-01-01","2014-12-31"),("2015-01-01","2023-12-31"),("2024-01-01","2026-11-30")):
    f=ev(spy,a,b); print(f"S&P {a[:4]}-{b[:4]}: {f[0]:.1%}, Sharpe {f[1]:.2f}, worst {f[2]:.0%}")
