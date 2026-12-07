"""The facts store: one DuckDB file, one row per reported fact.

Nothing is ever overwritten. A restated figure is a new row with a later
filing date, so "what did we know on date D" is always answerable.
"""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Iterator

import duckdb

from .dates import knowable_on, parse_date

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    cik          BIGINT  NOT NULL,
    taxonomy     VARCHAR NOT NULL,   -- us-gaap, dei, ifrs-full
    tag          VARCHAR NOT NULL,   -- AssetsCurrent, ...
    unit         VARCHAR NOT NULL,   -- USD, shares, ...
    period_start DATE,               -- NULL for balance-sheet (instant) facts
    period_end   DATE    NOT NULL,
    value        DECIMAL(38, 6) NOT NULL,
    form         VARCHAR,
    fy           INTEGER,
    fp           VARCHAR,
    accession    VARCHAR NOT NULL,
    filed        DATE    NOT NULL,
    knowable     DATE    NOT NULL    -- filed + 1 day; all as-of queries use this
);
CREATE TABLE IF NOT EXISTS companies (
    cik            BIGINT PRIMARY KEY,
    name           VARCHAR,
    sic            INTEGER,
    sic_desc       VARCHAR,
    tickers        VARCHAR,          -- comma separated
    exchanges      VARCHAR,
    state_country  VARCHAR           -- business address state or country code
);
"""

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID",
    "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO",
    "MT", "NE", "NV", "NH", "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA",
    "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY", "PR",
}


@dataclass(frozen=True)
class Fact:
    cik: int
    taxonomy: str
    tag: str
    unit: str
    period_start: date | None
    period_end: date
    value: Decimal
    form: str
    fy: int | None
    fp: str
    accession: str
    filed: date



def one(cursor):
    """First row or None, reading the result to the end.

    DuckDB 2.0 refuses any further work on a connection while a result is only
    partly read, so `.fetchone()` must never be used on a shared connection.
    """
    rows = cursor.fetchall()
    return rows[0] if rows else None

def connect(path: str | Path = "quantin.duckdb") -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    return con


# ---------------------------------------------------------------- parsing

def parse_companyfacts(doc: dict) -> Iterator[Fact]:
    """Turn one SEC companyfacts JSON document into Fact rows.

    Values become Decimal straight from the JSON text, never float, so a
    figure like 0.1 stays exactly 0.1.
    """
    cik = int(doc["cik"])
    for taxonomy, tags in (doc.get("facts") or {}).items():
        for tag, body in tags.items():
            for unit, rows in (body.get("units") or {}).items():
                for r in rows:
                    val, end, filed = r.get("val"), r.get("end"), r.get("filed")
                    if val is None or end is None or filed is None:
                        continue
                    try:
                        value = Decimal(str(val))
                    except Exception:
                        continue
                    fy = r.get("fy")
                    yield Fact(
                        cik=cik, taxonomy=taxonomy, tag=tag, unit=unit,
                        period_start=parse_date(r.get("start")),
                        period_end=parse_date(end),
                        value=value,
                        form=r.get("form", "") or "",
                        fy=int(fy) if isinstance(fy, (int, str)) and str(fy).isdigit() else None,
                        fp=r.get("fp", "") or "",
                        accession=r.get("accn", "") or "",
                        filed=parse_date(filed),
                    )


def _load_json(raw: bytes) -> dict:
    # Decimal-preserving parse: floats in the file never pass through float.
    return json.loads(raw, parse_float=Decimal)


_FACT_COLUMNS = ["cik", "taxonomy", "tag", "unit", "period_start", "period_end", "value",
                 "form", "fy", "fp", "accession", "filed", "knowable"]


def insert_facts(con: duckdb.DuckDBPyConnection, facts: Iterable[Fact]) -> int:
    """Bulk insert. Row-by-row inserts ran at ~800 rows/s, far too slow for the SEC file.

    Values travel as text and are cast to DECIMAL inside DuckDB, so they stay exact.
    """
    import pandas as pd

    rows = [
        (f.cik, f.taxonomy, f.tag, f.unit, f.period_start, f.period_end, str(f.value),
         f.form, f.fy, f.fp, f.accession, f.filed, knowable_on(f.filed))
        for f in facts
    ]
    if not rows:
        return 0
    df = pd.DataFrame(rows, columns=_FACT_COLUMNS)
    df["fy"] = df["fy"].astype("Int64")
    con.register("incoming_facts", df)
    con.execute("""
        INSERT INTO facts
        SELECT cik, taxonomy, tag, unit, CAST(period_start AS DATE), CAST(period_end AS DATE),
               CAST(value AS DECIMAL(38, 6)), form, CAST(fy AS INTEGER), fp, accession,
               CAST(filed AS DATE), CAST(knowable AS DATE)
        FROM incoming_facts""")
    con.unregister("incoming_facts")
    return len(rows)


def load_companyfacts_doc(con, doc: dict) -> int:
    con.execute("DELETE FROM facts WHERE cik = ?", [int(doc["cik"])])  # reload is idempotent
    return insert_facts(con, parse_companyfacts(doc))


def load_companyfacts_zip(con, zip_path: str | Path, limit: int | None = None) -> int:
    """Load the SEC bulk archive (companyfacts.zip, one JSON per company)."""
    total = 0
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if n.endswith(".json")]
        for i, name in enumerate(names):
            if limit is not None and i >= limit:
                break
            doc = _load_json(z.read(name))
            if "cik" in doc:
                total += load_companyfacts_doc(con, doc)
    return total


def load_submission_doc(con, doc: dict) -> None:
    """Company metadata from one SEC submissions JSON."""
    addr = ((doc.get("addresses") or {}).get("business") or {})
    sic = doc.get("sic")
    con.execute(
        "INSERT OR REPLACE INTO companies VALUES (?,?,?,?,?,?,?)",
        [
            int(doc["cik"]), doc.get("name"),
            int(sic) if sic not in (None, "") else None,
            doc.get("sicDescription"),
            ",".join(doc.get("tickers") or []),
            ",".join(e for e in (doc.get("exchanges") or []) if e),
            addr.get("stateOrCountry"),
        ],
    )


def load_submissions_zip(con, zip_path: str | Path, limit: int | None = None) -> int:
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        # The archive also holds overflow files (CIK...-submissions-001.json) with no metadata.
        names = [x for x in z.namelist() if x.endswith(".json") and "-submissions-" not in x]
        for name in names:
            if limit is not None and n >= limit:
                break
            doc = _load_json(z.read(name))
            if "cik" in doc:
                load_submission_doc(con, doc)
                n += 1
    return n


def load_tickers_exchange(con, doc: dict) -> int:
    """SEC company_tickers_exchange.json: {"fields": [...], "data": [[cik, name, ticker, exchange]]}.

    Fills names and tickers; keeps any industry code or address already loaded.
    """
    idx = {f: i for i, f in enumerate(doc["fields"])}
    by_cik: dict[int, dict] = {}
    for row in doc["data"]:
        cik = int(row[idx["cik"]])
        e = by_cik.setdefault(cik, {"name": row[idx["name"]], "tickers": [], "exchanges": []})
        if row[idx["ticker"]]:
            e["tickers"].append(str(row[idx["ticker"]]))
        if row[idx["exchange"]]:
            e["exchanges"].append(str(row[idx["exchange"]]))
    import pandas as pd  # one bulk upsert instead of 10,000 single-row statements

    incoming = pd.DataFrame(
        [(cik, e["name"], ",".join(e["tickers"]), ",".join(dict.fromkeys(e["exchanges"])))
         for cik, e in by_cik.items()],
        columns=["cik", "name", "tickers", "exchanges"])
    con.register("incoming_tickers", incoming)
    con.execute(
        """INSERT INTO companies (cik, name, tickers, exchanges)
           SELECT cik, name, tickers, exchanges FROM incoming_tickers
           ON CONFLICT (cik) DO UPDATE SET name = excluded.name,
               tickers = excluded.tickers, exchanges = excluded.exchanges""")
    con.unregister("incoming_tickers")
    return len(by_cik)


def missing_metadata(con, ciks: list[int]) -> list[int]:
    if not ciks:
        return []
    rows = con.execute("SELECT cik FROM companies WHERE sic IS NULL AND list_contains(?, cik)",
                       [ciks]).fetchall()
    known = {r[0] for r in con.execute("SELECT cik FROM companies").fetchall()}
    return sorted({r[0] for r in rows} | (set(ciks) - known))


# ---------------------------------------------------------------- as-of queries

def latest_instant(con, cik: int, tag: str, as_of: date, unit: str = "USD",
                   period_end: date | None = None, taxonomy: str | None = None):
    """Latest balance-sheet value of `tag` knowable on `as_of`.

    Picks the most recent period end; for that period, the most recently
    filed version (a restatement known by `as_of` replaces the original; one
    filed later does not). If `period_end` is given, only that period counts.
    Returns (value, period_end, filed, accession, form) or None.
    """
    sql = """
        SELECT value, period_end, filed, accession, form FROM facts
        WHERE cik = ? AND tag = ? AND unit = ? AND period_start IS NULL
          AND knowable <= ?
    """
    params: list = [cik, tag, unit, as_of]
    if taxonomy:
        sql += " AND taxonomy = ?"
        params.append(taxonomy)
    if period_end is not None:
        sql += " AND period_end = ?"
        params.append(period_end)
    sql += " ORDER BY period_end DESC, filed DESC, accession DESC LIMIT 1"
    return one(con.execute(sql, params))


def latest_annual_duration(con, cik: int, tag: str, as_of: date, unit: str = "USD"):
    """Latest full-year (roughly 12-month) flow value knowable on `as_of`.

    Returns (value, period_start, period_end, filed) or None.
    """
    return one(con.execute(
        """
        SELECT value, period_start, period_end, filed FROM facts
        WHERE cik = ? AND tag = ? AND unit = ? AND period_start IS NOT NULL
          AND date_diff('day', period_start, period_end) BETWEEN 350 AND 380
          AND knowable <= ?
        ORDER BY period_end DESC, filed DESC, accession DESC LIMIT 1
        """,
        [cik, tag, unit, as_of],
    ))


def instant_on_or_before(con, cik: int, tag: str, as_of: date, latest_end: date, unit: str):
    """Most recent instant value with period_end <= latest_end, knowable on as_of."""
    return one(con.execute(
        """
        SELECT value, period_end, filed FROM facts
        WHERE cik = ? AND tag = ? AND unit = ? AND period_start IS NULL
          AND knowable <= ? AND period_end <= ?
        ORDER BY period_end DESC, filed DESC LIMIT 1
        """,
        [cik, tag, unit, as_of, latest_end],
    ))


def ciks_with_balance_sheet(con, as_of: date) -> list[int]:
    return [r[0] for r in con.execute(
        "SELECT DISTINCT cik FROM facts WHERE tag = 'AssetsCurrent' AND knowable <= ?",
        [as_of]).fetchall()]
