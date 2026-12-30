"""Three-routes research, step 1: daily price and dollar-volume matrices for every US domestic common stock,
31 Dec 1997 to 29 Dec 2023. 2024-26 is not read. Mac only; files go to ~/q7/m (outside the repo).
  python3 research/sandbox/r3_matrix.py init | fill <year_from> <year_to> | exits
"""
import sys, os, json, numpy as np, duckdb, pandas as pd
OUT = os.path.expanduser("~/q7/m"); os.makedirs(OUT, exist_ok=True)
END = os.environ.get("R3_END", "2023-12-29"); TAG = "" if END == "2023-12-29" else "_" + END
START = "1997-12-31"
def con():
    c = duckdb.connect(); c.execute("SET memory_limit='1800MB'; SET threads=4"); c.execute(f"SET temp_directory='{OUT}/tmp'"); return c
if sys.argv[1] == "init":
    c = con()
    tk = c.execute("""SELECT ticker, any_value(name) AS name, any_value(category) AS category, any_value(try_cast(regexp_extract(secfilings,'CIK=0*([0-9]+)',1) AS BIGINT)) AS cik,
        any_value(try_cast(siccode AS INTEGER)) AS sic, any_value(sector) AS sector, any_value(industry) AS industry, any_value(location) AS loc,
        min(firstpricedate) AS f, max(lastpricedate) AS l
      FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP' AND category IN ('Domestic Common Stock','Domestic Common Stock Primary Class')
        AND firstpricedate <= DATE '%s' GROUP BY ticker ORDER BY ticker""" % END).df()
    days = c.execute(f"SELECT DISTINCT date FROM 'data/sharadar/stocks.parquet' WHERE ticker IN ('IBM','KO','GE','XOM') AND date >= DATE '{START}' AND date <= DATE '{END}' ORDER BY 1").df().date
    tk.to_pickle(f"{OUT}/tk{TAG}.pkl"); np.save(f"{OUT}/days{TAG}.npy", pd.to_datetime(days).values.astype("datetime64[D]"))
    shape = (len(days), len(tk))
    for k in ("adj", "dv", "raw"): np.memmap(f"{OUT}/{k}{TAG}.f32", dtype="float32", mode="w+", shape=shape)[:] = np.nan
    json.dump(shape, open(f"{OUT}/shape{TAG}.json", "w")); print("days x stocks", shape)
elif sys.argv[1] == "fill":
    a, b = int(sys.argv[2]), int(sys.argv[3]); shape = tuple(json.load(open(f"{OUT}/shape{TAG}.json")))
    tk = pd.read_pickle(f"{OUT}/tk{TAG}.pkl"); days = np.load(f"{OUT}/days{TAG}.npy")
    M = {k: np.memmap(f"{OUT}/{k}{TAG}.f32", dtype="float32", mode="r+", shape=shape) for k in ("adj", "dv", "raw")}
    c = con(); T = pd.DataFrame({"ticker": tk.ticker, "j": np.arange(len(tk), dtype="int32")}); Dd = pd.DataFrame({"date": pd.to_datetime(days), "i": np.arange(len(days), dtype="int32")})
    c.register("T0", T); c.register("D0", Dd); c.execute("CREATE TABLE T AS SELECT * FROM T0; CREATE TABLE D AS SELECT date::DATE date, i FROM D0")
    for y in range(a, b + 1):
        r = c.execute(f"""SELECT D.i, T.j, s.closeadj::FLOAT a, (s.close*s.volume)::FLOAT v, s.closeunadj::FLOAT u FROM 'data/sharadar/stocks.parquet' s
          JOIN T USING (ticker) JOIN D USING (date) WHERE s.date >= DATE '{y}-01-01' AND s.date <= DATE '{y}-12-31' AND s.date <= DATE '{END}' AND s.closeadj > 0""").fetchnumpy()
        i, j = np.asarray(r["i"]), np.asarray(r["j"])
        M["adj"][i, j] = np.ma.filled(r["a"], np.nan); M["dv"][i, j] = np.ma.filled(r["v"], np.nan); M["raw"][i, j] = np.ma.filled(r["u"], np.nan)
        print(y, len(i), flush=True)
    for m in M.values(): m.flush()
elif sys.argv[1] == "exits":
    c = con(); tk = pd.read_pickle(f"{OUT}/tk{TAG}.pkl")
    a = c.execute(f"SELECT ticker, date, action, value, contraticker FROM 'data/sharadar/actions.parquet' WHERE date <= DATE '{END}'").df(); a["date"] = pd.to_datetime(a.date)
    a[a.action == "split"][["ticker", "date", "value"]].to_pickle(f"{OUT}/splits{TAG}.pkl")
    a[a.action == "spunofffrom"].to_pickle(f"{OUT}/spun{TAG}.pkl")
    kind = np.zeros(len(tk), dtype="int8"); l = pd.to_datetime(tk.l).values; IX = {t: j for j, t in enumerate(tk.ticker)}
    for code, acts in ((1, ["bankruptcyliquidation"]), (2, ["regulatorydelisting"])):
        for t, d in a[a.action.isin(acts)][["ticker", "date"]].values:
            j = IX.get(t)
            if j is not None and abs((pd.Timestamp(l[j]) - d).days) <= 60 and kind[j] == 0: kind[j] = code
    np.save(f"{OUT}/exit{TAG}.npy", kind)
    dead = pd.to_datetime(tk.l) < pd.Timestamp(END) - pd.Timedelta(days=15)
    print("stopped trading before the end:", int(dead.sum()), "| bankruptcy/liquidation:", int(((kind == 1) & dead).sum()), "| exchange delisting:", int(((kind == 2) & dead).sum()))
