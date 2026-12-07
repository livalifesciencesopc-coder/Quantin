"""What does the fund's STRUCTURE produce with no picking skill? Random picks from the quality-grower lane, 2012-2023.
$1m on 31 Mar 2012 and $1m more every 31 March; valued 31 Dec 2023 (learning window only). Contains the future. Mac only.
 A  spread: each year the new money buys 5 new random lane companies; never sell
 B  concentrate + add to winners: start with 10 random lane companies; each later year the new money goes to the holdings
    whose business is still compounding (sales +10%, return on capital 15%+), topping up to 10 holdings with new random names
 C  as B, but the new money goes only to the 3 compounding holdings with the highest return on capital
 All: a holding is sold after two annual reports in a row with operating income under half its earlier average; takeovers become cash.
"""
import sys, tempfile, random, statistics as st, duckdb, pandas as pd
sys.path.insert(0, "research/sandbox"); from spx import spy_level
YEARS = list(range(2012, 2024)); END = "2023-12-29"; N = 200
ONLY = sys.argv[2] if len(sys.argv) > 2 else "ABCDEFGH"
N = int(sys.argv[3]) if len(sys.argv) > 3 else N
con = duckdb.connect(); con.execute(f"SET temp_directory='{tempfile.gettempdir()}/qd'")
scr = {}
for y in YEARS:
    s = pd.read_csv(f"data/sandbox_v3/{y}-03-31/screen.csv").merge(pd.read_csv(f"data/sandbox_v3/{y}-03-31/key.csv")[["id", "ticker"]], on="id")
    scr[y] = s.drop_duplicates("ticker").set_index("ticker")
ticks = sorted(set().union(*[set(s.index[s.lane == "quality_grower"]) for s in scr.values()]))
con.execute("CREATE TABLE t(ticker VARCHAR)"); con.executemany("INSERT INTO t VALUES (?)", [(x,) for x in ticks])
con.execute("CREATE TABLE px AS SELECT p.ticker,p.date,p.closeadj c FROM 'data/_work/px_v3.parquet' p JOIN t USING(ticker) WHERE date>=DATE '2012-03-01' AND date<=DATE '2023-12-31' AND closeadj>0")
P = {}
for d in [f"{y}-03-31" for y in YEARS] + [END]:
    P[d] = {a: (str(b), c) for a, b, c in con.execute(f"SELECT ticker, max(date), arg_max(c,date) FROM px WHERE date<=DATE '{d}' GROUP BY 1").fetchall()}
def live(t, d):
    x = P[d].get(t); return x is not None and (pd.Timestamp(d) - pd.Timestamp(x[0])).days <= 10
def irr(flows, final, t_end):
    lo, hi = -0.9, 3.0
    for _ in range(80):
        r = (lo + hi) / 2; v = sum(f * (1 + r) ** (t_end - t) for t, f in flows)
        lo, hi = (r, hi) if v < final else (lo, r)
    return r
T_END = (pd.Timestamp(END) - pd.Timestamp("2012-03-31")).days / 365.25
flows = [(i, 1e6) for i in range(len(YEARS))]
spx_final = sum(1e6 * spy_level(END) / spy_level(f"{y}-03-31") for y in YEARS)
print(f"money paid in: ${len(YEARS)}m. Same money in the S&P 500: ${spx_final/1e6:.1f}m, {irr(flows, spx_final, T_END):.1%} a year")
def run(variant, seed):
    rng = random.Random(seed); H = {}; weak = {}; COST = {}; cash = 0.0; worst = 0.0; prev_val = None
    for y in YEARS:
        d = f"{y}-03-31"; s = scr[y]
        for t in list(H):                       # takeovers and delistings become cash
            if not live(t, d): cash += H.pop(t) * P[d][t][1]
        val = cash + sum(u * P[d][t][1] for t, u in H.items())
        if prev_val: worst = min(worst, val / prev_val - 1)
        cash += 1e6
        for t in list(H):                       # sell after two weak annual reports in a row
            if t in s.index:
                r = s.loc[t]; bad = (r.op_income_vs_prior_avg <= 0.5) if pd.notna(r.op_income_vs_prior_avg) else False
                weak[t] = weak.get(t, 0) + 1 if bad else 0
                if weak[t] >= 2: cash += H.pop(t) * P[d][t][1]
        nav = cash + sum(u * P[d][t][1] for t, u in H.items())
        if variant in "LMN":                     # large companies only: either lane (L), plus a long clean record (M), top by score (N)
            m = s.lane.notna() & (s["size"] == "large")
            if variant in "MN": m &= (s.years_margin_10pct_plus >= 3) & (s.profitable_every_year.astype(str).str.lower() == "true")
            lane = [t for t in s.index[m] if t not in H and live(t, d)]
        else:
            lane = [t for t in s.index[s.lane == "quality_grower"] if t not in H and live(t, d)]
        comp = [t for t in H if t in s.index and s.loc[t].sales_growth_1y >= 0.10 and s.loc[t].return_on_capital >= 0.15]
        if variant in "EFN":                      # pick by score, not at random (ties broken at random)
            rng.shuffle(lane)
            sc = (lambda t: -(s.loc[t].return_on_capital + s.loc[t].sales_growth_1y)) if variant in "EN" else (lambda t: -s.loc[t].return_on_capital)
            lane = sorted(lane, key=sc)
            pick = lambda k: lane[:k]
        elif variant in "GH":                    # random within the top fifth (G) or the rest (H) of the lane by growth + return on capital
            lane = sorted(lane, key=lambda t: -(s.loc[t].return_on_capital + s.loc[t].sales_growth_1y)); cut = max(10, len(lane) // 5)
            pool = lane[:cut] if variant == "G" else lane[cut:]
            pick = lambda k: rng.sample(pool, min(k, len(pool)))
        else: pick = lambda k: rng.sample(lane, min(k, len(lane)))
        if variant == "A": buy = pick(5)
        else:
            new = pick(max(0, 10 - len(H)))
            if variant == "C": comp = sorted(comp, key=lambda t: -s.loc[t].return_on_capital)[:3]
            if variant == "D": comp = sorted(H, key=lambda t: -(H[t] * P[d][t][1] / COST[t]))[:3]
            buy = comp + new
            if not buy: buy = pick(3)
        each = cash / len(buy) if buy else 0
        for t in buy:
            have = H.get(t, 0) * P[d][t][1]; amt = each if variant == "A" else min(each, max(0.0, 0.25 * nav - have))
            H[t] = H.get(t, 0) + amt / P[d][t][1]; cash -= amt; COST[t] = COST.get(t, 0) + amt + 1e-9
        prev_val = cash + sum(u * P[d][t][1] for t, u in H.items())
    final = cash + sum(u * P[END][t][1] for t, u in H.items())
    top = max((u * P[END][t][1] for t, u in H.items()), default=0) / final
    return irr(flows, final, T_END), final, len(H), top, worst
START = int(sys.argv[1]) if len(sys.argv) > 1 else 2012
for v, name in (("A", "A spread: 5 new names a year"), ("B", "B concentrate, add to compounding holdings"), ("C", "C concentrate, add to top 3 by return on capital"),
                ("D", "D concentrate, add to the 3 holdings up most since purchase"), ("E", "E as B, but pick the lane names with the highest growth + return on capital"),
                ("F", "F as B, but pick the lane names with the highest return on capital"),
                ("G", "G as B, random picks from the top fifth of the lane by growth + return on capital"), ("H", "H as B, random picks from the other four fifths"),
                ("L", "L as B, random picks among LARGE lane companies"), ("M", "M as L, plus margin 10%+ in 3 of 4 years and profitable every year"),
                ("N", "N as M, always the highest growth + return on capital")):
    if v not in ONLY: continue
    R = [run(v, i) for i in range(N)]; ir = sorted(r[0] for r in R)
    q = lambda p: ir[int(p * (N - 1))]
    print(f"\n{name}  ({N} random funds)")
    print(f"  yearly return: worst {ir[0]:.1%} | 1 in 10 below {q(.1):.1%} | middle {q(.5):.1%} | 1 in 10 above {q(.9):.1%} | best {ir[-1]:.1%}")
    print(f"  beat the S&P: {sum(r[1] > spx_final for r in R)/N:.0%} | 20%+ a year: {sum(x >= .20 for x in ir)/N:.0%} | 25%+: {sum(x >= .25 for x in ir)/N:.0%} | 30%+: {sum(x >= .30 for x in ir)/N:.0%}")
    print(f"  middle fund: ${st.median(r[1] for r in R)/1e6:.1f}m, {st.median(r[2] for r in R):.0f} holdings, largest holding {st.median(r[3] for r in R):.0%} of the fund, worst year-on-year fall {st.median(r[4] for r in R):.0%}")
