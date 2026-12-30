"""SEC EDGAR live filings: polls the free 'latest filings' Atom feeds once a minute (SEC asks for <= 10 requests/second)."""
from __future__ import annotations

import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

from ..net import open_url

FORMS = ["8-K", "NT 10-Q", "NT 10-K", "SC 13D", "SCHEDULE 13D"]
FEED = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type={form}&company=&dateb=&owner=include&start=0&count=100&output=atom"
TICKERS = "https://www.sec.gov/files/company_tickers.json"
NS = {"a": "http://www.w3.org/2005/Atom"}

# 8-K items that matter for the red-flag desk. "council" goes straight to a full review; "triage" asks the cheap model first.
ITEM_LEVEL = {
    "1.03": "council",   # bankruptcy or receivership
    "3.01": "council",   # delisting notice
    "2.06": "council",   # material impairment (large companies then lagged similar ones by 7 points over a year, 63 cases 2012-22)
    "4.02": "council",   # past financial statements can no longer be relied on
    "1.05": "triage",    # material cybersecurity incident
    "4.01": "triage",    # auditor changed (no effect in 17 large-company cases)
    "5.02": "triage",    # director or officer leaving or appointed
    "2.05": "triage",    # exit or restructuring costs
}
FORM_LEVEL = {"NT 10-Q": "council", "NT 10-K": "council", "SC 13D": "triage", "SCHEDULE 13D": "triage"}


def _get(url: str, ua: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with open_url(req, timeout=timeout) as r:
        return r.read()


def cik_map(ua: str) -> dict[int, str]:
    """CIK -> ticker, from the SEC's own ticker file (first listed ticker per company)."""
    data = json.loads(_get(TICKERS, ua))
    out: dict[int, str] = {}
    for row in data.values():
        out.setdefault(int(row["cik_str"]), row["ticker"].upper())
    return out


def parse_feed(xml: bytes, form: str) -> list[dict]:
    """Atom entries -> dicts with cik, company, form, items, url, accession."""
    out = []
    root = ET.fromstring(xml)
    for e in root.findall("a:entry", NS):
        title = (e.findtext("a:title", "", NS) or "").strip()
        summary = (e.findtext("a:summary", "", NS) or "")
        link = e.find("a:link", NS); url = link.get("href") if link is not None else ""
        m = re.match(r"^(.*?) - (.*) \((\d{10})\)", title)
        if not m: continue
        acc = re.search(r"AccNo:</b>\s*([\d-]+)", summary) or re.search(r"(\d{10}-\d{2}-\d{6})", url or "")
        items = sorted(set(re.findall(r"Item (\d\.\d\d)", summary)))
        out.append(dict(form=m.group(1).strip(), company=m.group(2).strip(), cik=int(m.group(3)), items=items,
                        url=url, accession=acc.group(1) if acc else url, feed_form=form))
    return out


def level(filing: dict) -> str | None:
    """How serious a filing is: 'council', 'triage' or None (ignore)."""
    if filing["form"] in FORM_LEVEL: return FORM_LEVEL[filing["form"]]
    if filing["form"].startswith("8-K"):
        lv = [ITEM_LEVEL[i] for i in filing["items"] if i in ITEM_LEVEL]
        if "council" in lv: return "council"
        if lv: return "triage"
    return None


def to_event(f: dict, ticker: str) -> dict:
    what = f"{f['form']}" + (f" items {', '.join(f['items'])}" if f["items"] else "")
    return dict(id=f"sec:{f['accession']}", source="sec", ticker=ticker, kind=f["form"],
                title=f"{ticker} ({f['company']}) filed {what}", url=f["url"], extra={"items": f["items"], "cik": f["cik"]})


def poll(ua: str, ciks: dict[int, str], watched: set[str]) -> list[dict]:
    """One pass over the feeds. Returns serious filings by watched companies, as events with a 'level'."""
    events = []
    for form in FORMS:
        try:
            filings = parse_feed(_get(FEED.format(form=form.replace(" ", "+")), ua), form)
        except Exception:
            continue
        for f in filings:
            t = ciks.get(f["cik"])
            lv = level(f)
            if t in watched and lv:
                ev = to_event(f, t); ev["level"] = lv; events.append(ev)
        time.sleep(0.3)
    return events
