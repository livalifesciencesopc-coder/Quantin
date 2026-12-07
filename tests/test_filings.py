"""Filings index: SEC submissions files -> filings table, point-in-time."""
import json
from datetime import date

import pytest

from quantin import filings, store


def write_company(d, cik, recent, files=(), **meta):
    doc = {"cik": str(cik), "name": meta.get("name", f"Co {cik}"), "entityType": "operating",
           "sic": meta.get("sic", "3571"), "sicDescription": "Computers",
           "tickers": meta.get("tickers", ["CO"]), "exchanges": ["Nasdaq"],
           "stateOfIncorporation": "DE", "formerNames": [{"name": "Old Co", "from": "2001-01-01", "to": "2010-05-01"}],
           "filings": {"recent": recent, "files": [{"name": f} for f, _ in files]}}
    (d / f"CIK{cik:010d}.json").write_text(json.dumps(doc))
    for name, block in files:
        (d / name).write_text(json.dumps(block))


def block(rows):
    """rows: (accession, form, filed, report, items)"""
    return {"accessionNumber": [r[0] for r in rows], "form": [r[1] for r in rows],
            "filingDate": [r[2] for r in rows], "reportDate": [r[3] for r in rows],
            "items": [r[4] for r in rows]}


@pytest.fixture
def con():
    return store.connect(":memory:")


def test_loads_recent_and_overflow_and_entity(con, tmp_path):
    write_company(tmp_path, 42,
                  block([("a3", "8-K", "2015-3-2", "2015-02-27", "2.01,9.01"),
                         ("a2", "10-K", "2014-03-01", "2013-12-31", "")]),
                  files=[("CIK0000000042-submissions-001.json",
                          block([("a1", "10-Q", "2009-11-05", "2009-09-30", "")]))])
    found, n = filings.load(con, tmp_path, [42, 43])        # 43 has no file: skipped
    assert (found, n) == (1, 3)
    rows = con.execute("SELECT accession, form, filed, items, knowable FROM filings ORDER BY filed").fetchall()
    assert rows[0][:3] == ("a1", "10-Q", date(2009, 11, 5))
    assert rows[2][2] == date(2015, 3, 2)                  # unpadded date parsed
    assert rows[2][3] == "2.01,9.01" and rows[1][3] is None
    assert rows[2][4] == date(2015, 3, 3)                  # knowable the next day
    e = con.execute("SELECT name, sic, tickers, former_names FROM entities").fetchone()
    assert e[0] == "Co 42" and e[1] == 3571 and e[2] == "CO" and "Old Co" in e[3]


def test_point_in_time(con, tmp_path):
    write_company(tmp_path, 7, block([("x2", "15-12B", "2016-06-01", "", ""),
                                      ("x1", "8-K", "2016-05-01", "", "1.03")]))
    filings.load(con, tmp_path, [7])
    assert [r[0] for r in filings.filings_as_of(con, 7, date(2016, 5, 1))] == []        # filed that day: not yet
    assert [r[0] for r in filings.filings_as_of(con, 7, date(2016, 5, 2))] == ["8-K"]
    assert [r[0] for r in filings.filings_as_of(con, 7, date(2017, 1, 1))] == ["15-12B", "8-K"]
    assert [r[0] for r in filings.filings_as_of(con, 7, date(2017, 1, 1), ["8-K"])] == ["8-K"]


def test_reload_replaces_not_duplicates(con, tmp_path):
    write_company(tmp_path, 7, block([("x1", "8-K", "2016-05-01", "", "1.03")]))
    filings.load(con, tmp_path, [7])
    filings.load(con, tmp_path, [7])
    assert con.execute("SELECT count(*) FROM filings").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM entities").fetchone()[0] == 1


def test_malformed_file_is_skipped(con, tmp_path):
    (tmp_path / "CIK0000000009.json").write_text("{not json")
    write_company(tmp_path, 7, block([("x1", "8-K", "2016-05-01", "", "")]))
    assert filings.load(con, tmp_path, [9, 7]) == (1, 1)


def test_export_writes_parquet(tmp_path, monkeypatch):
    import types
    from quantin import cli
    db = tmp_path / "q.duckdb"
    c = store.connect(str(db))
    write_company(tmp_path, 7, block([("x1", "8-K", "2016-05-01", "", "1.03")]))
    filings.load(c, tmp_path, [7]); c.close()
    monkeypatch.setattr(cli, "DATA", tmp_path / "out")
    cli.cmd_export(types.SimpleNamespace(db=str(db)))
    import duckdb
    assert duckdb.sql(f"SELECT form FROM '{tmp_path}/out/filings.parquet'").fetchall() == [("8-K",)]
