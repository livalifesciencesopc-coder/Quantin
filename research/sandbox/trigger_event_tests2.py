"""Two more triggers on history: a change of chief executive (read from 55,038 officer-change filings) and insider open-market buying
(SEC insider data sets), in the 12 months before each scan. BIG = ended 3x ahead of the S&P; LOST = share price ended below half. Mac only."""
import tempfile, duckdb, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_events.pkl")
r = pd.read_csv("data/watch/history/officer_8k_results.csv"); r = r[~r.snippet.astype(str).str.startswith("ERR")].copy()
r["both"] = ((r.ceo_in == 1) & (r.ceo_out == 1)).astype(int); r["either"] = ((r.ceo_in == 1) | (r.ceo_out == 1)).astype(int); r["filed"] = pd.to_datetime(r.filed)
ins = pd.read_pickle("data/watch/history/insider_trades.pkl")
c = duckdb.connect(); c.register("r0", df[["rid", "cik", "d"]]); c.register("ceo", r[["cik", "filed", "both", "either"]]); c.register("ins", ins)
a = c.execute("""SELECT r0.rid, coalesce(sum(ceo.both), 0) ceo_both, coalesce(sum(ceo.either), 0) ceo_either FROM r0 LEFT JOIN ceo ON ceo.cik = r0.cik AND ceo.filed > r0.d - INTERVAL 365 DAY AND ceo.filed <= r0.d GROUP BY 1""").df()
b = c.execute("""SELECT r0.rid, coalesce(sum(ins.P), 0) buy, coalesce(sum(ins.S), 0) sell, count(DISTINCT CASE WHEN ins.P > 0 THEN ins.owner END) buyers, count(DISTINCT CASE WHEN ins.S > 0 THEN ins.owner END) sellers
   FROM r0 LEFT JOIN ins ON ins.cik = r0.cik AND ins.filed > r0.d - INTERVAL 365 DAY AND ins.filed <= r0.d GROUP BY 1""").df()
df = df.merge(a, on="rid", how="left").merge(b, on="rid", how="left")
beaten = df.price_vs_3y_high <= -.4; loss = df.ebit <= 0; nc = df.net_cash_pct_of_mcap > 0; grow = df.g1 >= .2
T = {
 "chief executive changed (one out, one in)": df.ceo_both >= 1, "any filing about the chief executive": df.ceo_either >= 1,
 "beaten down + chief executive changed": beaten & (df.ceo_both >= 1), "loss-making + chief executive changed": loss & (df.ceo_both >= 1),
 "beaten down + chief exec changed + restructuring": beaten & (df.ceo_both >= 1) & (df.restructurings >= 1),
 "sales shrinking + chief executive changed": (df.g1 < 0) & (df.ceo_both >= 1),
 "any insider open-market buying": df.buyers >= 1, "3+ insiders buying": df.buyers >= 3, "insiders bought $500k+": df.buy >= 5e5,
 "insiders bought more than they sold": (df.buy > df.sell) & (df.buy > 0),
 "no insider buying, 5+ insiders selling": (df.buyers == 0) & (df.sellers >= 5),
 "beaten down + 3+ insiders buying": beaten & (df.buyers >= 3), "beaten down + insiders bought $500k+": beaten & (df.buy >= 5e5),
 "beaten down, NO insider buying": beaten & (df.buyers == 0),
 "loss-making + 3+ insiders buying": loss & (df.buyers >= 3),
 "fast grower (20%+) + 3+ insiders buying": grow & (df.buyers >= 3),
 "beaten down + growing 20%+ + cash + insider buying": beaten & grow & nc & (df.buyers >= 1),
 "beaten down + growing 20%+ + cash, no insider buying": beaten & grow & nc & (df.buyers == 0),
 "good business + 3+ insiders buying": df.GOOD & (df.buyers >= 3),
}
base = {s: (df[df.set == s].win.mean(), df[df.set == s].dis.mean()) for s in "DV"}
print(f"base chance BIG {base['D'][0]:.1%} / {base['V'][0]:.1%}; LOST {base['D'][1]:.1%} / {base['V'][1]:.1%}")
print(f"{'in the 12 months before the scan':50s} | how common   | chance BIG (x base)          | chance LOST   | typical vs S&P")
for k, m in T.items():
    m = m.fillna(False); p = [[], [], [], []]; ok = True
    for s in "DV":
        y = df[m & (df.set == s)]; al = df[df.set == s]
        if len(y) < 60: ok = False; break
        p[0].append(f"{len(y)/len(al):5.1%}"); p[1].append(f"{y.win.mean():5.1%} ({y.win.mean()/base[s][0]:.1f}x)"); p[2].append(f"{y.dis.mean():5.1%}"); p[3].append(f"{y.rel5.median():.2f}")
    print(f"{k:50s} | " + (" | ".join(" / ".join(x) for x in p) if ok else "too few cases"))
df.to_pickle(f"{tempfile.gettempdir()}/wp_events2.pkl")
