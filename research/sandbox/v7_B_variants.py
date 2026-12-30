"""v7 batch 1: quality, valuation, weighting and near-miss variants of v6. 2012-2023 only. Guesses are in plan/v7-research-programme.md."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
def mem2(good=GOOD, entry=None, inU=U100, grace=4, gam=GAMBLE):
    member = np.zeros(N, bool); fails = np.zeros(N, np.int16); M = np.zeros((n, N), bool)
    for i in range(n):
        failed = member & ~good[i]
        if gam is not None: failed &= ~gam[i]
        fails = np.where(failed, fails + 1, 0)
        e = good[i] & inU[i] & B["present"][i]
        if entry is not None: e &= entry[i]
        member = (member & B["present"][i] & (fails < grace)) | e; M[i] = member
    return M
M0 = members(); out = []
QUIET = __name__ != "__main__"
def run(label, M=M0, **kw): r = score(weights(M, **kw), label); out.append(r); print(line(r), flush=True)
def main():
    global out
    print(HEAD); print(line(bench(), False)); print(line(v6(), False))
    with np.errstate(invalid="ignore"):
        print("-- C quality tests (as an extra entry AND hold test)")
        for x in (1.1, 1.2): run(f"C1 cash flow >= {x}x profit (3y)", members(good=GOOD & (A["ocf_ni3"] >= x)))
        run("C2 shares not up over 2% in 3y", members(good=GOOD & (A["dil3"] <= .02)))
        run("C2 shares falling (buybacks) over 3y", members(good=GOOD & (A["dil3"] < 0)))
        for x in (.03, .05): run(f"C3 margin swing (5y std) <= {x:.0%}", members(good=GOOD & (A["mstd"] <= x)))
        for x in (0, .05, .10): run(f"C4 sales growth 3y > {x:.0%} (entry only)", mem2(entry=A["sg3"] > x))
        print("-- D price paid (entry only)")
        for x in (.03, .04, .05): run(f"D1 operating earnings yield >= {x:.0%}", mem2(entry=A["ey"] >= x))
        for x in (30, 20, 15): run(f"D1 EV / normal op income <= {x}", mem2(entry=(A["evn"] <= x) & (A["evn"] > 0)))
        for x in (.02, .04): run(f"D1 cash-flow yield >= {x:.0%}", mem2(entry=A["cfy"] >= x))
        ey = np.where(M0, A["ey"], np.nan); med = np.nanmedian(ey, 1, keepdims=True)
        run("D2 tilt to cheaper (yield / median, 0.5-2x)", score=np.clip(A["ey"] / med, .5, 2))
        run("D2 tilt to dearer (reverse, for contrast)", score=np.clip(med / A["ey"], .5, 2))
        print("-- E weights")
        for c in (.10, .15, .20): run(f"E1 cap each holding at {c:.0%}", cap=c)
        run("E2 cap five biggest at 50% together", top5cap=.5)
        run("E3 tilt to 12-month price winners", score=np.clip(1 + A["pc1"], .5, 2))
        run("E3 tilt to 12-month price losers", score=np.clip(1 - A["pc1"], .5, 2))
        run("E4 tilt to higher 5-year-low ROC", score=np.clip(np.nanmin(Rk, 0) / .5, .5, 2))
        run("E5 equal weights", score=1 / np.maximum(CAPW, 1))
        run("E5 square-root-of-size weights", score=1 / np.sqrt(np.maximum(CAPW, 1)))
        print("-- F2 near-misses at half weight")
        near = B["base"] & ~np.isnan(Rk).any(0) & (Rk >= .25).all(0) & CASH & DEBT & ~B["heavy"]
        Mn = members(good=near); run("F2 ROC 25-30% joins at half weight", Mn, score=np.where(M0, 1.0, .5))
        one = B["base"] & ((Rk >= .30).sum(0) >= 4) & ~np.isnan(Rk[0]) & CASH & DEBT & ~B["heavy"]
        Mo = members(good=one); run("F2 one year short joins at half weight", Mo, score=np.where(M0, 1.0, .5))
        print("-- B2 mid-cap sleeve (ranks 101-500, same tests, equal weights) at 20%")
        Ms = members(inU=uni(500) & ~U100) & ~M0
        Ws = np.where(Ms, 1.0, 0.0); Ws = Ws / np.maximum(Ws.sum(1, keepdims=True), 1)
        for share in (.2, 1.0):
            r = score((1 - share) * weights(M0) + share * Ws, f"B2 mid-cap sleeve at {share:.0%}"); out.append(r); print(line(r))
    print("variants in this batch:", len(out))
    pickle.dump([{k: v for k, v in r.items() if k != "s"} for r in out], open(os.path.expanduser("~/q7/batch1.pkl"), "wb"))

if not QUIET: main()
