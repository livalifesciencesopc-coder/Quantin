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


def test_the_brake_holds_less_after_a_wild_month_and_keeps_what_was_recorded():
    i = pd.bdate_range("2025-01-01", "2027-03-31"); step = pd.Series(0.001, index=i); step["2027-01"] = 0.004                      # January swings four times as much as usual
    spy = (1 + step * [1 if k % 2 else -1 for k in range(len(i))]).cumprod(); share = lab.brake_share(spy); jan = pd.Period("2027-01", "M")
    assert share[jan - 1] == pytest.approx(1, abs=.02) and share[jan] == pytest.approx(1 / 16, rel=.05)
    days = i[i >= "2026-12-30"]; v6 = pd.Series([100 * 1.01 ** k for k in range(len(days))], index=days); b = lab.brake(v6, pd.Series(dtype=float), spy)
    assert b.index[0] == pd.Timestamp(lab.LATE) and b.iloc[0] == v6[lab.LATE] and b["2027-01-29"] == pytest.approx(v6["2027-01-29"], rel=.005)   # starts at v6's value, all in during January
    feb = b["2027-02"]; assert feb.iloc[-1] / feb.iloc[0] == pytest.approx((1 + .01 / 16) ** (len(feb) - 1), rel=.002)                              # one sixteenth of the rise in February
    assert b["2027-02-01"] / b["2027-01-29"] == pytest.approx(1 + .01 / 16 - 2 * lab.COST * 15 / 16, abs=2e-5)                                     # and the move is paid for
    again = lab.brake(v6, b[:"2027-02-10"] * 2, spy); assert again["2027-02-10"] == b["2027-02-10"] * 2 and again["2027-02-11"] == pytest.approx(b["2027-02-11"] * 2)
    bills = pd.Series(1.0001 ** pd.RangeIndex(len(i)), index=i); flat = lab.brake(v6 * 0 + 100, pd.Series(dtype=float), spy, bills)["2027-02"]
    assert flat.iloc[-1] / flat.iloc[0] == pytest.approx(1 + .0001 * 15 / 16 * (len(flat) - 1), rel=1e-4)                                          # the rest earns interest


def test_v6_with_the_bot_holds_a_fifth_of_what_the_bot_holds():
    days = pd.bdate_range("2027-01-01", "2027-01-15"); v6 = pd.Series(100.0, index=days); night = lambda d, h=26.7: pd.Timestamp(d) + pd.Timedelta(hours=h)      # 02:43 UTC, the night after day d
    def runs(h): return pd.DataFrame({"price": [100.0 if d < pd.Timestamp("2027-01-11") else 200.0 for d in days], "share": [0.0 if d < pd.Timestamp("2027-01-07") else 0.5 for d in days]}, index=[night(d, h) for d in days])
    b = runs(26.7); w = lab.withbot(v6, pd.Series(dtype=float), b); fee = (lab.COST + 0.003) * 0.1
    assert w.index[0] == pd.Timestamp(lab.LATE) and w["2027-01-07"] == 100 and w["2027-01-08"] == pytest.approx(100 * (1 - fee)) and w["2027-01-11"] == pytest.approx(w["2027-01-08"] * 1.1)      # Bitcoin doubles, a tenth of the fund is in it
    assert lab.withbot(v6, pd.Series(dtype=float), runs(22.7)).equals(w)                                                                                      # run from Dubai: 22:43 UTC the same day
    late = lab.withbot(v6, pd.Series(dtype=float), b.drop(night("2027-01-11"))); assert late["2027-01-11"] == late["2027-01-08"] and late["2027-01-12"] == pytest.approx(w["2027-01-12"])      # a night without a run is caught up
    grown = pd.Series(dtype=float)
    for k in range(2, len(days) + 1): grown = lab.withbot(v6[:k], grown, runs(22.7)[:k])                                                                       # night by night gives the same as all at once
    assert grown.to_numpy() == pytest.approx(w.to_numpy())
    again = lab.withbot(v6, w[:"2027-01-11"] * 2, b); assert again["2027-01-12"] == pytest.approx(w["2027-01-12"] * 2)
    none = lab.withbot(v6, pd.Series(dtype=float), pd.DataFrame({"price": [], "share": []}, index=pd.DatetimeIndex([]), dtype=float)); assert (none == 100).all()   # no bot, no Bitcoin
