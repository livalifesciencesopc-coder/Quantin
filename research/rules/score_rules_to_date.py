"""Score rulebook v1's checks with returns held to today (or to the last trade if the stock
stopped trading), for every decision from 2011 to Nov 2026.

Same checks as score_rules.py (imported). Because holding periods differ by decision year,
each case is compared with its own year: vs_cohort = annual return minus the median annual
return of all cases decided in the same calendar year. Disaster = lost half or more by today.
Cases held under a year have no annual return (too short to annualise) but count for
'lost half'. Big win = tripled, or 20%+ a year held at least a year.
RC (cheap with debt: P/E under 8 and net debt above normal operating income) is scored too,
to show why it was dropped.
Run from ~/quantin:  python research/rules/score_rules_to_date.py
Output: data/rules_scored_to_date.parquet and printed tables.
"""
import os
import tempfile

import duckdb

con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(), 'quantin_duckdb')}'")

CYCLICAL = """(t.sector IN ('Energy', 'Basic Materials')
   OR regexp_matches(lower(coalesce(t.sicindustry, '')),
        'water transportation|deep sea|air transportation|operative builders|steel|mining|coal'))"""
con.execute(f"""CREATE TABLE u0 AS
  SELECT d.*, {CYCLICAL} AS cyclical, d.decided - INTERVAL 365 DAY AS t_back
  FROM 'data/doors.parquet' d
  LEFT JOIN 'data/sharadar/tickers.parquet' t ON t.ticker = d.ticker AND t."table" = 'SEP'
  WHERE d.mcap >= 100e6 AND d.adj0 > 0""")
con.execute("""CREATE TABLE px AS SELECT ticker, date, closeadj FROM 'data/_work/px_v2.parquet'
  WHERE ticker IN (SELECT DISTINCT ticker FROM u0) AND date >= DATE '2009-12-01'""")
con.execute("""CREATE TABLE u AS
  SELECT u.*, u.adj0 / NULLIF(b.closeadj, 0) - 1 AS chg_1y,
    CASE WHEN year(u.decided) <= 2016 THEN 'a 2011-16' WHEN year(u.decided) <= 2021 THEN 'b 2017-21'
         ELSE 'c 2022-26' END AS era
  FROM u0 u ASOF LEFT JOIN px b ON b.ticker = u.ticker AND u.t_back >= b.date
  WHERE b.closeadj IS NOT NULL""")
con.execute("""CREATE TABLE r AS
  SELECT *,
    CASE WHEN debt IS NULL AND cash IS NULL THEN NULL
         WHEN nd <= 0 AND (coalesce(ocf, 0) >= 0 OR -nd >= 3 * (-ocf)) THEN TRUE
         WHEN ebit_avg5 > 0 AND nd <= 3 * ebit_avg5 THEN TRUE
         ELSE FALSE END AS v1_survival,
    NOT (coalesce(ebit_avg5, 0) <= 0 AND (chg_1y >= 0.5 OR off_high >= -0.10)) AS v2_no_hot_without_profit,
    NOT (off_high <= -0.40 AND ebit_avg_prior > 0 AND ebit / ebit_avg_prior < 0.7) AS v3_not_into_slide,
    NOT (cyclical AND (nd > 2 * ebit_avg5 OR (coalesce(ebit_avg5, 0) <= 0 AND nd > 0))
         AND (ebit / NULLIF(ebit_avg_prior, 0) < 0.8 AND ebit_avg_prior > 0 OR chg_1y < -0.25)) AS v4_no_debt_cyclical_slide,
    (n_years >= 3 AND ebit_min5 > 0) AS p_profit_record,
    NOT (ni > 0 AND mcap / ni < 8 AND nd > ebit_avg5 AND ebit_avg5 > 0) AS rc_no_cheap_with_debt,
    (ret >= 2 OR (cagr >= 0.2 AND yrs >= 1)) AS big_win
  FROM (SELECT *, coalesce(debt, 0) - coalesce(cash, 0) AS nd FROM u)""")
con.execute("""CREATE OR REPLACE TABLE r AS SELECT *,
  (v1_survival AND v2_no_hot_without_profit AND v3_not_into_slide AND v4_no_debt_cyclical_slide) AS core,
  cagr - median(cagr) OVER (PARTITION BY year(decided)) AS vs_year
  FROM r""")
con.execute("COPY r TO 'data/rules_scored_to_date.parquet' (FORMAT PARQUET)")

print("WHOLE MARKET, HELD TO TODAY: pass vs fail")
print("  check | era | n pass | n fail | lost half pass | lost half fail | median vs-year pass | median vs-year fail | median annual pass | median annual fail | big win pass | big win fail")
for c in ["v1_survival", "v2_no_hot_without_profit", "v3_not_into_slide", "v4_no_debt_cyclical_slide",
          "p_profit_record", "core", "rc_no_cheap_with_debt"]:
    for row in con.execute(f"""SELECT era,
        count(*) FILTER (WHERE {c}), count(*) FILTER (WHERE NOT {c}),
        round(avg((ret <= -0.5)::INT) FILTER (WHERE {c}), 3), round(avg((ret <= -0.5)::INT) FILTER (WHERE NOT {c}), 3),
        round(median(vs_year) FILTER (WHERE {c}), 3), round(median(vs_year) FILTER (WHERE NOT {c}), 3),
        round(median(cagr) FILTER (WHERE {c}), 3), round(median(cagr) FILTER (WHERE NOT {c}), 3),
        round(avg(big_win::INT) FILTER (WHERE {c}), 3), round(avg(big_win::INT) FILTER (WHERE NOT {c}), 3)
      FROM r WHERE {c} IS NOT NULL GROUP BY ROLLUP (era) ORDER BY era NULLS LAST""").fetchall():
        print(f"  {c} | " + " | ".join(str(v) for v in row))
print("  base (era, n, lost half, median annual, big win, median years):", con.execute("""SELECT era, count(*),
    round(avg((ret <= -0.5)::INT), 3), round(median(cagr), 3), round(avg(big_win::INT), 3),
    round(median(yrs), 1) FROM r GROUP BY ROLLUP (era) ORDER BY 1 NULLS LAST""").fetchall())
