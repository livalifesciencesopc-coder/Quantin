"""The council without a server. After each refresh: rulings on bad news first, then the new filings that matter, then one unread candidate.

It is on only when anthropic_key.txt in the quantin folder holds a key (the owner's own; git ignores the file). It is paid from
the monthly Claude API credit and stops at the limits below. Nothing here can touch the portfolio: the council writes dated calls.
By hand: `python -m quantin council` runs tonight's list; `python -m quantin council NVDA` asks it about one company.
"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .. import news
from . import casefile, universe
from .settings import Settings, file_key

TRIALS = 3              # rulings on bad news in a night; the rest wait, for two weeks at most
REVIEWS = 2             # filings that go to the full council in a night, most serious first; the rest wait for the next night
READINGS = 1            # unread candidates read in a night
USD_A_NIGHT = 5.0       # no new review starts once this much has been spent tonight
LOOK_BACK = 7           # days; older filings are left alone
CAND_FIELDS = ["ticker", "company", "added", "status", "note", "business", "market_value_bn", "sales_growth_3y", "sales_growth_1y", "return_on_capital",
               "price_to_operating_profit", "price_against_12m_high", "accounts_to"]


def settings(repo: Path) -> Settings:
    """Keys from the files on this computer."""
    s = Settings(); s.repo = Path(repo).resolve(); s.git_push = False
    s.anthropic_key = file_key(s.repo) or s.anthropic_key
    f = s.repo / "alpaca_keys.env"
    if f.exists():
        kv = dict(l.strip().split("=", 1) for l in f.read_text().splitlines() if "=" in l and not l.lstrip().startswith("#"))
        s.alpaca_key = kv.get("ALPACA_KEY_ID", "").strip().strip("'\""); s.alpaca_secret = kv.get("ALPACA_SECRET_KEY", "").strip().strip("'\"")
    f = s.repo / "identity.txt"
    if f.exists(): s.sec_user_agent = f.read_text().strip()
    return s


def _csv(f: Path) -> list[dict]:
    return list(csv.DictReader(open(f))) if f.exists() else []


def filing_events(repo: Path, today: date) -> list[dict]:
    """New filings worth the council's time: serious ones by any company we follow, then the rest by holdings and open calls. Plain bad news goes to the news desk instead."""
    held, called = set(universe.holdings(repo)), universe.open_call_tickers(repo); start = (today - timedelta(days=LOOK_BACK)).isoformat(); out = []
    for r in _csv(repo / "desk" / "inbox.csv"):
        ours = r["ticker"] in held or r["ticker"] in called
        if r["filed"] < start or r["level"] == "routine" or (r["level"] == "look" and not ours) or news.trouble(r): continue
        ev = dict(id=f"sec:{r['accession']}", source="sec", ticker=r["ticker"], kind=r["form"], url=r["url"], level="council" if r["level"] == "serious" else "triage",
                  title=f"{r['ticker']} ({r['company']}) filed a {r['form']} on {r['filed']}: {r['what']}", extra={"items": r["items"].split()})
        out.append((0 if r["level"] == "serious" else 1, 0 if ours else 1, r["filed"], ev))
    return [x[-1] for x in sorted(out, key=lambda x: x[:3])]


def candidate_event(r: dict) -> dict:
    """The question put to the council for a company on the fast-grower list."""
    says = {"business": "Business", "market_value_bn": "Market value, $bn", "sales_growth_3y": "Sales growth a year over 3 years", "sales_growth_1y": "Sales growth in the last year",
            "return_on_capital": "Return on capital", "price_to_operating_profit": "Price / operating profit", "price_against_12m_high": "Price against its 12-month high", "accounts_to": "Accounts to"}
    facts = "; ".join(f"{v}: {r[k]}" for k, v in says.items() if r.get(k))
    ask = ("Read this company for the first time and decide whether it could become one of the giants. It is on a list of about 50 that fit a growth profile; the profile alone is no reason to buy "
           "(see the base rates). Check the latest quarter first, because the yearly numbers here can be months old. Most candidates deserve 'pass'. In your JSON add \"verdict\": \"own\", \"watch\" or \"pass\"; "
           "\"own\" needs decision \"call\" on the undercurrents desk, \"watch\" names in the summary the one thing that would change your mind.")
    return dict(id=f"read:{r['ticker']}:{r.get('added', '')}", source="reading", ticker=r["ticker"], kind="candidate", url="", level="reading", title=f"First reading of {r['ticker']} ({r['company']})", extra={"summary": f"{ask} {facts}"})


def set_candidate(repo: Path, ticker: str, status: str, note: str) -> None:
    f = repo / "desk" / "candidates.csv"; rows = _csv(f)
    for r in rows:
        if r["ticker"] == ticker: r["status"], r["note"] = status, re.sub(r"\s+", " ", note).strip()[:160]
    with open(f, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def _watcher(repo: Path, client=None, store=None, notify=None):
    from .main import Watcher
    s = settings(repo); s.max_reviews_per_day = 99                       # this module applies its own limits, so nothing is marked as done unread
    return Watcher(s, client=client, store=store, notifier=notify or (lambda *a, **k: None))


def _read(w, r: dict) -> tuple[str, str]:
    """One candidate: the analyst reads it; the other seats join only if the analyst wants to buy. Returns (status, note)."""
    ev = candidate_event(r); out = w.handle(ev); j = w.last or {}
    if "CALL" in out: return "call", f"{out.replace('council: CALL ', 'Call ')}, {date.today().isoformat()}"
    return ("watch" if j.get("verdict") == "watch" else "pass"), str(j.get("summary") or out)


def run(repo: Path, client=None, store=None, notify=None, today: date | None = None, log=print) -> dict:
    """Tonight's work. {'on': False} when there is no key."""
    repo = Path(repo); today = today or date.today(); w = _watcher(repo, client, store, notify)
    if not w.client: return dict(on=False)
    before = w.store.month_spend(); spent = lambda: w.store.month_spend() - before; done = dict(on=True, trials=[], reviewed=[], sorted_out=0, read=[], waiting=0, error="")
    try:
        for ev in news.waiting(repo, today):
            if w.store.seen(ev["id"]): continue
            if len(done["trials"]) >= TRIALS or spent() >= USD_A_NIGHT or not w.budget.allowed(): done["waiting"] += 1; continue
            out = w.handle(ev); done["trials"].append((ev["ticker"], out)); log(f"  ruling on {ev['ticker']}: {out[:200]}")
        for ev in filing_events(repo, today):
            if w.store.seen(ev["id"]): continue
            if len(done["reviewed"]) >= REVIEWS or spent() >= USD_A_NIGHT or not w.budget.allowed(): done["waiting"] += 1; continue
            if ev["level"] == "triage":                                  # the cheap model needs the text to judge a filing that isn't serious by type
                try: ev["extra"]["summary"] = casefile.filing_text(ev["url"], w.s.sec_user_agent, 6000)
                except Exception: pass
            out = w.handle(ev); done["sorted_out"] += out.startswith("triage: no")
            if out.startswith("council"): done["reviewed"].append((ev["ticker"], out)); log(f"  council on {ev['ticker']}: {out[:160]}")
        for r in [r for r in _csv(repo / "desk" / "candidates.csv") if r["status"] == "unread"][:READINGS]:
            if spent() >= USD_A_NIGHT or not w.budget.allowed(): break
            status, note = _read(w, r); set_candidate(repo, r["ticker"], status, note); done["read"].append((r["ticker"], status)); log(f"  read {r['ticker']}: {status}. {note[:160]}")
    except Exception as e:
        done["error"] = f"{type(e).__name__}: {e}"
    return {**done, "usd": round(spent(), 2), "month_usd": round(w.store.month_spend(), 2)}


def ask(repo: Path, ticker: str, question: str = "", client=None, store=None) -> str:
    """The full council on one company, now, because the owner asked."""
    repo = Path(repo); w = _watcher(repo, client, store)
    if not w.client: return "The council is off: there is no key in anthropic_key.txt."
    t = ticker.upper(); r = next((x for x in _csv(repo / "desk" / "candidates.csv") if x["ticker"] == t), None)
    ev = candidate_event(r) if r and not question else dict(source="owner", ticker=t, kind="question", url="", title=question or f"Siddharth asks: what should we know about {t} now, and does it deserve a call?", extra={})
    ev.update(id=f"ask:{t}:{datetime.now(timezone.utc):%Y%m%d%H%M%S}", level="council"); out = w.handle(ev)
    return f"{out}\nRead the whole discussion in desk/deliberations/ or on the page (python -m quantin page)."
