"""Score rulebook v1's mechanical rules.

Each rule is a yes/no check that uses only what was public on the decision date. This script
scores the investors' big bets (data/bet_snapshots.parquet) with financials (2011 on), using
the ledger's outcome held to sale or today: big win (3x or 20%+ a year), lost half or more.
The whole-market scoring lives in score_rules_to_date.py (every decision 2011 to today, held
to today). There is no fixed-length outcome window anywhere.

Rules (pass = TRUE; NULL = not enough data):
  R1 Survival: net cash with at least 3 years of runway if cash flow is negative, or net debt
     no more than 3x normal operating income (average of the last 3-5 years, which must be > 0).
  R2 No debt plus cyclical slide: fails if the company is in a cyclical industry (energy, basic
     materials, shipping, airlines, homebuilding), owes more than 2x normal operating income
     (or has net debt with no normal income), and its income or price is sliding (latest
     operating income under 80% of the prior average, or price down 25%+ over the past year).
  R4 No hot price without profits: fails if normal operating income is not positive and the
     stock is hot (up 50%+ over the year, or within 10% of its 3-year high).
  R5 Buy after the reset, not into the slide: fails if the price is down 40%+ from its 3-year
     high and the latest operating income is still under 70% of the prior average.
  RC No cheap-with-debt: fails if price/earnings is under 8 and net debt exceeds one year of
     normal operating income.
  RP Profit record: operating income positive in every one of the last 3-5 years.
  CORE: passes R1, R2, R4 and R5. RC failed from 2017 on and is dropped; RP is reported
  separately (a preference, not a veto).
Run from ~/quantin:  python research/rules/score_rules.py
Output: data/rules_scored_bets.parquet, printed tables.
"""
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
import os, tempfile
con.execute(f"SET temp_directory='{os.path.join(tempfile.gettempdir(), 'quantin_duckdb')}'")

CYCLICAL = """(t.sector IN ('Energy', 'Basic Materials')
   OR regexp_matches(lower(coalesce(t.sicindustry, '')),
        'water transportation|deep sea|air transportation|operative builders|steel|mining|coal'))"""


def rules(src):
    """SQL adding rule columns to a table with ebit, ebit_avg5, ebit_avg_prior, ebit_min5,
    n_years, ocf, debt, cash, ni, mcap, off_high, chg_1y, cyclical."""
    return f"""
  SELECT *,
    CASE WHEN debt IS NULL AND cash IS NULL THEN NULL
         WHEN nd <= 0 AND (coalesce(ocf, 0) >= 0 OR -nd >= 3 * (-ocf)) THEN TRUE
         WHEN ebit_avg5 > 0 AND nd <= 3 * ebit_avg5 THEN TRUE
         ELSE FALSE END AS r1_survival,
    NOT (cyclical AND (nd > 2 * ebit_avg5 OR (coalesce(ebit_avg5, 0) <= 0 AND nd > 0))
         AND (ebit / NULLIF(ebit_avg_prior, 0) < 0.8 AND ebit_avg_prior > 0 OR chg_1y < -0.25)) AS r2_no_debt_cyclical_slide,
    NOT (coalesce(ebit_avg5, 0) <= 0 AND (chg_1y >= 0.5 OR off_high >= -0.10)) AS r4_no_hot_without_profit,
    NOT (off_high <= -0.40 AND ebit_avg_prior > 0 AND ebit / ebit_avg_prior < 0.7) AS r5_not_into_slide,
    NOT (ni > 0 AND mcap / ni < 8 AND nd > ebit_avg5 AND ebit_avg5 > 0) AS rc_no_cheap_with_debt,
    (n_years >= 3 AND ebit_min5 > 0) AS rp_profit_record
  FROM (SELECT *, coalesce(debt, 0) - coalesce(cash, 0) AS nd FROM {src})"""


RULES = ["r1_survival", "r2_no_debt_cyclical_slide", "r4_no_hot_without_profit", "r5_not_into_slide",
         "rc_no_cheap_with_debt", "rp_profit_record", "core"]

# ---------- the investors' big bets ----------
con.execute(f"""CREATE TABLE b0 AS
  SELECT s.*, p.ocf, s.off_3y_high AS off_high, {CYCLICAL} AS cyclical,
         CASE WHEN s.first_q < DATE '2017-01-01' THEN 'a before 2017' ELSE 'b 2017 on' END AS era
  FROM 'data/bet_snapshots.parquet' s
  LEFT JOIN read_csv('data/earnings_panel.csv', header=true) p ON p.cik = s.co_cik AND p.fy_end = s.fy_end
  LEFT JOIN 'data/sharadar/tickers.parquet' t ON t.ticker = s.ticker AND t."table" = 'SEP'
  WHERE s.ebit IS NOT NULL AND s.outcome NOT LIKE 'x%'""")
con.execute(f"CREATE TABLE br AS SELECT * FROM ({rules('b0')})")
con.execute("""CREATE OR REPLACE TABLE br AS SELECT *,
  (r1_survival AND r2_no_debt_cyclical_slide AND r4_no_hot_without_profit AND r5_not_into_slide) AS core FROM br""")
con.execute("COPY br TO 'data/rules_scored_bets.parquet' (FORMAT PARQUET)")
print("\nINVESTORS' BIG BETS with financials: outcome by rule (pass vs fail)")
print("  rule | era | n pass | n fail | lost half pass | lost half fail | big win pass | big win fail | median cagr pass | median cagr fail")
for r in RULES:
    for row in con.execute(f"""SELECT era,
        count(*) FILTER (WHERE {r}), count(*) FILTER (WHERE NOT {r}),
        round(avg((outcome LIKE '4%')::INT) FILTER (WHERE {r}), 3), round(avg((outcome LIKE '4%')::INT) FILTER (WHERE NOT {r}), 3),
        round(avg((outcome LIKE '1%')::INT) FILTER (WHERE {r}), 3), round(avg((outcome LIKE '1%')::INT) FILTER (WHERE NOT {r}), 3),
        round(median(cagr) FILTER (WHERE {r}), 3), round(median(cagr) FILTER (WHERE NOT {r}), 3)
      FROM br WHERE {r} IS NOT NULL GROUP BY ROLLUP (era) ORDER BY era NULLS LAST""").fetchall():
        print(f"  {r} | " + " | ".join(str(v) for v in row))
print("  base rates:", con.execute("""SELECT count(*), round(avg((outcome LIKE '4%')::INT), 3),
    round(avg((outcome LIKE '1%')::INT), 3), round(median(cagr), 3) FROM br""").fetchall())
print("  bets that lost half:", con.execute("""SELECT investor, ticker, first_q, round(ret, 2), core, r1_survival
    FROM br WHERE outcome LIKE '4%' ORDER BY ret""").fetchall())
print("  bets failing CORE:", con.execute("""SELECT investor, ticker, first_q, round(ret, 2), left(outcome, 1),
    r1_survival, r2_no_debt_cyclical_slide, r4_no_hot_without_profit, r5_not_into_slide, rc_no_cheap_with_debt
    FROM br WHERE NOT core ORDER BY ret""").fetchall())
