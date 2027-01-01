"""The news desk: when bad news hits a large company, buy it if it is a scare, short it if it is a lasting problem. Paper only.

Siddharth asked for it on 1 Jan 2027. It runs next to the fund, which keeps following the frozen rule: the page shows the fund
without and with the desk's trades.

What sets it off
  - one of the 500 largest US non-financial companies, or anything the fund holds, closes 10+ points behind the S&P 500 in one day;
  - a filing that spells trouble (cyber attack, accounts withdrawn, late report, write-down, debt called in, bankruptcy).
Who judges: a prosecutor, a defender and a judge (quantin/watch/trial.py). They need the AI key. By hand: `python -m quantin news rule`.
What follows is fixed here, not chosen by the AI
  scare, 65%+ sure, and the stock fell 10+ points in a day    buy, 1.5% of the fund
  lasting problem, 65%+ sure                                  short, 0.75% of the fund
  anything else                                               nothing
A trade opens at the first close after the ruling and ends after 126 trading days (six months). A short also ends if the stock
rises 50%. At most 25 buys and 25 shorts at a time. A later ruling that disagrees ends the trade. Money for a buy comes out of the
fund and money from a short goes into it, so the desk gains only when its stocks beat, or trail, the fund itself.
Why these numbers: research/news and research/papers/breadth.py (1,428 sudden falls among the 500 largest, 2012-2023). Until 1 Jan 2027, before the first trade
opened, it covered the 200 largest at twice these sizes: many small bets need less luck than a few big ones, and ranks 201-500 paid better for scares.

Files (news/, kept in git; the three lists only ever get new rows)
  shocks.csv    sudden falls          verdicts.csv  every ruling and what it led to          history.csv   the fund without and with the desk
  state.json    trades for the page   report.md     the same, readable                       universe.csv  the companies it covers
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

FALL, TOP, QUIET, WINDOW = .10, 500, 60, 10          # fall in a day, companies covered, days without an earlier fall, trading days to rule
SURE, BUY, SHORT, HOLD, STOP, ROOM = .65, .015, .0075, 126, .50, 25
COST, BORROW, START = .0005, .005, "2026-12-31"      # a side; a year; the last close before the first ruling
TROUBLE = {"1.03", "1.05", "2.04", "2.06", "3.01", "4.02"}
SHOCK_F = ["id", "day", "ticker", "company", "fall", "stock", "sp500", "rank", "held", "found"]
VERDICT_F = ["id", "made", "ticker", "company", "trigger", "fall", "news", "verdict", "sure", "why", "wrong_if", "sources", "judge", "action", "note"]
SIDE = {"buy": 1, "short": -1}


def _read(f: Path) -> list[dict]:
    return list(csv.DictReader(open(f))) if f.exists() else []


def _append(f: Path, fields: list[str], rows: list[dict]) -> None:
    f.parent.mkdir(parents=True, exist_ok=True); new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new: w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- what happened
def universe(ar) -> dict[str, int]:
    """The largest at the last check, with their rank. Foreign shares traded as receipts are left out: their market value is counted wrongly."""
    import duckdb
    adr = set(duckdb.connect().execute("""SELECT ticker FROM 'data/sharadar/tickers.parquet' WHERE "table"='SEP' AND category ILIKE 'ADR%'""").df().ticker)
    with np.errstate(invalid="ignore"): ok = np.flatnonzero((ar.A["capr"][-1] <= TOP) & ar.B["present"][-1])
    return {ar.TK[j]: int(ar.A["capr"][-1, j]) for j in ok if ar.TK[j] not in adr}


def covered(root: Path = Path(".")) -> set[str]:
    """The companies the desk covers, as written down by the last scan."""
    return {r["ticker"] for r in _read(root / "news/universe.csv")}


def gap(px: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    """Each day's return minus the S&P 500's."""
    return px.pct_change(fill_method=None).sub(spy.reindex(px.index).ffill().pct_change(), axis=0)


def falls(px: pd.DataFrame, spy: pd.Series, window: int = WINDOW) -> list[dict]:
    """Sudden falls in the last `window` trading days that are the stock's first in 60."""
    ab, out = gap(px, spy), []; r, s = px.pct_change(fill_method=None), spy.reindex(px.index).ffill().pct_change()
    for t in px.columns:
        hit = np.flatnonzero(ab[t].to_numpy() <= -FALL)
        for n, k in enumerate(hit):
            if k < len(px) - window or (n and k - hit[n - 1] <= QUIET): continue
            out.append(dict(day=str(px.index[k])[:10], ticker=t, fall=round(float(ab[t].iloc[k]), 4), stock=round(float(r[t].iloc[k]), 4), sp500=round(float(s.iloc[k]), 4)))
    return sorted(out, key=lambda x: (x["day"], x["fall"]))


def scan(root: Path = Path("."), end: str | None = None) -> list[dict]:
    """Write down new sudden falls. Needs no AI."""
    from . import core, paper
    end = end or core.latest_price_date(); ar = core.build(end); u = universe(ar); held = core.run(ar)[-1]["weights"]
    f = root / "news/universe.csv"; f.parent.mkdir(exist_ok=True); f.write_text("ticker,rank\n" + "".join(f"{t},{r}\n" for t, r in sorted(u.items(), key=lambda x: x[1])))
    px = core.daily_prices(set(u) | set(held), str(pd.Timestamp(end) - pd.Timedelta(days=200))[:10], end); old = {r["id"] for r in _read(root / "news/shocks.csv")}
    new = [dict(x, id=f"{x['ticker']}-{x['day']}", company=str(ar.names.get(x["ticker"], ""))[:60], rank=u.get(x["ticker"], ""), held=round(held.get(x["ticker"], 0.0), 4), found=date.today().isoformat()) for x in falls(px, paper._spy())]
    new = [x for x in new if x["id"] not in old]
    if new: _append(root / "news/shocks.csv", SHOCK_F, new)
    return new


def worst_day(ticker: str, window: int = WINDOW) -> float:
    """The stock's worst day against the S&P 500 in the last `window` trading days (0 when there are no prices on this computer)."""
    try:
        from . import core, paper
        end = core.latest_price_date(); px = core.daily_prices({ticker}, str(pd.Timestamp(end) - pd.Timedelta(days=40))[:10], end)
        return min(0.0, round(float(gap(px, paper._spy())[ticker].tail(window).min()), 4)) if ticker in px else 0.0
    except Exception: return 0.0


def trouble(r: dict) -> bool:
    """Is this filing (a row of the inbox) the kind that goes to the news desk?"""
    return r["form"].startswith("NT ") or bool(TROUBLE & set(r["items"].split()))


def waiting(root: Path = Path("."), today: date | None = None) -> list[dict]:
    """Bad news nobody has ruled on yet, one event per company: what the fund holds first, then the largest."""
    from .watch import universe as u
    today = today or date.today(); start = (today - timedelta(days=WINDOW + 2 * (WINDOW // 5) + 1)).isoformat(); held = u.holdings(root)
    judged = {t for v in _read(root / "news/verdicts.csv") for t in v["trigger"].split(";")}; by: dict[str, dict] = {}
    for x in _read(root / "news/shocks.csv"):
        if x["day"] < start or x["id"] in judged: continue
        by[x["ticker"]] = dict(source="price", ticker=x["ticker"], kind="sudden-fall", url="", triggers=[x["id"]], fall=float(x["fall"]), company=x["company"], says=[], order=(0 if x["ticker"] in held else 1, int(x["rank"] or 999)),
                               title=f"{x['ticker']} ({x['company']}) moved {float(x['stock']):+.1%} on {x['day']} while the S&P 500 moved {float(x['sp500']):+.1%}")
    for r in _read(root / "desk/inbox.csv"):
        if r["filed"] < (today - timedelta(days=7)).isoformat() or r["accession"] in judged or not trouble(r): continue
        line = f"{r['form']} filed {r['filed']}: {r['what']} ({r['url']})"; e = by.get(r["ticker"])
        if e: e["says"].append(line); e["triggers"].append(r["accession"]); continue
        by[r["ticker"]] = dict(source="sec", ticker=r["ticker"], kind=r["form"], url=r["url"], triggers=[r["accession"]], fall=None, company=r["company"], says=[], order=(0 if r["ticker"] in held else 1, 500), title=f"{r['ticker']} ({r['company']}): {line}")
    out = sorted(by.values(), key=lambda e: e["order"])
    for e in out: e.update(id="news:" + ";".join(e["triggers"]), level="news", extra={"summary": ("Also: " + "; ".join(e["says"])) if e["says"] else ""})
    return out


# ---------------------------------------------------------------- the ruling and what follows from it
def act(verdict: str, sure: float, fall: float) -> tuple[str, str]:
    """(buy / short / none, why not) from the ruling. The AI has no say in this part."""
    if verdict not in ("scare", "problem"): return "none", "neither a scare nor a lasting problem"
    if sure < SURE: return "none", f"not sure enough: {sure:.0%}, and it takes {SURE:.0%}"
    if verdict == "problem": return "short", ""
    return ("buy", "") if fall <= -FALL else ("none", f"no discount to buy: its worst day was {abs(fall) * 100:.1f} points behind the S&P 500, and it takes {FALL * 100:.0f}")


def check(j: dict) -> list[str]:
    """What is wrong with a ruling (empty list = fine)."""
    bad = [k for k in ("news", "why", "wrong_if", "sources") if not str(j.get(k) or "").strip()]
    if j.get("verdict") not in ("scare", "problem", "neither"): bad.append("verdict")
    try: ok = .5 <= float(j.get("sure")) <= .99
    except (TypeError, ValueError): ok = False
    if not ok and j.get("verdict") != "neither": bad.append("sure")
    return bad + ([] if len(str(j.get("why", "")).split()) >= 12 else ["why (too short)"])


def record(j: dict, ticker: str, company: str = "", triggers: list[str] | None = None, fall: float | None = None, judge: str = "AI", root: Path = Path("."), now: datetime | None = None) -> dict:
    """Write a ruling down, with the trade it leads to. It can't be dated back or changed later."""
    bad = check(j)
    if bad: raise ValueError("this ruling can't be used; problem with: " + ", ".join(bad))
    old = _read(root / "news/verdicts.csv"); fall = worst_day(ticker) if fall is None else float(fall); clean = lambda x: " ".join(str(x).split())
    try: sure = float(j.get("sure"))
    except (TypeError, ValueError): sure = .5
    action, note = act(j["verdict"], sure, fall); now = now or datetime.now(timezone.utc)
    row = dict(id=f"N{len(old) + 1:03d}", made=now.strftime("%Y-%m-%dT%H:%M:%SZ"), ticker=ticker.upper(), company=company[:60], trigger=";".join(triggers or []), fall=round(fall, 4), news=clean(j["news"]), verdict=j["verdict"],
               sure=f"{sure:.2f}", why=clean(j["why"]), wrong_if=clean(j["wrong_if"]), sources=clean(j["sources"]), judge=judge, action=action, note=note)
    _append(root / "news/verdicts.csv", VERDICT_F, [row]); return row


def first_close(made: str, days: pd.DatetimeIndex) -> int | None:
    """Position of the first close after the ruling. New York closes at 21:00 UTC in winter and 20:00 in summer; 20:00 is used all year, so a trade never opens before its ruling."""
    k = np.flatnonzero(days + pd.Timedelta(hours=20) > pd.Timestamp(made).tz_localize(None)); return int(k[0]) if len(k) else None


def simulate(verdicts: list[dict], px: pd.DataFrame, fund: pd.Series, start: str = START) -> tuple[pd.DataFrame, list[dict]]:
    """Run every ruling through the rules, day by day. Returns the fund (100 at the start) without and with the desk, and the trades."""
    days = fund.index[fund.index >= pd.Timestamp(start)]; P = px.reindex(px.index.union(days)).ffill().reindex(days); F = (fund.reindex(days) / fund[days[0]]).to_numpy(); S = P["SPY"].to_numpy()
    when: dict[int, list] = {}; trades, live, V, line = [], [], 100.0, []
    for v in sorted(verdicts, key=lambda v: v["made"]):
        k = first_close(v["made"], days)
        if k is not None: when.setdefault(k, []).append(v)
        elif v["action"] in SIDE: trades.append(dict(id=v["id"], ticker=v["ticker"], side=v["action"], status="opens at the next close"))

    def end(x: dict, k: int, why: str) -> None:
        nonlocal V
        V -= 2 * COST * x["stock"]; live.remove(x); x.update(status="closed", why=why, closed=str(days[k])[:10])

    for k, d in enumerate(days):
        if k:
            f = F[k] / F[k - 1]; g = 0.0
            for x in live:
                r = P[x["ticker"]].iloc[k] / P[x["ticker"]].iloc[k - 1] - 1; r = 0.0 if np.isnan(r) else r; s = SIDE[x["side"]]
                g += s * (x["stock"] * r - x["swap"] * (f - 1)) - (x["stock"] * BORROW / 252 if s < 0 else 0); x["stock"] *= 1 + r; x["swap"] *= f
            V = V * f + g
            for x in list(live):
                x["now"] = float(P[x["ticker"]].iloc[k] / P[x["ticker"]].iloc[x["k"]] - 1); x["sp"] = float(S[k] / S[x["k"]] - 1)
                if k - x["k"] >= HOLD: end(x, k, "six months are up")
                elif x.get("stop"): end(x, k, f"the stock rose {STOP:.0%}")
                elif x["side"] == "short" and x["now"] >= STOP: x["stop"] = True                       # seen at this close, covered at the next
        for v in when.get(k, []):
            t = v["ticker"]; mine = next((x for x in live if x["ticker"] == t), None)
            if mine and v["verdict"] == ("problem" if mine["side"] == "buy" else "scare"): end(mine, k, f"ruling {v['id']} disagrees"); mine = None
            if v["action"] not in SIDE or mine: continue
            x = dict(id=v["id"], ticker=t, side=v["action"])
            if t not in P or np.isnan(P[t].iloc[k]): trades.append(dict(x, status="no price, not opened")); continue
            if sum(y["side"] == x["side"] for y in live) >= ROOM: trades.append(dict(x, status=f"no room, {ROOM} already open")); continue
            n = (BUY if x["side"] == "buy" else SHORT) * V; x.update(status="open", opened=str(d)[:10], k=k, size=n / V, stock=n, swap=n, now=0.0, sp=0.0); V -= 2 * COST * n; live.append(x); trades.append(x)
        line.append((100 * F[k], V))
    for x in trades:
        for key in ("stock", "swap", "k", "stop"): x.pop(key, None)
        x["rel"] = SIDE[x["side"]] * (x["now"] - x["sp"]) if "now" in x else None
    return pd.DataFrame(line, index=days, columns=["fund", "with_desk"]), trades


def marks(verdicts: list[dict], px: pd.DataFrame) -> list[dict]:
    """Every ruling against the market, traded or not: did a scare beat the S&P 500, did a problem trail it, from the first close after and over six months?"""
    out = []
    for v in verdicts:
        if v["verdict"] == "neither" or v["ticker"] not in px: continue
        k = first_close(v["made"], px.index)
        if k is None or k + 1 >= len(px): continue
        z = min(k + HOLD, len(px) - 1); r = px[v["ticker"]].iloc[z] / px[v["ticker"]].iloc[k] - px["SPY"].iloc[z] / px["SPY"].iloc[k]
        if not np.isnan(r): out.append(dict(id=v["id"], rel=float(r), right=bool((r > 0) == (v["verdict"] == "scare")), done=bool(z == k + HOLD)))
    return out


def update(root: Path = Path("."), end: str | None = None) -> Path:
    """Bring the desk up to the latest prices: history, trades, report."""
    from . import core, paper
    v = _read(root / "news/verdicts.csv"); end = end or min(core.latest_price_date(), str(paper._spy().index.max())[:10]); rep = root / "news/report.md"; rep.parent.mkdir(exist_ok=True)
    if end < START:
        st = dict(started=START, last=end, fund=100.0, with_desk=100.0, marks=[], trades=[dict(id=x["id"], ticker=x["ticker"], side=x["action"], status="opens at the next close") for x in v if x["action"] in SIDE])
    else:
        fund = core.daily_value(core.run(core.build(end)), end); px = paper._prices({x["ticker"] for x in v} | {"AAPL"}, str(pd.Timestamp(START) - pd.Timedelta(days=10))[:10], end)
        h, trades = simulate(v, px, fund); hf = root / "news/history.csv"; old = _read(hf); day = lambda d: str(d)[:10]
        if old:                                                                                       # carry on from what was recorded
            last, now = old[-1], h[h.index <= old[-1]["date"]].iloc[-1]; h = h.assign(**{c: float(last[c]) * h[c] / now[c] for c in h}); rows = h[h.index > last["date"]]
        else: rows = h
        _append(hf, ["date", "fund", "with_desk"], [dict(date=day(d), fund=round(a, 4), with_desk=round(b, 4)) for d, (a, b) in zip(rows.index, rows.to_numpy())])
        st = dict(started=START, last=end, fund=round(float(h.fund.iloc[-1]), 4), with_desk=round(float(h.with_desk.iloc[-1]), 4), marks=marks(v, px), trades=trades)
    (root / "news/state.json").write_text(json.dumps(st, indent=1) + "\n"); rep.write_text(report(st, v, len(waiting(root)))); return rep


def report(st: dict, v: list[dict], left: int) -> str:
    done = [m for m in st["marks"] if m["done"]]; by = {t["id"]: t for t in st["trades"]}; pc = lambda x: "" if x is None else f"{x:+.1%}"
    L = ["# News desk", "", f"Started {st['started']}, prices to {st['last']}. Paper money. $100 in the fund is ${st['fund']:.2f} without the desk and ${st['with_desk']:.2f} with it.",
         f"Rulings: {len(v)}. Finished after six months: {len(done)}, right: {sum(m['right'] for m in done)}. Waiting for a ruling: {left}.", "",
         "| Ruling | Company | Says | Sure | Trade | Stock so far | S&P 500 | For us |", "|---|---|---|---|---|---|---|---|"]
    for x in v[::-1]:
        t = by.get(x["id"], {}); trade = f"{x['action']}, {t['status']}" + (f" ({t['why']})" if t.get("why") else "") if t else f"none: {x['note']}"
        L.append(f"| {x['id']}, {x['made'][:10]} | {x['ticker']} | {x['verdict']} | {float(x['sure']):.0%} | {trade} | {pc(t.get('now'))} | {pc(t.get('sp'))} | {pc(t.get('rel'))} |")
    for x in v[::-1]: L += ["", f"**{x['id']} {x['ticker']}: {x['verdict']}.** {x['news']} {x['why']} Wrong if: {x['wrong_if']} Judge: {x['judge']}. Sources: {x['sources']}"]
    return "\n".join(L) + "\n"
