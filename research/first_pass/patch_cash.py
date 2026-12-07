"""Update cash in data/doors.parquet from data/earnings_panel.csv without a full rebuild.

The 21 Nov 2026 cash fix (earnings_panel.py) only changed the `cash` column: cash now uses the
first reported cash tag (incl. restricted cash or plain `Cash` when the usual tag is missing)
plus the first short-term investment tag. Prices, matching and outcomes are unchanged, so this
recomputes only the columns that use cash: ev, ev_norm_ebit and door1.
A full rebuild (doors.py --rebuild) gives the same result but takes longer than the VM allows.
Run from ~/quantin:  python research/first_pass/patch_cash.py
"""
import duckdb

con = duckdb.connect()
con.execute("CREATE TABLE z AS SELECT * FROM 'data/doors.parquet'")
n0 = con.execute("SELECT count(*) FROM z").fetchone()[0]
con.execute("""CREATE TABLE p AS SELECT cik, fy_end, cash FROM read_csv('data/earnings_panel.csv', header=true)""")
con.execute("""CREATE TABLE z2 AS
  SELECT z.* REPLACE (
      p.cash AS cash,
      z.mcap + coalesce(z.debt, 0) - coalesce(p.cash, 0) AS ev,
      CASE WHEN z.n_years >= 3 AND z.ebit_avg5 > 0
           THEN (z.mcap + coalesce(z.debt, 0) - coalesce(p.cash, 0)) / z.ebit_avg5 END AS ev_norm_ebit,
      (z.n_years >= 3 AND z.ebit_avg5 > 0 AND z.mcap + coalesce(z.debt, 0) - coalesce(p.cash, 0) > 0
       AND (z.mcap + coalesce(z.debt, 0) - coalesce(p.cash, 0)) / z.ebit_avg5 <= 7) AS door1)
  FROM z JOIN p USING (cik, fy_end)""")
n1, changed = con.execute("""SELECT count(*), count(*) FILTER (WHERE z2.cash IS DISTINCT FROM z.cash)
  FROM z2 JOIN z USING (cik, fy_end)""").fetchone()
assert n1 == n0, (n0, n1)
print(f"rows {n1}, cash changed in {changed}")
con.execute("COPY z2 TO 'data/doors.parquet' (FORMAT PARQUET)")
