"""Re-decide which history cases were cheap using real market value, then score them.

Market value = traded price (Sharadar closeunadj) on the decision date x common shares
outstanding as last reported on or before that date (dei cover page, else balance sheet).
Decision date = day after the balance sheet was filed.

Inputs (all in data/): study_cases.csv, case_shares.csv, entities.parquet, sharadar/*.parquet
Output: data/study_real.parquet and a printed summary.
Run from ~/quantin:  python research/first_pass/real_cheap.py
"""
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
S = "data/sharadar"
con.execute(f"""CREATE TABLE tk AS SELECT ticker, name, category, firstpricedate, lastpricedate,
    TRY_CAST(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) AS cik
  FROM '{S}/tickers.parquet' WHERE "table" = 'SEP'
   AND category ILIKE '%Common Stock%' AND category NOT ILIKE '%Preferred%'""")
con.execute("""CREATE TABLE cases AS
  SELECT c.*, CAST(c.bs_filed AS DATE) + 1 AS decided,
         DATE '2026-11-16' AS horizon,
         s.shares, s.shares_date, s.shares_tag
  FROM read_csv('data/study_cases.csv', header=true) c
  LEFT JOIN read_csv('data/case_shares.csv', header=true) s USING (cik, fend)""")

# Name key for the fallback match (companies that re-registered under a new CIK keep the ticker
# but Sharadar lists the new CIK). Strips punctuation, spaces and legal suffixes.
NORM = """regexp_replace(regexp_replace(upper(regexp_replace({x}, '/[A-Z0-9]+$', '')),
          '[^A-Z0-9 ]', '', 'g'),
          '( (INC|CORP|CORPORATION|CO|LTD|LIMITED|PLC|HOLDINGS|GROUP|SA|NV|LLC|LP))+$', '')"""
con.execute(f"""CREATE TABLE sec AS
  WITH by_cik AS (
    SELECT c.cik, c.fend, t.ticker, 'cik' AS matched_by,
           (t.category ILIKE '%Secondary Class%') AS secondary, t.firstpricedate
    FROM cases c JOIN tk t ON t.cik = c.cik
     AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)),
  names AS (SELECT cik, replace({NORM.format(x='name')}, ' ', '') AS k FROM 'data/entities.parquet'),
  tkn AS (SELECT *, replace({NORM.format(x='name')}, ' ', '') AS k FROM tk),
  by_name AS (
    SELECT c.cik, c.fend, t.ticker, 'name' AS matched_by,
           (t.category ILIKE '%Secondary Class%') AS secondary, t.firstpricedate
    FROM cases c JOIN names n ON n.cik = c.cik JOIN tkn t ON t.k = n.k AND length(n.k) >= 5
     AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)
    WHERE c.cik NOT IN (SELECT DISTINCT cik FROM tk WHERE cik IS NOT NULL))
  SELECT * FROM (SELECT * FROM by_cik UNION ALL SELECT * FROM by_name)
  QUALIFY row_number() OVER (PARTITION BY cik, fend ORDER BY matched_by, secondary, firstpricedate, ticker) = 1""")

con.execute(f"""CREATE TABLE px AS
  SELECT ticker, date, closeunadj, closeadj FROM '{S}/stocks.parquet'
  WHERE ticker IN (SELECT DISTINCT ticker FROM sec)""")
con.execute("""CREATE TABLE r AS
  WITH s AS (SELECT c.*, s.ticker, s.matched_by FROM cases c LEFT JOIN sec s USING (cik, fend)),
  p0 AS (SELECT s.*, p.date AS d0, p.closeunadj AS price0, p.closeadj AS adj0
         FROM s ASOF LEFT JOIN px p ON p.ticker = s.ticker AND p.date <= s.decided),
  p1 AS (SELECT p0.*, p.date AS d1, p.closeadj AS adj1
         FROM p0 ASOF LEFT JOIN px p ON p.ticker = p0.ticker AND p.date <= p0.horizon)
  SELECT *, (d0 IS NOT NULL AND date_diff('day', d0, decided) <= 10) AS priced,
         adj1 / adj0 - 1 AS ret_2y, date_diff('day', d0, d1) / 365.25 AS yrs, (date_diff('day', d1, horizon) > 10) AS stopped,
         price0 * shares AS mcap
  FROM p1""")
con.execute(f"""CREATE TABLE r2 AS
  SELECT r.*,
    -- Trust the market value unless the share count looks like one class of several:
    -- cover-page count well below the balance-sheet count, or public float 3-100x the market
    -- value (float is dated weeks earlier, so moderate gaps are just price moves; >100x is a
    -- scale error in the float itself, not in our share count).
    (mcap IS NOT NULL AND mcap < 4e12 AND (sh IS NULL OR shares BETWEEN 0.8 * sh AND 5 * sh)
     AND NOT (float_usd > 3 * mcap AND float_usd < 100 * mcap)) AS mcap_ok,
    mcap / NULLIF(ncav, 0) AS p_ncav,
    (ncav > 0 AND mcap <= ncav * 2 / 3) OR (net_cash > 0 AND mcap < net_cash) AS cheap_real,
    CASE WHEN r.stopped THEN (SELECT CASE WHEN a.action LIKE 'acquisition%' THEN 'acquired'
                 WHEN a.action IN ('mergerto','spacmerger') THEN 'merged'
                 WHEN a.action = 'bankruptcyliquidation' THEN 'bankruptcy or liquidation'
                 WHEN a.action IN ('regulatorydelisting','voluntarydelisting','delisted') THEN 'delisted'
            END
     FROM '{S}/actions.parquet' a
     WHERE a.ticker = r.ticker AND a.date > r.d0 AND a.date <= r.horizon
       AND ((a.action LIKE 'acquisition%' AND a.action <> 'acquisitionof') OR a.action IN ('mergerto','spacmerger','bankruptcyliquidation',
            'regulatorydelisting','voluntarydelisting','delisted'))
     ORDER BY (a.action = 'delisted'), a.date DESC LIMIT 1) END AS exit_why
  FROM r""")
con.execute("CREATE OR REPLACE TABLE r2 AS SELECT *, CASE WHEN yrs >= 1 THEN power(1 + ret_2y, 1 / yrs) - 1 END AS cagr FROM r2")
con.execute("CREATE OR REPLACE TABLE r2 AS SELECT *, cagr - median(cagr) OVER (PARTITION BY year(decided), mcap_ok) AS vs_cohort FROM r2")
con.execute("COPY r2 TO 'data/study_real.parquet' (FORMAT PARQUET)")


def show(title, sql):
    print(f"\n{title}")
    rows = con.execute(sql).fetchall()
    print("  " + " | ".join(d[0] for d in con.description))
    for row in rows:
        print("  " + " | ".join(f"{v:.1%}" if isinstance(v, float) and abs(v) < 50 else
                                f"{v:,.0f}" if isinstance(v, float) else str(v) for v in row))


show("MATCHING AND MARKET VALUE", """
  SELECT count(*) cases, count(*) FILTER (WHERE priced) priced,
         count(*) FILTER (WHERE priced AND matched_by = 'name') priced_via_name,
         count(*) FILTER (WHERE priced AND shares IS NOT NULL) with_shares,
         count(*) FILTER (WHERE mcap_ok) mcap_trusted
  FROM r2""")

show("FLOAT-CHEAP vs REAL-CHEAP (trusted market value only)", """
  SELECT cheap AS float_cheap, cheap_real, count(*) cases, count(DISTINCT cik) companies
  FROM r2 WHERE mcap_ok GROUP BY ALL ORDER BY ALL""")

RET = """count(*) n, count(DISTINCT cik) cos, median(yrs)::DECIMAL(5,1) med_years, median(cagr) med_cagr,
  median(vs_cohort) med_vs_cohort, avg((vs_cohort > 0)::INT)::DOUBLE beat_cohort,
  avg((ret_2y >= 4)::INT)::DOUBLE five_x, avg((ret_2y < -0.5)::INT)::DOUBLE lost_half"""

show("HELD TO TODAY OR UNTIL IT STOPPED TRADING (ret_2y column = return to date): REAL-CHEAP vs THE REST", f"""
  SELECT CASE WHEN cheap_real THEN 'cheap (real value)' ELSE 'other' END grp, {RET}
  FROM r2 WHERE mcap_ok AND ret_2y IS NOT NULL AND yrs >= 1 GROUP BY 1 ORDER BY 1""")

show("BY PRICE / NCAV (companies with positive NCAV): does cheaper mean better?", f"""
  SELECT CASE WHEN p_ncav < 0.33 THEN 'a <0.33' WHEN p_ncav < 0.5 THEN 'b 0.33-0.5'
              WHEN p_ncav < 0.67 THEN 'c 0.5-0.67' WHEN p_ncav < 1 THEN 'd 0.67-1'
              WHEN p_ncav < 2 THEN 'e 1-2' WHEN p_ncav < 5 THEN 'f 2-5' ELSE 'g 5+' END bucket, {RET}
  FROM r2 WHERE mcap_ok AND ret_2y IS NOT NULL AND yrs >= 1 AND ncav > 0 GROUP BY 1 ORDER BY 1""")

show("REAL-CHEAP: WHAT HAPPENED", """
  SELECT coalesce(exit_why, CASE WHEN stopped THEN 'stopped, no action recorded' ELSE 'still trading' END) outcome,
         count(*) n, median(cagr) med_cagr, median(vs_cohort) med_vs_cohort, median(ret_2y) median_total
  FROM r2 WHERE mcap_ok AND cheap_real AND ret_2y IS NOT NULL AND yrs >= 1 GROUP BY 1 ORDER BY 2 DESC""")

show("REAL-CHEAP BY YEAR", f"""
  SELECT year(decided) yr, {RET} FROM r2 WHERE mcap_ok AND cheap_real AND ret_2y IS NOT NULL AND yrs >= 1
  GROUP BY 1 ORDER BY 1""")

show("NOT TRUSTED: sample", """
  SELECT r2.cik, e.name, fend, ticker, float_usd, mcap, shares_tag FROM r2
  LEFT JOIN 'data/entities.parquet' e USING (cik)
  WHERE priced AND shares IS NOT NULL AND NOT mcap_ok ORDER BY random() LIMIT 10""")
