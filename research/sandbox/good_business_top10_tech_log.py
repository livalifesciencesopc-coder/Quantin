"""Holdings log for: technology only, top 10 by grade then steadiest return on capital, re-picked every six months. Mac only."""
import sys, pandas as pd, numpy as np
src = open("research/sandbox/good_business_top10.py").read().split("RULES = {")[0]
exec(src)
names = {}
for D in DATES:
    k = pd.read_csv(f"data/sandbox_v4/{D}/key.csv"); names.update(dict(zip(k.ticker, k.co_name)))
rows = []; held_prev = set()
for i, D in enumerate(DATES):
    p = S[D][S[D].tech].sort_values(["grades", "rocmin"], ascending=False).head(10)
    for r in p.itertuples(): rows.append(dict(scan=D, ticker=r.ticker, grades=int(r.grades), rocmin=round(r.rocmin, 2), ret=r.r))
L = pd.DataFrame(rows); L.to_csv("data/sandbox/good_business_top10_tech_holdings.csv", index=False)
print("holdings per scan:", L.groupby("scan").size().min(), "to", L.groupby("scan").size().max(), "| distinct companies:", L.ticker.nunique())
idx = {D: i for i, D in enumerate(DATES)}; out = []
for t, g in L.groupby("ticker"):
    ii = sorted(idx[s] for s in g.scan); stints = []; a = b = ii[0]
    for j in ii[1:]:
        if j == b + 1: b = j
        else: stints.append((a, b)); a = b = j
    stints.append((a, b)); gain = float(np.prod(1 + g.ret.values))
    out.append(dict(ticker=t, name=names.get(t, "")[:30], first=DATES[ii[0]][:7], halves=len(ii), gain=gain,
                    held=" ; ".join(f"{DATES[a][:7]} to {(DATES + [END])[b + 1][:7]}" for a, b in stints)))
O = pd.DataFrame(out).sort_values(["first", "ticker"]); pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 90)
O["gain"] = O.gain.map(lambda x: f"{x:.2f}x"); print(O.to_string(index=False))
