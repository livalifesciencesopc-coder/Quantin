"""The filing inbox: classification, no duplicates, catch-up after a gap."""
import csv
import json
from datetime import date

from quantin.watch import digest


def doc(*rows):
    k = ("form", "filingDate", "items", "accessionNumber", "primaryDocument")
    return {"cik": "320193", "name": "Test Co", "filings": {"recent": {n: [r[i] for r in rows] for i, n in enumerate(k)}}}


A = ("8-K", "2026-12-28", "4.02,9.01", "0000-26-000001", "a.htm"); B = ("4", "2026-12-28", "", "0000-26-000002", "b.xml")
C = ("8-K", "2026-12-20", "5.02", "0000-26-000003", "c.htm"); E = ("8-K", "2026-11-01", "2.02", "0000-26-000004", "d.htm"); F = ("8-K", "2026-12-29", "7.01,9.01", "0000-26-000005", "e.htm")


def test_levels():
    assert digest.classify("8-K", ["4.02", "9.01"]) == ("serious", "past accounts can't be relied on")
    assert digest.classify("8-K", ["2.02", "2.06"])[0] == "serious" and digest.classify("8-K", ["2.02", "2.06"])[1].startswith("wrote down assets")
    assert digest.classify("8-K", ["5.02"])[0] == "look" and digest.classify("NT 10-K", [])[0] == "serious"
    assert digest.classify("8-K", ["7.01", "9.01"]) is None and digest.classify("4", []) is None


def test_inbox_grows_without_duplicates_and_catches_up(tmp_path):
    (tmp_path / "desk").mkdir(); (tmp_path / "paper").mkdir()
    (tmp_path / "paper/state.json").write_text(json.dumps({"ports": {"core": {"weights": {"TST": 1.0}}}}))
    go = lambda d, *rows: digest.run(tmp_path, "x@y.z", fetch=lambda c: doc(*rows), today=d, numbers={"TST": 320193})
    r = go(date(2026, 12, 30), F, A, B, C, E)
    assert r["new"] == 2 and [x["accession"] for x in r["serious"]] == ["0000-26-000001"]            # E is too old, B and F don't matter
    assert go(date(2026, 12, 30), F, A, B, C, E)["new"] == 0
    G = ("NT 10-K", "2027-01-05", "", "0000-27-000001", "g.htm")
    assert go(date(2027, 1, 20), G, F, A, B, C, E)["new"] == 1                                       # three weeks later, nothing missed
    rows = list(csv.DictReader(open(tmp_path / "desk/inbox.csv"))); assert len(rows) == 3
    page = (tmp_path / "desk/inbox.md").read_text(); assert "**TST** (held): past accounts can't be relied on" in page and "will miss the deadline" in page


def test_a_dead_connection_is_reported_not_hidden(tmp_path):
    """On 30 Dec 2026 every request failed on the Mac (no certificates) and the log only said 'could not read 83'."""
    import pytest
    (tmp_path / "desk").mkdir(); (tmp_path / "desk/watchlist.txt").write_text("\n".join(f"T{i:02d}" for i in range(12)))
    def dead(c): raise OSError("certificate verify failed")
    with pytest.raises(RuntimeError, match="certificate verify failed"): digest.run(tmp_path, "x@y.z", fetch=dead, today=date(2026, 12, 30), numbers={f"T{i:02d}": i + 1 for i in range(12)})
    assert not (tmp_path / "desk/inbox.csv").exists()


def test_every_fetch_uses_the_shared_opener():
    from pathlib import Path
    bad = [str(f) for f in Path("quantin").rglob("*.py") if "urlopen(" in f.read_text() and f.name != "net.py"]
    assert not bad


def test_only_trouble_is_kept_from_the_news_desks_other_companies(tmp_path):
    for d in ("desk", "news"): (tmp_path / d).mkdir()
    (tmp_path / "desk/watchlist.txt").write_text("TST\n"); (tmp_path / "news/universe.csv").write_text("ticker,rank\nTST,1\nOTH,300\nGONE,400\n")
    r = digest.run(tmp_path, "x@y.z", fetch=lambda c: doc(A, C), today=date(2026, 12, 30), numbers={"TST": 1, "OTH": 2})
    rows = {(x["ticker"], x["accession"][-1]) for x in csv.DictReader(open(tmp_path / "desk/inbox.csv"))}
    assert rows == {("TST", "1"), ("TST", "3"), ("OTH", "1")} and r["companies"] == 3 and r["failed"] == []           # GONE has left the market: nothing to report every night
    assert "the 1 companies Quantin follows closely, and bad news filed by 2 others" in (tmp_path / "desk/inbox.md").read_text()
