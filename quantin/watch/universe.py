"""Which companies the watcher cares about: current core holdings, open desk calls and the watch list."""
from __future__ import annotations

import csv
import json
from pathlib import Path


def holdings(repo: Path) -> dict[str, float]:
    """Core rule weights from the paper portfolio (paper/state.json)."""
    f = repo / "paper" / "state.json"
    if not f.exists(): return {}
    return json.loads(f.read_text())["ports"]["core"]["weights"]


def open_call_tickers(repo: Path) -> set[str]:
    calls, res = repo / "desk" / "calls.csv", repo / "desk" / "resolutions.csv"
    done = {r["id"] for r in csv.DictReader(open(res))} if res.exists() else set()
    return {c["ticker"] for c in csv.DictReader(open(calls)) if c["id"] not in done} if calls.exists() else set()


def watchlist(repo: Path) -> set[str]:
    """desk/watchlist.txt: one ticker per line; '#' starts a comment."""
    f = repo / "desk" / "watchlist.txt"
    if not f.exists(): return set()
    return {l.split("#")[0].strip().upper() for l in f.read_text().splitlines() if l.split("#")[0].strip()}


def news_trades(repo: Path) -> set[str]:
    """Stocks the news desk has bought or shorted and not closed yet."""
    f = repo / "news" / "state.json"
    return {t["ticker"] for t in json.loads(f.read_text())["trades"] if t["status"].startswith("open")} if f.exists() else set()


def watched(repo: Path) -> set[str]:
    return set(holdings(repo)) | open_call_tickers(repo) | watchlist(repo) | news_trades(repo)
