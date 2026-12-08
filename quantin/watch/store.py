"""Small SQLite store: events seen, AI spend, reviews and calls per day, key-value state."""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, ts REAL, source TEXT, ticker TEXT, kind TEXT,
  title TEXT, url TEXT, level TEXT, outcome TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS spend (ts REAL, month TEXT, model TEXT, purpose TEXT, usd REAL,
  input_tokens INTEGER, output_tokens INTEGER, searches INTEGER);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
"""


def _month(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).strftime("%Y-%m")


def _day(ts: float | None = None) -> str:
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).strftime("%Y-%m-%d")


class Store:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:": Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(path), check_same_thread=False)
        self.con.executescript(SCHEMA)

    # events -------------------------------------------------------------
    def seen(self, event_id: str) -> bool:
        return self.con.execute("SELECT 1 FROM events WHERE id=?", (event_id,)).fetchone() is not None

    def add_event(self, ev: dict, level: str) -> None:
        self.con.execute("INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (ev["id"], time.time(), ev["source"], ev.get("ticker"), ev.get("kind"), ev.get("title", "")[:500],
                          ev.get("url"), level, None, json.dumps(ev.get("extra", {}))[:4000]))
        self.con.commit()

    def set_outcome(self, event_id: str, outcome: str) -> None:
        self.con.execute("UPDATE events SET outcome=? WHERE id=?", (outcome[:1000], event_id)); self.con.commit()

    def count_today(self, outcome_prefix: str) -> int:
        start = datetime.strptime(_day(), "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
        return self.con.execute("SELECT count(*) FROM events WHERE ts>=? AND outcome LIKE ?",
                                (start, outcome_prefix + "%")).fetchone()[0]

    # spend --------------------------------------------------------------
    def add_spend(self, model: str, purpose: str, usd: float, inp: int, out: int, searches: int) -> None:
        self.con.execute("INSERT INTO spend VALUES (?,?,?,?,?,?,?,?)", (time.time(), _month(), model, purpose, usd, inp, out, searches))
        self.con.commit()

    def month_spend(self) -> float:
        return self.con.execute("SELECT coalesce(sum(usd),0) FROM spend WHERE month=?", (_month(),)).fetchone()[0]

    # key-value ----------------------------------------------------------
    def get(self, k: str, default=None):
        r = self.con.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    def put(self, k: str, v) -> None:
        self.con.execute("INSERT OR REPLACE INTO kv VALUES (?,?)", (k, json.dumps(v))); self.con.commit()
