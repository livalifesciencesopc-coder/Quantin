"""The news desk: what sets it off, what a ruling leads to, and that trades never use tomorrow's price."""
import csv
import json
from datetime import date, datetime, timezone

import numpy as np
import pandas as pd
import pytest

from quantin import core, dashboard, news, paper
from quantin.watch import casefile, nightly
from quantin.watch.store import Store
from tests.test_watch import FakeClient, repo  # noqa: F401

DAYS = pd.bdate_range("2026-12-31", periods=160)
GOOD = dict(verdict="scare", sure=.8, news="A bill may limit sales to China", why="Only 16% of sales are in China and orders are at a record, so profit should hold up.", wrong_if="Profit falls by half", sources="10-Q")


def _v(n, made, ticker, verdict, action): return dict(id=f"N{n:03d}", made=made, ticker=ticker, verdict=verdict, action=action, sure="0.80", note="")


def _px(**cols): return pd.DataFrame({"SPY": 100.0, **{k: np.full(len(DAYS), 100.0) if np.isscalar(v) else v for k, v in cols.items()}}, index=DAYS)


def test_a_sudden_fall_is_ten_points_in_a_day_and_the_first_in_sixty():
    i = pd.bdate_range("2026-06-01", periods=120); spy = pd.Series(100.0, index=i); spy.iloc[115:] = 99.0
    def path(*drops):
        s = np.full(120, 100.0)
        for k, x in drops: s[k:] *= 1 + x
        return s
    px = pd.DataFrame(dict(A=path((115, -.12)), B=path((115, -.09)), C=path((80, -.2), (115, -.2)), D=path((20, -.2), (115, -.2)), E=path((105, -.2))), index=i)
    assert [(x["ticker"], x["day"], x["fall"]) for x in news.falls(px, spy)] == [("D", str(i[115])[:10], -.19), ("A", str(i[115])[:10], -.11)]         # B too small, C fell before, E too long ago


@pytest.mark.parametrize("verdict, sure, fall, want", [("scare", .8, -.12, "buy"), ("scare", .8, -.02, "none"), ("scare", .6, -.12, "none"), ("problem", .7, -.01, "short"), ("problem", .6, -.3, "none"), ("neither", .9, -.3, "none")])
def test_what_a_ruling_leads_to(verdict, sure, fall, want):
    action, note = news.act(verdict, sure, fall); assert action == want and bool(note) == (want == "none")


def test_rulings_are_checked_numbered_and_kept(tmp_path):
    a = news.record(GOOD, "cdns", "Cadence", ["CDNS-2026-12-22"], -.135, root=tmp_path); b = news.record({**GOOD, "verdict": "neither", "sure": "?"}, "XYZ", fall=-.2, root=tmp_path)
    assert (a["id"], a["ticker"], a["action"], b["id"], b["action"], b["sure"]) == ("N001", "CDNS", "buy", "N002", "none", "0.50") and len(news._read(tmp_path / "news/verdicts.csv")) == 2
    for bad in ({"verdict": "maybe"}, {"sure": .3}, {"why": "because"}, {"sources": ""}):
        with pytest.raises(ValueError): news.record({**GOOD, **bad}, "CDNS", fall=-.2, root=tmp_path)


def test_trades_open_at_the_first_close_after_the_ruling():
    assert news.first_close("2027-01-01T01:00:00Z", DAYS) == 1                       # at night: that day's close
    assert news.first_close("2027-01-01T19:59:00Z", DAYS) == 1 and news.first_close("2027-01-01T20:01:00Z", DAYS) == 2 and news.first_close("2030-01-01T00:00:00Z", DAYS) is None
    px = _px(A=np.r_[100.0, 90.0, np.full(158, 99.0)]); fund = pd.Series(50.0, index=DAYS)
    h, t = news.simulate([_v(1, "2027-01-01T01:00:00Z", "A", "scare", "buy")], px, fund)
    assert t[0]["opened"] == "2027-01-01" and abs(t[0]["now"] - .1) < 1e-9 and h.with_desk.iloc[1] < 100                    # the fall on the first day is not ours, the rise after it is
    assert abs(h.with_desk.iloc[2] - 100 * (1 + news.BUY * .1 - 2 * news.COST * news.BUY)) < 1e-6 and (h.fund == 100).all()


def test_the_desk_earns_the_gap_to_the_fund_not_the_market():
    up = 100 * 1.001 ** np.arange(160); px = _px(A=up, B=up); px["SPY"] = up; fund = pd.Series(up, index=DAYS)
    h, t = news.simulate([_v(1, "2027-01-01T01:00:00Z", "A", "scare", "buy"), _v(2, "2027-01-01T01:00:00Z", "B", "problem", "short")], px, fund)
    assert -.02 < h.with_desk.iloc[20] / h.fund.iloc[20] * 100 - 100 < 0 and abs(t[0]["rel"]) < 1e-9 and abs(t[1]["rel"]) < 1e-9     # everything rises alike: only costs are left


def test_shorts_gain_from_falls_stop_after_a_rise_of_half_and_all_trades_end_after_six_months():
    px = _px(A=np.r_[100.0, 100.0, np.full(158, 80.0)], B=np.r_[100.0, 100.0, 100.0, 155.0, 160.0, np.full(155, 50.0)], C=100.0); fund = pd.Series(1.0, index=DAYS); m = "2027-01-01T01:00:00Z"
    h, t = news.simulate([_v(1, m, "A", "problem", "short"), _v(2, m, "B", "problem", "short"), _v(3, m, "C", "scare", "buy")], px, fund); a, b, c = t
    assert a["status"] == "closed" and a["why"] == "six months are up" and a["closed"] == str(DAYS[1 + news.HOLD])[:10] == c["closed"] and abs(a["rel"] - .2) < 1e-9
    assert b["closed"] == str(DAYS[4])[:10] and "50%" in b["why"] and abs(b["now"] - .6) < 1e-9                             # seen at 155, covered at the next close
    assert abs(h.with_desk.iloc[2] - 100 * (1 + .2 * news.SHORT)) < .02 and h.with_desk.iloc[-1] == h.with_desk.iloc[135]


def test_a_ruling_that_disagrees_ends_the_trade_and_there_is_a_limit():
    many = [f"S{i}" for i in range(news.ROOM + 2)]; px = _px(**{k: 100.0 for k in ["A", *many]}); fund = pd.Series(1.0, index=DAYS[:60]); m = "2027-01-01T01:00:00Z"
    h, t = news.simulate([_v(1, m, "A", "scare", "buy"), _v(2, "2027-01-11T01:00:00Z", "A", "problem", "short"), _v(3, "2027-01-12T01:00:00Z", "A", "problem", "short")], px, fund)
    assert [(x["side"], x["status"]) for x in t] == [("buy", "closed"), ("short", "open")] and t[0]["closed"] == t[1]["opened"] == "2027-01-11"
    h, t = news.simulate([_v(i, m, k, "scare", "buy") for i, k in enumerate(many)] + [_v(99, "2030-01-01T00:00:00Z", "A", "scare", "buy"), _v(98, m, "ZZZ", "scare", "buy")], px, fund)
    s = {x["id"]: x["status"] for x in t}; assert sum(x == "open" for x in s.values()) == news.ROOM and s[f"N{news.ROOM:03d}"].startswith("no room") and s["N099"] == "opens at the next close" and s["N098"].startswith("no price")


def test_rulings_are_scored_against_the_market_even_without_a_trade():
    px = _px(A=np.linspace(100, 120, 160), B=np.linspace(100, 120, 160)); m = "2027-01-01T01:00:00Z"
    r = {x["id"]: x for x in news.marks([_v(1, m, "A", "scare", "none"), _v(2, m, "B", "problem", "none"), _v(3, m, "A", "neither", "none"), _v(4, "2027-07-01T01:00:00Z", "A", "scare", "none")], px)}
    assert r["N001"]["right"] and r["N001"]["done"] and not r["N002"]["right"] and "N003" not in r and not r["N004"]["done"]


def _files(root, shocks=(), inbox=()):
    (root / "news").mkdir(exist_ok=True)
    with open(root / "news/shocks.csv", "w", newline="") as f: w = csv.writer(f); w.writerow(news.SHOCK_F); w.writerows(shocks)
    with open(root / "desk/inbox.csv", "w", newline="") as f: w = csv.writer(f); w.writerow("filed ticker company form items level what url accession".split()); w.writerows(inbox)


SHOCKS = [["XYZ-2026-12-28", "2026-12-28", "XYZ", "XYZ Co", -.15, -.14, .01, 12, 0, "2026-12-29"], ["AAPL-2026-12-22", "2026-12-22", "AAPL", "Apple", -.11, -.12, -.01, 2, .2, "2026-12-29"], ["OLD-2026-11-02", "2026-11-02", "OLD", "Old Co", -.3, -.3, 0, 90, 0, "2026-11-03"]]
INBOX = [["2026-12-29", "AAPL", "Apple", "8-K", "2.06", "serious", "wrote down assets", "u1", "0001"], ["2026-12-29", "NVDA", "Nvidia", "NT 10-Q", "", "serious", "will miss the deadline", "u2", "0002"], ["2026-12-29", "NVDA", "Nvidia", "8-K", "5.02", "look", "an executive left", "u3", "0003"], ["2026-12-01", "NVDA", "Nvidia", "8-K", "4.02", "serious", "x", "u4", "0004"]]


def test_waiting_news_is_one_event_per_company_ours_first(repo):
    _files(repo, SHOCKS, INBOX); w = news.waiting(repo, date(2026, 12, 30))
    assert [(x["ticker"], x["triggers"]) for x in w] == [("AAPL", ["AAPL-2026-12-22", "0001"]), ("NVDA", ["0002"]), ("XYZ", ["XYZ-2026-12-28"])] and "wrote down assets" in w[0]["extra"]["summary"] and w[1]["fall"] is None
    news.record(GOOD, "AAPL", triggers=w[0]["triggers"], fall=w[0]["fall"], root=repo); assert [x["ticker"] for x in news.waiting(repo, date(2026, 12, 30))] == ["NVDA", "XYZ"]


def test_nightly_rules_on_bad_news_first_and_acts(repo, monkeypatch):
    monkeypatch.setattr(casefile, "filing_text", lambda *a, **k: "text"); monkeypatch.setattr(casefile, "bond_context", lambda: ""); monkeypatch.setattr(casefile, "price_context", lambda *a: ""); monkeypatch.setattr(news, "worst_day", lambda t: -.01)
    _files(repo, SHOCKS, INBOX); c = FakeClient(); st = Store(":memory:"); r = nightly.run(repo, client=c, store=st, today=date(2026, 12, 30), log=lambda *a: None); rows = news._read(repo / "news/verdicts.csv")
    assert [t for t, _ in r["trials"]] == ["AAPL", "NVDA", "XYZ"] and c.calls[:3] == ["prosecutor", "defender", "judge"] and not r["error"]
    assert [(x["ticker"], x["action"]) for x in rows] == [("AAPL", "buy"), ("NVDA", "none"), ("XYZ", "buy")] and "no discount" in rows[1]["note"]
    assert r["reviewed"] == [] or all(t == "NVDA" for t, _ in r["reviewed"])                       # the late report went to the desk, only the resignation may go to the council
    text = next((repo / "desk/deliberations").glob("*AAPL*")).read_text(); assert all(s in text for s in ("## Prosecutor", "## Defender", "## Judge"))
    assert nightly.run(repo, client=c, store=st, today=date(2026, 12, 30), log=lambda *a: None)["trials"] == []


def test_an_answer_that_cannot_be_used_means_no_trade(repo, monkeypatch):
    monkeypatch.setattr(casefile, "bond_context", lambda: ""); _files(repo, SHOCKS[:1]); nightly.run(repo, client=FakeClient(seats={"judge": {"verdict": "scare"}}), store=Store(":memory:"), today=date(2026, 12, 30), log=lambda *a: None)
    r = news._read(repo / "news/verdicts.csv"); assert r[0]["verdict"] == "neither" and r[0]["action"] == "none" and "could not be used" in r[0]["why"]


@pytest.fixture
def prices(tmp_path, monkeypatch):
    """A fund that rises 1% a day from the start, a stock that doubles on its second day."""
    monkeypatch.chdir(tmp_path); i = DAYS[:6]; p = _px(CDNS=np.r_[100.0, 100.0, np.full(158, 110.0)]); box = {"end": "2026-12-30"}
    monkeypatch.setattr(core, "latest_price_date", lambda: box["end"]); monkeypatch.setattr(core, "build", lambda end: None); monkeypatch.setattr(core, "run", lambda ar: [])
    monkeypatch.setattr(core, "daily_value", lambda c, end: pd.Series(1.01 ** np.arange(6), index=i)[:end]); monkeypatch.setattr(paper, "_spy", lambda: p["SPY"]); monkeypatch.setattr(paper, "_prices", lambda t, a, end: p[:end]); return box


def test_update_waits_for_the_start_then_only_adds_rows(prices, tmp_path):
    news.record(GOOD, "CDNS", "Cadence", ["x"], -.13, root=tmp_path, now=datetime(2027, 1, 1, 1, tzinfo=timezone.utc)); news.update(); st = json.loads((tmp_path / "news/state.json").read_text())
    assert st["with_desk"] == 100 and st["trades"][0]["status"] == "opens at the next close" and not (tmp_path / "news/history.csv").exists()
    prices["end"] = "2027-01-01"; news.update(); a = (tmp_path / "news/history.csv").read_text(); news.update(); assert (tmp_path / "news/history.csv").read_text() == a and len(a.splitlines()) == 3
    prices["end"] = "2027-01-04"; text = news.update().read_text(); b = (tmp_path / "news/history.csv").read_text(); assert b.startswith(a) and len(b.splitlines()) == 4 and "| N001, 2027-01-01 | CDNS | scare | 80% | buy, open |" in text
    st = json.loads((tmp_path / "news/state.json").read_text()); assert st["with_desk"] > st["fund"] and abs(st["trades"][0]["now"] - .1) < 1e-9


def test_the_page_shows_the_desk(prices, tmp_path):
    assert "starts at the next refresh" in dashboard.news_desk()
    news.record({**GOOD, "why": GOOD["why"] + " <script>x</script>"}, "CDNS", "Cadence", ["x"], -.13, root=tmp_path, now=datetime(2027, 1, 1, 1, tzinfo=timezone.utc)); news.record(GOOD, "GOOGL", "Alphabet", ["y"], -.02, root=tmp_path)
    (tmp_path / "paper").mkdir(); (tmp_path / "paper/state.json").write_text(json.dumps({"ports": {"core": {"weights": {}}}})); news.update(); t = dashboard.news_desk()
    assert "Opens at the next close" in t and "No discount to buy" in t and "&lt;script&gt;" in t and "<script>x" not in t and "Scare, 80% sure" in t
