"""Add financial companies (SIC 6000-6799, except blank-check shells 6770) to the sandbox universe.

Writes data/doors_fin.parquet (point-in-time accounts with ticker, same columns build_screen.py reads; no outcomes)
and data/_work/px_v3.parquet (px_v2 plus the financial tickers' prices). Run from ~/quantin: python research/sandbox/build_fin.py
"""
import duckdb, os, sys, tempfile
sys.path.insert(0, ".")
from quantin import topup
con = duckdb.connect(); con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(), 'quantin_duckdb')}'")
S = "data/sharadar"
NORM = """regexp_replace(regexp_replace(upper(regexp_replace({x}, '/[A-Z0-9]+$', '')), '[^A-Z0-9 ]', '', 'g'),
          '( (INC|CORP|CORPORATION|CO|LTD|LIMITED|PLC|HOLDINGS|GROUP|SA|NV|LLC|LP))+$', '')"""
con.execute(f"""CREATE TABLE tk AS SELECT ticker, name, category, firstpricedate, lastpricedate,
    TRY_CAST(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) AS cik
  FROM '{S}/tickers.parquet' WHERE "table" = 'SEP' AND category ILIKE '%Common Stock%' AND category NOT ILIKE '%Preferred%'""")
con.execute("""CREATE TABLE cases AS
  SELECT p.*, e.sic, e.name AS co_name FROM read_csv('data/earnings_panel.csv', header=true) p
  JOIN 'data/entities.parquet' e USING (cik)
  WHERE p.decided >= DATE '2011-01-01' AND p.fy_end >= DATE '2010-06-30' AND e.sic BETWEEN 6000 AND 6799 AND e.sic <> 6770""")
con.execute(f"""CREATE TABLE sec AS
  WITH by_cik AS (
    SELECT c.cik, c.fy_end, t.ticker, 'cik' AS matched_by, (t.category ILIKE '%Secondary Class%') AS secondary, t.firstpricedate
    FROM cases c JOIN tk t ON t.cik = c.cik
     AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)),
  tkn AS (SELECT *, replace({NORM.format(x='name')}, ' ', '') AS k FROM tk),
  by_name AS (
    SELECT c.cik, c.fy_end, t.ticker, 'name' AS matched_by, (t.category ILIKE '%Secondary Class%') AS secondary, t.firstpricedate
    FROM cases c JOIN tkn t ON t.k = replace({NORM.format(x='c.co_name')}, ' ', '') AND length(t.k) >= 5
     AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)
    WHERE c.cik NOT IN (SELECT DISTINCT cik FROM tk WHERE cik IS NOT NULL))
  SELECT * FROM (SELECT * FROM by_cik UNION ALL SELECT * FROM by_name)
  QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY matched_by, secondary, firstpricedate, ticker) = 1""")
con.execute("""COPY (SELECT c.cik, c.fy_end, c.decided, c.ebit, c.ni, c.ocf, c.rev, c.debt, c.cash, c.equity, c.n_years, c.ebit_avg5,
    c.ebit_avg_prior, c.good_margin_years, c.prior_years, c.ebit_min5, c.shares, c.sic, c.co_name, s.ticker
  FROM cases c JOIN sec s USING (cik, fy_end)
  WHERE c.shares IS NOT NULL AND (c.bs_shares IS NULL OR c.shares BETWEEN 0.5 * c.bs_shares AND 5 * c.bs_shares))
  TO 'data/doors_fin.parquet' (FORMAT PARQUET)""")
print("financial company-years:", con.execute("SELECT count(*), count(DISTINCT cik), count(DISTINCT ticker) FROM 'data/doors_fin.parquet'").fetchall())
if not os.path.exists("data/_work/px_v3.parquet") or os.path.getmtime("data/_work/px_v3.parquet") < os.path.getmtime("data/_work/px_v2.parquet"):
    con.execute(f"""COPY (SELECT ticker, date, closeunadj, closeadj FROM 'data/_work/px_v2.parquet'
      UNION ALL SELECT ticker, date, closeunadj, closeadj FROM ({topup.union_sql("ticker, date, closeunadj, closeadj")})
      WHERE ticker IN (SELECT DISTINCT ticker FROM 'data/doors_fin.parquet') AND ticker NOT IN (SELECT DISTINCT ticker FROM 'data/_work/px_v2.parquet'))
      TO 'data/_work/px_v3.parquet.part' (FORMAT PARQUET)""")
    os.replace("data/_work/px_v3.parquet.part", "data/_work/px_v3.parquet")
print("px_v3 rows/tickers:", con.execute("SELECT count(*), count(DISTINCT ticker) FROM 'data/_work/px_v3.parquet'").fetchall())
