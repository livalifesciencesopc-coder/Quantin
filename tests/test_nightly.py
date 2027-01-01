"""The council run after each refresh, with a fake AI client: order, limits, nothing lost, candidates marked, off without a key."""
import csv
import io
import json
import urllib.error
from datetime import date
from types import SimpleNamespace

import pytest

from quantin.watch import casefile, claude_api, nightly
from quantin.watch.store import Store
from tests.test_watch import FakeClient, _call, repo  # noqa: F401

TODAY = date(2026, 12, 30)


def _inbox(root, *rows):
    with open(root / "desk/inbox.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow("filed ticker company form items level what url accession".split()); w.writerows(rows)


def _row(day, t, level, n): return [day, t, t + " Co", "8-K", "5.01" if level == "serious" else "5.02", level, "something", f"https://www.sec.gov/Archives/edgar/data/1/{n:018d}/x.htm", f"{n:010d}-26-000001"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(casefile, "filing_text", lambda *a, **k: "text"); monkeypatch.setattr(casefile, "bond_context", lambda: ""); monkeypatch.setattr(casefile, "price_context", lambda *a: "")


def test_off_without_a_key(repo):
    _inbox(repo, _row("2026-12-29", "NVDA", "serious", 1)); assert nightly.run(repo, today=TODAY) == {"on": False}


def test_serious_first_and_the_rest_wait(repo):
    _inbox(repo, _row("2026-12-28", "AAPL", "look", 1), _row("2026-12-28", "XYZ", "serious", 2), _row("2026-12-29", "NVDA", "serious", 3), _row("2026-12-29", "ABC", "look", 4), _row("2026-12-01", "NVDA", "serious", 5), _row("2026-12-29", "AAPL", "serious", 6))
    st = Store(":memory:"); c = FakeClient(seats={"cio": {"decision": "none", "summary": "no"}})
    r = nightly.run(repo, client=c, store=st, today=TODAY, log=lambda *a: None)
    assert [t for t, _ in r["reviewed"]] == ["NVDA", "AAPL"] and r["waiting"] == 2 and r["usd"] > 0        # held first; XYZ and Apple's minor filing wait; ABC isn't ours; the old one is ignored
    r = nightly.run(repo, client=c, store=st, today=TODAY, log=lambda *a: None); assert [t for t, _ in r["reviewed"]] == ["XYZ", "AAPL"] and r["waiting"] == 0
    assert nightly.run(repo, client=c, store=st, today=TODAY, log=lambda *a: None)["reviewed"] == []


def test_candidates_are_read_one_a_night_and_marked(repo):
    with open(repo / "desk/candidates.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["ticker", "company", "added", "status", "note"]); w.writerows([["AAA", "A", "2026-12-29", "pass", "old"], ["BBB", "B", "2026-12-29", "unread", ""], ["CCC", "C", "2026-12-29", "unread", ""]])
    st = Store(":memory:"); no = FakeClient(seats={"analyst": {"decision": "none", "verdict": "watch", "summary": "needs a second customer"}})
    r = nightly.run(repo, client=no, store=st, today=TODAY, log=lambda *a: None); assert r["read"] == [("BBB", "watch")] and no.calls == ["analyst"]
    own = _call(desk="undercurrent", ticker="CCC", category="near", paper_trade={"action": "add", "weight": 0.02}, verdict="own")
    r = nightly.run(repo, client=FakeClient(seats={"analyst": own, "cio": own}), store=st, today=TODAY, log=lambda *a: None); assert r["read"] == [("CCC", "call")]
    rows = {x["ticker"]: x for x in csv.DictReader(open(repo / "desk/candidates.csv"))}
    assert rows["AAA"]["note"] == "old" and rows["BBB"]["note"] == "needs a second customer" and rows["CCC"]["note"].startswith("Call U001")


def test_client_continues_paused_turns_and_hides_the_key(monkeypatch):
    c = claude_api.Client("sk-secret", tries=2, wait=0); sent = []
    answers = [dict(content=[{"type": "text", "text": "a"}], stop_reason="pause_turn", usage=dict(input_tokens=5, output_tokens=1, server_tool_use=dict(web_search_requests=2))),
               dict(content=[{"type": "text", "text": "b"}], stop_reason="end_turn", usage=dict(input_tokens=7, output_tokens=2))]
    monkeypatch.setattr(c, "_send", lambda body: (sent.append(json.loads(json.dumps(body))), answers[len(sent) - 1])[1])
    r = c.messages.create(model="m", max_tokens=5, messages=[{"role": "user", "content": "q"}])
    assert [b.text for b in r.content] == ["a", "b"] and r.usage.input_tokens == 12 and r.usage.server_tool_use.web_search_requests == 2 and sent[1]["messages"][1]["role"] == "assistant"
    def refuse(body): raise urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b'{"error": {"message": "invalid x-api-key"}}'))
    monkeypatch.setattr(c, "_send", refuse)
    with pytest.raises(claude_api.ApiError) as e: c.messages.create(model="m", max_tokens=5, messages=[])
    assert "key was refused" in str(e.value) and "sk-secret" not in str(e.value)


def test_filing_text_adds_the_press_release(monkeypatch):
    monkeypatch.undo()
    index = """<table><tr><td>1</td><td>FORM 8-K</td><td><a href="/ix?doc=/Archives/edgar/data/1/000000000126000001/a.htm">a.htm</a></td><td>8-K</td></tr>
      <tr><td>2</td><td>PRESS</td><td><a href="/Archives/edgar/data/1/000000000126000001/ex991.htm">ex991.htm</a></td><td>EX-99.1</td></tr><tr><td>3</td><td>x</td><td><a href="/Archives/edgar/data/1/000000000126000001/R1.htm">R1</a></td><td>XML</td></tr></table>"""
    asked = []
    def get(url, h, timeout=30): asked.append(url); return (index if url.endswith("-index.htm") else "<p>release</p>" if "ex99" in url else "<p>main</p>").encode()
    monkeypatch.setattr(casefile, "_get", get)
    t = casefile.filing_text("https://www.sec.gov/Archives/edgar/data/1/000000000126000001/a.htm", "x@y.z")
    assert asked[0].endswith("/000000000126000001/0000000001-26-000001-index.htm") and "[8-K]\nmain" in t and "[EX-99.1]\nrelease" in t


def test_the_key_file_can_be_a_note_with_the_key_pasted_in(tmp_path):
    from quantin.watch.settings import file_key
    f = tmp_path / "anthropic_key.txt"; assert file_key(tmp_path) == ""
    f.write_text("Paste your key below, then save.\n\n"); assert file_key(tmp_path) == "" and nightly.settings(tmp_path).anthropic_key == ""
    f.write_text("Paste your key below, then save.\n\n  sk-ant-api03-Abc_123-xyzABCDEFGHIJ \n"); assert file_key(tmp_path) == "sk-ant-api03-Abc_123-xyzABCDEFGHIJ" == nightly.settings(tmp_path).anthropic_key
