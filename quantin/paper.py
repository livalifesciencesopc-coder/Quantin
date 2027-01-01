"""Paper portfolio: the frozen core rule run forward with weekly deposits, next to two benchmarks.

Three portfolios get the same deposits on the same days:
  core     the frozen rule (quantin.core)
  top100   the 100 largest non-financial companies by market value, no screen
  sp500    the S&P 500 with dividends (SPY)
New money buys each portfolio in its current proportions. At each check (31 March,
30 September) the core and top100 portfolios move to the rule's new weights.

Files (kept in git, so the record cannot be quietly rewritten):
  paper/config.json   weekly deposit
  paper/state.json    current weights and values
  paper/history.csv   one row per weekly valuation
  paper/events.csv    every deposit and every check
  paper/reports/      one report per update
No real money. Prices are dividend-adjusted closes (Sharadar; SPY from data/reference/spy_full.csv).
"""
from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

import pandas as pd

from . import core

ROOT = Path("paper")
CONFIG = {"weekly_deposit": 19231.0, "currency": "USD"}
PORTS = ("core", "top100", "sp500")
LABEL = {"core": "Core rule (frozen v6)", "top100": "100 largest, no screen", "sp500": "S&P 500"}


def _spy(f: str | Path = "data/reference/spy_full.csv") -> pd.Series:
    rows = [r for r in csv.reader(open(f)) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
    return pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).sort_index()


def _prices(tickers, start: str, end: str) -> pd.DataFrame:
    px = core.daily_prices(set(tickers) - {"SPY"}, start, end)
    spy = _spy()
    px["SPY"] = spy.reindex(px.index.union(spy.index)).ffill().reindex(px.index)
    return px


def _move(port: dict, px: pd.DataFrame, a, b) -> None:
    """Let a portfolio's weights drift with prices from day a to day b."""
    if a == b or port["value"] == 0:
        return
    w = pd.Series(port["weights"])
    rel = (px.loc[b, w.index] / px.loc[a, w.index]).fillna(1.0)   # a missing price counts as unchanged
    grown = w * rel
    port["value"] *= float(grown.sum())
    port["weights"] = (grown / grown.sum()).to_dict()


def _weekends(index: pd.DatetimeIndex) -> list:
    s = pd.Series(index, index=index)
    iso = index.isocalendar()
    return list(s.groupby([iso.year.values, iso.week.values]).last().sort_values())


def _complete(day, index: pd.DatetimeIndex) -> bool:
    """Is `day` the last trading day of a week that is over? A Friday, or a later week has already traded."""
    return day.weekday() == 4 or index[-1].isocalendar()[:2] > day.isocalendar()[:2]


def _monday(d) -> pd.Timestamp:
    return pd.Timestamp(d) - pd.Timedelta(days=pd.Timestamp(d).weekday())


def deposits_due(started: str, day) -> int:
    """One deposit at the start, then one for each later calendar week, counted on that week's last trading day."""
    return 1 + int((_monday(day) - _monday(started)).days // 7)


def _deposits_made(st: dict) -> int:
    if "deposits_made" in st: return st["deposits_made"]
    f = ROOT / "events.csv"
    return sum(r["event"] == "deposit" for r in csv.DictReader(open(f))) if f.exists() else 0


def _log(rows: list[dict]) -> None:
    f = ROOT / "events.csv"; new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "event", "detail"])
        if new: w.writeheader()
        w.writerows(rows)


def update(as_of: str | None = None) -> Path:
    """Bring the paper portfolio up to the latest price date and write a report. Returns the report path."""
    ROOT.mkdir(exist_ok=True); (ROOT / "reports").mkdir(exist_ok=True)
    cfg = {**CONFIG, **(json.loads((ROOT / "config.json").read_text()) if (ROOT / "config.json").exists() else {})}
    (ROOT / "config.json").write_text(json.dumps(cfg, indent=2) + "\n")
    spy_last = str(_spy().index.max())[:10]
    end = as_of or min(core.latest_price_date(), spy_last)
    ar = core.build(end); checks = core.run(ar); tops = core.plain_top(ar)
    target = {c["date"]: {"core": c["weights"], "top100": t["weights"], "sp500": {"SPY": 1.0}} for c, t in zip(checks, tops)}
    sf = ROOT / "state.json"; events = []
    if sf.exists():
        st = json.loads(sf.read_text())
    else:
        last = checks[-1]["date"]
        st = {"started": end, "last": last, "deposited": 0.0,
              "ports": {p: {"value": 1.0, "weights": target[last][p]} for p in PORTS}}
        events.append(dict(date=end, event="start", detail=f"weights from the {last} check, moved with prices to {end}"))
    tick = {t for p in PORTS for t in st["ports"][p]["weights"]} | {t for d in target.values() for p in d.values() for t in p}
    px = _prices(tick, "2012-03-01", end)
    day = lambda d: px.index[px.index <= pd.Timestamp(d)][-1]
    last = day(st["last"]); stop = day(end)
    first_run = st["deposited"] == 0
    todo = [(day(d), "check", d) for d in target if pd.Timestamp(d) > last and day(d) <= stop]
    # each finished week is handled once, on its last trading day (known only after a holiday Friday has passed, so that day may equal `last`)
    made = _deposits_made(st); idx = px.index[px.index <= stop]
    done = pd.Timestamp(st["week_done"]) if "week_done" in st else _monday(st["last"]) - pd.Timedelta(days=7)
    todo += [(w, "deposit", None) for w in _weekends(idx) if w >= last and _monday(w) > done and _complete(w, idx)]
    if first_run:
        todo = [t for t in todo if t[1] != "deposit"] + [(stop, "deposit", None)]
    missing = [f"{y}-{md}" for y in range(int(str(last)[:4]), int(end[:4]) + 1) for md in ("03-31", "09-30")
               if last < pd.Timestamp(f"{y}-{md}") <= stop and f"{y}-{md}" not in target]
    if first_run: done = _monday(stop)
    for d, kind, ck in sorted(todo, key=lambda x: (x[0], x[1] == "deposit")):
        if kind == "deposit" and not first_run: done = _monday(d)
        for p in PORTS: _move(st["ports"][p], px, last, d)
        last = d
        if kind == "check":
            for p in PORTS: st["ports"][p]["weights"] = target[ck][p]
            c = next(c for c in checks if c["date"] == ck)
            events.append(dict(date=str(d)[:10], event="check", detail=f"bought {c['bought'] or 'nothing'}; sold {c['sold'] or 'nothing'}"))
        elif made >= deposits_due(st["started"], d) and not first_run:
            events.append(dict(date=str(d)[:10], event="skipped", detail=f"no deposit: {made} already made, {deposits_due(st['started'], d)} due by now"))
        else:
            made += 1
            if first_run and st["deposited"] == 0:
                for p in PORTS: st["ports"][p]["value"] = 0.0
            for p in PORTS: st["ports"][p]["value"] += cfg["weekly_deposit"]
            st["deposited"] += cfg["weekly_deposit"]
            events.append(dict(date=str(d)[:10], event="deposit", detail=f"{cfg['weekly_deposit']:.0f} into each portfolio"))
    for p in PORTS: _move(st["ports"][p], px, last, stop)
    st["last"] = str(stop)[:10]; st["deposits_made"] = made; st["week_done"] = str(done)[:10]
    sf.write_text(json.dumps(st, indent=1) + "\n")
    if events: _log(events)
    hf = ROOT / "history.csv"; new = not hf.exists()
    if not new and not events and hf.read_text().strip().splitlines()[-1].startswith(st["last"]):
        return _report(st, checks, ar, end, missing)
    with open(hf, "a", newline="") as fh:
        w = csv.writer(fh)
        if new: w.writerow(["date", "deposited"] + list(PORTS))
        w.writerow([st["last"], round(st["deposited"], 2)] + [round(st["ports"][p]["value"], 2) for p in PORTS])
    return _report(st, checks, ar, end, missing)


def _next_check(d: str) -> str:
    y = int(d[:4])
    for c in (f"{y}-03-31", f"{y}-09-30", f"{y + 1}-03-31"):
        if c > d: return c


def _report(st: dict, checks: list, ar, end: str, missing: list) -> Path:
    dep = st["deposited"]; c = checks[-1]
    age = (pd.Timestamp(date.today()) - pd.Timestamp(st["last"])).days
    L = [f"# Quantin paper portfolio — {st['last']}", "",
         f"Prices as of {st['last']} ({age} days ago). Started {st['started']}. Deposited so far: ${dep:,.0f}. No real money.", ""]
    if age > 7: L += [f"**Data is {age} days old. Run the refresh before trusting these numbers.**", ""]
    from . import topup
    if topup.FILE.exists() and str(topup.last_sharadar_day()) < st["last"]:
        L += [f"Prices after {topup.last_sharadar_day()} are free ones from Yahoo, checked against Sharadar on the days both have.", ""]
    old = core.stale([t for p in ("core", "top100") for t in st["ports"][p]["weights"]], st["last"])
    if old: L += [f"**No recent price for {', '.join(old[:15])}{' and more' if len(old) > 15 else ''}: carried at the last known price.**", ""]
    for m in missing: L += [f"**Check {m} is due but its screen is not built yet. Run `python -m quantin check`.**", ""]
    L += ["| Portfolio | Value | Gain on deposits |", "|---|---|---|"]
    for p in PORTS:
        v = st["ports"][p]["value"]; L.append(f"| {LABEL[p]} | ${v:,.0f} | {v / dep - 1:+.1%} |" if dep else f"| {LABEL[p]} | ${v:,.0f} | |")
    w = pd.Series(st["ports"]["core"]["weights"]).sort_values(ascending=False)
    L += ["", f"## Core holdings ({len(w)})", "", "| Company | Share | Status at the last check |", "|---|---|---|"]
    for t, x in w.items():
        s = "passes" if c["passes"].get(t) else ("kept by the gamble rule" if c["failed_in_row"].get(t, 0) == 0 else f"failed {c['failed_in_row'][t]} check{'s' if c['failed_in_row'][t] > 1 else ''} in a row (sold at 4)")
        L.append(f"| {t} — {str(ar.names.get(t, ''))[:40].title()} | {x:.1%} | {s} |")
    L += ["", f"Last check {c['date']}: bought {', '.join(c['bought']) or 'nothing'}; sold {', '.join(c['sold']) or 'nothing'}.",
          f"Next check: {_next_check(st['last'])}.", ""]
    from . import desk
    try:
        cv = core.daily_value(checks, end) if desk.CALLS.exists() else None
        L += [desk.scoreboard(end, cv, c["weights"])]
    except Exception as e:
        L += ["## Analysis desks", "", f"Scoreboard failed: {e}", ""]
    out = ROOT / "reports" / f"{st['last']}.md"; out.write_text("\n".join(L) + "\n")
    return out
