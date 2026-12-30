"""What happened to every company-year bought on its 10-K date and held to today or until it
stopped trading (acquired, bankrupt, delisted). Decisions 2011 to Nov 2026.

Each case: decision date = day after the 10-K results were filed. Price paid = that day's
close. Outcome = dividend-reinvested return to the last trade on or before LAST_DAY, so an
acquisition is held to the deal close and a bankruptcy to its last trade. Annual return (CAGR)
makes different holding lengths comparable; "vs cohort" = CAGR minus the median CAGR of all
cases decided in the same calendar year (same market, same holding period).

Doors tested:
  D1  cheap on normal earnings: EV / average operating income of the last 3-5 fiscal years <= 7
  D2  good business in temporary trouble: operating margin >= 10% in all (or all but one) of the
      prior 3-4 years, latest year's operating income <= 60% of the prior average, and the stock
      at least 40% below its 3-year high
Financials (SIC 6000-6799) excluded. Market value >= $20M.
Inputs: data/earnings_panel.csv, data/entities.parquet, data/sharadar/*.parquet
Run from ~/quantin:  python research/first_pass/doors.py [--rebuild]
"""
import os
import sys

import duckdb

sys.path.insert(0, ".")
from quantin import topup

OUT = "data/doors.parquet"
PX = "data/_work/px_v2.parquet"
con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
S = "data/sharadar"
ALL = topup.union_sql("ticker, date, closeunadj, closeadj")      # Sharadar, plus free prices for days it doesn't cover
LAST_DAY = str(con.execute(f"SELECT max(date) FROM ({ALL})").fetchone()[0])[:10]
NORM = """regexp_replace(regexp_replace(upper(regexp_replace({x}, '/[A-Z0-9]+$', '')), '[^A-Z0-9 ]', '', 'g'),
          '( (INC|CORP|CORPORATION|CO|LTD|LIMITED|PLC|HOLDINGS|GROUP|SA|NV|LLC|LP))+$', '')"""
EXIT_ACTIONS = """((a.action LIKE 'acquisition%' AND a.action <> 'acquisitionof') OR a.action IN
  ('mergerto','spacmerger','bankruptcyliquidation','regulatorydelisting','voluntarydelisting','delisted'))"""


def build():
    con.execute(f"""CREATE TABLE tk AS SELECT ticker, name, category, firstpricedate, lastpricedate,
        TRY_CAST(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) AS cik
      FROM '{S}/tickers.parquet' WHERE "table" = 'SEP'
       AND category ILIKE '%Common Stock%' AND category NOT ILIKE '%Preferred%'""")
    con.execute("""CREATE TABLE cases AS
      SELECT p.*, e.sic, e.name AS co_name FROM read_csv('data/earnings_panel.csv', header=true) p
      LEFT JOIN 'data/entities.parquet' e USING (cik)
      WHERE p.decided >= DATE '2011-01-01' AND p.fy_end >= DATE '2010-06-30' AND NOT coalesce(e.sic BETWEEN 6000 AND 6799, false)""")
    con.execute(f"""CREATE TABLE sec AS
      WITH by_cik AS (
        SELECT c.cik, c.fy_end, t.ticker, 'cik' AS matched_by,
               (t.category ILIKE '%Secondary Class%') AS secondary, t.firstpricedate
        FROM cases c JOIN tk t ON t.cik = c.cik
         AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)),
      tkn AS (SELECT *, replace({NORM.format(x='name')}, ' ', '') AS k FROM tk),
      by_name AS (
        SELECT c.cik, c.fy_end, t.ticker, 'name' AS matched_by,
               (t.category ILIKE '%Secondary Class%') AS secondary, t.firstpricedate
        FROM cases c JOIN tkn t ON t.k = replace({NORM.format(x='c.co_name')}, ' ', '') AND length(t.k) >= 5
         AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)
        WHERE c.cik NOT IN (SELECT DISTINCT cik FROM tk WHERE cik IS NOT NULL))
      SELECT * FROM (SELECT * FROM by_cik UNION ALL SELECT * FROM by_name)
      QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY matched_by, secondary, firstpricedate, ticker) = 1""")
    # the price subset is rebuilt every time, so it always runs to the latest day
    os.makedirs("data/_work", exist_ok=True)
    con.execute(f"""COPY (SELECT ticker, date, closeunadj, closeadj FROM ({ALL})
      WHERE ticker IN (SELECT DISTINCT ticker FROM sec)) TO '{PX}.part' (FORMAT PARQUET)""")
    os.replace(PX + ".part", PX)
    con.execute(f"CREATE TABLE px AS SELECT * FROM '{PX}'")
    con.execute(f"""CREATE TABLE act AS SELECT ticker, date, action FROM '{S}/actions.parquet' a WHERE {EXIT_ACTIONS}""")
    con.execute("""CREATE TABLE mhi AS SELECT ticker, date_trunc('month', date) AS m, max(closeadj) AS hi
      FROM px GROUP BY 1, 2""")
    con.execute(f"""CREATE TABLE r AS
      WITH s AS (SELECT c.*, s.ticker FROM cases c JOIN sec s USING (cik, fy_end)),
      p0 AS (SELECT s.*, DATE '{LAST_DAY}' AS last_day, p.date AS d0, p.closeunadj AS price0, p.closeadj AS adj0
             FROM s ASOF LEFT JOIN px p ON p.ticker = s.ticker AND p.date <= s.decided),
      pl AS (SELECT p0.*, p.date AS d_last, p.closeadj AS adj_last
             FROM p0 ASOF LEFT JOIN px p ON p.ticker = p0.ticker AND p.date <= p0.last_day)
      SELECT pl.*, max(mhi.hi) OVER (PARTITION BY pl.cik, pl.fy_end) AS hi3y
      FROM pl LEFT JOIN mhi ON mhi.ticker = pl.ticker
       AND mhi.m BETWEEN date_trunc('month', pl.decided - INTERVAL 1095 DAY) AND date_trunc('month', pl.decided)
      WHERE d0 IS NOT NULL AND date_diff('day', d0, decided) <= 10
      QUALIFY row_number() OVER (PARTITION BY pl.cik, pl.fy_end) = 1""")
    con.execute(f"""CREATE TABLE d AS
      SELECT *, price0 * shares AS mcap, price0 * shares + coalesce(debt,0) - coalesce(cash,0) AS ev,
        adj0 / hi3y - 1 AS off_high,
        adj_last / adj0 - 1 AS ret,
        date_diff('day', d0, d_last) / 365.25 AS yrs,
        (date_diff('day', d_last, DATE '{LAST_DAY}') > 10) AS stopped
      FROM r WHERE shares IS NOT NULL AND (bs_shares IS NULL OR shares BETWEEN 0.5 * bs_shares AND 5 * bs_shares)
        AND price0 * shares < 2e13 AND price0 * shares >= 20e6""")
    con.execute(f"""CREATE TABLE z0 AS SELECT d.*,
        CASE WHEN yrs >= 1 THEN power(1 + ret, 1 / yrs) - 1 END AS cagr,
        CASE WHEN n_years >= 3 AND ebit_avg5 > 0 THEN ev / ebit_avg5 END AS ev_norm_ebit,
        (n_years >= 3 AND ebit_avg5 > 0 AND ev > 0 AND ev / ebit_avg5 <= 7) AS door1,
        (prior_years >= 3 AND good_margin_years >= prior_years - 1 AND ebit_avg_prior > 0
         AND ebit <= 0.6 * ebit_avg_prior AND off_high <= -0.4) AS door2,
        (sic IN (2834,2835,2836,8731,3841,8071)) AS bio,
        CASE WHEN d.stopped THEN (SELECT CASE WHEN a.action LIKE 'acquisition%' OR a.action IN ('mergerto','spacmerger')
                                              THEN 'acquired/merged'
                                              WHEN a.action = 'bankruptcyliquidation' THEN 'bankruptcy'
                                              ELSE 'delisted' END
             FROM act a WHERE a.ticker = d.ticker AND a.date > d.d0 AND {EXIT_ACTIONS}
             ORDER BY (a.action = 'delisted'), a.date LIMIT 1) END AS exit_why
      FROM d WHERE ret IS NOT NULL""")
    con.execute("""CREATE TABLE z AS SELECT z0.*,
        cagr - median(cagr) OVER (PARTITION BY year(decided)) AS vs_cohort FROM z0""")
    con.execute(f"COPY z TO '{OUT}' (FORMAT PARQUET)")


if "--rebuild" in sys.argv or not os.path.exists(OUT):
    msg = build()
    if msg:
        sys.exit(msg)
con.execute(f"CREATE OR REPLACE TABLE z AS SELECT * FROM '{OUT}'")

# Held at least a year (so an annual rate means something). Multi-bagger and lost-half columns
# use the whole holding period to date, so older cohorts have had longer to get there.
RET = """count(*) n, count(DISTINCT cik) cos, round(median(yrs), 1) med_years,
  median(cagr) med_cagr, median(vs_cohort) med_vs_cohort, avg((vs_cohort > 0)::INT)::DOUBLE beat_cohort,
  avg((ret >= 4)::INT)::DOUBLE five_x, avg((ret < -0.5)::INT)::DOUBLE lost_half,
  avg(coalesce(exit_why = 'acquired/merged', false)::INT)::DOUBLE acquired,
  avg(coalesce(exit_why = 'bankruptcy', false)::INT)::DOUBLE bankrupt"""
HELD = "yrs >= 1"


def show(title, sql):
    print(f"\n{title}")
    rows = con.execute(sql).fetchall()
    print("  " + " | ".join(d[0] for d in con.description))
    for row in rows:
        print("  " + " | ".join(f"{v:.1%}" if isinstance(v, float) and abs(v) < 50 else str(v) for v in row))


show("BY DECISION YEAR (all cases held 1+ year)", f"""
  SELECT year(decided) yr, {RET} FROM z WHERE {HELD} GROUP BY 1 ORDER BY 1""")
show("BY WHAT IT LOOKED LIKE: EV / NORMAL OPERATING INCOME", f"""
  SELECT CASE WHEN NOT (n_years >= 3 AND ebit_avg5 > 0) THEN
                (CASE WHEN bio THEN '0 no profit record: biotech/medtech' ELSE '0 no profit record: other' END)
              WHEN ev <= 0 THEN '1 EV <= 0' WHEN ev_norm_ebit <= 4 THEN '2 0-4' WHEN ev_norm_ebit <= 7 THEN '3 4-7'
              WHEN ev_norm_ebit <= 10 THEN '4 7-10' WHEN ev_norm_ebit <= 15 THEN '5 10-15'
              WHEN ev_norm_ebit <= 25 THEN '6 15-25' ELSE '7 25+' END bucket, {RET}
  FROM z WHERE {HELD} GROUP BY 1 ORDER BY 1""")
show("D1 CHEAP ON NORMAL EARNINGS", f"""
  SELECT CASE WHEN ebit_min5 > 0 THEN 'D1, profitable every year' ELSE 'D1, a loss year' END grp, {RET}
  FROM z WHERE {HELD} AND door1 GROUP BY 1 ORDER BY 1""")
show("D2 GOOD BUSINESS IN TEMPORARY TROUBLE", f"""
  SELECT CASE WHEN door2 THEN 'D2: slump + price -40%' WHEN ebit <= 0.6 * ebit_avg_prior THEN 'slump, price held up'
              ELSE 'good record, no slump' END grp, {RET}
  FROM z WHERE {HELD} AND prior_years >= 3 AND good_margin_years >= prior_years - 1 AND ebit_avg_prior > 0
  GROUP BY 1 ORDER BY 1""")
show("10x OR MORE TO DATE, profit record at the start (first such decision per company, largest first)", f"""
  SELECT co_name, ticker, decided, round(mcap / 1e9, 2) mcap_b, round(ev_norm_ebit, 1) ev_norm,
         round(off_high, 2) off_high, round(1 + ret, 1) multiple, round(yrs, 1) yrs, round(cagr, 2) cagr, exit_why
  FROM z WHERE ret >= 9 AND n_years >= 3 AND ebit_avg5 > 0
  QUALIFY row_number() OVER (PARTITION BY cik ORDER BY decided) = 1
  ORDER BY mcap DESC LIMIT 30""")
show("HOW MANY MULTI-BAGGERS TO DATE", """
  SELECT count(DISTINCT cik) FILTER (WHERE ret >= 4) cos_5x, count(DISTINCT cik) FILTER (WHERE ret >= 9) cos_10x,
         count(DISTINCT cik) FILTER (WHERE ret >= 9 AND n_years >= 3 AND ebit_avg5 > 0) cos_10x_with_profit_record
  FROM z""")
