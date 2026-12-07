"""Rebuild the 95-case story library on the corrected ledger (v4).

Each v1 case is matched to the corrected big bets (same investor, same company, holding
covering the v1 buy quarter). Cases that no longer qualify (buy date unknown, not a 10%+ bet
once values were corrected, tiny portfolio) are dropped; matched cases get corrected dates and
returns and are regrouped by their corrected outcome. Empty slots are refilled from big bets
not yet in the library: wins with the highest return, disasters with the worst, and middle
cases from investors with the fewest cases.

Output: data/story_cases_v2.csv (with a 'change' column) and a printed change log.
Run from ~/quantin after build_ledger.py and bet_snapshots.py.
"""
import duckdb

TARGET = {"big win": 40, "disaster": 31, "middle": 24}
con = duckdb.connect()
con.execute("""CREATE TABLE s AS SELECT *,
    CASE WHEN outcome LIKE '1%' THEN 'big win' WHEN outcome LIKE '4%' THEN 'disaster'
         WHEN outcome LIKE 'x%' THEN 'exit unknown' ELSE 'middle' END AS grp_new
  FROM 'data/bet_snapshots.parquet'""")
con.execute("""CREATE TABLE v1 AS SELECT o.*, coalesce('c' || TRY_CAST(regexp_extract(t.secfilings, 'CIK=(\\d+)', 1) AS BIGINT), 't' || o.ticker) AS k
  FROM read_csv('data/story_cases_v1.csv') o
  LEFT JOIN 'data/sharadar/tickers.parquet' t ON t.ticker = o.ticker AND t."table" = 'SEP'""")
con.execute("""CREATE TABLE m AS
  SELECT v1.grp AS grp_old, v1.investor, v1.ticker AS ticker_old, v1.buy_quarter AS buy_old, v1.ret AS ret_old,
         s.ticker, s.first_q, s.last_q, s.ret, s.cagr, s.grp_new, s.outcome, s.still_held, s.exit_unknown,
         s.bought_near_listing, s.co_key, s.peak_weight
  FROM v1 LEFT JOIN s ON s.investor = v1.investor AND s.co_key = v1.k
   AND s.first_q <= v1.buy_quarter AND s.last_q >= v1.buy_quarter
  QUALIFY row_number() OVER (PARTITION BY v1.investor, v1.ticker, v1.buy_quarter ORDER BY s.first_q DESC NULLS LAST) = 1""")
con.execute("""CREATE TABLE kept AS SELECT *,
    CASE WHEN grp_new = 'exit unknown' THEN grp_old ELSE grp_new END AS grp,
    CASE WHEN grp_new = 'exit unknown' THEN 'kept, exit unknown (investor stopped filing)'
         WHEN grp_new <> grp_old THEN 'regrouped: ' || grp_old || ' -> ' || grp_new
         WHEN first_q <> buy_old THEN 'buy date corrected'
         WHEN abs(ret - ret_old) > 0.05 THEN 'return corrected'
         ELSE 'unchanged' END AS change
  FROM m WHERE first_q IS NOT NULL""")
con.execute("CREATE TABLE dropped AS SELECT * FROM m WHERE first_q IS NULL")

# refill
rows = con.execute("SELECT grp, count(*) FROM kept GROUP BY 1").fetchall()
have = dict(rows)
adds = []
for grp, n in TARGET.items():
    need = n - have.get(grp, 0)
    if need <= 0:
        continue
    order = {"big win": "ret DESC", "disaster": "ret ASC",
             "middle": "(SELECT count(*) FROM kept k WHERE k.investor = s.investor) ASC, peak_weight DESC"}[grp]
    adds += con.execute(f"""SELECT '{grp}' grp, investor, ticker, first_q, last_q, ret, cagr, outcome, still_held,
          exit_unknown, bought_near_listing, co_key, peak_weight FROM s
        WHERE grp_new = '{grp}' AND NOT bought_near_listing
          AND (investor, co_key) NOT IN (SELECT investor, co_key FROM kept)
        ORDER BY {order} LIMIT {need}""").fetchall()
con.execute("""CREATE TABLE added (grp VARCHAR, investor VARCHAR, ticker VARCHAR, first_q DATE, last_q DATE, ret DOUBLE,
  cagr DOUBLE, outcome VARCHAR, still_held BOOLEAN, exit_unknown BOOLEAN, bought_near_listing BOOLEAN, co_key VARCHAR, peak_weight DOUBLE)""")
if adds:
    con.executemany("INSERT INTO added VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", adds)
con.execute("""COPY (
  SELECT grp, investor, ticker, first_q AS buy_quarter, last_q AS last_quarter, still_held, exit_unknown,
         bought_near_listing, round(peak_weight, 3) peak_weight, round(ret, 2) ret, round(cagr, 3) cagr, change,
         ticker_old, buy_old AS buy_quarter_v1, round(ret_old, 2) AS ret_v1
  FROM kept
  UNION ALL
  SELECT grp, investor, ticker, first_q, last_q, still_held, exit_unknown, bought_near_listing, round(peak_weight, 3),
         round(ret, 2), round(cagr, 3), 'added', NULL, NULL, NULL FROM added
  ORDER BY grp, ret DESC) TO 'data/story_cases_v2.csv' (HEADER)""")

print("DROPPED:")
for r in con.execute("SELECT grp_old, investor, ticker_old, buy_old, round(ret_old, 2) FROM dropped ORDER BY 1, 2").fetchall():
    print("  ", r)
print("CHANGED:")
for r in con.execute("""SELECT change, investor, ticker_old, buy_old, round(ret_old, 2), first_q, round(ret, 2)
                        FROM kept WHERE change <> 'unchanged' ORDER BY 1, 2""").fetchall():
    print("  ", r)
print("ADDED:")
for r in con.execute("SELECT grp, investor, ticker, first_q, round(ret, 2), round(cagr, 3) FROM added ORDER BY 1, 5 DESC").fetchall():
    print("  ", r)
print(con.execute("SELECT grp, count(*) FROM read_csv('data/story_cases_v2.csv') GROUP BY 1 ORDER BY 1").fetchall())
