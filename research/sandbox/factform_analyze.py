"""Fact-form history test: share answering yes among winners (ended 2x ahead of S&P after 5 yrs) and among the rest, by period.
Mac only: reads key.csv (outcomes). Usage: python3 research/sandbox/factform_analyze.py <tar of out/*.json>"""
import sys, json, tarfile, pandas as pd, numpy as np
KEYS = ["repeat_sales","price_increases","big_customer","price_competition","leading_share","legal_barrier","switching_cost","toll","network","dependence","capital_heavy","founder_led"]
EXPECT = dict(repeat_sales=1, price_increases=1, big_customer=-1, price_competition=-1, leading_share=1, legal_barrier=1, switching_cost=1, toll=1, network=1, dependence=-1, capital_heavy=-1, founder_led=1)
rows = []
with tarfile.open(sys.argv[1]) as tar:
    for m in tar.getmembers():
        if not m.name.endswith(".json"): continue
        j = json.load(tar.extractfile(m)); r = {"fid": j["fid"]}
        for k in KEYS: r[k] = int(j["facts"][k]["answer"] == "yes")
        rows.append(r)
f = pd.DataFrame(rows); key = pd.read_csv("data/sandbox/factform/key.csv"); d = f.merge(key[["fid", "set", "case", "pool", "pilot"]], on="fid")
print(f"forms {len(d)}:", d.groupby(["set", "case"]).size().to_dict())
print(f"{'fact':18s} exp | 2012-15: winners  rest   gap | 2016-18: winners  rest   gap | all: winners  rest   gap | same sign & as expected")
for k in KEYS:
    out = f"{k:18s} {'+' if EXPECT[k] > 0 else '-':>3s} |"; gaps = []
    for s in ["D", "V", None]:
        x = d if s is None else d[d.set == s]; w = x[x.case == 1][k]; o = x[x.case == 0][k]
        g = w.mean() - o.mean(); gaps.append(g)
        out += f"          {w.mean():5.0%} {o.mean():5.0%} {g:+5.0%} |"
    ok = np.sign(gaps[0]) == np.sign(gaps[1]) == EXPECT[k]
    print(out, "YES" if ok else "no")
d["score"] = sum(d[k] * EXPECT[k] for k in KEYS)
print("\nscore = facts expected to help minus facts expected to hurt")
print(d.groupby(["set", "case"]).score.agg(["mean", "median", "size"]).round(2).to_string())
