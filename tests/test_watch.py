"""Offline tests for the always-on watcher: no network, a fake AI client."""
import csv
import json
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from quantin.watch import ai, market, sec, universe
from quantin.watch.main import Watcher
from quantin.watch.settings import Settings
from quantin.watch.store import Store

ATOM = b"""<?xml version="1.0" encoding="ISO-8859-1" ?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>8-K - NVIDIA CORP (0001045810) (Filer)</title>
<link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/1045810/000104581026000099/0001045810-26-000099-index.htm"/>
<summary type="html"> &lt;b&gt;Filed:&lt;/b&gt; 2026-12-08 &lt;b&gt;AccNo:&lt;/b&gt; 0001045810-26-000099 &lt;b&gt;Size:&lt;/b&gt; 40 KB
&lt;br&gt;Item 4.02: Non-Reliance on Previously Issued Financial Statements&lt;br&gt;Item 9.01: Financial Statements and Exhibits</summary></entry>
<entry><title>8-K - APPLE INC (0000320193) (Filer)</title>
<link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/320193/x/0000320193-26-000001-index.htm"/>
<summary type="html"> &lt;b&gt;AccNo:&lt;/b&gt; 0000320193-26-000001 &lt;br&gt;Item 7.01: Regulation FD Disclosure</summary></entry>
<entry><title>NT 10-Q - SOME CO (0000000001) (Filer)</title>
<link rel="alternate" href="https://www.sec.gov/x/0000000001-26-000002-index.htm"/>
<summary type="html"> &lt;b&gt;AccNo:&lt;/b&gt; 0000000001-26-000002</summary></entry>
</feed>"""


def test_sec_feed_parsing_and_levels():
    f = sec.parse_feed(ATOM, "8-K")
    assert [x["cik"] for x in f] == [1045810, 320193, 1]
    assert f[0]["items"] == ["4.02", "9.01"] and f[0]["accession"] == "0001045810-26-000099"
    assert sec.level(f[0]) == "council"          # non-reliance goes straight to the council
    assert sec.level(f[1]) is None               # Reg FD is ignored
    assert sec.level(f[2]) == "council"          # late filing notice
    assert sec.level(dict(form="8-K", items=["5.02"])) == "triage"


def test_news_filter():
    w = {"NVDA", "AAPL"}
    lv, t, desk = market.classify_news({"symbols": ["NVDA"], "headline": "Nvidia delays its 10-Q, flags material weakness"}, w)
    assert (lv, t, desk) == ("triage", "NVDA", "redflag")
    assert market.classify_news({"symbols": ["NVDA"], "headline": "Nvidia shares tick higher"}, w)[0] is None
    assert market.classify_news({"symbols": ["XYZ"], "headline": "XYZ fraud probe"}, w)[0] is None
    many = {"symbols": list("ABCDEFG") + ["NVDA"], "headline": "Ten stocks under investigation"}
    assert market.classify_news(many, w)[0] is None


def test_session_hours_23_5():
    et = market.ET
    def at(y, m, d, h): return datetime(y, m, d, h, 30, tzinfo=et)
    assert market.session_open(at(2026, 12, 8, 2))       # Tuesday 02:30 ET: night session
    assert not market.session_open(at(2026, 12, 8, 20))  # daily pause
    assert not market.session_open(at(2026, 12, 12, 12)) # Saturday
    assert market.session_open(at(2026, 12, 13, 21))     # Sunday night open
    assert not market.session_open(at(2026, 12, 11, 20)) # Friday after 20:00


def test_price_events_relative_to_spy():
    ev = market.price_events({"SPY": -0.01, "NVDA": -0.09, "AAPL": -0.02}, {"NVDA", "AAPL"}, 0.07, "2026-12-08")
    assert [e["ticker"] for e in ev] == ["NVDA"] and ev[0]["id"] == "px:NVDA:2026-12-08"


def test_last_json_and_check_call():
    j = ai.last_json('thinking {"a": 1} more text {"decision": "none", "summary": "ok {fine}"}')
    assert j == {"decision": "none", "summary": "ok {fine}"}
    good = _call()
    assert ai.check_call(good, 0.05) == []
    assert "paper_trade.weight" in ai.check_call({**good, "paper_trade": {"action": "add", "weight": 0.2}}, 0.05)
    assert "probability" in ai.check_call({**good, "probability": 0.3}, 0.05)


def test_budget_pauses_at_90_percent():
    st = Store(":memory:"); sent = []
    b = ai.Budget(st, 100.0, lambda *a, **k: sent.append(a))
    assert b.allowed()
    st.add_spend("m", "x", 75.0, 0, 0, 0); assert b.allowed() and len(sent) == 1   # warning only
    st.add_spend("m", "x", 20.0, 0, 0, 0); assert not b.allowed() and len(sent) == 2
    assert not b.allowed() and len(sent) == 2                                     # no repeat notice


# ---------------------------------------------------------------- end to end with a fake model
def _call(**kw):
    return {"decision": "call", "summary": "Accounts can't be relied on", "desk": "redflag", "ticker": "NVDA",
            "category": "against", "probability": 0.7, "prediction": "Nvidia restates its financial statements",
            "resolves_by": (date.today() + timedelta(days=200)).isoformat(),
            "thesis": " ".join(["word"] * 16), "evidence": "SEC 8-K item 4.02",
            "paper_trade": {"action": "drop", "weight": 0.0}, **kw}


class FakeClient:
    """Answers like each seat would. `seats` overrides a seat's JSON reply."""
    def __init__(self, triage_yes=True, seats=None):
        self.calls = []; self.triage_yes = triage_yes
        self.replies = {"analyst": _call(), "red": {"agree": True, "strongest_objection": "price already fell", "premortem": "x"},
                        "risk": {"approve": True, "max_weight": 0.03, "note": "ok"}, "cio": {**_call(), "ruling": "Analyst wins."}}
        self.replies.update(prosecutor={"profit_at_risk": 0.2, "best_fact": "x", "sources": "s"}, defender={"best_fact": "y", "sources": "s"},
                            judge={"verdict": "scare", "sure": 0.8, "news": "A bill may limit sales to China", "why": " ".join(["figure"] * 12), "wrong_if": "profit falls by half", "sources": "10-Q"})
        self.replies.update(seats or {})
        self.messages = SimpleNamespace(create=self.create)

    def create(self, model, system="", **kw):
        seat = ("prosecutor" if "the PROSECUTOR" in system else "defender" if "the DEFENDER" in system else "judge" if "the JUDGE" in system else
                "triage" if "screen events" in system else "analyst" if "ANALYST seat" in system else
                "red" if "RED TEAM" in system else "risk" if "RISK OFFICER" in system else "cio")
        self.calls.append(seat)
        u = SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0, cache_creation_input_tokens=0,
                            server_tool_use=SimpleNamespace(web_search_requests=3 if "tools" in kw else 0))
        body = json.dumps({"review": self.triage_yes, "why": "x"}) if seat == "triage" else "Memo text.\n" + json.dumps(self.replies[seat])
        return SimpleNamespace(usage=u, content=[SimpleNamespace(type="text", text=body)])


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "paper").mkdir(); (tmp_path / "desk").mkdir()
    (tmp_path / "paper" / "state.json").write_text(json.dumps({"ports": {"core": {"weights": {"NVDA": 0.14, "AAPL": 0.21}}}}))
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def _watcher(repo, client):
    s = Settings(); s.repo = repo; s.git_push = False; s.alpaca_key = ""; s.ntfy_topic = ""
    sent = []
    return Watcher(s, client=client, store=Store(":memory:"), notifier=lambda *a, **k: sent.append(a)), sent


def test_council_call_is_written_and_capped(repo):
    w, sent = _watcher(repo, FakeClient())
    ev = dict(id="sec:1", source="sec", ticker="NVDA", kind="8-K", title="NVDA filed 8-K items 4.02", url="u", level="council")
    out = w.handle(ev)
    assert out.startswith("council: CALL R001")
    rows = list(csv.DictReader(open(repo / "desk" / "calls.csv")))
    assert rows[0]["ticker"] == "NVDA" and "trigger: NVDA filed 8-K" in rows[0]["evidence"]
    trades = list(csv.DictReader(open(repo / "desk" / "council_trades.csv")))
    assert trades[0]["category"] == "against" and trades[0]["action"] == "drop"
    journals = list((repo / "desk" / "deliberations").glob("*NVDA*.md"))
    assert len(journals) == 1
    text = journals[0].read_text()
    for seat in ("## Analyst", "## Red team", "## Risk officer", "## CIO", "Analyst wins.", "Case file"):
        assert seat in text
    assert (repo / "desk" / "seat_votes.csv").exists()
    assert sent and "R001" in sent[-1][0]
    assert w.handle(ev) == "seen"
    # a second call on the same company is refused while the first is open
    out2 = w.handle({**ev, "id": "sec:2"})
    assert "already has an open call" in out2
    assert w.store.month_spend() > 0


def test_triage_no_stops_before_council(repo):
    c = FakeClient(triage_yes=False)
    w, _ = _watcher(repo, c)
    out = w.handle(dict(id="news:1", source="news", ticker="AAPL", kind="redflag", title="Apple lawsuit", level="triage"))
    assert out.startswith("triage: no") and c.calls == ["triage"]


def test_no_key_only_logs(repo):
    s = Settings(); s.repo = repo; s.anthropic_key = ""
    w = Watcher(s, client=None, store=Store(":memory:"), notifier=lambda *a, **k: None)
    assert w.handle(dict(id="x", source="sec", ticker="NVDA", title="t", level="council")) == "logged (no AI key)"


def test_universe_reads_holdings_and_calls(repo):
    assert universe.watched(repo) == {"NVDA", "AAPL"}
    (repo / "desk" / "watchlist.txt").write_text("tsm  # supplier\n\n")
    assert "TSM" in universe.watched(repo)


def test_risk_veto_and_size_cap(repo):
    w, _ = _watcher(repo, FakeClient(seats={"risk": {"approve": False, "max_weight": 0, "note": "too concentrated"}}))
    out = w.handle(dict(id="sec:9", source="sec", ticker="NVDA", title="NVDA 8-K 4.02", level="council"))
    assert out.startswith("council: none") and "risk officer did not approve" in out
    add = _call(desk="undercurrent", ticker="AAPL", category="near", paper_trade={"action": "add", "weight": 0.05})
    w2, _ = _watcher(repo, FakeClient(seats={"cio": add, "analyst": add, "risk": {"approve": True, "max_weight": 0.02}}))
    out2 = w2.handle(dict(id="news:9", source="news", ticker="AAPL", title="Apple wins huge order", level="council"))
    assert "CALL" in out2
    trades = list(csv.DictReader(open(repo / "desk" / "council_trades.csv")))
    assert float(trades[-1]["weight"]) == 0.02        # CIO asked 5%, risk allowed 2%


def test_minor_event_analyst_can_end_it(repo):
    c = FakeClient(seats={"analyst": {"decision": "none", "summary": "routine"}})
    w, _ = _watcher(repo, c)
    out = w.handle(dict(id="news:5", source="news", ticker="AAPL", title="Apple lawsuit", level="triage"))
    assert out.startswith("council: none") and c.calls == ["triage", "analyst"]
    assert list((repo / "desk" / "deliberations").glob("*AAPL*.md"))


def test_casefile_marks_missing_parts(repo, monkeypatch):
    from quantin.watch import casefile
    monkeypatch.setattr(casefile, "bond_context", lambda: "(offline)")
    text = casefile.build(repo, dict(id="x", source="news", ticker="NVDA", title="t"))
    assert "rule numbers not available" in text and "NVDA 14.0%" in text
    assert casefile.html_to_text("<p>Item 4.02</p><style>x{}</style><br>Next") == "Item 4.02\n\nNext"


def test_fred_parse_and_bond_line(monkeypatch):
    from quantin.watch import casefile
    rows = "DATE,DGS10\n" + "\n".join(f"2026-{1 + i // 28:02d}-{1 + i % 28:02d},{4.0 + i / 100:.2f}" for i in range(80)) + "\n2026-12-12,.\n"
    assert casefile.parse_fred(rows)[-1] == ("2026-03-24", 4.79)
    monkeypatch.setattr(casefile, "_get", lambda url, h, timeout=30: rows.encode())
    line = casefile.bond_context()
    assert "10-year yield 4.79%" in line and "+0.05 pts in a week" in line
