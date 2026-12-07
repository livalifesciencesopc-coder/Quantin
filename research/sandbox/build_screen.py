"""Build the anonymised whole-market screen for one sandbox date (Dream-RSI step 1).

For every US non-financial company worth $100m+ on the screen date, take its latest annual
report already public on that date (decided <= date, fiscal year ended within the last 15
months) and the price on that date. Nothing after the date is used: outcome columns in
doors.parquet (ret, cagr, d_last, adj_last, stopped, exit_why, vs_cohort) are never read.

Output (data/sandbox/<date>/):
  screen.csv  what the decision AI sees: an anonymous ID per company, a broad business type,
              a coarse size and rounded ratios only. No names, tickers, dollar figures, dates
              or fiscal year-end timing.
  key.csv     ID -> cik, ticker, name. Never shown to the decision AI.

Made hard to recognise on purpose (v2, 21 Nov 2026), because the first pilot showed the AI
naming companies from exact ratios:
  - business type is the industry only when 25+ companies share it, and a business type +
    size cell with fewer than 8 companies falls back to "Other <sector>"
  - size has three levels instead of six (the $50bn+ band alone gave companies away)
  - every ratio is clamped and rounded to a coarse step (COARSE multiplies the steps)
  - the fiscal year-end timing and the years-of-history count are gone
  - companies that report in another currency are left out (their ratios against a
    US-dollar price are meaningless); see reporting_currency.py
No random noise is added: the values stay true, only less precise.

IDs are stable across dates for the same company (salted hash of the CIK), so the AI can
follow a company from quarter to quarter without knowing who it is. The salt lives in
data/sandbox/.salt and is never shown to the AI.

Known limits: sector/industry are Sharadar's current labels, not as of the date; SIC codes
are the SEC's current ones.
Run from ~/quantin:  python research/sandbox/build_screen.py 2012-03-31 [COARSE]
"""
import hashlib
import os
import secrets
import sys
import tempfile

import duckdb

D = sys.argv[1]
ARGS = [a for a in sys.argv[2:] if not a.startswith("--")]
# --v3: rulebook v3 screen (financial companies, return on capital, two years of growth, lanes)
V3 = "--v3" in sys.argv
ROOT = next((a.split("=", 1)[1] for a in sys.argv[2:] if a.startswith("--out=")), "data/sandbox")
PXF = "data/_work/px_v3.parquet" if V3 else "data/_work/px_v2.parquet"
COARSE = float(ARGS[0]) if ARGS else 1.0
# --keep=<csv with a cik column>: companies to keep even below $100m (the fund's holdings)
KEEP = next((a.split("=", 1)[1] for a in sys.argv[2:] if a.startswith("--keep=")), None)
OUT = f"{ROOT}/{D}"
os.makedirs(OUT, exist_ok=True)
SALT_FILE = "data/sandbox/.salt"
if not os.path.exists(SALT_FILE):
    with open(SALT_FILE, "w") as f:
        f.write(secrets.token_hex(16))
SALT = open(SALT_FILE).read().strip()
CUR = "data/reference/reporting_currency.csv"
MIN_TYPE, MIN_CELL = 25, 8

con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(), 'quantin_duckdb')}'")
con.create_function("anon_id", lambda cik: "C-" + hashlib.sha256(f"{SALT}{cik}".encode()).hexdigest()[:8].upper(),
                    ["BIGINT"], "VARCHAR")

POINT_IN_TIME = """cik, fy_end, decided, ebit, ni, ocf, rev, debt, cash, equity, n_years, ebit_avg5,
  ebit_avg_prior, good_margin_years, prior_years, ebit_min5, shares, sic, co_name, ticker"""
con.execute(f"""CREATE VIEW src AS SELECT {POINT_IN_TIME}, false AS fin FROM 'data/doors.parquet'"""
            + (f""" UNION ALL BY NAME SELECT {POINT_IN_TIME}, true AS fin FROM 'data/doors_fin.parquet'""" if V3 else ""))
con.execute(f"""CREATE TABLE f AS
  SELECT {POINT_IN_TIME}, fin FROM src
  WHERE decided <= DATE '{D}' AND fy_end >= DATE '{D}' - INTERVAL 456 DAY
  QUALIFY row_number() OVER (PARTITION BY cik ORDER BY fy_end DESC) = 1""")
# prior fiscal year's revenue for growth (also public by D: it is older)
con.execute(f"""CREATE TABLE prev AS
  SELECT f.cik, p.rev AS rev_prev FROM f JOIN src p
    ON p.cik = f.cik AND p.fy_end BETWEEN f.fy_end - INTERVAL 400 DAY AND f.fy_end - INTERVAL 330 DAY
  QUALIFY row_number() OVER (PARTITION BY f.cik ORDER BY p.fy_end DESC) = 1""")
# revenue two fiscal years back, from the earnings panel (older than the latest report, so public by D)
con.execute("""CREATE TABLE prev2 AS
  SELECT f.cik, p.rev AS rev_prev2 FROM f JOIN read_csv('data/earnings_panel.csv', header=true) p
    ON p.cik = f.cik AND p.fy_end BETWEEN f.fy_end - INTERVAL 765 DAY AND f.fy_end - INTERVAL 695 DAY
  QUALIFY row_number() OVER (PARTITION BY f.cik ORDER BY p.fy_end DESC) = 1""")
con.execute(f"""CREATE TABLE px AS SELECT ticker, date, closeunadj, closeadj FROM '{PXF}'
  WHERE ticker IN (SELECT ticker FROM f) AND date BETWEEN DATE '{D}' - INTERVAL 1095 DAY AND DATE '{D}'""")
con.execute(f"""CREATE TABLE s AS
  WITH q AS (SELECT f.*, DATE '{D}' AS d, DATE '{D}' - INTERVAL 365 DAY AS d1 FROM f),
  hi AS (SELECT ticker, max(closeadj) AS hi3y FROM px GROUP BY 1)
  SELECT q.*, pv.rev_prev, pv2.rev_prev2, p0.closeunadj AS price, p0.date AS price_date, p0.closeadj AS adj,
         p1.closeadj AS adj_1y, hi.hi3y
  FROM q
  ASOF LEFT JOIN px p0 ON p0.ticker = q.ticker AND q.d >= p0.date
  ASOF LEFT JOIN px p1 ON p1.ticker = q.ticker AND q.d1 >= p1.date
  LEFT JOIN hi ON hi.ticker = q.ticker
  LEFT JOIN prev pv ON pv.cik = q.cik
  LEFT JOIN prev2 pv2 ON pv2.cik = q.cik""")
con.execute(f"""CREATE TABLE t AS
  SELECT s.*, tk.sector, tk.industry,
    price * shares AS mcap,
    coalesce(debt, 0) - coalesce(cash, 0) AS nd,
    adj / NULLIF(adj_1y, 0) - 1 AS chg_1y,
    adj / NULLIF(hi3y, 0) - 1 AS off_high,
    (tk.sector IN ('Energy', 'Basic Materials')
      OR regexp_matches(lower(coalesce(tk.sicindustry, '')),
         'water transportation|deep sea|air transportation|operative builders|steel|mining|coal')) AS cyclical
  FROM s LEFT JOIN (SELECT ticker, sector, industry, sicindustry FROM 'data/sharadar/tickers.parquet'
                    WHERE "table" = 'SEP') tk USING (ticker)
  WHERE price IS NOT NULL AND date_diff('day', price_date, DATE '{D}') <= 10""")

# US-dollar reporters only. A company with more than 3% of its core figures in another
# currency is left out; one not yet in the currency file is kept and counted in a warning.
if os.path.exists(CUR):
    con.execute(f"CREATE TABLE cur AS SELECT cik, usd_n, other_n FROM '{CUR}'")
else:
    con.execute("CREATE TABLE cur (cik BIGINT, usd_n BIGINT, other_n BIGINT)")
if KEEP and os.path.exists(KEEP):
    con.execute(f"CREATE TABLE keep AS SELECT CAST(cik AS BIGINT) AS cik FROM read_csv('{KEEP}', header=true, all_varchar=true)")
else:
    con.execute("CREATE TABLE keep (cik BIGINT)")
con.execute("""CREATE TABLE v AS
  SELECT t.*,
    CASE WHEN fin THEN (ebit_min5 > 0 AND equity > 0)
         WHEN debt IS NULL AND cash IS NULL THEN NULL
         WHEN nd <= 0 AND (coalesce(ocf, 0) >= 0 OR -nd >= 3 * (-ocf)) THEN TRUE
         WHEN ebit_avg5 > 0 AND nd <= 3 * ebit_avg5 THEN TRUE ELSE FALSE END AS v1_survival,
    NOT (coalesce(ebit_avg5, 0) <= 0 AND (chg_1y >= 0.5 OR off_high >= -0.10)) AS v2_no_hot_without_profit,
    NOT (off_high <= -0.40 AND ebit_avg_prior > 0 AND ebit / ebit_avg_prior < 0.7) AS v3_not_into_slide,
    NOT (cyclical AND (nd > 2 * ebit_avg5 OR (coalesce(ebit_avg5, 0) <= 0 AND nd > 0))
         AND (ebit / NULLIF(ebit_avg_prior, 0) < 0.8 AND ebit_avg_prior > 0 OR chg_1y < -0.25)) AS v4_no_debt_cyclical_slide,
    (n_years >= 3 AND ebit_min5 > 0) AS p_profit_record,
    (cur.cik IS NULL) AS currency_unknown
  FROM t LEFT JOIN cur USING (cik)
  WHERE (mcap >= 100e6 OR t.cik IN (SELECT cik FROM keep))
    AND NOT coalesce(cur.other_n > 0.03 * (cur.usd_n + cur.other_n), FALSE)
    AND NOT coalesce(fin AND equity > 0 AND mcap / equity < 0.1, FALSE)""")  # drops share-count errors (multi-class financials)
n_all = con.execute("SELECT count(*) FROM t WHERE mcap >= 100e6 OR cik IN (SELECT cik FROM keep)").fetchone()[0]

# Business type: the industry when enough companies share it, otherwise "Other <sector>".
con.execute(f"""CREATE TABLE lab AS
  WITH a AS (SELECT cik, coalesce(sector, 'Unknown') AS sector, coalesce(industry, 'Unknown') AS industry,
                    CASE WHEN mcap < 1e9 THEN 'small' WHEN mcap < 10e9 THEN 'mid' ELSE 'large' END AS size
             FROM v),
  b AS (SELECT *, CASE WHEN count(*) OVER (PARTITION BY industry) >= {MIN_TYPE} THEN industry
                       ELSE 'Other ' || sector END AS bt FROM a)
  SELECT cik, sector, size,
         CASE WHEN count(*) OVER (PARTITION BY bt, size) >= {MIN_CELL} THEN bt ELSE 'Other ' || sector END AS business_type
  FROM b""")


def step(x, s, lo, hi, n=2):
    """Clamp x to [lo, hi] and round to a multiple of s (scaled by COARSE)."""
    s *= COARSE
    # greatest/least skip NULLs, so a missing figure must be kept missing by hand: without the
    # CASE a company with no revenue showed up as growth 1.0 and margin 0.5 (the caps).
    return (f"(CASE WHEN ({x}) IS NULL THEN NULL ELSE "
            f"round(round(greatest({lo}, least({hi}, {x})) / {s}) * {s}, {n}) + 0.0 END)")  # + 0.0 turns -0.0 into 0.0


pos = "ebit_avg5 > 0 AND NOT fin"
ROC = "(CASE WHEN fin THEN (CASE WHEN equity > 0 THEN ni / equity END) WHEN equity IS NOT NULL AND equity + nd > 0 THEN ebit / (equity + nd) END)"
G1, G2 = "(rev / NULLIF(rev_prev, 0) - 1)", "(rev_prev / NULLIF(rev_prev2, 0) - 1)"
EARN = "(CASE WHEN fin THEN ni ELSE ebit END)"
V3_COLS = f"""
    {step(ROC, 0.05, -0.5, 1.0)} AS return_on_capital,
    {step(G2, 0.05, -0.5, 1.0)} AS sales_growth_prev_year,""" if V3 else ""
V3_LANE = f""",
    CASE WHEN {EARN} > 0 AND NOT coalesce(v.industry ILIKE '%biotech%', false) AND {G1} >= 0.10
              AND {ROC} >= 0.15 AND ({G2} >= 0.10 OR ({G2} IS NULL AND {ROC} >= 0.20)) THEN 'quality_grower'
         WHEN lab.size = 'large' AND {EARN} > 0 AND {ROC} >= 0.15 AND {G1} >= 0.05 THEN 'large_steady' END AS lane""" if V3 else ""
ev = "(mcap + nd) / ebit_avg5"
con.execute(f"""CREATE TABLE screen AS SELECT
    anon_id(v.cik) AS id, lab.sector, lab.business_type, lab.size,
    {step('rev / NULLIF(rev_prev, 0) - 1', 0.05, -0.5, 1.0)} AS sales_growth_1y,{V3_COLS}
    {step('ebit / NULLIF(rev, 0)', 0.05, -0.5, 0.5)} AS op_margin,
    {step('ebit / NULLIF(ebit_avg_prior, 0)', 0.25, -1, 3)} AS op_income_vs_prior_avg,
    good_margin_years AS years_margin_10pct_plus, prior_years,
    (ebit_min5 > 0) AS profitable_every_year,
    {step('ni / NULLIF(mcap, 0)', 0.02, -0.2, 0.2)} AS earnings_yield,
    {step('ocf / NULLIF(mcap, 0)', 0.02, -0.2, 0.3)} AS cash_flow_yield,
    CASE WHEN NOT ({pos}) THEN NULL WHEN {ev} < 20 THEN {step(ev, 2, -20, 20, 0)}
         ELSE {step(ev, 10, 20, 60, 0)} END AS ev_to_normal_op_income,
    CASE WHEN equity > 0 THEN {step('mcap / equity', 0.5, 0, 10, 1)} END AS price_to_book,
    CASE WHEN NOT fin THEN {step('-nd / NULLIF(mcap, 0)', 0.1, -2, 1, 1)} END AS net_cash_pct_of_mcap,
    CASE WHEN {pos} THEN {step('nd / ebit_avg5', 1, -5, 10, 0)} END AS net_debt_to_normal_op_income,
    {step('chg_1y', 0.1, -0.8, 2, 1)} AS price_change_1y,
    {step('off_high', 0.1, -1, 0, 1)} AS price_vs_3y_high,
    v1_survival, v2_no_hot_without_profit, v3_not_into_slide, v4_no_debt_cyclical_slide, p_profit_record{V3_LANE}
  FROM v JOIN lab USING (cik) ORDER BY id""")
con.execute(f"COPY screen TO '{OUT}/screen.csv' (HEADER)")
con.execute(f"""COPY (SELECT anon_id(cik) AS id, cik, ticker, co_name, fy_end, decided, round(mcap) AS mcap
  FROM v ORDER BY id) TO '{OUT}/key.csv' (HEADER)""")
n, dup = con.execute("SELECT count(*), count(*) - count(DISTINCT id) FROM screen").fetchone()
assert dup == 0, "anonymous ID collision"
unknown = con.execute("SELECT count(*) FROM v WHERE currency_unknown").fetchone()[0]
print(f"screen {D}: {n} companies -> {OUT}/screen.csv (key in key.csv, never shown to the AI)")
print(f"left out for reporting in another currency: {n_all - n}")
if unknown:
    print(f"WARNING: {unknown} companies have no currency check yet. Run "
          f"research/sandbox/reporting_currency.py {OUT}/key.csv, then build the screen again.")
print("size:", con.execute("SELECT size, count(*) FROM screen GROUP BY 1 ORDER BY 2 DESC").fetchall())
print("business types:", con.execute("SELECT count(DISTINCT business_type) FROM screen").fetchone()[0],
      "| smallest type+size cell:",
      con.execute("SELECT min(c) FROM (SELECT count(*) c FROM screen GROUP BY business_type, size)").fetchone()[0])
print("rows identical to another row:",
      con.execute("""SELECT coalesce(sum(c), 0) FROM (SELECT *, count(*) AS c
                     FROM (SELECT * EXCLUDE (id) FROM screen) GROUP BY ALL HAVING count(*) > 1)""").fetchone()[0])
print("pass all vetoes / profit record:", con.execute("""SELECT count(*) FILTER (WHERE v1_survival
  AND v2_no_hot_without_profit AND v3_not_into_slide AND v4_no_debt_cyclical_slide),
  count(*) FILTER (WHERE p_profit_record) FROM screen""").fetchall())
