"""Coverage and first real returns for the history-study cases (2011-2021).

Run from ~/quantin after `python -m quantin sharadar`:
    python research/first_pass/coverage.py

Input: data/study_cases.csv (one row per company-year from the first pass; `cheap`
= at or below 2/3 of NCAV, or below net cash, on public float).
For each case the decision date is the day after the balance sheet was filed
(bs_filed + 1): the first day an investor could have acted on it.
Writes data/study_case_returns.parquet and prints the summary.
"""
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from quantin import sharadar  # noqa: E402

D = Path("data")
con = duckdb.connect()
sharadar.register(con, sharadar.directory(D))
con.execute(f"""CREATE TABLE cases AS SELECT *, CAST(bs_filed AS DATE) + 1 AS decided
                FROM read_csv('{D / "study_cases.csv"}', header=true)""")

# 1. which common stock was trading for this CIK on the decision date
con.execute("""CREATE TABLE sec AS
  SELECT c.cik, c.fend, t.ticker FROM cases c JOIN sharadar_tickers t
    ON t.cik = c.cik AND t.category ILIKE '%Common Stock%' AND t.category NOT ILIKE '%Preferred%'
   AND t.firstpricedate <= c.decided AND (t.lastpricedate IS NULL OR t.lastpricedate >= c.decided - 10)
  QUALIFY row_number() OVER (PARTITION BY c.cik, c.fend
          ORDER BY (t.category ILIKE '%Secondary Class%'), t.firstpricedate, t.ticker) = 1""")

# 2. price on the decision date and two years later (last close on or before each)
con.execute("""CREATE TABLE px AS
  WITH s AS (SELECT c.*, s.ticker, CAST(c.decided + INTERVAL 730 DAY AS DATE) AS horizon
             FROM cases c LEFT JOIN sec s USING (cik, fend)),
  p0 AS (SELECT s.*, p.date AS d0, p.closeunadj AS price0, p.closeadj AS adj0
         FROM s ASOF LEFT JOIN sharadar_prices p ON p.ticker = s.ticker AND p.date <= s.decided),
  p1 AS (SELECT p0.*, p.date AS d1, p.closeadj AS adj1
         FROM p0 ASOF LEFT JOIN sharadar_prices p ON p.ticker = p0.ticker AND p.date <= p0.horizon)
  SELECT *, (d0 IS NOT NULL AND date_diff('day', d0, decided) <= 10) AS priced,
         adj1 / adj0 - 1 AS ret_2y, (date_diff('day', d1, horizon) > 10) AS stopped
  FROM p1""")

# 3. why it stopped trading, from Sharadar's corporate actions
con.execute("""CREATE TABLE px2 AS
  SELECT p.*, CASE WHEN p.stopped THEN (SELECT CASE WHEN a.action LIKE 'acquisition%' THEN 'acquired'
                           WHEN a.action IN ('mergerto','spacmerger') THEN 'merged'
                           WHEN a.action = 'bankruptcyliquidation' THEN 'bankruptcy or liquidation'
                           WHEN a.action = 'regulatorydelisting' THEN 'delisted by the exchange'
                           WHEN a.action = 'voluntarydelisting' THEN 'voluntarily delisted'
                           ELSE 'delisted (no reason given)' END
               FROM sharadar_actions a
               WHERE a.ticker = p.ticker AND a.date > p.d0 AND a.date <= p.horizon
                 AND ((a.action LIKE 'acquisition%' AND a.action <> 'acquisitionof') OR a.action IN ('mergerto','spacmerger',
                      'bankruptcyliquidation','regulatorydelisting','voluntarydelisting','delisted'))
               ORDER BY (a.action = 'delisted'), a.date DESC LIMIT 1) END AS exit_why
  FROM px p""")
con.execute(f"COPY px2 TO '{D / 'study_case_returns.parquet'}' (FORMAT PARQUET)")


def show(title, sql, params=()):
    print(f"\n{title}")
    rows = con.execute(sql, params).fetchall()
    cols = [d[0] for d in con.description]
    print("  " + " | ".join(cols))
    for r in rows:
        print("  " + " | ".join(f"{v:.1%}" if isinstance(v, float) and abs(v) < 50 else str(v) for v in r))


show("COVERAGE: cases with a ticker and a price on the decision date", """
  SELECT CASE WHEN cheap THEN 'cheap' ELSE 'other' END grp, count(*) cases,
         count(DISTINCT cik) companies,
         avg((ticker IS NOT NULL)::INT)::DOUBLE has_ticker, avg(priced::INT)::DOUBLE priced,
         count(DISTINCT cik) FILTER (WHERE priced) companies_priced
  FROM px2 GROUP BY 1 ORDER BY 1""")

show("COVERAGE of cheap cases by how they left (first-pass exit reason)", """
  SELECT exit_reason, count(*) cases, avg(priced::INT)::DOUBLE priced
  FROM px2 WHERE cheap GROUP BY 1 ORDER BY 2 DESC""")

show("TWO-YEAR TOTAL RETURN, priced cases (dividends reinvested; to last trade if it stopped)", """
  SELECT CASE WHEN cheap THEN 'cheap' ELSE 'other' END grp, count(*) n,
         median(ret_2y) median, avg(ret_2y) mean,
         quantile_cont(ret_2y, 0.25) p25, quantile_cont(ret_2y, 0.75) p75,
         avg((ret_2y > 0)::INT)::DOUBLE share_up, avg((ret_2y < -0.5)::INT)::DOUBLE share_lost_half
  FROM px2 WHERE priced AND ret_2y IS NOT NULL GROUP BY 1 ORDER BY 1""")

show("CHEAP CASES BY WHAT HAPPENED (Sharadar actions)", """
  SELECT coalesce(exit_why, CASE WHEN stopped THEN 'stopped, no action recorded' ELSE 'still trading' END) outcome,
         count(*) n, median(ret_2y) median_ret, avg(ret_2y) mean_ret
  FROM px2 WHERE cheap AND priced GROUP BY 1 ORDER BY 2 DESC""")

show("CHEAP CASES NOT PRICED: sample to check by hand", """
  SELECT cik, fend, decided, ticker, exit_reason FROM px2
  WHERE cheap AND NOT priced ORDER BY random() LIMIT 15""")
