"""Sharadar US price history (survivorship-bias-free), point-in-time.

Source files: the full-history bulk zips from api.sharadar.com (tickers, actions,
stocks), converted once to Parquet in data/sharadar/. The database only holds
views over those files, so nothing large is copied into quantin.duckdb.

Point-in-time rules:
- A price row is knowable after that day's close, so an as-of query uses rows
  with date <= as_of.
- Decisions may only use `closeunadj` (the price actually traded that day) and
  `volume`. `closeadj` is back-adjusted using dividends and splits that happen
  later, so it is used only to score outcomes (total return), never to decide.
- The tickers table is a current snapshot (sector, delisted flag, last price
  date). Its fields describing the future are outcome data, not decision data.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import duckdb

TABLES = ("tickers", "actions", "stocks")

# Corporate actions that end a listing, grouped into outcome reasons.
EXIT_REASONS = {
    "bankruptcyliquidation": "bankruptcy or liquidation",
    "regulatorydelisting": "delisted by the exchange",
    "voluntarydelisting": "voluntarily delisted",
    "delisted": "delisted (no reason given)",
}
ACQUIRED_PREFIX = "acquisition"   # acquisitionby, acquisitioncash, acquisitionstock, ...
MERGED = ("mergerto", "spacmerger")

# In Dec 2026 Sharadar renamed the labels in the tickers table. All our code uses the old codes.
OLD_LABELS = {"stocks": "SEP", "fundamentals": "SF1", "insiders": "SF2", "funds": "SFP"}
MIN_STOCKS = 15_000                 # the list has about 21,000 stocks and only grows


def normalise_tickers(path: Path) -> int:
    """Rewrite a tickers Parquet file with the old table labels. Returns the number of stocks; raises if they are missing."""
    con = duckdb.connect()
    case = " ".join(f"WHEN '{new}' THEN '{old}'" for new, old in OLD_LABELS.items())
    tmp = path.with_name(path.name + ".labels")
    con.execute(f"""COPY (SELECT * REPLACE (CASE "table" {case} ELSE "table" END AS "table") FROM read_parquet('{path}'))
        TO '{tmp}' (FORMAT PARQUET, COMPRESSION ZSTD)""")
    n = con.execute(f"""SELECT count(*) FROM read_parquet('{tmp}') WHERE "table" = 'SEP'""").fetchone()[0]
    if n < MIN_STOCKS:
        tmp.unlink()
        raise RuntimeError(f"tickers: only {n:,} stocks labelled SEP; Sharadar has probably renamed its labels again")
    os.replace(tmp, path)
    return n


def directory(data_dir: Path | str = "data") -> Path:
    return Path(data_dir) / "sharadar"


def convert(d: Path) -> dict[str, int]:
    """Turn each downloaded <table>_full.zip into <table>.parquet (streams; no big CSV on disk)."""
    out = {}
    for name in TABLES:
        z, pq = d / f"{name}_full.zip", d / f"{name}.parquet"
        if not z.exists():
            if pq.exists():          # zip already converted and cleaned up: keep the Parquet file
                out[name] = -1
                continue
            raise FileNotFoundError(f"{z} is missing; run scripts/sharadar_download.py first")
        if pq.exists() and pq.stat().st_mtime >= z.stat().st_mtime:
            out[name] = -1
            continue
        tmp = pq.with_suffix(".parquet.part")
        con = duckdb.connect()
        con.execute("SET memory_limit='2GB'; SET preserve_insertion_order=false")
        p = subprocess.Popen(["unzip", "-p", str(z)], stdout=subprocess.PIPE)
        saved = os.dup(0)
        os.dup2(p.stdout.fileno(), 0)
        try:
            con.execute(f"""COPY (SELECT * FROM read_csv('/dev/stdin', header=true, sample_size=200000))
                TO '{tmp}' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 1000000)""")
        finally:
            os.dup2(saved, 0)
            os.close(saved)
            p.wait()
        if name == "tickers":
            try:
                normalise_tickers(tmp)
            except RuntimeError:
                tmp.unlink(missing_ok=True); z.unlink()   # keep the existing, working file
                raise
        new_rows = con.execute(f"SELECT count(*) FROM read_parquet('{tmp}')").fetchall()[0][0]
        old_rows = con.execute(f"SELECT count(*) FROM '{pq}'").fetchall()[0][0] if pq.exists() else 0
        # A broken or cut-off zip must never replace good data: the table only grows over time.
        if p.returncode != 0 or new_rows == 0 or new_rows < 0.98 * old_rows:
            tmp.unlink(missing_ok=True); z.unlink()
            raise RuntimeError(f"{name}: the downloaded zip looks broken ({new_rows:,} rows, unzip exit {p.returncode}; "
                               f"existing file has {old_rows:,}). Kept the existing file; deleted the bad zip.")
        os.replace(tmp, pq)
        out[name] = new_rows
        z.unlink()                   # the zip is not needed once converted (about 1 GB)
    return out


def register(con: duckdb.DuckDBPyConnection, d: Path) -> None:
    """Create views over the Parquet files. Safe to call repeatedly."""
    for name in TABLES:
        if not (d / f"{name}.parquet").exists():
            raise FileNotFoundError(f"{d / name}.parquet missing; run `python -m quantin sharadar` first")
    con.execute(f"""CREATE OR REPLACE VIEW sharadar_tickers AS
        SELECT permaticker, ticker, name, exchange, isdelisted = 'Y' AS delisted, category,
               siccode, sicsector, sicindustry, famaindustry, location, currency,
               firstpricedate, lastpricedate,
               TRY_CAST(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) AS cik
        FROM '{d / "tickers.parquet"}' WHERE "table" = 'SEP'""")
    con.execute(f"CREATE OR REPLACE VIEW sharadar_actions AS SELECT * FROM '{d / 'actions.parquet'}'")
    con.execute(f"""CREATE OR REPLACE VIEW sharadar_prices AS
        SELECT ticker, date, open, high, low, close, volume, closeadj, closeunadj FROM '{d / "stocks.parquet"}'""")


@dataclass(frozen=True)
class Quote:
    ticker: str
    date: date            # last trading day on or before as_of
    price: float          # closeunadj: what it actually traded at
    volume: float
    avg_dollar_volume: float | None   # mean closeunadj*volume over the prior ~21 trading days


def security_for(con, cik: int, as_of: date) -> str | None:
    """The common-stock ticker for a company that was trading on as_of.
    Prefers the primary or only class; skips preferreds."""
    rows = con.execute("""
        SELECT ticker FROM sharadar_tickers
        WHERE cik = ? AND category ILIKE '%Common Stock%' AND category NOT ILIKE '%Preferred%'
          AND firstpricedate <= ? AND (lastpricedate IS NULL OR lastpricedate >= ?)
        ORDER BY (category ILIKE '%Secondary Class%'), firstpricedate, ticker""",
        [cik, as_of, as_of - timedelta(days=10)]).fetchall()
    return rows[0][0] if rows else None


def quote(con, ticker: str, as_of: date, max_stale_days: int = 10) -> Quote | None:
    rows = con.execute("""
        SELECT date, closeunadj, volume FROM sharadar_prices
        WHERE ticker = ? AND date <= ? AND date > ? ORDER BY date DESC LIMIT 21""",
        [ticker, as_of, as_of - timedelta(days=45)]).fetchall()
    if not rows or (as_of - rows[0][0]).days > max_stale_days:
        return None
    dv = [r[1] * r[2] for r in rows if r[1] is not None and r[2] is not None]
    return Quote(ticker, rows[0][0], rows[0][1], rows[0][2], sum(dv) / len(dv) if dv else None)


@dataclass(frozen=True)
class Outcome:
    ticker: str
    start: date
    end: date                 # requested end, or the last trading day if it stopped trading first
    total_return: float | None   # dividends reinvested, from closeadj
    stopped_trading: bool
    exit_action: str | None   # Sharadar action that ended the listing, if any
    exit_reason: str | None   # grouped: acquired, merged, bankruptcy or liquidation, ...
    exit_value: float | None  # cash/stock value per share from the action, when given


def _exit(con, ticker: str, after: date, before: date):
    rows = con.execute("""
        SELECT action, value FROM sharadar_actions
        WHERE ticker = ? AND date > ? AND date <= ?
          AND ((action LIKE 'acquisition%' AND action <> 'acquisitionof') OR action IN ('mergerto','spacmerger','bankruptcyliquidation',
               'regulatorydelisting','voluntarydelisting','delisted'))
        ORDER BY date DESC""", [ticker, after, before]).fetchall()
    if not rows:
        return None, None, None
    # A specific reason beats the generic 'delisted' row that often accompanies it.
    rows.sort(key=lambda r: r[0] == "delisted")
    action, value = rows[0]
    if action.startswith(ACQUIRED_PREFIX):
        reason = "acquired"
    elif action in MERGED:
        reason = "merged"
    else:
        reason = EXIT_REASONS[action]
    return action, reason, value


def outcome(con, ticker: str, start: date, end: date) -> Outcome | None:
    """Total return from the last close on or before `start` to the last close on or before `end`.
    If the stock stopped trading in between, the return runs to its last trade and the
    delisting action says why. A bankruptcy's last trade can overstate what holders got."""
    first = con.execute("""SELECT date, closeadj FROM sharadar_prices
        WHERE ticker = ? AND date <= ? AND date > ? ORDER BY date DESC LIMIT 1""",
        [ticker, start, start - timedelta(days=10)]).fetchall()
    if not first:
        return None
    last = con.execute("""SELECT date, closeadj FROM sharadar_prices
        WHERE ticker = ? AND date <= ? AND date >= ? ORDER BY date DESC LIMIT 1""",
        [ticker, end, first[0][0]]).fetchall()
    d0, p0 = first[0]
    d1, p1 = last[0]
    stopped = (end - d1).days > 10
    action, reason, value = _exit(con, ticker, d0, end) if stopped else (None, None, None)
    tr = (p1 / p0 - 1) if p0 else None
    return Outcome(ticker, d0, d1, tr, stopped, action, reason, value)
