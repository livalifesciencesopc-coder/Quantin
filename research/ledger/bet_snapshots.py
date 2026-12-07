"""Snapshot of every big bet on its buy date, using only what was public then.

A big bet = a position that reached >= 10% of an investor's reported US portfolio, worth at
least $5m, in a quarter when the reported book was at least $20m, with a known buy quarter
(not in the investor's first report or a coverage jump). Flags carried from the ledger:
exit_unknown (investor stopped filing), bought_near_listing (IPO/SPAC: real cost may be far
lower), is_adr (share counts are ordinary shares, so market-value measures are blanked). Buy date = end of the
quarter it first appeared (the investor bought at some point during that quarter).

What it looked like (all knowable by the end of the buy quarter):
  - price: fall from its 3-year high, change over the prior 1 and 3 years
  - business: last annual report filed before the quarter end (first-filed figures):
    operating income now vs its 3-5 year average, years of positive operating income,
    EV / normal operating income, price / earnings, net cash as % of market value
  - size: market value at the quarter end
Outcome (from the ledger): return to sale or to today, annual rate, and how it ended.

Inputs: data/ledger_positions.parquet, data/earnings_panel.csv, data/entities.parquet,
        data/sharadar/{tickers,stocks}.parquet
Output: data/bet_snapshots.parquet; prints the comparison of winners and losers.
"""
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
con.execute("""CREATE TABLE bets AS
  SELECT l.*, t.sicsector, t.sicindustry
  FROM 'data/ledger_positions.parquet' l
  JOIN 'data/sharadar/tickers.parquet' t ON t.ticker = l.ticker AND t."table" = 'SEP'
  WHERE l.peak_weight >= 0.10 AND l.peak_value >= 5e6 AND NOT l.peak_small_book
    AND l.buy_date_known AND l.ret IS NOT NULL AND t.category ILIKE '%Common Stock%'""")
con.execute("""CREATE TABLE px AS SELECT ticker, date, closeunadj, closeadj FROM 'data/sharadar/stocks.parquet'
  WHERE ticker IN (SELECT DISTINCT ticker FROM bets)""")
con.execute("""CREATE TABLE b1 AS
  SELECT b.*,
    (SELECT arg_max(closeunadj, date) FROM px WHERE px.ticker = b.ticker AND px.date <= b.first_q AND px.date > b.first_q - 10) AS price_q,
    (SELECT arg_max(closeadj, date) FROM px WHERE px.ticker = b.ticker AND px.date <= b.first_q AND px.date > b.first_q - 10) AS adj_q,
    (SELECT max(closeadj) FROM px WHERE px.ticker = b.ticker AND px.date BETWEEN b.first_q - INTERVAL 1095 DAY AND b.first_q) AS hi3y,
    (SELECT arg_max(closeadj, date) FROM px WHERE px.ticker = b.ticker AND px.date <= b.first_q - INTERVAL 365 DAY AND px.date > b.first_q - INTERVAL 375 DAY) AS adj_1y,
    (SELECT arg_max(closeadj, date) FROM px WHERE px.ticker = b.ticker AND px.date <= b.first_q - INTERVAL 1095 DAY AND px.date > b.first_q - INTERVAL 1105 DAY) AS adj_3y
  FROM bets b""")
con.execute("""CREATE TABLE b2 AS
  SELECT b.*, f.fy_end, f.ebit, f.ebit_avg5, f.ebit_avg_prior, f.n_years, f.ebit_min5, f.ni, f.rev, f.debt, f.cash,
         f.shares, f.good_margin_years, f.prior_years
  FROM b1 b LEFT JOIN read_csv('data/earnings_panel.csv', header=true) f
    ON f.cik = b.co_cik AND f.decided <= b.first_q AND f.decided > b.first_q - INTERVAL 456 DAY
  QUALIFY row_number() OVER (PARTITION BY b.investor, b.co_key, b.first_q ORDER BY f.decided DESC NULLS LAST) = 1""")
con.execute("""CREATE TABLE s AS SELECT *,
    adj_q / hi3y - 1 AS off_3y_high, adj_q / adj_1y - 1 AS chg_1y, adj_q / adj_3y - 1 AS chg_3y,
    m.mcap,
    m.mcap + coalesce(debt, 0) - coalesce(cash, 0) AS ev,
    CASE WHEN ebit_avg5 > 0 AND n_years >= 3 THEN (m.mcap + coalesce(debt, 0) - coalesce(cash, 0)) / ebit_avg5 END AS ev_norm_ebit,
    CASE WHEN ni > 0 THEN m.mcap / ni END AS pe,
    (coalesce(cash, 0) - coalesce(debt, 0)) / NULLIF(m.mcap, 0) AS net_cash_pct,
    CASE WHEN ebit_avg_prior > 0 THEN ebit / ebit_avg_prior END AS ebit_vs_prior,
    CASE WHEN exit_unknown THEN 'x exit unknown (investor stopped filing)'
         WHEN ret >= 2 OR cagr >= 0.20 THEN '1 big win (3x+ or 20%+/yr)' WHEN ret > 0 THEN '2 made money'
         WHEN ret > -0.5 THEN '3 lost < half' ELSE '4 lost half or more' END AS outcome
  FROM (SELECT *, CASE WHEN NOT is_adr THEN price_q * shares END AS mcap FROM b2) m""")
con.execute("COPY s TO 'data/bet_snapshots.parquet' (FORMAT PARQUET)")


def show(title, sql):
    print(f"\n{title}")
    rows = con.execute(sql).fetchall()
    print("  " + " | ".join(d[0] for d in con.description))
    for row in rows:
        print("  " + " | ".join(str(v) for v in row))


show("BIG BETS: coverage", """SELECT count(*) bets, count(DISTINCT investor) investors, count(off_3y_high) priced,
  count(ebit) with_financials FROM s""")
show("WHAT THE BETS LOOKED LIKE ON THE BUY DATE, by how they turned out (medians)", """
  SELECT outcome, count(*) n,
    round(median(off_3y_high), 2) off_3y_high, round(median(chg_1y), 2) chg_1y, round(median(chg_3y), 2) chg_3y,
    round(median(ev_norm_ebit), 1) ev_norm_ebit, round(median(pe), 1) pe, round(median(net_cash_pct), 2) net_cash_pct,
    round(median(ebit_vs_prior), 2) ebit_vs_prior, round(avg((ebit_min5 > 0)::INT), 2) always_profitable,
    round(median(mcap) / 1e9, 1) mcap_bn, round(median(yrs), 1) yrs_held
  FROM s GROUP BY 1 ORDER BY 1""")
show("SHARE OF EACH OUTCOME by fall from 3-year high at purchase", """
  SELECT CASE WHEN off_3y_high <= -0.5 THEN 'a down 50%+' WHEN off_3y_high <= -0.25 THEN 'b down 25-50%'
              WHEN off_3y_high <= -0.10 THEN 'c down 10-25%' ELSE 'd near the high' END grp, count(*) n,
    round(avg((outcome LIKE '1%')::INT), 2) big_win, round(avg((outcome LIKE '4%')::INT), 2) lost_half, round(median(cagr), 3) med_cagr
  FROM s WHERE off_3y_high IS NOT NULL GROUP BY 1 ORDER BY 1""")
show("SHARE OF EACH OUTCOME by profit record at purchase", """
  SELECT CASE WHEN ebit IS NULL THEN 'z no data' WHEN ebit_min5 > 0 THEN 'a profitable every year'
              WHEN ebit_avg5 > 0 THEN 'b profitable on average' ELSE 'c losing money' END grp, count(*) n,
    round(avg((outcome LIKE '1%')::INT), 2) big_win, round(avg((outcome LIKE '4%')::INT), 2) lost_half, round(median(cagr), 3) med_cagr
  FROM s GROUP BY 1 ORDER BY 1""")
show("SHARE OF EACH OUTCOME by EV / normal operating income at purchase", """
  SELECT CASE WHEN ev_norm_ebit IS NULL THEN 'z n/a' WHEN ev_norm_ebit <= 10 THEN 'a <=10' WHEN ev_norm_ebit <= 20 THEN 'b 10-20'
              WHEN ev_norm_ebit <= 40 THEN 'c 20-40' ELSE 'd 40+' END grp, count(*) n,
    round(avg((outcome LIKE '1%')::INT), 2) big_win, round(avg((outcome LIKE '4%')::INT), 2) lost_half, round(median(cagr), 3) med_cagr
  FROM s GROUP BY 1 ORDER BY 1""")
show("SHARE OF EACH OUTCOME by sector", """
  SELECT coalesce(sicsector, 'unknown') sector, count(*) n,
    round(avg((outcome LIKE '1%')::INT), 2) big_win, round(avg((outcome LIKE '4%')::INT), 2) lost_half, round(median(cagr), 3) med_cagr
  FROM s GROUP BY 1 HAVING count(*) >= 15 ORDER BY big_win DESC""")
show("BY INVESTOR (5+ big bets)", """
  SELECT investor, count(*) n, round(avg((outcome LIKE '1%')::INT), 2) big_win, round(avg((ret > 0)::INT), 2) made_money,
    round(avg((outcome LIKE '4%')::INT), 2) lost_half, round(median(cagr), 3) med_cagr
  FROM s GROUP BY 1 HAVING count(*) >= 5 ORDER BY med_cagr DESC""")
