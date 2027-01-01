"""The forward lab: rules fixed in advance and run forward from one start date, side by side with v6 and the S&P 500.

Why it exists: 2012-2026 has been searched so many times that no back-test on those years can prove a new idea.
Only days after the start date count here. A rule goes in this file before it starts and is not edited afterwards;
a changed idea is a new entry with a later start.

Each line is the growth of $100 with no deposits, after trading costs of 0.05% a side. Holdings move only at the
31 March and 30 September checks, like v6. At the start each rule holds what it chose at the last check, moved with prices.

Two rules joined later. Both start at the close of 4 January 2027 at v6's value on that day, and neither borrows.
  "brake": in each month it holds v6 when the S&P 500's daily moves in the month before were of their usual size or smaller, and less of v6, with the rest in
  Treasury bills, when they were larger. Why: research/papers. On the US market since 1927 that cost about 1 point a year and cut the worst fall from 84% to 48%.
  "withbot": v6 with up to 20% of the fund in Bitcoin. The share is 20% times what the Bitcoin bot (quantin/bot.py) holds after its run that night, paid for out of v6.
  Why: research/bitcoin/beside_v6.py. The two hardly move together and the bot added to v6 in each of three periods, with worst falls about the same. But it has cost
  about 1 point a year since April 2024, so this is here to be watched.

Files (kept in git; history only ever gets new rows):
  lab/history.csv    one row per trading day
  lab/state.json     current weights
  lab/report.md      the scoreboard
Run by every refresh, or `python -m quantin lab`.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from . import core

ROOT = Path("lab")
START = "2026-12-30"          # the first close after the rules below were written
COST = 0.0005
LATE = "2027-01-04"           # the first close after the two late rules were written
BOT_MAX = 0.20                # most of the fund that "withbot" puts in Bitcoin
LEDGER = "data/ledger80_quarters.parquet"
RULES = {
    "v6": "Core rule v6 (frozen)",
    "eight": "Eight: v6's list, sales growing 5%+ a year over 3 years, the 8 largest, equal money",
    "gurus": "v6's list, only names that 2 or more of 87 famous investors hold at 3%+ of their portfolio, by size",
    "mega8": "The 8 largest non-financial companies, no other rule, equal money",
    "sp500": "S&P 500 with dividends",
    "brake": "v6 with a brake: part of it in Treasury bills after a month when the S&P 500 swung more than usual; never borrows",
    "withbot": "v6 with the Bitcoin bot: up to 20% of the fund in Bitcoin when the bot holds it, the rest in v6",
}


def _cap(ar: core.Arrays) -> np.ndarray:
    return np.nan_to_num(np.where(np.isnan(ar.A["cap"]), ar.A["mcap"], ar.A["cap"]))


def sales_growth(D: str) -> pd.Series:
    """Three-year sales growth a year, by company (CIK), from accounts public on D. No three-year record: missing."""
    d = duckdb.connect().execute(f"""SELECT cik, fy_end::DATE fy, rev FROM read_csv_auto('{core.PANEL}')
      WHERE decided::DATE <= DATE '{D}' QUALIFY row_number() OVER (PARTITION BY cik, fy_end ORDER BY decided)=1""").df()
    d["fy"] = pd.to_datetime(d.fy); last = d.sort_values("fy").groupby("cik").tail(1)
    m = last.merge(d, on="cik", suffixes=("", "0")); gap = (m.fy - m.fy0).dt.days; m = m[gap.between(1000, 1190) & (m.rev0 > 0) & (m.rev > 0)]
    return ((m.rev / m.rev0) ** (1 / 3) - 1).set_axis(m.cik)


def holders(D: str, share: float = 0.03) -> pd.Series:
    """How many of the tracked investors held each stock at `share`+ in the latest quarterly filings public by D."""
    q = pd.Timestamp(D) - pd.Timedelta(days=46); quarter = (q - pd.offsets.QuarterEnd(1)) if q != q + pd.offsets.QuarterEnd(0) else q
    r = duckdb.connect().execute(f"""SELECT ticker, count(DISTINCT investor) n FROM '{LEDGER}'
      WHERE period = DATE '{quarter.date()}' AND weight >= {share} AND ticker IS NOT NULL AND NOT small_book GROUP BY 1""").df()
    if len(r) < 100:
        raise RuntimeError(f"investor filings for {quarter.date()} are missing; run scripts/fetch_13f.py and rebuild the ledger")
    return r.set_index("ticker").n


def brake_share(spy: pd.Series) -> pd.Series:
    """How much of v6 to hold in the month after each month: all of it after a normal or calm one, less after a wild one."""
    size = spy.pct_change().pow(2).groupby(spy.index.to_period("M")).mean(); return (size.expanding(12).median() / size).clip(upper=1.0)


def brake(v6: pd.Series, known: pd.Series, spy: pd.Series, bills: pd.Series | None = None, start: str = LATE) -> pd.Series:
    """The brake's value on every day of `v6` from `start` on. Days already in `known` stay as they were recorded."""
    share = brake_share(spy); hold = lambda d: float(share.get(d.to_period("M") - 1, 1.0)); out = known.dropna().to_dict(); days = v6.index[v6.index >= pd.Timestamp(start)]
    b = pd.Series(1.0, index=days) if bills is None else bills.reindex(days, method="ffill")
    for p, d in zip([None, *days[:-1]], days):
        if d in out: continue
        if p is None: out[d] = float(v6[d]); continue
        w, rest = hold(d), b[d] / b[p] - 1; out[d] = out[p] * (1 + w * (v6[d] / v6[p] - 1) + (1 - w) * (0.0 if np.isnan(rest) else rest) - 2 * COST * abs(w - hold(p)))
    return pd.Series(out, dtype=float).sort_index()


def withbot(v6: pd.Series, known: pd.Series, bot: pd.DataFrame, start: str = LATE) -> pd.Series:
    """v6 with up to 20% of the fund in Bitcoin, on every day of `v6` from `start` on. `bot`: its price and share by the moment of each run (UTC).
    A run belongs to the last trading day that had closed by then, wherever in the world the laptop is. A night without a run keeps the last share; the price
    catches up at the next one. Days already in `known` stay as they were recorded."""
    from .bot import COST as FEE
    at = v6.index.searchsorted(bot.index - pd.Timedelta(hours=20), side="right") - 1; B = bot[at >= 0].groupby(v6.index[at[at >= 0]]).last()
    out = known.dropna().to_dict(); days = v6.index[v6.index >= pd.Timestamp(start)]; B = B.reindex(B.index.union(days)).ffill().reindex(days); f = (BOT_MAX * B.share).fillna(0.0)
    for k, d in enumerate(days):
        if d in out: continue
        if k == 0: out[d] = float(v6[d]); continue
        p = days[k - 1]; b = B.price[d] / B.price[p] - 1; b = 0.0 if np.isnan(b) else b
        out[d] = out[p] * (1 + f[p] * b + (1 - f[p]) * (v6[d] / v6[p] - 1) - (COST + FEE) * abs(f[p] - (f[days[k - 2]] if k > 1 else 0.0)))
    return pd.Series(out, dtype=float).sort_index()


def choose(rule: str, ar: core.Arrays, checks: list[dict], i: int) -> dict[str, float]:
    """Weights the rule wants at check i."""
    D = ar.DATES[i]; cap = _cap(ar)[i]; IX = {t: j for j, t in enumerate(ar.TK)}; own = list(checks[i]["weights"])
    if rule == "v6":
        return dict(checks[i]["weights"])
    if rule == "sp500":
        return {"SPY": 1.0}
    if rule == "eight":
        key = pd.read_csv(core.SCREENS / D / "key.csv", usecols=["ticker", "cik"]).drop_duplicates("ticker").set_index("ticker").cik
        g = sales_growth(D); g = g[~g.index.duplicated()]
        ok = [t for t in own if g.get(key.get(t, -1), -9.0) >= 0.05]
        pick = sorted(ok, key=lambda t: -cap[IX[t]])[:8]
        return {t: 1 / len(pick) for t in pick}
    if rule == "gurus":
        h = holders(D); pick = [t for t in own if h.get(t, 0) >= 2]
        if not pick: raise RuntimeError(f"no v6 holding is held by two investors at {D}")
        s = sum(cap[IX[t]] for t in pick); return {t: float(cap[IX[t]] / s) for t in pick}
    if rule == "mega8":
        with np.errstate(invalid="ignore"):
            r = np.where((ar.A["capr"][i] <= 100) & ar.B["present"][i], ar.A["capr"][i], np.inf)
        return {ar.TK[j]: 1 / 8 for j in np.argsort(r, kind="stable")[:8]}
    raise KeyError(rule)


def path(target: dict[str, dict], px: pd.DataFrame, start: str, cost: float = COST) -> tuple[pd.Series, dict]:
    """Daily value (1.0 on the first trading day on or after `start`) and today's weights.
    target: {check date: weights}. Weights drift with prices between checks."""
    day = lambda d: px.index[px.index <= pd.Timestamp(d)][-1]
    first = px.index[px.index >= pd.Timestamp(start)]
    if not len(first): return pd.Series(dtype=float), {}
    s0 = first[0]; dates = sorted(target); prev = [d for d in dates if day(d) <= s0][-1]
    def grow(w: pd.Series, a, b) -> pd.Series: return w * (px.loc[b, w.index] / px.loc[a, w.index]).fillna(1.0)
    w = grow(pd.Series(target[prev], dtype=float), day(prev), s0); w = w / w.sum(); v, a, out = 1.0, s0, {s0: 1.0}
    for d in [x for x in dates if day(x) > s0] + [None]:
        z = day(d) if d else px.index[-1]
        seg = px.loc[(px.index > a) & (px.index <= z), w.index]
        for t, m in ((seg / px.loc[a, w.index]).fillna(1.0) * w).sum(axis=1).items(): out[t] = v * m
        if z > a: g = grow(w, a, z); v = v * float(g.sum()); w = g / g.sum(); a = z
        if d:
            new = pd.Series(target[d], dtype=float); names = new.index.union(w.index)
            v *= 1 - cost * float((new.reindex(names).fillna(0) - w.reindex(names).fillna(0)).abs().sum()); out[z] = v; w = new
    return pd.Series(out).sort_index(), w.to_dict()


def update(end: str | None = None, start: str = START) -> Path:
    """Value every rule to the latest price day, add the new days to the history, write the scoreboard."""
    from . import paper
    ROOT.mkdir(exist_ok=True); spy = paper._spy(); end = end or min(core.latest_price_date(), str(spy.index.max())[:10])
    if end < start:
        (ROOT / "report.md").write_text(f"# Forward lab\n\nStarts at the close of {start}. Prices so far run to {end}.\n"); return ROOT / "report.md"
    ar = core.build(end); checks = core.run(ar); first = max(i for i, d in enumerate(ar.DATES) if d <= start); idx = range(first, len(ar.DATES))
    targets, failed = {}, {}
    for r in RULES:
        if r in ("brake", "withbot"): continue
        try: targets[r] = {ar.DATES[i]: choose(r, ar, checks, i) for i in idx}
        except Exception as e: failed[r] = str(e)
    px = paper._prices({t for tg in targets.values() for w in tg.values() for t in w}, str(pd.Timestamp(ar.DATES[first]) - pd.Timedelta(days=15))[:10], end)
    vals, state = {}, {}
    for r, tg in targets.items(): vals[r], state[r] = path(tg, px, start)
    new = pd.DataFrame(vals); hf = ROOT / "history.csv"; cols = list(RULES)
    if hf.exists():
        old = pd.read_csv(hf, parse_dates=["date"]).set_index("date"); last = old.index[-1]
        if list(old.columns) != cols: old = old.reindex(columns=cols); _write(hf, old, "w")      # a rule that joined later gets an empty column; what was recorded stays
        add = new[new.index > last]
        rows = pd.DataFrame({c: old[c].iloc[-1] * add[c] / new[c].get(last, np.nan) if c in add and c in old and last in new.index else np.nan for c in cols}, index=add.index)   # carry on from what was recorded
    else:
        old, rows = None, 100 * new.reindex(columns=cols)
    both = rows if old is None else pd.concat([old, rows]); v6 = both["v6"].dropna(); bil, bf = Path("data/reference/bil_full.csv"), Path("bot/history.csv")
    bot = pd.read_csv(bf) if bf.exists() else pd.DataFrame({"time": [], "price": [], "share": []}); bot = bot.set_index(pd.DatetimeIndex(pd.to_datetime(bot.time, utc=True)).tz_localize(None))[["price", "share"]].astype(float)
    lines = {"brake": brake(v6, both["brake"], spy, paper._spy(bil) if bil.exists() else None), "withbot": withbot(v6, both["withbot"], bot)}
    left = {"brake": ("BIL", 1 - float(brake_share(spy).get(pd.Timestamp(end).to_period("M") - 1, 1.0))), "withbot": ("Bitcoin", BOT_MAX * float(bot.share.iloc[-1]) if len(bot) else 0.0)}
    for r, line in lines.items():
        rows[r] = line.reindex(rows.index); name, x = left[r]
        if len(line): state[r] = {**{t: w * (1 - x) for t, w in state.get("v6", {}).items()}, name: x}
        else: failed[r] = f"joins at the close of {LATE}"
    _write(hf, rows, "a")
    (ROOT / "state.json").write_text(json.dumps({"started": start, "last": end, "ports": {r: {"weights": {t: round(x, 6) for t, x in w.items()}} for r, w in state.items()}}, indent=1) + "\n")
    return _report(state, failed)


def _write(f: Path, rows: pd.DataFrame, mode: str) -> None:
    with open(f, mode, newline="") as fh:
        w = csv.writer(fh)
        if fh.tell() == 0: w.writerow(["date", *rows.columns])
        for d, x in rows.iterrows(): w.writerow([str(d)[:10]] + ["" if pd.isna(v) else round(float(v), 4) for v in x])


def _report(state: dict, failed: dict) -> Path:
    h = pd.read_csv(ROOT / "history.csv", parse_dates=["date"]).set_index("date"); days = len(h) - 1; last = h.ffill().iloc[-1]
    L = ["# Forward lab", "", f"Rules fixed before {START} and run forward from that close. {days} trading day{'s' if days != 1 else ''} so far, to {str(h.index[-1])[:10]}. "
         "Fewer than about 250 days says nothing; three years says something.", "", "| Rule | $100 is now | Against the S&P 500 | Worst fall |", "|---|---|---|---|"]
    for r, text in RULES.items():
        if pd.isna(last.get(r, np.nan)): L.append(f"| {text} | {'' if r in failed and failed[r].startswith('joins') else 'not running: '}{failed.get(r, 'no prices')} | | |"); continue
        s = h[r].dropna(); L.append(f"| {text} | ${last[r]:.2f} | {(last[r] - last['sp500']) / 100:+.1%} | {(s / s.cummax() - 1).min():.1%} |")
    L += ["", "## What each rule holds", ""]
    for r, w in state.items():
        if r != "sp500": L.append(f"- **{r}**: " + ", ".join(f"{t} {x:.0%}" for t, x in sorted(w.items(), key=lambda kv: -kv[1])[:12]) + (f" and {len(w) - 12} more" if len(w) > 12 else ""))
    out = ROOT / "report.md"; out.write_text("\n".join(L) + "\n"); return out
