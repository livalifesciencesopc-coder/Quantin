"""Grade one quarter's shortlist: what happened to each pick, held from the screen date to today.

For every company in the screen, the return is measured from the screen date to its last
trade on or before the last day of price data (dividends reinvested), so a takeover is held
to the deal and a bankruptcy to its last trade. The shortlist is then compared with the whole
screen and with the companies that pass every rulebook check.

  big win    = the price tripled or more, or it grew 20%+ a year for at least a year
  lost half  = it fell 50% or more

Inputs: data/sandbox/<date>/screen.csv, key.csv, shortlist.csv (id, why, ..., p_big_win,
        p_lose_half, recognised); data/_work/px_v2.parquet
Output: data/sandbox/<date>/outcomes.csv (every company) and shortlist_scored.csv (the picks).
        Both contain the future. NEVER show them to the decision AI.
Run from ~/quantin:  python research/sandbox/score_shortlist.py 2012-03-31
"""
import sys

import duckdb

D = sys.argv[1]
OUT = f"data/sandbox/{D}"
LAST_DAY = "2026-11-16"
con = duckdb.connect()
con.execute("SET memory_limit='2GB'")
con.execute(f"CREATE TABLE k AS SELECT * FROM read_csv('{OUT}/key.csv', header=true)")
con.execute(f"CREATE TABLE s AS SELECT * FROM read_csv('{OUT}/screen.csv', header=true)")
con.execute(f"CREATE TABLE sl AS SELECT * FROM read_csv('{OUT}/shortlist.csv', header=true, all_varchar=true)")
con.execute(f"""CREATE TABLE px AS SELECT ticker, date, closeadj FROM 'data/_work/px_v2.parquet'
  WHERE ticker IN (SELECT ticker FROM k) AND date >= DATE '{D}' - INTERVAL 10 DAY AND date <= DATE '{LAST_DAY}'""")
con.execute(f"""CREATE TABLE o AS
  WITH a AS (SELECT k.id, k.ticker, k.co_name, DATE '{D}' AS d, DATE '{LAST_DAY}' AS last_day FROM k),
  p0 AS (SELECT a.*, p.closeadj AS adj0 FROM a ASOF LEFT JOIN px p ON p.ticker = a.ticker AND a.d >= p.date),
  p1 AS (SELECT p0.*, p.date AS d_last, p.closeadj AS adj_last
         FROM p0 ASOF LEFT JOIN px p ON p.ticker = p0.ticker AND p0.last_day >= p.date)
  SELECT id, ticker, co_name, d_last, adj_last / adj0 - 1 AS ret,
         date_diff('day', d, d_last) / 365.25 AS yrs,
         (date_diff('day', d_last, last_day) > 10) AS stopped
  FROM p1""")
con.execute("""CREATE TABLE r AS SELECT o.*, CASE WHEN yrs >= 1 THEN power(1 + ret, 1 / yrs) - 1 END AS cagr,
    s.sector, s.size,
    (s.v1_survival AND s.v2_no_hot_without_profit AND s.v3_not_into_slide AND s.v4_no_debt_cyclical_slide) AS passes_all,
    (o.id IN (SELECT id FROM sl)) AS picked
  FROM o JOIN s USING (id)""")
con.execute("""CREATE TABLE g AS SELECT *, (ret >= 2 OR (cagr >= 0.2 AND yrs >= 1)) AS big_win,
  (ret <= -0.5) AS lost_half FROM r""")
con.execute(f"COPY (SELECT * FROM g ORDER BY id) TO '{OUT}/outcomes.csv' (HEADER)")
con.execute(f"""COPY (SELECT g.id, g.co_name, g.ticker, g.sector, g.size, round(g.ret, 2) AS ret, round(g.cagr, 3) AS cagr,
    round(g.yrs, 1) AS yrs, g.stopped, g.big_win, g.lost_half, sl.thesis_family, sl.p_big_win, sl.p_lose_half,
    sl.recognised, sl.why
  FROM sl JOIN g USING (id) ORDER BY g.ret DESC) TO '{OUT}/shortlist_scored.csv' (HEADER)""")

Q = """SELECT count(*) n, round(100 * avg(big_win::INT), 1) big_win_pct, round(100 * avg(lost_half::INT), 1) lost_half_pct,
  round(100 * median(cagr), 1) median_cagr_pct, round(median(ret), 2) median_ret,
  round(100 * (power(avg(1 + ret), 1 / avg(yrs)) - 1), 1) basket_cagr_pct FROM g WHERE {w}"""
for label, w in (("whole screen", "TRUE"), ("passes every rulebook check", "passes_all"), ("SHORTLIST", "picked"),
                 ("not picked", "NOT picked")):
    print(f"{label:30s}", con.execute(Q.format(w=w)).fetchall())
print("\nby sector group: shortlist vs the rest of the same sectors")
for row in con.execute("""SELECT sector, count(*) FILTER (WHERE picked) picks,
    round(100 * avg(big_win::INT) FILTER (WHERE picked), 0) pick_big_win, round(100 * avg(big_win::INT), 0) all_big_win,
    round(100 * median(cagr) FILTER (WHERE picked), 1) pick_median_cagr, round(100 * median(cagr), 1) all_median_cagr
  FROM g GROUP BY 1 HAVING count(*) FILTER (WHERE picked) > 0 ORDER BY 2 DESC""").fetchall():
    print("  ", row)
print("\nby thesis family")
for row in con.execute("""SELECT sl.thesis_family, count(*), round(100 * avg(g.big_win::INT), 0), round(100 * avg(g.lost_half::INT), 0),
    round(100 * median(g.cagr), 1) FROM sl JOIN g USING (id) GROUP BY 1 ORDER BY 2 DESC""").fetchall():
    print("  ", row)
print("\nthe picks, best to worst")
for row in con.execute("""SELECT g.id, g.co_name, round(g.ret, 2), round(100 * g.cagr, 1), round(g.yrs, 1), g.stopped,
    sl.thesis_family, sl.p_big_win, sl.p_lose_half FROM sl JOIN g USING (id) ORDER BY g.ret DESC""").fetchall():
    print("  ", row)
print("\naverage stated odds vs what happened:",
      con.execute("""SELECT round(avg(CAST(sl.p_big_win AS DOUBLE)), 2), round(avg(g.big_win::INT), 2),
        round(avg(CAST(sl.p_lose_half AS DOUBLE)), 2), round(avg(g.lost_half::INT), 2) FROM sl JOIN g USING (id)""").fetchall())
