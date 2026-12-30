"""v7 data checks: (1) ticker collisions, (2) large companies with no share count, (3) split-aware market value vs the
'hygiene' value used by core v6, and what v6 would have returned with the split-aware value. Training years only."""
import sys; sys.path.insert(0, "research/sandbox")
from v7_lib import *
import duckdb
con = duckdb.connect()
sp = con.execute("SELECT ticker, date, value FROM 'data/sharadar/actions.parquet' WHERE action='split' AND value>0").df(); sp["date"] = pd.to_datetime(sp.date)
pan = con.execute("SELECT cik, fy_end::DATE fy_end, decided::DATE decided, ebit, shares FROM read_csv_auto('data/earnings_panel.csv') QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1").df()
fix = np.full((n, N), np.nan); coll = []; noshare = {}
for i, D in enumerate(DATES):
    k = pd.read_csv(f"data/sandbox_v4/{D}/key.csv"); k["decided"] = pd.to_datetime(k.decided)
    dup = k[k.duplicated("ticker", keep=False) & (k.mcap > 2e10)]
    for t, g in dup.groupby("ticker"): coll.append((D, t, " / ".join(g.co_name.str[:22])))
    k = k[k.ticker != "GOOG"].drop_duplicates("ticker").drop_duplicates("cik")
    s = sp.merge(k[["ticker", "decided"]], on="ticker"); s = s[(s.date > s.decided) & (s.date <= pd.Timestamp(D))]
    f = s.groupby("ticker").value.prod()
    k["fixed"] = k.mcap * k.ticker.map(f).fillna(1.0)
    fix[i] = k.set_index("ticker").fixed.reindex(TK).values
    p = pan[pd.to_datetime(pan.decided) <= pd.Timestamp(D)].sort_values("fy_end").groupby("cik").tail(1)
    for c, e in p[(p.ebit > 3e9) & p.shares.isna() & (pd.to_datetime(p.fy_end) > pd.Timestamp(D) - pd.Timedelta(days=500))][["cik", "ebit"]].values: noshare.setdefault(int(c), []).append(D[:4])
print("1. Ticker shared by two companies, market value over $20bn:", len(coll)); 
for t in sorted({(t, nm) for _, t, nm in coll}): print("   ", t)
print("2. Operating profit over $3bn but no share count (never enter the screen):", len(noshare), "companies")
nm = con.execute("SELECT try_cast(regexp_extract(secfilings,'CIK=(\\d+)',1) AS BIGINT) cik, any_value(ticker) t FROM 'data/sharadar/tickers.parquet' WHERE \"table\"='SEP' GROUP BY 1").df().set_index("cik").t
print("   ", ", ".join(f"{nm.get(c, c)} ({min(v)}-{max(v)})" for c, v in sorted(noshare.items(), key=lambda kv: -len(kv[1]))[:40]))
with np.errstate(invalid="ignore", divide="ignore"):
    r = fix / A["cap"]; differ = ((r > 1.5) | (r < 1 / 1.5)) & (A["capr"] <= 150)
print("3. Split-aware value differs from v6's cleaned value by over 1.5x, 150 largest:", int(differ.sum()))
for i, j in zip(*np.nonzero(differ)): print(f"    {DATES[i]} {TK[j]:6s} split-aware {fix[i,j]/1e9:7.0f}  v6 cleaned {A['cap'][i,j]/1e9:7.0f}  raw {A['mcap'][i,j]/1e9:7.0f}")
import v7_lib as L
capw0 = L.CAPW.copy(); 
print(HEAD); print(line(v6(), False))
L.CAPW = np.nan_to_num(np.where(np.isnan(fix), capw0, fix))
rk = pd.DataFrame(np.where(B["nonfin"] & B["present"], L.CAPW, np.nan)).rank(axis=1, ascending=False).values
with np.errstate(invalid="ignore"): U = rk <= 100
print(line(score(weights(members(inU=U)), "v6 with split-aware market values"), False))
pickle.dump(fix, open(os.path.expanduser("~/q7/capfix.pkl"), "wb"))
