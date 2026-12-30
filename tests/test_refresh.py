"""Accounts updates never lose data, and due checks are found."""
import duckdb
import pytest

from quantin import core, refresh


def _db(path, rows):
    c = duckdb.connect(str(path)); c.execute("CREATE TABLE facts (cik BIGINT, v DOUBLE)"); c.executemany("INSERT INTO facts VALUES (?, ?)", rows); c.close()


def test_new_facts_replace_old_only_when_complete(tmp_path):
    old = [(k % 50, 1.0) for k in range(1000)]
    _db(tmp_path / "main.db", old); _db(tmp_path / "good.db", old + [(99, 2.0)]); _db(tmp_path / "short.db", old[:900])
    read = lambda: duckdb.connect(str(tmp_path / "main.db")).execute("SELECT count(*), max(v) FROM facts").fetchall()[0]
    with pytest.raises(RuntimeError): refresh.swap_facts(tmp_path / "short.db", str(tmp_path / "main.db"))
    assert read() == (1000, 1.0)
    assert refresh.swap_facts(tmp_path / "good.db", str(tmp_path / "main.db")) == 1001 and read() == (1001, 2.0)


def test_a_check_is_due_once_its_day_has_passed_and_has_a_price(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "SCREENS", tmp_path)
    for y in range(2012, 2027):
        for md in ("03-31", "09-30"): (tmp_path / f"{y}-{md}").mkdir(); (tmp_path / f"{y}-{md}" / "key.csv").write_text("x")
    monkeypatch.setattr(core, "latest_price_date", lambda: "2027-04-01")
    assert refresh.checks_due("2027-03-31") == [] and refresh.checks_due("2027-04-02") == ["2027-03-31"]
    monkeypatch.setattr(core, "latest_price_date", lambda: "2027-03-30")
    assert refresh.checks_due("2027-04-02") == []
