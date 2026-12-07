"""Match activist filings (13D) to the big bets.

A filing matches a bet when the same investor filed it about the same company
(subject CIK = the bet company's CIK) during the holding, from one year before
the first 13F quarter to one quarter after the last.

`near_buy` marks filings from 270 days before to 180 days after the first
quarter: those are the reasons written at the time of the buy. Later filings
show how the thesis changed.

Outputs:
  data/13d_matches.parquet  one row per (bet, filing), with Item 4 text
  data/13d_bets.csv         one row per bet: counts and first filing date
Run from the repo root:  python research/ledger/match_13d.py
"""
import glob
import json

import duckdb

rows = []
for f in glob.glob("data/13d/*.jsonl"):
    for line in open(f):
        r = json.loads(line)
        rows.append({
            "investor_cik": int(r["investor_cik"]),
            "accession": r["accession"],
            "form": r["form"],
            "filed": r["filed"],
            "subject_cik": int(r["subject_cik"]) if r.get("subject_cik") else None,
            "subject_name": r.get("subject_name"),
            "item4": r.get("item4") or "",
            "n_exhibits": len(r.get("exhibits") or []),
            "exhibit_types": ";".join(
                (e.get("type") or "") + ":" + (e.get("description") or "")[:60]
                for e in (r.get("exhibits") or [])),
        })

con = duckdb.connect()
con.execute("""CREATE TABLE d13 (investor_cik BIGINT, accession VARCHAR, form VARCHAR,
               filed DATE, subject_cik BIGINT, subject_name VARCHAR, item4 VARCHAR,
               n_exhibits INT, exhibit_types VARCHAR)""")
con.executemany("INSERT INTO d13 VALUES (?,?,?,?,?,?,?,?,?)",
                [tuple(r.values()) for r in rows])

con.execute("""
CREATE TABLE m AS
SELECT b.investor, b.cik AS investor_cik, b.ticker, b.name, b.first_q, b.last_q,
       b.peak_weight, b.outcome, b.cagr,
       d.accession, d.form, d.filed, d.subject_name, d.n_exhibits, d.exhibit_types,
       d.filed BETWEEN b.first_q - INTERVAL 270 DAY AND b.first_q + INTERVAL 180 DAY AS near_buy,
       d.item4
FROM 'data/bet_snapshots.parquet' b
JOIN d13 d ON d.investor_cik = b.cik AND d.subject_cik = b.co_cik
 AND d.filed BETWEEN b.first_q - INTERVAL 365 DAY AND b.last_q + INTERVAL 92 DAY
""")
con.execute("COPY m TO 'data/13d_matches.parquet' (FORMAT parquet)")

con.execute("""
COPY (
  SELECT b.investor, b.ticker, b.name, b.first_q, b.outcome,
         count(m.accession) AS n_13d,
         count(m.accession) FILTER (WHERE m.near_buy) AS n_near_buy,
         count(m.accession) FILTER (WHERE length(m.item4) > 50) AS n_with_item4,
         sum(m.n_exhibits) AS n_exhibits,
         min(m.filed) AS first_13d
  FROM 'data/bet_snapshots.parquet' b
  LEFT JOIN m ON m.investor_cik = b.cik AND m.ticker = b.ticker AND m.first_q = b.first_q
  GROUP BY ALL ORDER BY n_13d DESC
) TO 'data/13d_bets.csv' (HEADER)
""")

print(con.execute("""
SELECT count(DISTINCT (investor, ticker, first_q)) bets_with_13d,
       count(DISTINCT (investor, ticker, first_q)) FILTER (WHERE near_buy) bets_with_13d_near_buy,
       count(*) filings
FROM m""").fetchall())
print(con.execute("""
SELECT investor, count(DISTINCT (ticker, first_q)) bets, count(*) filings
FROM m GROUP BY 1 ORDER BY 2 DESC""").fetchall())
