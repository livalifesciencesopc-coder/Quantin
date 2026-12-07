"""Failed-trend test: what did the screen show for the leaders of trends that failed, at the height of the hype,
and for the leaders of trends that worked? Contains the future. Mac only."""
import csv, glob, duckdb, sys, datetime as dt
sys.path.insert(0, "research/sandbox"); from spx import spy_level
B = "data/sandbox/runs/r2"; dates = {int(r["q"]): r["date"] for r in csv.DictReader(open(f"{B}/nav.csv"))}
T = {"3D printing (peak 2013-14)": (["DDD","SSYS","XONE","VJET","ONVO"], ["2013-09-30","2014-03-31"]),
     "Shale / energy (2014)": (["CHK","WLL","CLR","SD","OAS","HAL"], ["2014-03-31","2014-09-30"]),
     "Cannabis (peak 2018-19)": (["CGC","TLRY","ACB","CRON","APHA","GWPH","IIPR"], ["2018-09-30","2019-03-31"]),
     "SPAC electric vehicles (2020-21)": (["NKLA","FSR","LCID","RIDE","QS","WKHS","HYLN","CHPT","PLUG"], ["2020-09-30","2021-03-31"]),
     "Metaverse / pandemic tech (2021)": (["RBLX","U","META","MTTR","ZM","PTON","SNAP"], ["2021-09-30","2022-03-31"]),
     "WORKED: AI compute (2016-18)": (["NVDA","LRCX","KLAC","AMAT","ANET","MU"], ["2016-09-30","2018-03-31"]),
     "WORKED: power/data-centre build (2021-23)": (["FIX","EME","PWR","IESC","POWL","VRT"], ["2021-09-30","2023-03-31"]),
     "WORKED: obesity drugs (2021)": (["LLY"], ["2021-03-31","2021-09-30"])}
con = duckdb.connect(); allt = sorted({t for v in T.values() for t in v[0]})
con.execute("CREATE TABLE px AS SELECT ticker,date,closeadj c FROM 'data/_work/px_v2.parquet' WHERE ticker IN (" + ",".join(f"'{t}'" for t in allt) + ") AND closeadj>0")
def fwd(t, d):
    a = con.execute(f"SELECT arg_max(c,date) FROM px WHERE ticker=? AND date<=DATE '{d}' AND date>DATE '{d}'-INTERVAL 10 DAY", [t]).fetchone()[0]
    d3 = min(str(dt.date.fromisoformat(d) + dt.timedelta(days=1095)), "2026-11-16")
    b, e = con.execute(f"SELECT arg_max(c,date), max(date) FROM px WHERE ticker=? AND date<=DATE '{d3}'", [t]).fetchone()
    return (b / a, (b / a) / (spy_level(str(e)) / spy_level(d))) if a and b else (None, None)
F = ["v1_survival","v2_no_hot_without_profit","v3_not_into_slide","v4_no_debt_cyclical_slide"]
for name, (ticks, ds) in T.items():
    print(f"\n== {name} ==")
    for d in ds:
        q = [k for k, v in dates.items() if v == d][0]
        key = {r["ticker"]: r["id"] for r in csv.DictReader(open(f"data/sandbox/{d}/key.csv"))}
        scan = {}
        for p in glob.glob(f"{B}/q{q:02d}/agent/part_*_page_*.csv"):
            for r in csv.DictReader(open(p)): scan[r["id"]] = r
        for t in ticks:
            r = scan.get(key.get(t))
            if not r: print(f"  {d} {t:5s} not in universe"); continue
            m, rel = fwd(t, d)
            fails = ",".join(f[:2].upper() for f in F if r[f] != "true") or "none"
            print(f"  {d} {t:5s} margin {r['op_margin']:>6} growth {r['sales_growth_1y']:>5} yrs10%+ {r['years_margin_10pct_plus']} profit-record {r['p_profit_record']:5s} EV/norm {r['ev_to_normal_op_income']:>5} failed {fails:9s} -> next 3y {m if m is None else round(m,2)}x, vs S&P {rel if rel is None else round(rel,2)}")
