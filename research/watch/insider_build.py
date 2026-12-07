"""Build one table of insider open-market purchases and sales per company per filing date from the SEC's quarterly data sets. Mac only."""
import zipfile, glob, pandas as pd, numpy as np, sys
out = []
for zp in sorted(glob.glob("data/watch/history/insider/*.zip")):
    z = zipfile.ZipFile(zp)
    s = pd.read_csv(z.open("SUBMISSION.tsv"), sep="\t", dtype=str, usecols=["ACCESSION_NUMBER", "FILING_DATE", "ISSUERCIK", "DOCUMENT_TYPE"])
    t = pd.read_csv(z.open("NONDERIV_TRANS.tsv"), sep="\t", dtype=str, usecols=["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE"])
    o = pd.read_csv(z.open("REPORTINGOWNER.tsv"), sep="\t", dtype=str, usecols=["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"])
    t = t[t.TRANS_CODE.isin(["P", "S"])].copy(); t["v"] = pd.to_numeric(t.TRANS_SHARES, errors="coerce") * pd.to_numeric(t.TRANS_PRICEPERSHARE, errors="coerce")
    t = t[t.v.notna() & (t.v > 0)]
    o["insider"] = o.RPTOWNER_RELATIONSHIP.fillna("").str.contains("Officer|Director", case=False); o = o.groupby("ACCESSION_NUMBER").agg(owner=("RPTOWNERCIK", "first"), insider=("insider", "max")).reset_index()
    g = t.groupby(["ACCESSION_NUMBER", "TRANS_CODE"]).v.sum().unstack(fill_value=0).reset_index()
    for c in ("P", "S"):
        if c not in g: g[c] = 0.0
    g = g.merge(s[s.DOCUMENT_TYPE.isin(["4", "4/A"])], on="ACCESSION_NUMBER").merge(o, on="ACCESSION_NUMBER", how="left")
    g["filed"] = pd.to_datetime(g.FILING_DATE, errors="coerce", format="mixed", dayfirst=True); g["cik"] = pd.to_numeric(g.ISSUERCIK, errors="coerce")
    out.append(g[g.insider.fillna(False) & g.filed.notna() & g.cik.notna()][["cik", "filed", "owner", "P", "S"]]); print(zp[-19:], len(out[-1]), flush=True)
a = pd.concat(out); a["cik"] = a.cik.astype("int64"); a.to_pickle("data/watch/history/insider_trades.pkl")
print("rows", len(a), "| with purchases", int((a.P > 0).sum()), "| span", a.filed.min().date(), a.filed.max().date(), "| purchases $bn", round(a.P.sum() / 1e9, 1), "| sales $bn", round(a.S.sum() / 1e9, 1))
