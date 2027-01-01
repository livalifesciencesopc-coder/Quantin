"""The one-page view: right headline, escaped text, nothing loaded from elsewhere, one broken part doesn't take the page down."""
import csv
import json
import re
from datetime import date

import pytest

from quantin import dashboard


@pytest.fixture
def fund(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for d in ("paper", "desk", "lab", "logs"): (tmp_path / d).mkdir()
    port = lambda v, w: {"value": v, "weights": w}
    (tmp_path / "paper/state.json").write_text(json.dumps({"started": "2026-11-16", "last": "2026-12-29", "deposited": 100.0, "deposits_made": 8, "week_done": "2026-12-21",
        "ports": {"core": port(110.0, {"AAA": 0.7, "BBB": 0.3}), "top100": port(105.0, {"AAA": 1.0}), "sp500": port(103.0, {"SPY": 1.0})}}))
    (tmp_path / "paper/config.json").write_text('{"weekly_deposit": 19231}')
    (tmp_path / "paper/history.csv").write_text("date,deposited,core,top100,sp500\n2026-11-16,50,50,50,50\n2026-12-29,100,110,105,103\n")
    with open(tmp_path / "desk/rule_numbers.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["ticker", "co_name", "check_date", "rule_passes", "failed_checks_in_row"]); w.writerows([["AAA", "<script>alert(1)</script>", "2026-09-30", "True", 0], ["BBB", "BEE CO /DE/", "2026-09-30", "False", 3]])
    (tmp_path / "logs/refresh.log").write_text("2026-12-28 02:43 Refresh started\n2026-12-28 02:44   old thing failed\n2026-12-30 02:43 Refresh started\n2026-12-30 02:43   download failed (attempt 1); trying again\n2026-12-30 02:44   SPY failed, using the old file: x\n")
    return tmp_path


def test_page(fund):
    t = dashboard.write(today=date(2026, 12, 30)).read_text()
    assert "7.0 points ahead of the S&amp;P 500" in t and "$110" in t and "Passes" in t and "Missed the last 3 checks, sold after 4" in t and "Bee Co<" in t
    assert "<script>alert(1)" not in t.lower() and not re.search(r"<(script|link|img)[^>]+(src|href)=", t)      # nothing from outside
    assert "Next deposit of $19,231" in t and "15 Jan 2027" in t                                                # 8 made, 7 due by 1 Jan
    data = json.loads(re.search(r'id="fund-data">(.*?)</script>', t).group(1)); assert data["series"][0]["values"] == [0.0, 10.0]


def test_problems_come_from_the_last_run_only(fund):
    when, bad = dashboard.last_run(); assert when == "2026-12-30 02:43" and bad == ["SPY failed, using the old file: x"]


def test_a_broken_part_is_named_and_the_rest_survives(fund):
    (fund / "desk/calls.csv").write_text("nonsense\n1\n")
    t = dashboard.write(today=date(2026, 12, 30)).read_text(); assert "could not be built" in t and "What it holds" in t


def test_a_council_discussion_can_be_read_on_the_page(fund):
    from quantin.watch import council as c
    res = {"final": {"decision": "none", "summary": "Priced in", "ruling": "Red team wins."}, "seats": {"Analyst": ("# Case\n**Big** order\n- one\n- two <b>x</b>\n[link](https://a.b/c)", {"decision": "none"}), "Red team": ("Not new", {"agree": False}), "Risk officer": ("Fine", {}), "CIO": ("I rule", {})}}
    f = c.write_journal(fund, dict(source="sec", kind="8-K", ticker="AAA", title="AAA filed 8-K"), "case text ## Analyst", res, "council: none (Priced in)")
    d = dashboard.deliberation(f); assert [s for s, _ in d["seats"]] == ["Analyst", "Red team", "Risk officer", "CIO"] and d["ruling"] == "Red team wins." and "decision" not in d["seats"][0][1]
    t = dashboard.write(today=date(2026, 12, 30)).read_text()
    assert "<b>Big</b> order" in t and "<li>one</li>" in t and "&lt;b&gt;x" in t and "href='https://a.b/c'" in t and "Priced in" in t and "case text" not in t


def test_the_bitcoin_bot_has_its_own_part(fund):
    assert "It starts at the next refresh" in dashboard.bitcoin_bot()
    (fund / "bot").mkdir(); (fund / "data/reference").mkdir(parents=True); (fund / "data/reference/spy_full.csv").write_text("Price,Close\nTicker,SPY\nDate,\n2026-12-31,700\n2027-01-04,707\n")
    (fund / "bot/state.json").write_text(json.dumps(dict(started="2027-01-01", locked="", answers={"Is it <up>?": True, "Is it high?": False})))
    (fund / "bot/history.csv").write_text("day,time,price,value,share,yes,swing,wanted,held,source,note\n2027-01-01,2027-01-02T02:43:00Z,50000,10000,0,0,.7,0,10000,Bitstamp,\n2027-01-04,2027-01-05T02:43:00Z,55000,10300.5,.3,1,.7,.3,11000,Bitstamp,no trade\n")
    (fund / "bot/trades.csv").write_text("id,time,day,side,dollars,price,coins,cost,share_before,share_after,yes,swing,why\nB001,2027-01-02T02:43:00Z,2027-01-01,buy,3000,50000,.06,9,0,.3,1,.7,1 of 2 say yes\n")
    t = dashboard.bitcoin_bot(); assert "$10,300" in t and "(+3.0%)" in t and "$11,000" in t and "<b>30%</b> in Bitcoin, because 1 of 2 answers are yes. No trade." in t and "Bought $3,000" in t and "Is it &lt;up&gt;?" in t
    data = json.loads(re.search(r'id="bot-data">(.*?)</script>', t).group(1)); assert [s["values"][1] for s in data["series"]] == [3.005, 10.0, 1.0]
