"""The forward lab: value paths, append-only history, and the rules reproduce the research."""
from pathlib import Path

import pandas as pd
import pytest

from quantin import core, lab

D = pd.bdate_range("2026-09-28", "2027-04-09")


def prices():
    a = pd.Series([100 * 1.001 ** i for i in range(len(D))], D); b = pd.Series(100.0, D)
    return pd.DataFrame({"A": a, "B": b})


def test_weights_drift_and_a_check_costs_money():
    px = prices(); t = {"2026-09-30": {"A": 0.5, "B": 0.5}, "2027-03-31": {"B": 1.0}}
    s, w = lab.path(t, px, "2026-12-30", cost=0.001)
    a0 = px.A[pd.Timestamp("2026-09-30")]; s0 = pd.Timestamp("2026-12-30"); c = pd.Timestamp("2027-03-31")
    wa = px.A[s0] / a0 / (px.A[s0] / a0 + 1)                                   # drifted from half and half at the last check
    before = wa * px.A[c] / px.A[s0] + (1 - wa); share = wa * px.A[c] / px.A[s0] / before
    assert s.index[0] == s0 and s.iloc[0] == 1.0
    assert s.iloc[-1] == pytest.approx(before * (1 - 0.001 * 2 * share)) and w == {"B": 1.0}


def test_not_started_yet():
    s, w = lab.path({"2026-09-30": {"A": 1.0}}, prices()[:"2026-12-01"], "2026-12-30")
    assert s.empty and w == {}


needs_data = pytest.mark.skipif(not Path("data/earnings_panel.csv").exists() or not Path("data/sandbox_v4/2026-09-30/key.csv").exists(), reason="needs the local data folder")


@needs_data
def test_rules_reproduce_the_research():
    ar = core.build("2026-11-16"); checks = core.run(ar); i = ar.DATES.index("2026-09-30")
    assert set(lab.choose("eight", ar, checks, i)) == {"AMZN", "COST", "GOOGL", "LRCX", "MA", "META", "MSFT", "NVDA"}
    assert set(lab.choose("mega8", ar, checks, i)) == {"AAPL", "AMZN", "AVGO", "GOOGL", "META", "MSFT", "NVDA", "TSLA"}
    assert lab.choose("v6", ar, checks, i) == checks[i]["weights"]
    if Path(lab.LEDGER).exists(): assert len(lab.choose("gurus", ar, checks, i)) == 14


@needs_data
def test_history_only_gets_new_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "ROOT", tmp_path / "lab"); (tmp_path / "lab").mkdir()
    lab.update("2026-11-13", start="2026-11-02"); a = (tmp_path / "lab/history.csv").read_text()
    lab.update("2026-11-13", start="2026-11-02"); assert (tmp_path / "lab/history.csv").read_text() == a
    lab.update("2026-11-16", start="2026-11-02"); b = (tmp_path / "lab/history.csv").read_text()
    assert b.startswith(a) and b.count("\n") == a.count("\n") + 1 and "2026-11-16" in b
    assert "Forward lab" in (tmp_path / "lab/report.md").read_text()
