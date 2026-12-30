"""Sanity check of the cheap small-company lists (S2, S3): who made and lost the money, and are the holdings real?"""
import sys; sys.path.insert(0, "research/sandbox")
from r3_lib import *
U = base_universe()
with np.errstate(all="ignore"):
    debt = NETDEBT <= 2 * F["ebit0"]; prof = (YRS >= 3) & np.where(np.isnan(EB), True, EB > 0).all(0) & (F["ebit0"] > 0); ok = (F["ebit0"] > 0) & (F["ni0"] > 0) & (F["ocf0"] > 0)
    e = U & ok; sc = (pct(EY, e) + pct(F["roc0"], e) + pct(F["mom12"], e)) / 3
    sets = {"S2": top(EY3, U & prof & debt), "S3": top(sc, e)}
for lab, W in sets.items():
    r = report(lab, W); c = pd.Series({TK[j]: x for j, x in r["contrib"].items()}).sort_values(); print(line(r)); print("  worst:", {k: round(v, 2) for k, v in c.head(8).items()}); print("  best: ", {k: round(v, 2) for k, v in c.tail(8)[::-1].items()})
    sect = pd.Series(tk.sector.fillna("?").values); yr = {}
    for i in (0, 5, 8, 12, 16, 20, 23): yr[CHECKS[i]] = pd.Series(sect.values[list(W[i])]).value_counts().head(4).to_dict()
    for k, v in yr.items(): print("  ", k, v)
    # year by year against the S&P
    s = r["s"]; y = s.resample("YE").last().pct_change().dropna(); q = SPY[s.index[0]:].resample("YE").last().pct_change().dropna(); print("  by year:", {k.year: f"{a:.0%} ({b:.0%})" for k, a, b in zip(y.index, y, q)})
    print("  China-based share of picks:", round(np.mean([S["china"][list(w)].mean() for w in W]), 2), "| earnings yield median", round(np.nanmedian([np.nanmedian(EY[i, list(w)]) for i, w in enumerate(W)]), 2))
i = 8
for lab, W in sets.items():
    j = list(W[i])[:12]; print(lab, CHECKS[i]); print(pd.DataFrame({"t": TK[j], "name": tk.name.values[j] if "name" in tk else "", "px": F["px"][i, j].round(2), "mcap_m": (F["mcap"][i, j] / 1e6).round(0), "ebit_m": (F["ebit0"][i, j] / 1e6).round(1), "netdebt_m": (NETDEBT[i, j] / 1e6).round(0), "roc": F["roc0"][i, j].round(2), "mom12": F["mom12"][i, j].round(2)}).to_string())
