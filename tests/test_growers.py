"""The fast-grower list keeps every verdict, refreshes the numbers and adds new names as unread."""
import csv

import pandas as pd
import pytest

from quantin import growers


def _fit(*names):
    return pd.DataFrame([dict(ticker=t, name=f"{t} INC", industry="Software", mcap=5.0, g3=0.2 + i / 100, g1=0.1, roc=0.3 if i else 9.99, ev_ebit=20.0, high=0.5, fy=pd.Timestamp("2026-12-31")) for i, t in enumerate(names)])


def test_update_keeps_verdicts(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path); (tmp_path / "desk").mkdir()
    with open("desk/candidates.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["ticker", "company", "added", "status", "note"]); w.writerows([["OLD", "Old Co", "2026-12-29", "pass", "too dear"], ["GONE", "Gone Co", "2026-12-29", "watch", "one customer"], ["SAME", "Same Co", "2026-12-29", "unread", ""]])
    many = [f"N{i}" for i in range(12)]; monkeypatch.setattr(growers, "profile", lambda end=None: _fit("OLD", "SAME", *many))
    assert growers.update(today="2027-01-30") == many
    r = {x["ticker"]: x for x in csv.DictReader(open("desk/candidates.csv"))}
    assert r["OLD"]["status"] == "pass" and r["OLD"]["note"] == "too dear" and r["OLD"]["added"] == "2026-12-29" and r["OLD"]["return_on_capital"].startswith("over 500%")
    assert r["GONE"]["status"] == "watch" and r["N3"]["status"] == "unread" and r["N3"]["added"] == "2027-01-30"
    monkeypatch.setattr(growers, "profile", lambda end=None: _fit("A"))
    with pytest.raises(RuntimeError): growers.update()
    assert len(list(csv.DictReader(open("desk/candidates.csv")))) == 15
