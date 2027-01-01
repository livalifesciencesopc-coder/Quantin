"""The filing listener for when no server is running: once per refresh, read every new SEC filing by the companies we follow.

It needs no AI and no key. For each company (holdings, open calls, watch list, candidates) it asks the SEC for the list of
recent filings, keeps the ones that can matter, and ranks them. From the other companies the news desk covers it keeps only
filings that spell trouble. It also catches up after a gap, which the live feed can't: the live feed only ever shows the
latest 100 filings of the whole market.

Output: desk/inbox.csv (append-only, one row per filing) and desk/inbox.md (the last 30 days, most serious first).
"""
from __future__ import annotations

import csv
import json
import time
from datetime import date, timedelta
from pathlib import Path

from . import sec, universe

URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FIELDS = ["filed", "ticker", "company", "form", "items", "level", "what", "url", "accession"]
FIRST_LOOK_DAYS = 14
RANK = {"serious": 0, "look": 1, "routine": 2}
SAYS = {
    "1.01": "signed a major agreement", "1.02": "ended a major agreement", "1.03": "bankruptcy or receivership", "1.05": "cyber attack",
    "2.01": "completed a purchase or sale of a business", "2.02": "published results", "2.03": "took on a major debt", "2.04": "a debt is being called early",
    "2.05": "restructuring or closures", "2.06": "wrote down assets", "3.01": "delisting notice", "3.02": "sold unregistered shares",
    "4.01": "changed auditor", "4.02": "past accounts can't be relied on", "5.01": "change of control", "5.02": "a director or top executive left or joined",
}
FORMS = {
    "10-K": ("look", "yearly report"), "10-Q": ("look", "quarterly report"), "20-F": ("look", "yearly report"), "10-K/A": ("look", "corrected yearly report"),
    "10-Q/A": ("look", "corrected quarterly report"), "NT 10-K": ("serious", "will miss the deadline for its yearly report"),
    "NT 10-Q": ("serious", "will miss the deadline for its quarterly report"), "SC 13D": ("look", "someone disclosed a stake of over 5% and may push for change"),
    "SCHEDULE 13D": ("look", "someone disclosed a stake of over 5% and may push for change"), "S-4": ("look", "shares being issued for a takeover"),
    "SC TO-T": ("serious", "a takeover offer"), "15-12B": ("serious", "is leaving the stock market"), "25": ("serious", "is being removed from its exchange"),
}
# 4.02 and late reports: large companies trailed similar ones by about 20 points over the next year in our tests (9 cases each, 2012-22);
# 2.06 by 7 points (63 cases). Auditor and officer changes showed no effect.
SERIOUS = {"1.03", "2.04", "2.06", "3.01", "4.02", "5.01"}
LOOK = {"1.02", "1.05", "2.01", "2.02", "2.05", "4.01", "5.02", "1.01"}


def classify(form: str, items: list[str]) -> tuple[str, str] | None:
    """(level, plain words) for a filing, or None to leave it out."""
    if form in FORMS: return FORMS[form]
    if form in ("8-K", "8-K/A"):
        known = [i for i in items if i in SAYS]
        if not known: return None
        lv = "serious" if SERIOUS & set(known) else ("look" if LOOK & set(known) else "routine")
        return lv, "; ".join(SAYS[i] for i in sorted(known, key=lambda i: (i not in SERIOUS, i not in LOOK, i)))
    return None


def parse(doc: dict, ticker: str, since: str) -> list[dict]:
    """New filings (filed on or after `since`) worth showing, from one SEC submissions document."""
    r = (doc.get("filings") or {}).get("recent") or {}; cik = int(doc.get("cik") or 0); out = []
    for i, form in enumerate(r.get("form", [])):
        filed = r["filingDate"][i]
        if filed < since: continue
        items = [x.strip() for x in (r.get("items", [""] * (i + 1))[i] or "").split(",") if x.strip()]
        c = classify(form, items)
        if not c: continue
        acc = r["accessionNumber"][i]; main = (r.get("primaryDocument") or [""] * (i + 1))[i]
        out.append(dict(filed=filed, ticker=ticker, company=doc.get("name", ""), form=form, items=" ".join(items), level=c[0], what=c[1],
                        url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{main}", accession=acc))
    return out


def candidates(repo: Path) -> set[str]:
    """Companies on the fast-grower list, whatever the verdict: a pass can become wrong."""
    f = repo / "desk" / "candidates.csv"
    return {r["ticker"].strip().upper() for r in csv.DictReader(open(f)) if r.get("ticker")} if f.exists() else set()


def ciks(tickers: set[str]) -> dict[str, int]:
    """Ticker -> SEC number, from Sharadar's company list."""
    import duckdb
    rows = duckdb.connect().execute("""SELECT ticker, TRY_CAST(regexp_extract(secfilings, 'CIK=(\\d+)', 1) AS BIGINT) cik
        FROM 'data/sharadar/tickers.parquet' WHERE "table" = 'SEP' AND lastpricedate >= (SELECT max(lastpricedate) FROM 'data/sharadar/tickers.parquet') - 30""").fetchall()
    return {t: int(c) for t, c in rows if t in tickers and c}


def run(repo: Path, ua: str, fetch=None, today: date | None = None, numbers: dict[str, int] | None = None) -> dict:
    """Read new filings for everything we follow; append them to the inbox; rewrite the readable page."""
    today = today or date.today(); f = repo / "desk" / "inbox.csv"
    old = list(csv.DictReader(open(f))) if f.exists() else []; seen = {(r["accession"], r["ticker"]) for r in old}
    last = max((r["filed"] for r in old), default=None)
    since = min(last, (today - timedelta(days=3)).isoformat()) if last else (today - timedelta(days=FIRST_LOOK_DAYS)).isoformat()
    from .. import news
    ours = universe.watched(repo) | candidates(repo); who = ours | news.covered(repo); num = numbers if numbers is not None else ciks(who); fetch = fetch or (lambda c: json.loads(sec._get(URL.format(cik=c), ua)))
    new, failed, why = [], [], ""
    for t in sorted(who):
        if t not in num: failed += [t] if t in ours else []; continue              # one of the news desk's others without a number has left the market
        for attempt in range(2):
            try: new += [r for r in parse(fetch(num[t]), t, since) if (r["accession"], t) not in seen and (t in ours or news.trouble(r))]; break       # the rest of the news desk's 500: trouble only
            except Exception as x:
                if attempt: failed.append(t); why = f"{type(x).__name__}: {x}"
                else: time.sleep(1)
        if len(failed) >= 10 and not new and len(failed) == sorted(who).index(t) + 1: raise RuntimeError(f"the SEC could not be read ({why[:160]})")      # nothing works: say why and stop
        if numbers is None: time.sleep(0.12)                       # the SEC allows 10 requests a second
    new.sort(key=lambda r: (r["filed"], RANK[r["level"]], r["ticker"]))
    if new:
        f.parent.mkdir(parents=True, exist_ok=True); fresh = not f.exists()
        with open(f, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            if fresh: w.writeheader()
            w.writerows(new)
    page(repo, old + new, today, len(ours), failed, len(who) - len(ours))
    return dict(new=len(new), serious=[r for r in new if r["level"] == "serious"], companies=len(who), failed=failed)


def page(repo: Path, rows: list[dict], today: date, companies: int, failed: list[str], others: int = 0) -> Path:
    held = set(universe.holdings(repo)); start = (today - timedelta(days=30)).isoformat()
    rows = sorted((r for r in rows if r["filed"] >= start and r["level"] != "routine"), key=lambda r: r["filed"], reverse=True)
    L = ["# Filing inbox", "", f"SEC filings by the {companies} companies Quantin follows closely" + (f", and bad news filed by {others} others the news desk covers" if others else "") + f", last 30 days, read {today.isoformat()}. "
         "Sorted by rules, not by an AI: nobody has read these yet.", ""]
    for lv, title in (("serious", "Serious"), ("look", "Worth a look")):
        part = [r for r in rows if r["level"] == lv]; L += [f"## {title} ({len(part)})", ""]
        L += [f"- {r['filed']} **{r['ticker']}**{' (held)' if r['ticker'] in held else ''}: {r['what']} ([{r['form']}]({r['url']}))" for r in part[:80]] or ["- none"]; L.append("")
    if failed: L += [f"Could not read: {', '.join(failed[:20])}.", ""]
    out = repo / "desk" / "inbox.md"; out.write_text("\n".join(L) + "\n"); return out
