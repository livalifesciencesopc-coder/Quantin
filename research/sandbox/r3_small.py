"""Route 1, tests S1-S10 as pre-registered in plan/three-routes-research.md. 2012-2023 only."""
import sys; sys.path.insert(0, "research/sandbox")
from r3_lib import *
V6 = dict(g1=.196, g2=.204, sh1=1.21, sh2=.80); a = DAYS[BUY[0]]; SP = spy_row(a); out = []
def run(label, W, **kw):
    r = report(label, W, **kw); g = report(label, W, cost=False, **kw)["g"]; r["gross"] = g; out.append(r); print(line(r, f"{verdict(r, SP, V6):9s} before costs {g:5.1%}"), flush=True); return r
U = base_universe(); micro = base_universe(3e7, 3e8); small = base_universe(3e8, 2e9); large = base_universe(1e10, 1e14)
print("companies per check: micro", int(micro.sum(1).mean()), "small", int(small.sum(1).mean()), "large", int(large.sum(1).mean()))
print(HEAD); print(line(SP))
with np.errstate(all="ignore"):
    run("S0 every micro + small, equal money", equal(U)); run("S0 every micro, equal money", equal(micro)); run("S0 every small, equal money", equal(small))
    rec = (YRS >= 3) & np.where(np.isnan(RO), True, RO >= .30).all(0); cash = (NI3 > 0) & (OCF3 >= NI3); debt = NETDEBT <= 2 * F["ebit0"]
    run("S1 v6's quality tests, equal money", equal(U & rec & cash & debt & (F["ebit0"] > 0) & ~S["heavy"][None]))
    prof = (YRS >= 3) & np.where(np.isnan(EB), True, EB > 0).all(0) & (F["ebit0"] > 0)
    run("S2 cheap + unbroken profits, top 30", top(EY3, U & prof & debt))
    ok = (F["ebit0"] > 0) & (F["ni0"] > 0) & (F["ocf0"] > 0)
    def comp(Un): e = Un & ok; return (pct(EY, e) + pct(F["roc0"], e) + pct(F["mom12"], e)) / 3, e
    for lab, Un in (("S3 cheap + quality + rising, top 30", U), ("S4 the same, micro only", micro), ("S5 the same, $300m-2bn", small), ("S6 the same, over $10bn (contrast)", large)):
        sc, e = comp(Un); run(lab, top(sc, e))
    run("S7 small growers near their high, equal money", equal(U & ok & (G1 >= .10) & (G2 >= .10) & (F["roc0"] >= .15) & (F["hi52"] >= .75)))
    run("S8 net cash 30%+ of value, profitable", equal(U & (F["ebit0"] > 0) & (F["ocf0"] > 0) & (NETDEBT <= -.3 * F["mcap"])))
    low = pct(F["turn"], U) <= .5; sc, e = comp(U & low); run("S9 S3 among the least-traded half", top(sc, e))
    run("S10 share count shrinking 3%+, cheap, profitable", equal(U & (F["dsh"] <= -.03) & (F["dsh"] > -.5) & (F["ebit0"] > 0) & (pct(EY, U & (F["ebit0"] > 0)) >= .5)))
pickle.dump([{k: v for k, v in r.items() if k not in ("s", "contrib")} for r in out], open(f"{OUT}/small1.pkl", "wb"))
print("variants:", len(out))
