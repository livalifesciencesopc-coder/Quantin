"""The SEC filings index: every filing every company made, with its date.

Source: SEC's bulk submissions files, downloaded with edgartools
(`python -m quantin download --filings`). One JSON file per company,
`CIK##########.json`, holding its most recent filings, plus overflow files
(`CIK##########-submissions-001.json`, ...) for older ones.

What the sandbox uses this for:
  - why a company stopped filing: takeover, bankruptcy, going private,
    deregistration (exit reasons, from the last filings it made);
  - dated events for the reason types: 8-K items, SC 13D, tender offers,
    insider trades (Form 4), late-filing notices (NT 10-K), Form 25.

Point-in-time: a filing is knowable the day after its filing date, the same
rule as for financial facts.

The bulk folder holds about a million files. Never list it: open each
company's file by name, for the companies we care about.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .dates import knowable_on, parse_date

SCHEMA = """
CREATE TABLE IF NOT EXISTS filings (
    cik        BIGINT  NOT NULL,
    accession  VARCHAR NOT NULL,
    form       VARCHAR NOT NULL,
    filed      DATE    NOT NULL,
    report_date DATE,
    items      VARCHAR,            -- 8-K item numbers, e.g. '2.01,9.01'
    knowable   DATE    NOT NULL    -- filed + 1 day
);
CREATE TABLE IF NOT EXISTS entities (
    cik          BIGINT PRIMARY KEY,
    name         VARCHAR,
    entity_type  VARCHAR,          -- operating, other, ...
    sic          INTEGER,
    sic_desc     VARCHAR,
    tickers      VARCHAR,
    exchanges    VARCHAR,
    state_of_incorporation VARCHAR,
    former_names VARCHAR           -- JSON list of {name, from, to}
);
"""

_COLUMNS = ("accessionNumber", "form", "filingDate", "reportDate", "items")


def init(con) -> None:
    con.execute(SCHEMA)


def _rows(cik: int, block: dict) -> list[tuple]:
    """Filings from one columnar block (the 'recent' block or an overflow file)."""
    cols = {c: block.get(c) or [] for c in _COLUMNS}
    n = len(cols["accessionNumber"])
    out = []
    for i in range(n):
        filed = parse_date(cols["filingDate"][i]) if i < len(cols["filingDate"]) else None
        form = cols["form"][i] if i < len(cols["form"]) else None
        if filed is None or not form:
            continue
        report = cols["reportDate"][i] if i < len(cols["reportDate"]) else None
        items = cols["items"][i] if i < len(cols["items"]) else None
        out.append((cik, cols["accessionNumber"][i], form, filed,
                    parse_date(report) if report else None, items or None,
                    knowable_on(filed)))
    return out


def read_company(directory: Path, cik: int) -> tuple[dict | None, list[tuple]]:
    """(entity details, filings) for one company, or (None, []) if no file."""
    main = directory / f"CIK{cik:010d}.json"
    if not main.exists():
        return None, []
    doc = json.loads(main.read_bytes())
    filings_doc = doc.get("filings") or {}
    rows = _rows(cik, filings_doc.get("recent") or {})
    for extra in filings_doc.get("files") or []:
        p = directory / extra.get("name", "")
        if extra.get("name") and p.exists():
            rows += _rows(cik, json.loads(p.read_bytes()))
    sic = doc.get("sic")
    entity = {
        "cik": cik,
        "name": doc.get("name"),
        "entity_type": doc.get("entityType"),
        "sic": int(sic) if sic and str(sic).isdigit() else None,
        "sic_desc": doc.get("sicDescription"),
        "tickers": ",".join(t for t in (doc.get("tickers") or []) if t),
        "exchanges": ",".join(e for e in (doc.get("exchanges") or []) if e),
        "state_of_incorporation": doc.get("stateOfIncorporation"),
        "former_names": json.dumps(doc.get("formerNames") or []),
    }
    return entity, rows


def load(con, directory: Path, ciks: list[int], progress_every: int = 2000) -> tuple[int, int]:
    """Replace the filings index for `ciks`. Returns (companies found, filings)."""
    init(con)
    found = total = 0
    entities, batch = [], []

    def flush():
        nonlocal batch, entities
        if batch:
            df = pd.DataFrame(batch, columns=["cik", "accession", "form", "filed",
                                              "report_date", "items", "knowable"])
            con.register("incoming_filings", df)
            con.execute("INSERT INTO filings SELECT * FROM incoming_filings")
            con.unregister("incoming_filings")
        if entities:
            df = pd.DataFrame(entities)
            con.register("incoming_entities", df)
            con.execute("""INSERT OR REPLACE INTO entities
                SELECT cik, name, entity_type, sic, sic_desc, tickers, exchanges,
                       state_of_incorporation, former_names FROM incoming_entities""")
            con.unregister("incoming_entities")
        batch, entities = [], []

    con.execute("DELETE FROM filings WHERE list_contains(?, cik)", [list(ciks)])
    for i, cik in enumerate(ciks, 1):
        try:
            entity, rows = read_company(directory, cik)
        except (ValueError, OSError) as e:
            print(f"  skipped CIK {cik}: {e}")
            continue
        if entity is None:
            continue
        found += 1
        total += len(rows)
        entities.append(entity)
        batch += rows
        if len(batch) > 200_000:
            flush()
        if progress_every and i % progress_every == 0:
            print(f"  filings index: {i:,}/{len(ciks):,} companies, {total:,} filings")
    flush()
    return found, total


def filings_as_of(con, cik: int, as_of, forms: list[str] | None = None):
    """Filings knowable on `as_of`, newest first: (form, filed, items, accession)."""
    sql = "SELECT form, filed, items, accession FROM filings WHERE cik = ? AND knowable <= ?"
    params = [cik, as_of]
    if forms:
        sql += " AND list_contains(?, form)"
        params.append(forms)
    return con.execute(sql + " ORDER BY filed DESC, accession DESC", params).fetchall()
