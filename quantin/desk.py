"""The analysis desks: a red-flag desk (stocks to avoid) and an undercurrents desk (stocks to own).

For now the desks have NO power over the portfolio. Every call is written down, dated and committed to git,
then scored against what really happens. They earn power only on Siddharth's decision, after a record.

Files (desk/, kept in git, never edited after the fact):
  calls.csv        one row per call
  resolutions.csv  whether each call's written prediction came true (added later, append-only)
  config.json      the desks' current power (stage 0 = log only)
  scoreboard.md    written by `python -m quantin desk score` and by every paper update

Two scores per call:
  1. Market score (automatic). From the close on the first trading day after the call, over 12 months:
     a red-flag call is right if the stock does worse than the S&P 500; an undercurrents call is right
     if it does better. Open calls show their result so far.
  2. Prediction score (Brier). Each call states something checkable ("cuts its profit forecast within
     12 months") with a probability. When it resolves, the Brier score is (probability - outcome)^2.
     0 is perfect; always saying 50% scores 0.25.

Shadow overlay: what the desks would have added if they had stage-1 power (vetoes up to 10% of the core,
added stocks 2% each up to 10%), measured against the core rule's daily return.
"""
from __future__ import annotations

import csv
import json
import subprocess
from datetime import date
from pathlib import Path

import pandas as pd

from . import core

ROOT = Path("desk")
CALLS = ROOT / "calls.csv"
RES = ROOT / "resolutions.csv"
CALL_FIELDS = ["id", "made", "desk", "ticker", "action", "probability", "prediction", "resolves_by", "thesis", "evidence"]
RES_FIELDS = ["id", "resolved", "came_true", "note"]
DESKS = {"redflag": "avoid", "undercurrent": "own"}
HORIZON_DAYS = 365
CONFIG = {"stage": 0,
          "stage_1": {"veto_cap": 0.10, "add_each": 0.02, "add_cap": 0.10},
          "promotion_needs": "at least 10 calls with a full 12-month market result; at least 60% right; "
                             "Brier below 0.25 on resolved predictions; shadow overlay positive. Siddharth decides."}


def _read(f: Path, fields: list[str]) -> list[dict]:
    return list(csv.DictReader(open(f))) if f.exists() else []


def _append(f: Path, fields: list[str], row: dict) -> None:
    ROOT.mkdir(exist_ok=True); new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if new: w.writeheader()
        w.writerow(row)


def _commit(msg: str, files: list[Path]) -> None:
    try:
        subprocess.run(["git", "add", *map(str, files)], check=True, capture_output=True)
        subprocess.run(["git", "commit", "-q", "-m", msg, "--", *map(str, files)], check=True, capture_output=True)
    except Exception as e:          # the call is still on disk; the next paper commit picks it up
        print(f"  (git commit skipped: {e})")


def config() -> dict:
    f = ROOT / "config.json"
    cfg = {**CONFIG, **(json.loads(f.read_text()) if f.exists() else {})}
    ROOT.mkdir(exist_ok=True); f.write_text(json.dumps(cfg, indent=2) + "\n")
    return cfg


def add(desk: str, ticker: str, probability: float, prediction: str, resolves_by: str, thesis: str,
        evidence: str, made: str | None = None, commit: bool = True) -> dict:
    """Write down a new call. `made` defaults to today; back-dating is refused."""
    if desk not in DESKS: raise ValueError(f"desk must be one of {list(DESKS)}")
    made = made or date.today().isoformat()
    if made < date.today().isoformat(): raise ValueError("calls cannot be back-dated")
    if not 0.5 <= probability <= 0.99: raise ValueError("probability must be between 0.5 and 0.99")
    if resolves_by <= made: raise ValueError("resolves_by must be after the call date")
    if len(thesis.split()) < 15: raise ValueError("thesis too short: say why, in at least 15 words")
    if not evidence.strip(): raise ValueError("evidence (links or filings) is required")
    calls = _read(CALLS, CALL_FIELDS)
    row = dict(id=f"{desk[0].upper()}{len(calls) + 1:03d}", made=made, desk=desk, ticker=ticker.upper(),
               action=DESKS[desk], probability=f"{probability:.2f}", prediction=prediction.strip(),
               resolves_by=resolves_by, thesis=thesis.strip(), evidence=evidence.strip())
    _append(CALLS, CALL_FIELDS, row)
    if commit: _commit(f"Desk call {row['id']}: {row['action']} {row['ticker']}", [CALLS])
    return row


def resolve(call_id: str, came_true: bool, note: str, commit: bool = True) -> dict:
    calls = {c["id"]: c for c in _read(CALLS, CALL_FIELDS)}
    if call_id not in calls: raise KeyError(call_id)
    if call_id in {r["id"] for r in _read(RES, RES_FIELDS)}: raise ValueError(f"{call_id} is already resolved")
    row = dict(id=call_id, resolved=date.today().isoformat(), came_true=int(came_true), note=note.strip())
    _append(RES, RES_FIELDS, row)
    if commit: _commit(f"Desk call {call_id} resolved: {'true' if came_true else 'false'}", [RES])
    return row


def _spy() -> pd.Series:
    rows = [r for r in csv.reader(open("data/reference/spy_full.csv")) if len(r) > 1 and len(r[0]) >= 10 and r[0][4] == "-" and r[1]]
    return pd.Series({pd.Timestamp(r[0][:10]): float(r[1]) for r in rows}).sort_index()


def market_scores(calls: list[dict], px: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    """Return of each call's stock minus the S&P 500, from the first close after the call, up to 12 months."""
    out = []
    for c in calls:
        t = c["ticker"]; made = pd.Timestamp(c["made"])
        if t not in px.columns:
            out.append(dict(id=c["id"], start=None, end=None, rel=None, right=None, complete=False)); continue
        s = px[t].dropna(); s = s[s.index > made]
        m = spy[spy.index > made]
        if s.empty or m.empty:
            out.append(dict(id=c["id"], start=None, end=None, rel=None, right=None, complete=False)); continue
        a = s.index[0]; stop = a + pd.Timedelta(days=HORIZON_DAYS)
        s, m = s[s.index <= stop], m[(m.index >= a) & (m.index <= stop)]
        z = min(s.index[-1], m.index[-1])
        rel = (s[:z].iloc[-1] / s.iloc[0]) - (m[:z].iloc[-1] / m.iloc[0])
        right = rel < 0 if c["action"] == "avoid" else rel > 0
        out.append(dict(id=c["id"], start=str(a)[:10], end=str(z)[:10], rel=float(rel), right=bool(right),
                        complete=z >= stop - pd.Timedelta(days=5)))
    return pd.DataFrame(out, columns=["id", "start", "end", "rel", "right", "complete"])


def overlay(calls: list[dict], core_value: pd.Series, core_w: dict, px: pd.DataFrame, cfg: dict) -> pd.Series:
    """Growth of $1 in 'core + desks at stage-1 power' divided by $1 in the core alone (1.0 = no difference)."""
    if not calls: return pd.Series(dtype=float)
    s1 = cfg["stage_1"]; start = min(pd.Timestamp(c["made"]) for c in calls)
    rc = core_value.pct_change(); r = px.pct_change().reindex(rc.index)
    days = rc.index[rc.index > start]; edge = []
    for d in days:
        live = [c for c in calls if pd.Timestamp(c["made"]) < d <= pd.Timestamp(c["resolves_by"]) and c["ticker"] in r.columns]
        vetoes = sorted([c for c in live if c["action"] == "avoid"], key=lambda c: -float(c["probability"]))
        adds = sorted([c for c in live if c["action"] == "own"], key=lambda c: -float(c["probability"]))
        e, used = 0.0, 0.0
        for c in vetoes:
            w = min(core_w.get(c["ticker"], 0.0), s1["veto_cap"] - used)
            if w <= 0: continue
            used += w; e -= w * ((r.at[d, c["ticker"]] if pd.notna(r.at[d, c["ticker"]]) else 0.0) - rc[d])
        used = 0.0
        for c in adds:
            w = min(s1["add_each"], s1["add_cap"] - used)
            if w <= 0: break
            used += w; e += w * ((r.at[d, c["ticker"]] if pd.notna(r.at[d, c["ticker"]]) else 0.0) - rc[d])
        edge.append(e)
    return (1 + pd.Series(edge, index=days)).cumprod()


def scoreboard(end: str | None = None, core_value: pd.Series | None = None, core_w: dict | None = None) -> str:
    """Markdown scoreboard; also saved to desk/scoreboard.md."""
    cfg = config(); calls = _read(CALLS, CALL_FIELDS); res = {r["id"]: r for r in _read(RES, RES_FIELDS)}
    L = ["## Analysis desks", "", f"Power: stage {cfg['stage']} ({'log only, no effect on the portfolio' if cfg['stage'] == 0 else 'see desk/config.json'})."]
    if not calls:
        L += ["", "No calls yet.", ""]; text = "\n".join(L) + "\n"
        (ROOT / "scoreboard.md").write_text(text); return text
    end = end or core.latest_price_date()
    px = core.daily_prices({c["ticker"] for c in calls}, min(c["made"] for c in calls), end)
    ms = market_scores(calls, px, _spy()).set_index("id")
    done = ms[ms.complete]; resolved = [c for c in calls if c["id"] in res]
    brier = [(float(c["probability"]) - int(res[c["id"]]["came_true"])) ** 2 for c in resolved]
    L += ["", f"Calls: {len(calls)} ({sum(c['action'] == 'avoid' for c in calls)} avoid, {sum(c['action'] == 'own' for c in calls)} own). "
              f"Full 12-month results: {len(done)}, of which right: {int(done.right.sum()) if len(done) else 0}. "
              f"Predictions resolved: {len(resolved)}" + (f", Brier {sum(brier) / len(brier):.3f} (0.25 = coin flip)." if brier else ".")]
    if core_value is not None and core_w is not None:
        ov = overlay(calls, core_value, core_w, px, cfg)
        if len(ov): L += [f"Shadow overlay at stage-1 power: {ov.iloc[-1] - 1:+.2%} against the core rule since {str(ov.index[0])[:10]}."]
    L += [f"Promotion needs: {cfg['promotion_needs']}", "",
          "| Call | Made | Desk | Stock | Probability | Prediction | vs S&P so far | Market | Prediction result |",
          "|---|---|---|---|---|---|---|---|---|"]
    for c in calls:
        m = ms.loc[c["id"]]
        so_far = "no price" if pd.isna(m.rel) else f"{m.rel:+.1%}"
        mk = "open" if not m.complete else ("right" if m.right else "wrong")
        pr = ("came true" if res[c["id"]]["came_true"] == "1" else "did not") if c["id"] in res else f"due {c['resolves_by']}"
        L.append(f"| {c['id']} | {c['made']} | {c['desk']} | {c['action']} {c['ticker']} | {float(c['probability']):.0%} | {c['prediction']} | {so_far} | {mk} | {pr} |")
    text = "\n".join(L) + "\n"
    (ROOT / "scoreboard.md").write_text(text)
    return text
