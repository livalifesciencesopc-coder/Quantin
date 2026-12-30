"""Route 3, G1-G5 as pre-registered: finding the next giant early. 2012-2023 only."""
import sys; sys.path.insert(0, "research/sandbox")
from r3_lib import *
which = sys.argv[1]; V6 = dict(g1=.196, g2=.204, sh1=1.21, sh2=.80); Uany = base_universe(3e7, 1e14)
capr = pd.DataFrame(np.where(~S["fin"][None] & ~np.isnan(F["mcap"]), F["mcap"], np.nan)).rank(axis=1, ascending=False).values
def price_at(e): return pd.DataFrame(np.asarray(ADJ[max(e - 5, 0):e + 1], "float64")).ffill().values[-1]
B2 = list(BUY) + [len(DAYS) - 1]; Pm = np.stack([price_at(e) for e in B2]); lastpx = np.array([ADJ[LAST[j], j] if 0 <= LAST[j] < len(DAYS) else np.nan for j in range(N)], "float64")
gone = np.stack([LAST < e for e in B2]); Pm = np.where(gone, lastpx * HAIR, Pm); SPb = SPY.values[B2]
if which == "g1":
    rows = []; fi = np.array([np.flatnonzero(~np.isnan(np.asarray(ADJ[:, j])))[0] if tk.f.iloc[j] is not None and (capr[:, j] <= 100).any() else -1 for j in range(N)])
    for j in np.flatnonzero((np.nan_to_num(capr, nan=1e9) <= 100).any(0)):
        k = int(np.flatnonzero(np.nan_to_num(capr[:, j], nan=1e9) <= 100)[0])
        if k == 0 or np.nan_to_num(capr[0, j], nan=1e9) <= 100: continue                       # already a giant in 2012
        s = max(int(np.searchsorted(DAYS.values, np.datetime64("2012-04-02"))), int(fi[j])); p0 = price_at(s + 5)[j]; pe, pz = Pm[k, j], Pm[-1, j]
        first = next((x for x in range(n) if not np.isnan(F["mcap"][x, j])), None); rows.append(dict(t=TK[j], entered=CHECKS[k], start=DAYS[s].date(), before=pe / p0, after=pz / pe, sp_after=SPb[-1] / SPb[k], cap0=F["mcap"][first, j] / 1e9 if first is not None else np.nan, cap_in=F["mcap"][k, j] / 1e9, capz=F["mcap"][k, j] / 1e9 * pz / pe))
    d = pd.DataFrame(rows); d["total"] = d.before * d.after; d = d.sort_values("total", ascending=False); print("companies that joined the 100 largest after Mar 2012:", len(d)); print(d.head(25).round(1).to_string())
    big = d[d.total >= 5]; print("\nfive-fold or more in total:", len(big), "| share of the (log) gain made before joining: median", round(float((np.log(big.before) / np.log(big.total)).median()), 2), "| share of the dollars of value added before joining:", round(float((big.cap_in - big.cap0).sum() / (big.capz - big.cap0).sum()), 2))
    print("all joiners: median multiple before", round(d.before.median(), 2), "after", round(d.after.median(), 2), "S&P after", round(d.sp_after.median(), 2), "| share that beat the S&P after joining", round((d.after > d.sp_after).mean(), 2))
if which == "g2":
    U = base_universe(1e9, 2e10); rec = []
    with np.errstate(all="ignore"):
        prof = {"every $1-20bn company": U, "sales +15% a year for 3 years": U & (G3 >= .15), "return on capital 20%+": U & (F["roc0"] >= .20) & (F["ebit0"] > 0), "both": U & (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0),
          "both + near its high": U & (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["hi52"] >= .85), "both + under $5bn": U & (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["mcap"] < 5e9), "both + sales +25%": U & (G3 >= .25) & (F["roc0"] >= .20) & (F["ebit0"] > 0),
          "both + return on capital 40%+": U & (G3 >= .15) & (F["roc0"] >= .40) & (F["ebit0"] > 0), "both + price up 30%+ last year": U & (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["mom12"] >= .3), "losing money, sales +25%": U & (G3 >= .25) & (F["ebit0"] <= 0), "fell 40%+ last year, both": U & (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["mom12"] <= -.4)}
    H = 10; ks = [i for i in range(n) if i + H < len(B2)]; print("checks used:", CHECKS[ks[0]], "to", CHECKS[ks[-1]], "(five years later is known for all)")
    print(f"{'profile':36s} {'cases':>6s} {'companies':>9s} | {'5x in 5 yrs':>11s} {'3x':>5s} | {'beat S&P':>8s} {'lost half+':>10s} | median 5-yr return, average (S&P median)")
    for lab, m in prof.items():
        g = []; cos = set(); 
        for i in ks: j = np.flatnonzero(m[i]); r = Pm[i + H, j] / Pm[i, j]; g += list(zip(r, [SPb[i + H] / SPb[i]] * len(j))); cos |= set(j)
        g = np.array(g); g = g[~np.isnan(g[:, 0])]; r, sp = g[:, 0], g[:, 1]
        print(f"{lab:36s} {len(r):6d} {len(cos):9d} | {np.mean(r >= 5):11.1%} {np.mean(r >= 3):5.0%} | {np.mean(r > sp):8.0%} {np.mean(r <= .5):10.0%} | {np.median(r) - 1:+.0%}, {np.mean(r) - 1:+.0%} ({np.median(sp) - 1:+.0%})")
    m = prof["both"]; seen = {}
    for i in ks:
        for j in np.flatnonzero(m[i]):
            r = Pm[i + H, j] / Pm[i, j]
            if r >= 5 and j not in seen: seen[j] = (CHECKS[i], round(float(F["mcap"][i, j] / 1e9), 1), round(float(r), 1))
    print("five-fold winners with the 'both' profile (first date, $bn then, multiple in 5 years):", {TK[j]: v for j, v in seen.items()})
def seed(U, qual, keepok, gamble, double=False, grace=4):
    """Equal stake in every new qualifier; never trimmed; sold after 4 failed checks in a row. Returns weights by check."""
    val = {}; fail = {}; ref = {}; W = []; 
    for i in range(n):
        for j in list(val):
            if gone[i, j]: val.pop(j); fail.pop(j, None); ref.pop(j, None); continue
            fail[j] = 0 if (keepok[i, j] or gamble[i, j]) else fail.get(j, 0) + 1
            if fail[j] >= grace: val.pop(j); fail.pop(j); ref.pop(j, None)
        for j in np.flatnonzero(U[i] & qual[i]):
            if j not in val: val[j] = 1.0; fail[j] = 0; ref[j] = Pm[i, j]
            elif double and Pm[i, j] >= 2 * ref[j]: val[j] *= 2; ref[j] = Pm[i, j]
        tot = sum(val.values()); W.append({int(j): v / tot for j, v in val.items()})
        if i < n - 1:
            for j in val: g = Pm[i + 1, j] / Pm[i, j]; val[j] *= g if g == g else 1.0
    return W
if which == "g3":
    with np.errstate(all="ignore"):
        U = base_universe(1e9, 2e10); q = (G3 >= .15) & (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["ocf0"] > 0); keepok = (F["roc0"] >= .20) & (F["ebit0"] > 0) & (F["ocf0"] > 0); gam = (F["rev0"] > F["rev1"]) & (F["ocf0"] >= F["ocf1"]) & (F["ocf0"] > 0) & (NETDEBT <= 2 * F["ebit0"])
    SP = spy_row(DAYS[BUY[0]]); print(HEAD); print(line(SP)); keep = {}
    def go(lab, W): r = report(lab, W); print(line(r, verdict(r, SP, V6)), flush=True); keep[lab[:2]] = r; return r
    g3 = go("G3 seed every new qualifier ($1-20bn), let run", seed(U, q, keepok, gam)); g4 = go("G4 the same, doubling into winners", seed(U, q, keepok, gam, double=True))
    c = pd.Series({TK[j]: x for j, x in g3["contrib"].items()}).sort_values(ascending=False); print("   G3 best:", {k: round(v, 2) for k, v in c.head(10).items()}, "worst:", {k: round(v, 2) for k, v in c.tail(6).items()}, "| names ever held:", len(c))
    W = seed(U, q, keepok, gam); print("   G3 largest at the last check:", {TK[j]: round(w, 3) for j, w in sorted(W[-1].items(), key=lambda x: -x[1])[:10]}, "| top ten share", round(sum(sorted(W[-1].values())[-10:]), 2))
    print("   comparison: all $1-20bn, equal money"); go("   every $1-20bn company, equal money", equal(U)); go("   qualifiers only, equal money, re-formed", equal(U & q))
    pickle.dump({k: v["s"] for k, v in keep.items()}, open(f"{OUT}/giants_s.pkl", "wb"))
if which == "g5":
    import v7_lib as L; v = L.v6()["s"]; P = pickle.load(open(f"{OUT}/giants_s.pkl", "rb")); SP = spy_row(DAYS[BUY[0]]); print(HEAD)
    def mix(a, b, w):                                   # (1-w) in a and w in b, put back to that split at every check
        a, b = a[b.index[0]:].reindex(b.index).ffill(), b; r = []; v0 = 1.0; pts = [b.index[0]] + [DAYS[e] for e in BUY[1:]] + [b.index[-1]]
        for x, z in zip(pts[:-1], pts[1:]): seg = v0 * ((1 - w) * a[x:z] / a[x] + w * b[x:z] / b[x]); r.append(seg if not r else seg.iloc[1:]); v0 = seg.iloc[-1]
        return pd.concat(r)
    def show(lab, s): g, sh, dd = stats(s); g1, s1, _ = stats(s[:SPLIT]); g2, s2, _ = stats(s[SPLIT:]); r = dict(label=lab, g=g, g1=g1, g2=g2, sh1=s1, sh2=s2, dd=dd, turn=0, cost=0, hold=0, top5=np.nan); print(line(r, verdict(r, SP, V6)))
    show("v6 alone", mix(v, P["G3"], 0)); 
    for w in (.2, .3): show(f"G5 v6 with a {w:.0%} sleeve of G3", mix(v, P["G3"], w)); show(f"   the same with G4", mix(v, P["G4"], w))
