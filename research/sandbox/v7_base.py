"""v7 research base. Builds the arrays the experiments share, for the TRAINING+VALIDATION years only
(31 Mar 2012 to 29 Dec 2023). 2024-26 is never read here. Mac only; cache in ~/q7 (outside the repo).
  python3 research/sandbox/v7_base.py core|extra|daily
"""
import pickle, sys, os, numpy as np, pandas as pd, duckdb
sys.path.insert(0, ".")
from quantin import core
END = os.environ.get("V7_END", "2023-12-29")
CACHE = os.path.expanduser(f"~/q7/base_{END}.pkl")

def load(): return pickle.load(open(CACHE, "rb"))
def save(z): pickle.dump(z, open(CACHE, "wb"))

def step_core():
    ar = core.build(END)
    save(dict(TK=ar.TK, DATES=ar.DATES, END=END, A=ar.A, B=ar.B, names=ar.names))
    print("core", ar.A["ret"].shape)

def step_extra():
    z = load(); TK, DATES = z["TK"], z["DATES"]; n, N = len(DATES), len(TK); A = z["A"]
    con = duckdb.connect()
    con.execute("""CREATE TABLE pan AS SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, ni, ocf, rev, shares, equity, debt, cash
      FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""")
    for k in ("m0", "m1", "m2", "m3", "m4", "rev0", "rev3", "sh0", "sh3", "ey", "cfy", "evn", "pb", "pc1", "ocf_ni3"):
        A[k] = np.full((n, N), np.nan)
    for i, D in enumerate(DATES):
        key = pd.read_csv(f"data/sandbox_v4/{D}/key.csv"); scr = pd.read_csv(f"data/sandbox_v4/{D}/screen.csv")
        k = key.merge(scr, on="id").drop_duplicates("ticker").set_index("ticker").reindex(TK)
        for a, c in (("ey", "earnings_yield"), ("cfy", "cash_flow_yield"), ("evn", "ev_to_normal_op_income"), ("pb", "price_to_book"), ("pc1", "price_change_1y")):
            A[a][i] = pd.to_numeric(k[c], errors="coerce").values
        p = con.execute(f"""SELECT cik, fy_end, ebit/nullif(rev,0) m, rev, shares, row_number() OVER (PARTITION BY cik ORDER BY fy_end DESC) rn
            FROM pan WHERE decided <= DATE '{D}'""").df()
        p = p[p.rn <= 5]
        piv = lambda col: p.pivot(index="cik", columns="rn", values=col)
        m, rv, sh, fy = piv("m"), piv("rev"), piv("shares"), piv("fy_end")
        ok = lambda j: ((pd.to_datetime(fy[1]) - pd.to_datetime(fy[j])).dt.days.between(365 * (j - 1) - 70, 365 * (j - 1) + 70)) if j in fy else False
        cik = k.cik
        for j in range(1, 6):
            if j in m: A[f"m{j-1}"][i] = cik.map(m[j].where(ok(j)) if j > 1 else m[j]).values
        A["rev0"][i] = cik.map(rv[1]).values; A["sh0"][i] = cik.map(sh[1]).values
        if 4 in rv: A["rev3"][i] = cik.map(rv[4].where(ok(4))).values; A["sh3"][i] = cik.map(sh[4].where(ok(4))).values
    with np.errstate(invalid="ignore", divide="ignore"):
        A["ocf_ni3"] = np.where(A["n3"] > 0, A["o3"] / A["n3"], np.nan)
        A["sg3"] = (A["rev0"] / A["rev3"]) ** (1 / 3) - 1
        A["dil3"] = A["sh0"] / A["sh3"] - 1
        M = np.stack([A[f"m{j}"] for j in range(5)]); A["mstd"] = np.nanstd(M, 0); A["mstd"][np.isnan(M).any(0)] = np.nan
    save(z); print("extra ok")

def step_daily():
    z = load(); TK, DATES, A = z["TK"], z["DATES"], z["A"]
    with np.errstate(invalid="ignore"):
        use = sorted({TK[j] for j in np.flatnonzero((A["capr"] <= 600).any(0))})
    tl = "','".join(use)
    px = duckdb.connect().execute(f"""SELECT ticker, date, closeadj FROM 'data/sharadar/stocks.parquet'
      WHERE date >= DATE '2012-03-20' AND date <= DATE '{END}' AND closeadj > 0 AND ticker IN ('{tl}')""").df()
    P = px.pivot(index="date", columns="ticker", values="closeadj"); P.index = pd.to_datetime(P.index); P = P.sort_index().ffill()
    import csv
    rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
    spy = pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).sort_index().reindex(P.index).ffill()
    z["P"] = P.astype("float32"); z["spy"] = spy; save(z); print("daily", P.shape)

if __name__ == "__main__":
    {"core": step_core, "extra": step_extra, "daily": step_daily}[sys.argv[1]]()
