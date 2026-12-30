"""Investor ledger: every position each investor held, from their 13F reports.

For each investor and company: when it first appeared, its largest share of the portfolio,
how many quarters it was held, and when it left. The price paid and received is estimated
from the average dividend-adjusted price (Sharadar) in the quarter the position was opened
and in the quarter it was sold (13F shows quarter-end holdings, not trade prices).

Data-quality handling (v4, 18 Nov 2026):
  - Successor filers: an investor can report under a new CIK after a restructuring
    (Greenlight from 2024, Ruane Cunniff from 2018, Pershing Square from Q2 2026). Each
    quarter uses the investor's first-listed CIK that reported it, so nothing is counted twice.
  - Positions are tracked by COMPANY, not by CUSIP: a CUSIP change (O'Reilly 2011, Google ->
    Alphabet 2015) or a second share class (GOOG/GOOGL, BRK.A/BRK.B) no longer creates a fake
    new buy. Company = the Sharadar ticker's SEC CIK; unmapped securities fall back to the CUSIP.
  - Buy date known? No if the position was in the investor's first report, or first appeared in
    a quarter where the investor's reported book jumped 3x with 1.5x as many holdings (20+):
    coverage starting late, not buying (Berkshire's early reports list only part of its holdings).
  - Exit unknown: the investor stopped filing (fund closed or below the 13F threshold), so a
    position in its last report may still be held.
  - Bought near listing: the stock started trading (IPO, SPAC merger, spin-off) within about
    six months before the end of the buy quarter; the investor may have bought privately at a
    much lower price, so the 13F-based buy price can be far too high.
  - Small book: the investor's reported US portfolio that quarter was under $20m, so weights
    are unreliable (Li Lu 2017).
  - Bonds listed as shares (CUSIP issue number with letters) are dropped.
  - Garbled reports: a report where under 5% of CUSIPs match a known security is dropped
    (old text filings that parsed into shifted columns); unmatched lines implying over
    $100,000 a share or worth over $100bn are dropped.
  - Value units: reports whose values are off by a factor of 1000 (thousands vs dollars) are
    rescaled using the market price at the quarter end.
  - Stock mergers: shares received when a held company was bought for stock are not a fresh
    buy (from_merger_of names the earlier holding; buy date unknown).
  - Business changes: a reverse merger or SPAC merger (name and industry change within 30 days)
    splits a holding in two, so Green Brick (2014) is not mixed with BioFuel Energy (2007).
  - Manager era: label who ran the money (ValueAct: Ubben to 2019, Morfit from 2020;
    Third Avenue: Whitman to 2012, his team after).
  - Options (puts and calls) are kept separately in data/ledger_options.parquet.

Inputs: data/13f/*.jsonl, data/13f/investors.csv, data/sharadar/{tickers,stocks,actions}.parquet
Outputs: data/ledger_quarters.parquet (investor x quarter x company),
         data/ledger_positions.parquet (one row per position spell),
         data/ledger_options.parquet (put and call rows)
Run from ~/quantin:  python research/ledger/build_ledger.py
"""
import csv
import glob
import os

import duckdb

NAME = os.environ.get("LEDGER", "ledger")     # LEDGER=ledger80 writes data/ledger80_*.parquet and leaves the original files alone
con = duckdb.connect()
con.execute(f"SET memory_limit='{os.environ.get('LEDGER_MEMORY', '3GB')}'; SET threads=2; SET preserve_insertion_order=false")
LAST_DAY = str(con.execute("SELECT max(date) FROM 'data/sharadar/stocks.parquet'").fetchone()[0])      # the last day we have prices for

# 0. CIK priority per investor (order in investors.csv: main filer first, successors after)
prio = []
with open("data/13f/investors.csv") as f:
    seen = {}
    for row in csv.DictReader(f):
        if row["cik"]:
            seen[row["label"]] = seen.get(row["label"], -1) + 1
            prio.append((row["label"], int(row["cik"]), seen[row["label"]]))
con.execute("CREATE TABLE prio (investor VARCHAR, cik BIGINT, p INT)")
con.executemany("INSERT INTO prio VALUES (?, ?, ?)", prio)

# 1. raw rows; for each investor and quarter keep only the highest-priority CIK that reported it
COLS = "{" + ", ".join(f"{c}: '{t}'" for c, t in dict(investor="VARCHAR", cik="BIGINT", accession="VARCHAR", form="VARCHAR", filed="DATE", period="DATE", Cusip="VARCHAR", Issuer="VARCHAR",
        Ticker="VARCHAR", PutCall="VARCHAR", Type="VARCHAR", empty="BOOLEAN", SharesPrnAmount="DOUBLE", Value="DOUBLE").items()) + "}"
for i, f in enumerate(sorted(glob.glob("data/13f/*.jsonl"))):          # one file at a time: reading all of them at once needs more memory than a small computer has
    con.execute(("CREATE TABLE raw0 AS" if i == 0 else "INSERT INTO raw0") + f"""
  SELECT investor, cik, accession, form, filed, period, upper(Cusip) AS cusip,
         Issuer AS issuer, Ticker AS ticker13f, upper(coalesce(PutCall, '')) AS putcall,
         coalesce(Type, 'Shares') AS typ, coalesce(empty, false) AS empty,
         SharesPrnAmount AS shares, Value AS value
  FROM read_json('{f}', format='newline_delimited', columns={COLS})
  WHERE period IS NOT NULL""")
# an investor whose last report is more than a quarter behind the newest one has stopped filing
STILL_FILING = str(con.execute("SELECT last_day(max(period) - INTERVAL 3 MONTH)::DATE FROM raw0").fetchone()[0])
con.execute("""CREATE TABLE raw1 AS
  SELECT r.* FROM raw0 r JOIN prio USING (investor, cik)
  QUALIFY prio.p = min(prio.p) OVER (PARTITION BY r.investor, r.period)""")
con.execute("""CREATE TABLE options AS
  SELECT investor, cik, period, filed, cusip, issuer, putcall, shares, value FROM raw1
  WHERE putcall IN ('PUT', 'CALL') AND NOT empty""")
con.execute("""CREATE TABLE raw AS SELECT * FROM raw1
  WHERE NOT empty AND putcall = '' AND typ <> 'Principal' AND cusip IS NOT NULL""")

# debt lines: a CUSIP whose issue number (characters 7-8) contains a letter is a bond or note
# (Oaktree's reports list many convertibles); the ledger is stocks only.
con.execute("DELETE FROM raw WHERE regexp_matches(substr(cusip, 7, 2), '[A-Z]')")
# garbled reports: some old text-format 13Fs parse into shifted columns (CUSIP 'MON966837',
# values in the trillions). A report where under 5% of CUSIPs match any Sharadar security is
# dropped whole (that quarter is then treated as not reported, so holdings on either side of
# it stay one spell). In kept reports, an unmatched line implying over $100,000 a share or
# worth over $100bn is dropped.
con.execute("""CREATE TABLE known AS SELECT DISTINCT unnest(string_split(cusips, ' ')) AS cusip
  FROM 'data/sharadar/tickers.parquet' WHERE cusips IS NOT NULL""")
con.execute("""CREATE OR REPLACE TABLE raw AS SELECT r.*,
    (r.cusip IN (SELECT cusip FROM known) OR left(r.cusip, 8) IN (SELECT left(cusip, 8) FROM known)) AS cusip_known
  FROM raw r""")
bad = con.execute("""SELECT investor, period, accession, count(*) n, avg(cusip_known::INT) known_share
  FROM raw GROUP BY ALL HAVING count(*) >= 5 AND avg(cusip_known::INT) < 0.05 ORDER BY 1, 2""").fetchall()
print("garbled reports dropped:", len(bad), [(b[0], str(b[1]), b[3], round(b[4], 2)) for b in bad])
con.execute("""DELETE FROM raw WHERE accession IN (SELECT accession FROM raw GROUP BY 1
  HAVING count(*) >= 5 AND avg(cusip_known::INT) < 0.05)""")
absurd = "NOT cusip_known AND (value > 1e11 OR (shares > 0 AND value / shares > 1e5))"
print("absurd unmatched lines dropped:", con.execute(f"SELECT count(*) FROM raw WHERE {absurd}").fetchone()[0])
con.execute(f"DELETE FROM raw WHERE {absurd}")

# value units: some reports state values in thousands when dollars are expected (or the reverse),
# so the same holding jumps 1000x between quarters (Icahn 2004-06, Davis 2002). For each report,
# compare value / shares with the Sharadar closing price at the quarter end and rescale the whole
# report by the power of 1000 that brings the median ratio closest to 1.
con.execute("""CREATE TABLE tk0 AS SELECT ticker, cusips FROM 'data/sharadar/tickers.parquet'
  WHERE "table" = 'SEP' AND cusips IS NOT NULL""")
con.execute("""CREATE TABLE cmap0 AS SELECT DISTINCT ticker, unnest(string_split(cusips, ' ')) AS cusip FROM tk0""")
con.execute("""CREATE TABLE rt AS SELECT r.accession, r.period, r.shares, r.value, m.ticker FROM raw r
  JOIN (SELECT cusip, any_value(ticker) ticker FROM cmap0 GROUP BY 1) m USING (cusip) WHERE r.shares > 0""")
con.execute("""CREATE TABLE qclose AS
  SELECT ticker, last_day(date_trunc('quarter', date) + INTERVAL 2 MONTH) AS qend, arg_max(closeunadj, date) AS px
  FROM 'data/sharadar/stocks.parquet' WHERE ticker IN (SELECT DISTINCT ticker FROM rt) GROUP BY 1, 2""")
con.execute("""CREATE TABLE scale AS
  SELECT accession, median(rt.value / rt.shares / c.px) AS med, count(*) AS n,
         CASE WHEN median(rt.value / rt.shares / c.px) > 0
              THEN power(1000, round(log10(median(rt.value / rt.shares / c.px)) / 3)) ELSE 1 END AS factor
  FROM rt JOIN qclose c ON c.ticker = rt.ticker AND c.qend = rt.period AND c.px > 0
  GROUP BY 1 HAVING count(*) >= 2""")
con.execute("""CREATE OR REPLACE TABLE raw AS SELECT r.* REPLACE (r.value / coalesce(s.factor, 1) AS value)
  FROM raw r LEFT JOIN scale s USING (accession)""")
print("reports rescaled:", con.execute("SELECT factor, count(*) FROM scale WHERE factor <> 1 GROUP BY 1 ORDER BY 1").fetchall())
# single bad lines (e.g. 9.2e18, an overflowed number): if a line's value is more than 20x off
# shares x price, replace it with shares x quarter-end price; drop absurd unpriced lines (> $1 trillion)
con.execute("""CREATE OR REPLACE TABLE raw AS
  WITH m AS (SELECT cusip, any_value(ticker) ticker FROM cmap0 GROUP BY 1)
  SELECT r.* REPLACE (
           CASE WHEN c.px > 0 AND r.shares > 0 AND (r.value / (r.shares * c.px) > 20 OR r.value / (r.shares * c.px) < 0.05)
                THEN r.shares * c.px ELSE r.value END AS value),
         (c.px > 0 AND r.shares > 0 AND (r.value / (r.shares * c.px) > 20 OR r.value / (r.shares * c.px) < 0.05)) AS line_fixed
  FROM raw r LEFT JOIN m USING (cusip) LEFT JOIN qclose c ON c.ticker = m.ticker AND c.qend = r.period""")
print("lines fixed:", con.execute("SELECT count(*) FILTER (WHERE line_fixed), count(*) FILTER (WHERE value > 1e12) FROM raw").fetchall())
con.execute("DELETE FROM raw WHERE value > 1e12")

# latest-filed report per investor, quarter and CUSIP (amendments that restate win)
con.execute("""CREATE TABLE qc AS
  WITH latest AS (SELECT investor, period, cusip, max(filed) AS f FROM raw GROUP BY ALL)
  SELECT r.investor, any_value(r.cik) AS cik, r.period, r.cusip, any_value(r.issuer) AS issuer,
         any_value(r.ticker13f) AS ticker13f, sum(r.shares) AS shares, sum(r.value) AS value
  FROM raw r JOIN latest l ON l.investor = r.investor AND l.period = r.period AND l.cusip = r.cusip AND l.f = r.filed
  GROUP BY r.investor, r.period, r.cusip HAVING sum(r.value) > 0""")

# 2. CUSIP -> Sharadar ticker (full 9 characters, else first 8) -> company CIK
con.execute("""CREATE TABLE tk AS
  SELECT ticker, name, category, firstpricedate,
         TRY_CAST(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) AS co_cik, cusips
  FROM 'data/sharadar/tickers.parquet' WHERE "table" = 'SEP'""")
con.execute("""CREATE TABLE cmap AS SELECT DISTINCT ticker, unnest(string_split(cusips, ' ')) AS cusip
  FROM tk WHERE cusips IS NOT NULL""")
con.execute("""CREATE OR REPLACE TABLE qc AS
  SELECT q.*, coalesce(m9.ticker, m8.ticker) AS ticker FROM qc q
  LEFT JOIN (SELECT cusip, any_value(ticker) ticker FROM cmap GROUP BY 1) m9 ON m9.cusip = q.cusip
  LEFT JOIN (SELECT left(cusip, 8) c8, any_value(ticker) ticker FROM cmap GROUP BY 1) m8
         ON m9.cusip IS NULL AND m8.c8 = left(q.cusip, 8)""")
con.execute("""CREATE OR REPLACE TABLE qc AS
  SELECT q.*, coalesce('c' || tk.co_cik, 't' || q.ticker, 'u' || q.cusip) AS co_key
  FROM qc q LEFT JOIN tk USING (ticker)""")

# one row per investor, quarter and company: value summed over CUSIPs/classes; the largest
# line supplies the ticker and share count (share counts of different classes are not additive)
con.execute("""CREATE TABLE q AS
  SELECT investor, any_value(cik) AS cik, period, co_key,
         arg_max(cusip, value) AS cusip, arg_max(issuer, value) AS issuer, arg_max(ticker13f, value) AS ticker13f,
         arg_max(ticker, value) AS ticker, arg_max(shares, value) AS shares, sum(value) AS value,
         count(*) AS lines
  FROM qc GROUP BY investor, period, co_key""")
con.execute("""CREATE OR REPLACE TABLE q AS
  SELECT *, value / sum(value) OVER (PARTITION BY investor, period) AS weight FROM q""")

# 3. investor book per quarter: size, coverage jumps, quarter index
con.execute("""CREATE TABLE periods AS
  WITH b AS (SELECT investor, period, sum(value) AS book, count(*) AS n FROM q GROUP BY 1, 2)
  SELECT *, row_number() OVER w AS qn,
         lag(book) OVER w AS prev_book, lag(n) OVER w AS prev_n,
         max(period) OVER (PARTITION BY investor) AS last_period, min(period) OVER (PARTITION BY investor) AS first_period
  FROM b WINDOW w AS (PARTITION BY investor ORDER BY period)""")
con.execute("""CREATE OR REPLACE TABLE periods AS SELECT *,
    -- a jump in the reported book that is coverage, not buying: 3x the value, 1.5x the holdings, 20+ holdings
    (prev_book IS NOT NULL AND book >= 3 * prev_book AND n >= 1.5 * prev_n AND n >= 20) AS coverage_jump,
    (book < 20e6) AS small_book
  FROM periods""")
con.execute("""CREATE OR REPLACE TABLE q AS
  SELECT q.*, p.qn, p.last_period, p.first_period, p.coverage_jump, p.small_book, p.book
  FROM q JOIN periods p USING (investor, period)""")

# business changes: the same legal company became a different business (a reverse merger or
# a SPAC merger: Sharadar records a name change and an industry change within 30 days, e.g.
# BioFuel Energy -> Green Brick Partners in 2014). A holding is split there into two spells.
con.execute("""CREATE TABLE bizchange AS
  SELECT DISTINCT s.ticker, s.date FROM 'data/sharadar/actions.parquet' s
  JOIN 'data/sharadar/actions.parquet' n ON n.ticker = s.ticker AND n.action = 'namechangeto'
   AND abs(date_diff('day', n.date, s.date)) <= 30
  WHERE s.action = 'sicchangeto' AND s.ticker IN (SELECT DISTINCT ticker FROM q WHERE ticker IS NOT NULL)""")
con.execute("""CREATE OR REPLACE TABLE q AS
  SELECT q.*, (SELECT count(*) FROM bizchange b WHERE b.ticker = q.ticker AND b.date <= q.period) AS biz_era FROM q""")

# spells: consecutive reported quarters holding the same company (and the same business)
con.execute("""CREATE TABLE sp AS
  SELECT *, qn - row_number() OVER (PARTITION BY investor, co_key, biz_era ORDER BY qn) AS grp FROM q""")
con.execute("""CREATE TABLE pos AS
  SELECT investor, any_value(cik) AS cik, co_key,
         arg_min(cusip, period) AS cusip, arg_max(issuer, period) AS issuer, arg_max(ticker13f, period) AS ticker13f,
         arg_max(ticker, period) AS ticker, count(DISTINCT cusip) AS n_cusips,
         min(period) AS first_q, max(period) AS last_q, count(*) AS quarters,
         max(weight) AS peak_weight, arg_max(period, weight) AS peak_q, arg_max(value, weight) AS peak_value,
         max(shares) AS peak_shares, arg_min(shares, period) AS first_shares, arg_max(shares, period) AS last_shares,
         arg_min(coverage_jump, period) AS first_q_coverage_jump, arg_max(small_book, weight) AS peak_small_book,
         any_value(last_period) AS investor_last_q, any_value(first_period) AS investor_first_q,
         biz_era, (biz_era > 0 AND lag(max(period)) OVER (PARTITION BY investor, co_key ORDER BY min(period)) IS NOT NULL
                   AND lag(biz_era) OVER (PARTITION BY investor, co_key ORDER BY min(period)) < biz_era) AS starts_at_business_change
  FROM sp GROUP BY investor, co_key, biz_era, grp""")
con.execute(f"""CREATE OR REPLACE TABLE pos AS SELECT p.*,
    (first_q = investor_first_q) AS held_at_first_report,
    NOT (first_q = investor_first_q OR first_q_coverage_jump) AS buy_date_known,
    (last_q = investor_last_q AND investor_last_q < DATE '{STILL_FILING}') AS exit_unknown,
    (last_q = investor_last_q AND investor_last_q >= DATE '{STILL_FILING}') AS still_held,
    (tk.firstpricedate > p.first_q - INTERVAL 183 DAY) AS bought_near_listing,
    tk.firstpricedate, tk.category, tk.co_cik, tk.name,
    (tk.category ILIKE 'ADR%') AS is_adr,
    CASE WHEN p.investor = 'Jeff Ubben / ValueAct' THEN
              CASE WHEN p.first_q < DATE '2020-01-01' THEN 'Jeff Ubben' ELSE 'Mason Morfit' END
         WHEN p.investor = 'Marty Whitman / Third Avenue' THEN
              CASE WHEN p.first_q < DATE '2013-01-01' THEN 'Marty Whitman' ELSE 'Third Avenue team (after Whitman)' END
    END AS manager_era
  FROM pos p LEFT JOIN tk USING (ticker)""")

# shares received in a stock merger: the investor held the target in the quarter before, and the
# target was bought for stock by this company (ValueAct's Valeant stake became Biovail/new Valeant
# shares in 2010). Not a fresh buy: buy date unknown, and the earlier holding carries the story.
con.execute("""CREATE TABLE stockmerge AS
  SELECT DISTINCT ticker AS target, contraticker AS acquirer, date FROM 'data/sharadar/actions.parquet'
  WHERE action IN ('acquisitionstock', 'mergerto') AND contraticker IS NOT NULL""")
con.execute("""CREATE OR REPLACE TABLE pos AS
  SELECT p.*, sm.target AS from_merger_of,
         CASE WHEN sm.target IS NOT NULL THEN false ELSE p.buy_date_known END AS buy_date_known2
  FROM pos p LEFT JOIN (
    SELECT DISTINCT p2.investor, p2.co_key, p2.first_q, any_value(m.target) AS target
    FROM pos p2 JOIN stockmerge m ON m.acquirer = p2.ticker
      AND m.date > p2.first_q - INTERVAL 183 DAY AND m.date <= p2.first_q
    JOIN q h ON h.investor = p2.investor AND h.ticker = m.target
      AND h.period < p2.first_q AND h.period >= p2.first_q - INTERVAL 200 DAY
    GROUP BY 1, 2, 3) sm ON sm.investor = p.investor AND sm.co_key = p.co_key AND sm.first_q = p.first_q""")
con.execute("ALTER TABLE pos DROP COLUMN buy_date_known")
con.execute("ALTER TABLE pos RENAME COLUMN buy_date_known2 TO buy_date_known")
print("positions received in a stock merger:", con.execute("SELECT count(*) FROM pos WHERE from_merger_of IS NOT NULL").fetchone()[0])

# 4. prices: quarterly average dividend-adjusted price
con.execute("""CREATE TABLE qpx AS
  SELECT ticker, last_day(date_trunc('quarter', date) + INTERVAL 2 MONTH) AS qend, avg(closeadj) AS avg_adj,
         min(closeadj) AS lo_adj, max(closeadj) AS hi_adj, max(date) AS last_date, arg_max(closeadj, date) AS close_adj
  FROM 'data/sharadar/stocks.parquet' WHERE ticker IN (SELECT DISTINCT ticker FROM pos WHERE ticker IS NOT NULL)
  GROUP BY 1, 2""")
con.execute(f"""CREATE TABLE ledger AS
  SELECT p.*,
    b.avg_adj AS buy_px, b.lo_adj AS buy_lo, b.hi_adj AS buy_hi,
    CASE WHEN p.still_held THEN cur.close_adj ELSE coalesce(s.avg_adj, l.close_adj) END AS sell_px,
    CASE WHEN p.still_held THEN cur.last_date ELSE coalesce(s.qend, l.last_date) END AS sell_date,
    (l.last_date < DATE '{LAST_DAY}' - 10 AND NOT p.still_held AND s.avg_adj IS NULL) AS stock_stopped_trading,
    cur.close_adj AS today_px, cur.last_date AS today_date
  FROM pos p
  LEFT JOIN qpx b ON b.ticker = p.ticker AND b.qend = p.first_q
  LEFT JOIN qpx s ON s.ticker = p.ticker AND s.qend = last_day(date_trunc('quarter', p.last_q + INTERVAL 1 DAY) + INTERVAL 2 MONTH)
  LEFT JOIN (SELECT ticker, arg_max(close_adj, qend) close_adj, max(last_date) last_date FROM qpx GROUP BY 1) l ON l.ticker = p.ticker
  LEFT JOIN (SELECT ticker, arg_max(close_adj, qend) close_adj, max(last_date) last_date FROM qpx GROUP BY 1) cur
         ON cur.ticker = p.ticker""")
con.execute("""CREATE OR REPLACE TABLE ledger AS SELECT *,
    sell_px / buy_px - 1 AS ret,
    date_diff('day', first_q, sell_date) / 365.25 AS yrs,
    CASE WHEN date_diff('day', first_q, sell_date) >= 365 THEN power(sell_px / buy_px, 365.25 / date_diff('day', first_q, sell_date)) - 1 END AS cagr,
    -- for positions whose exit is unknown: the return if still held today
    CASE WHEN exit_unknown THEN today_px / buy_px - 1 END AS ret_if_held
  FROM ledger""")

con.execute(f"COPY q TO 'data/{NAME}_quarters.parquet' (FORMAT PARQUET)")
con.execute(f"COPY ledger TO 'data/{NAME}_positions.parquet' (FORMAT PARQUET)")
con.execute(f"COPY options TO 'data/{NAME}_options.parquet' (FORMAT PARQUET)")

print(con.execute("""SELECT count(*) positions, count(DISTINCT investor) investors, count(ticker) priced_ticker,
  count(buy_px) with_buy_price, count(*) FILTER (WHERE buy_date_known) buy_date_known,
  count(*) FILTER (WHERE n_cusips > 1) merged_cusips, count(*) FILTER (WHERE exit_unknown) exit_unknown,
  count(*) FILTER (WHERE bought_near_listing) near_listing FROM ledger""").fetchall())
print("coverage jumps:", con.execute("""SELECT investor, period, round(prev_book/1e9,2), round(book/1e9,2), prev_n, n
  FROM periods WHERE coverage_jump ORDER BY 1, 2""").fetchall())
print("CIKs used:", con.execute("""SELECT investor, cik, min(period), max(period), count(DISTINCT period)
  FROM raw1 GROUP BY 1, 2 HAVING investor IN (SELECT investor FROM prio GROUP BY 1 HAVING count(*) > 1) ORDER BY 1, 3""").fetchall())
# sanity: value / shares vs the Sharadar unadjusted close at quarter end, by year (should be ~1)
print("value-unit check (median implied/actual price by year):", con.execute("""
  WITH c AS (SELECT q.period, q.value / q.shares AS implied,
    (SELECT arg_max(closeunadj, date) FROM 'data/sharadar/stocks.parquet' s WHERE s.ticker = q.ticker
       AND s.date <= q.period AND s.date > q.period - 7) AS px
    FROM (SELECT * FROM q WHERE ticker IS NOT NULL AND lines = 1 USING SAMPLE 400 ROWS) q)
  SELECT year(period), round(median(implied / px), 2), count(*) FROM c WHERE px > 0 GROUP BY 1 ORDER BY 1""").fetchall())
print("options rows:", con.execute("SELECT count(*), count(DISTINCT investor) FROM options").fetchall())
