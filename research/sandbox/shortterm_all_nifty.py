"""Short-term rules on the NIFTY 50 (same code as the SPY test) (daily), rules as published, no tuning. 1999-2023 test, 2024-Nov 2026 extra check. Mac only."""
import csv, pandas as pd, numpy as np, pickle
d=pd.read_csv("data/reference/nifty.csv",header=[0,1],index_col=0); d.index=pd.to_datetime(d.index,errors="coerce"); d=d[d.index.notna()]
s=pd.DataFrame({k:pd.to_numeric(d[(k.capitalize(),"^NSEI")],errors="coerce") for k in ("close","high","low","open")}).dropna(); s.columns=["c","h","l","o"]; s=s[s.h>s.l]
r=s.c.pct_change()
P=dict()
def pos_rule(entry, exitc, start=None):
    p=np.zeros(len(s)); h=0
    for i in range(len(s)):
        if not h and entry[i]: h=1
        elif h and exitc[i]: h=0
        p[i]=h
    return pd.Series(p,index=s.index)
def add(name,gross,turn,note=""):   # gross daily returns; turn = daily fraction traded (sides)
    P[name]=(gross.fillna(0),turn.fillna(0),note)
def held(pos,note=""):  # pos decided at close t, earns close t -> close t+1
    return pos.shift().fillna(0)*r, pos.diff().abs().fillna(pos.iloc[0])
# 0 buy and hold
add("S&P 500, buy and hold", r, pd.Series(0.0,index=s.index))
# 1 overnight / 2 intraday
add("1 Overnight only (close to open), 2008", s.o/s.c.shift()-1, pd.Series(2.0,index=s.index))
add("2 Daytime only (open to close)", s.c/s.o-1, pd.Series(2.0,index=s.index))
# 3 RSI-2 Connors
d=s.c.diff(); ag=d.clip(lower=0).ewm(alpha=.5,adjust=False).mean(); al=(-d.clip(upper=0)).ewm(alpha=.5,adjust=False).mean(); rsi=100-100/(1+ag/al)
ma200=s.c.rolling(200).mean(); ma5=s.c.rolling(5).mean()
add("3 RSI-2 dip buying (Connors 2008)",*held(pos_rule(((rsi<10)&(s.c>ma200)).values,(s.c>ma5).values)))
# 4 turn of month
per=s.index.to_period("M"); idx=pd.Series(np.arange(len(s)),index=s.index); rk=idx.groupby(per).rank(); rkr=idx.groupby(per).rank(ascending=False)
tom=((rk<=3)|(rkr==1)).astype(float); add("4 Turn of the month (1987)", tom*r, tom.diff().abs().fillna(0))
# 5 weekend effect: skip Mondays
mon=(s.index.dayofweek==0); nm=pd.Series((~mon).astype(float),index=s.index); add("5 Skip Mondays, weekend effect (1973)", nm*r, nm.diff().abs().fillna(0))
# 6 pre-holiday: hold the day before a market holiday
nxt=pd.Series(s.index,index=s.index).shift(-1); gap=(nxt-pd.Series(s.index,index=s.index)).dt.days
pre=((gap>1)&(s.index.dayofweek<4))|((gap>3)&(s.index.dayofweek==4)); ph=pd.Series(pre.astype(float).values,index=s.index)
add("6 Pre-holiday days only (1990)", ph*r, ph.diff().abs().fillna(0))  # position held during the pre-holiday day
# 7 sell in May
inv=pd.Series(s.index.month.isin([11,12,1,2,3,4]).astype(float),index=s.index); add("7 Sell in May, hold Nov-Apr (2002)", inv*r, inv.diff().abs().fillna(0))
# 8 10-month average (decided at month end)
mc=s.c.groupby(per).last(); sig=(mc>mc.rolling(10).mean()).astype(float); dpos=sig.reindex(per).values; dp=pd.Series(dpos,index=s.index)
# position for month m+1 is sig at end of month m
dp=pd.Series(sig.shift().reindex(per).values,index=s.index).fillna(0); add("8 10-month average (Faber 2007)", dp*r, dp.diff().abs().fillna(0))
# 9 golden cross 50/200
gc=(s.c.rolling(50).mean()>ma200).astype(float); add("9 Golden cross, 50 over 200 days", *held(gc))
# 10 Donchian 20/10 long only
hi20=s.c.rolling(20).max(); lo10=s.c.rolling(10).min()
add("10 20-day breakout, exit 10-day low (Turtle)",*held(pos_rule((s.c>=hi20).values,(s.c<=lo10).values)))
# 11 double 7s
hi7=s.c.rolling(7).max(); lo7=s.c.rolling(7).min()
add("11 Double 7s (Connors 2009)",*held(pos_rule(((s.c<=lo7)&(s.c>ma200)).values,(s.c>=hi7).values)))
# 12 IBS
ibs=(s.c-s.l)/(s.h-s.l); add("12 IBS below 0.2, exit above 0.8",*held(pos_rule((ibs<.2).values,(ibs>.8).values)))
# 13 three down closes
dn=(r<0)&(r.shift()<0)&(r.shift(2)<0); add("13 Buy after 3 down days, exit first up day",*held(pos_rule(dn.values,(r>0).values)))
# 14 gap-down fade
gd=(s.o/s.c.shift()-1)<-.01; g=gd.astype(float); add("14 Gap down 1%+: buy open, sell close", g*(s.c/s.o-1), 2*g)
# 15 Bollinger 20,2 lower band, exit middle
m20=s.c.rolling(20).mean(); sd20=s.c.rolling(20).std()
add("15 Bollinger lower band, exit at middle",*held(pos_rule((s.c<m20-2*sd20).values,(s.c>m20).values)))
# 16 12-month time-series momentum, monthly
tsm=(mc/mc.shift(12)-1>0).astype(float); dp=pd.Series(tsm.shift().reindex(per).values,index=s.index).fillna(0); add("16 12-month trend (Moskowitz 2012)", dp*r, dp.diff().abs().fillna(0))
pickle.dump((P,r),open("/tmp/st_nifty.pkl","wb"))

def ev(x):
    m=(1+x).groupby(x.index.to_period("M")).prod()-1; n=len(m)/12; v=(1+m).cumprod()
    return v.iloc[-1]**(1/n)-1, (m.mean()/m.std()*np.sqrt(12) if m.std()>0 else 0.0), (v/v.cummax()-1).min()
W=[("2008-09-01","2016-12-31"),("2017-01-01","2026-12-07"),("2024-01-01","2026-12-07")]; full=("2008-09-01","2026-12-07")
sl=lambda x,a,b: x[(x.index>=a)&(x.index<=b)]
B=[ev(sl(r,a,b)) for a,b in W]; bf=ev(sl(r,*full))
print(f"NIFTY 50 Sep 2008-2026 (price only): {bf[0]:.1%} a year, Sharpe {bf[1]:.2f}, worst fall {bf[2]:.0%} | halves {B[0][0]:.1%} / {B[1][0]:.1%} | 2024-26 {B[2][0]:.1%}")
print(f"{'rule':46s} {'in mkt':>6s} {'trades/yr':>9s} | {'no cost':>7s} {'2bp/10bp':>8s} {'shares':>6s} | {'Sharpe':>6s} {'worst':>6s} | {'2008-16':>7s} {'2017-26':>7s} {'2024-26':>7s} | verdict")
out=[]
for k,(g,t,note) in P.items():
    if k.startswith("S&P"): continue
    c1=2e-4; c2=25e-4
    n1=g-t*c1; n2=g-t*c2
    f0=ev(sl(g,*full)); f1=ev(sl(n1,*full)); f2=ev(sl(n2,*full)); H=[ev(sl(n1,a,b)) for a,b in W]
    ok=[(H[i][0]>B[i][0], H[i][1]>B[i][1]) for i in (0,1)]
    v="VALIDATED" if all(a and b for a,b in ok) else ("TRADE-OFF" if all(a or b for a,b in ok) else "NO EDGE")
    tsl=sl(t,*full); inm=k  # time in market
    print(f"{k:46s} {'':>6s} {tsl.sum()/25/2:9.0f} | {f0[0]:7.1%} {f1[0]:8.1%} {f2[0]:6.1%} | {f1[1]:6.2f} {f1[2]:6.0%} | {H[0][0]:7.1%} {H[1][0]:7.1%} {H[2][0]:7.1%} | {v}{'  (2024-26 ahead)' if H[2][0]>B[2][0] else ''}")
