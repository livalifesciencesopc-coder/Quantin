"""Buy each company at the first half-yearly scan where it passes the book's four must-rules, with a stake sized by its grades (1x to 4x), and hold.
Compared with putting the same dollars into the S&P 500 on the same dates. 31 Mar 2014 to 29 Dec 2023; 2024-26 not read. Mac only."""
import sys, pandas as pd, numpy as np
exec(open("research/sandbox/good_business_sim.py").read().split("V = {")[0])
def irr(flows, t_end):
    lo, hi = -0.9, 2.0
    f = lambda r: sum(a * (1 + r) ** ((t_end - pd.Timestamp(t)).days / 365.25) for t, a in flows)
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(mid) > 0: lo = mid   # flows: money in negative, money out positive, valued forward to t_end
        else: hi = mid
    return mid
pend = at(END); T_END = pd.Timestamp(END)
snap = {D: good(D).join(at(D).rename(columns={"dt": "dt0", "c": "c0"}), on="ticker") for D in DATES}
def run(flag="GOOD", sized=True, sell=False, pick=None, label=""):
    seen = set(); lots = []; open_ = {}
    for D in DATES:
        d = snap[D]; d = d[d.c0.notna() & ((pd.Timestamp(D) - pd.to_datetime(d.dt0)).dt.days <= 10)].set_index("ticker")
        passing = d[d[flag]]
        if sell:
            for t in list(open_):
                if t in d.index and t not in passing.index:
                    l = open_.pop(t); l["out_d"] = D; l["out_v"] = l["units"] * d.c0[t]; l["spy_out"] = l["spy_units"] * spy_level(D)
        for t, r in passing.iterrows():
            if (t in open_) or (not sell and t in seen): continue
            if pick is not None and not pick(r): seen.add(t); continue
            w = (1.0 + r.grades) if sized else 1.0
            l = dict(t=t, D=D, w=w, units=w / r.c0, spy_units=w / spy_level(D), grades=int(r.grades), tech=bool(r.tech), size=r["size"]); lots.append(l); open_[t] = l; seen.add(t)
    for l in lots:
        if "out_d" not in l:
            l["out_d"] = END; l["out_v"] = l["units"] * pend.c.get(l["t"], np.nan); l["spy_out"] = l["spy_units"] * spy_level(END)
    L = pd.DataFrame(lots); paid = L.w.sum(); got = L.out_v.sum(); sp = L.spy_out.sum()
    fl = [(l.D, -l.w) for l in L.itertuples()] + [(l.out_d, l.out_v) for l in L.itertuples()]; fs = [(l.D, -l.w) for l in L.itertuples()] + [(l.out_d, l.spy_out) for l in L.itertuples()]
    print(f"{label:58s} {L.t.nunique():5d} {got/paid:7.2f} {sp/paid:7.2f} {irr(fl, T_END):7.1%} {irr(fs, T_END):7.1%} {(L.out_v > L.spy_out).mean():6.0%}")
    return L
print(f"{'buy at first pass, 2014-03 to 2023-12':58s} cos.  $1 ->  S&P ->  a year  S&P/yr  beat S&P")
L = run(label="Hold to the end, stake sized by grades (1x-4x)")
run(sized=False, label="Hold to the end, equal stake")
run(sell=True, label="Sell when it stops passing, sized by grades")
run(flag="GOODnc", label="Cash rule dropped, hold to the end, sized by grades")
run(pick=lambda r: r.grades == 3, label="Only companies passing all three grades at first pass")
run(pick=lambda r: r.grades == 0, label="Only companies passing no grade at first pass")
run(pick=lambda r: r.tech, label="Technology only, sized by grades")
run(pick=lambda r: not r.tech, label="Technology excluded, sized by grades")
run(pick=lambda r: r["size"] == "large", label="Large companies only, sized by grades")
L["mult"] = L.out_v / L.w; L["spy_mult"] = L.spy_out / L.w
print("\nby first-pass date (hold to end, sized): companies, $1 became, S&P same dates")
print(L.groupby("D").apply(lambda x: pd.Series({"cos": len(x), "mult": x.out_v.sum() / x.w.sum(), "spy": x.spy_out.sum() / x.w.sum()})).round(2).to_string())
print("\nby grades at first pass:"); print(L.groupby("grades").apply(lambda x: pd.Series({"cos": len(x), "mult": x.out_v.sum() / x.w.sum(), "spy": x.spy_out.sum() / x.w.sum(), "beat": (x.out_v > x.spy_out).mean()})).round(2).to_string())
print("\nresult per company: share that lost money", f"{(L.mult < 1).mean():.0%}", "| share under half", f"{(L.mult < .5).mean():.0%}", "| share 5x+", f"{(L.mult >= 5).mean():.0%}", "| median", f"{L.mult.median():.2f}")
top = L.assign(gain=L.out_v - L.w).sort_values("gain", ascending=False)
print("top 15 by dollars gained:", ", ".join(f"{r.t} {r.mult:.1f}x ({r.D[:7]})" for r in top.head(15).itertuples()))
print("share of all gains from top 15:", f"{top.head(15).gain.sum() / top.gain.sum():.0%}")
print("worst 8:", ", ".join(f"{r.t} {r.mult:.2f}x" for r in top.tail(8).itertuples()))
L.to_csv("data/sandbox/good_business_buyhold_lots.csv", index=False)
