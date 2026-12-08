import pandas as pd
import pytest

from quantin import desk


def _px():
    d = pd.bdate_range("2027-01-01", periods=300)
    up = pd.Series(range(100, 400), index=d, dtype=float)          # rises fast
    flat = pd.Series(100.0, index=d)
    return pd.DataFrame({"UP": up, "FLAT": flat}), pd.Series(range(100, 400), index=d, dtype=float) * 0 + pd.Series(
        [100 + i * 0.1 for i in range(300)], index=d)


def test_market_score_direction():
    px, spy = _px()
    calls = [dict(id="R001", made="2027-01-04", action="avoid", ticker="UP"),
             dict(id="U001", made="2027-01-04", action="own", ticker="UP"),
             dict(id="R002", made="2027-01-04", action="avoid", ticker="FLAT")]
    ms = desk.market_scores(calls, px, spy).set_index("id")
    assert ms.loc["U001", "right"] and not ms.loc["R001", "right"] and ms.loc["R002", "right"]
    assert ms.loc["R001", "start"] == "2027-01-05"          # first close after the call, never the call day
    assert ms.complete.all()                                # 300 business days is more than 12 months


def test_overlay_vetoing_a_loser_helps():
    px, spy = _px()
    core_value = px["UP"] * 0.5 + px["FLAT"] * 0.5
    calls = [dict(id="R001", made="2027-01-04", resolves_by="2028-01-04", action="avoid", ticker="FLAT", probability="0.7")]
    ov = desk.overlay(calls, core_value, {"FLAT": 0.5, "UP": 0.5}, px, desk.CONFIG)
    assert ov.iloc[-1] > 1.0                                # dropping the flat stock beats the core


def test_add_refuses_backdating_and_thin_calls(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError):
        desk.add("redflag", "X", 0.7, "p", "2099-01-01", "too short", "link", made="2000-01-01", commit=False)
    with pytest.raises(ValueError):
        desk.add("redflag", "X", 0.7, "p", "2099-01-01", "too short", "link", commit=False)
    r = desk.add("redflag", "x", 0.7, "cuts guidance", "2099-01-01", " ".join(["word"] * 15), "https://sec.gov", commit=False)
    assert r["id"] == "R001" and r["ticker"] == "X" and r["action"] == "avoid"
    desk.resolve("R001", True, "it did", commit=False)
    with pytest.raises(ValueError):
        desk.resolve("R001", False, "again", commit=False)
