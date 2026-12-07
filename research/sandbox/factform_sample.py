"""Sample for the history test of the document fact form. Mac only: key.csv holds outcomes (the future).
Pool = companies a research desk would see: v3 lane or durable growers (ROC 15%+ x4 yrs, growth 5%+), profitable, non-biotech.
One row per company per period (its first qualifying scan). Cases = ended 2x ahead of S&P after 5 yrs; controls = 2 random others per case, same period.
Writes key.csv (with outcomes, never leaves the Mac) and todo.csv (fid, cik, accession, filed: no outcome, no scan date)."""
import tempfile, hashlib, duckdb, pandas as pd, numpy as np
df = pd.read_pickle(f"{tempfile.gettempdir()}/wp_moat.pkl")
prof = df.ebit > 0; bio = df.industry.fillna("").str.contains("Biotech")
dur = (df.roic >= .15) & (df.r1 >= .15) & (df.r2 >= .15) & (df.r3 >= .15)
lane = (df.g1 >= .10) & (df.g1p >= .10) & (df.roic >= .15)
pool = df[prof & ~bio & (lane | (dur & (df.g1 >= .05))) & df.rel5.notna()].copy()
pool["pool"] = np.where(dur[pool.index] & lane[pool.index], "both", np.where(dur[pool.index], "durable", "lane"))
pool = pool.sort_values("q").drop_duplicates(["cik", "set"])
rng = np.random.default_rng(20261123)
rows = []
for s in "DV":
    p = pool[pool.set == s]; cases = p[p.win2 == 1]; others = p[p.win2 != 1]
    ctrl = others.sample(n=min(len(others), 2 * len(cases)), random_state=int(rng.integers(1e9)))
    print(s, "pool", len(p), "cases", len(cases), "controls", len(ctrl))
    rows += [cases.assign(case=1), ctrl.assign(case=0)]
smp = pd.concat(rows)
con = duckdb.connect(); con.register("s", smp[["rid", "cik", "d"]])
f = con.execute("""SELECT s.rid, f.accession, f.filed, f.form FROM s JOIN 'data/filings.parquet' f ON f.cik = s.cik
   WHERE f.form IN ('10-K','10-K405','10-KT') AND coalesce(f.knowable, f.filed) <= CAST(s.d AS DATE) AND f.filed >= CAST(s.d AS DATE) - INTERVAL 15 MONTH
   QUALIFY row_number() OVER (PARTITION BY s.rid ORDER BY f.filed DESC) = 1""").df()
smp = smp.merge(f, on="rid", how="left")
print("with a 10-K found:", smp.accession.notna().sum(), "of", len(smp))
smp = smp[smp.accession.notna()].copy()
smp["fid"] = ["F" + hashlib.sha1(f"ff{r}".encode()).hexdigest()[:7] for r in smp.rid]
smp = smp.sample(frac=1, random_state=7)
smp[["fid", "rid", "cik", "ticker", "name", "set", "q", "d", "pool", "size", "industry", "case", "rel5", "accession", "filed", "form"]].to_csv("data/sandbox/factform/key.csv", index=False)
smp[["fid", "cik", "accession", "filed"]].to_csv("data/sandbox/factform/todo.csv", index=False)
print(smp.groupby(["set", "case"]).size().to_string()); print(smp.groupby(["set", "pool"]).case.agg(["size", "mean"]).to_string())
