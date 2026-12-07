"""Which feature ranks good businesses best? Candidates fixed in advance. Within the good-business list (four musts) at each scan,
top third vs bottom third by the feature; 5-year result vs S&P; two-period check. 'lost half' = share price ended below half its starting level. Mac only."""
import tempfile, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_good.pkl"); G = df[df.GOOD & df.rel5.notna()].copy()
F = [("larger company", "mcap_rank", True), ("faster sales growth last year", "g1", True), ("higher lowest-of-4-years return on capital", "rocmin", True), ("higher profit margin", "mar", True),
     ("more profit per extra dollar of capital (3 yrs)", "incr", True), ("lower price multiple", "ev_to_normal_op_income", False), ("bigger 1-year share price gain", "price_change_1y", True),
     ("industry growing sales faster", "ind_g", True), ("more cash per dollar of reported profit", "cashconv", True), ("share count shrinking more", "sh3c", False), ("more grades passed (0-3)", "grades", True)]
def stat(y, s): 
    y = y[y.set == s]; return (len(y) / G[G.set == s].q.nunique(), y.win2.mean(), y.dis.mean(), y.rel5.median(), y.rel5.clip(upper=10).mean()) if len(y) >= 40 else None
print(f"{'good businesses ranked by':50s} |  2012-15: top third              bottom third           | 2016-18: top third              bottom third           | verdict")
print(f"{'':50s} |  2x ahead lost half typical   2x ahead lost half typical |  2x ahead lost half typical   2x ahead lost half typical |")
for nm, c, hi in F:
    if c == "mcap_rank": top = G[c] == 2; bot = G[c] == 0
    elif c == "grades": top = G[c] >= 2; bot = G[c] == 0
    else:
        r = G.groupby("q")[c].rank(pct=True); top = (r >= 2 / 3) if hi else (r <= 1 / 3); bot = (r <= 1 / 3) if hi else (r >= 2 / 3)
    out = f"{nm:50s} |"; v = []
    for s in "DV":
        a, b = stat(G[top], s), stat(G[bot], s)
        if a and b: out += f"  {a[1]:7.1%} {a[2]:8.1%} {a[3]:7.2f}    {b[1]:7.1%} {b[2]:8.1%} {b[3]:7.2f} |"; v.append((a[1] - b[1], a[3] - b[3], a[2] - b[2]))
        else: out += " (too few)" + " " * 46 + "|"
    if len(v) == 2:
        win = v[0][0] > 0.01 and v[1][0] > 0.01; med = v[0][1] > 0.03 and v[1][1] > 0.03; safe = v[0][2] < -0.02 and v[1][2] < -0.02
        out += " " + (", ".join(k for k, f in [("more winners", win), ("better typical", med), ("fewer halved", safe)] if f) or "nothing consistent")
    print(out)
