"""Alpaca (free account): live news stream (Benzinga) and price snapshots. US stocks trade 23/5 since 6 Dec 2026."""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

NEWS_WS = "wss://stream.data.alpaca.markets/v1beta1/news"
SNAPSHOTS = "https://data.alpaca.markets/v2/stocks/snapshots?symbols={symbols}&feed=iex"
NEWS_REST = "https://data.alpaca.markets/v1beta1/news?symbols={symbols}&limit=10"
ET = ZoneInfo("America/New_York")

RED = re.compile(r"restat|non-reliance|material weakness|auditor|going concern|subpoena|investigat|probe|indict|fraud|"
                 r"short seller|short report|sec charges|doj|ftc|antitrust|lawsuit|class action|recall|ban|sanction|export control|"
                 r"resign|steps down|ousted|fired|departure|delay(?:s|ed)? (?:its )?(?:10-[qk]|filing|earnings)|late filing|"
                 r"bankrupt|default|downgrade|guidance cut|cuts guidance|withdraws guidance|halt", re.I)
UNDER = re.compile(r"record order|backlog|contract|partnership|wins|selected|approval|approved|launch|breakthrough|"
                   r"supply deal|capacity|raises guidance|beats|surge in demand|sold out|acquire|acquisition", re.I)


def headers(key: str, secret: str) -> dict:
    return {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}


def session_open(now: datetime | None = None) -> bool:
    """23/5: Sunday 21:00 ET to Friday 20:00 ET, with a pause 20:00-21:00 ET Monday-Thursday."""
    t = (now or datetime.now(timezone.utc)).astimezone(ET)
    wd, h = t.weekday(), t.hour  # Monday=0
    if wd == 5: return False
    if wd == 6: return h >= 21
    if wd == 4: return h < 20
    return h != 20


def classify_news(item: dict, watched: set[str]) -> tuple[str | None, str | None, str | None]:
    """(level, ticker, desk) for a news item: only stories naming a watched company and matching a pattern."""
    syms = [s for s in item.get("symbols", []) if s in watched]
    if not syms or len(item.get("symbols", [])) > 6:  # roundups that name many companies are noise
        return None, None, None
    text = f"{item.get('headline', '')} {item.get('summary', '')}"
    if RED.search(text): return "triage", syms[0], "redflag"
    if UNDER.search(text): return "triage", syms[0], "undercurrent"
    return None, None, None


def news_event(item: dict, ticker: str, desk: str) -> dict:
    return dict(id=f"news:{item.get('id')}", source="news", ticker=ticker, kind=desk, title=item.get("headline", ""),
                url=item.get("url", ""), extra={"summary": (item.get("summary") or "")[:800], "symbols": item.get("symbols", []),
                                                "created_at": item.get("created_at")})


def snapshots(symbols: list[str], key: str, secret: str) -> dict:
    out = {}
    for i in range(0, len(symbols), 100):
        url = SNAPSHOTS.format(symbols=",".join(symbols[i:i + 100]))
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers(key, secret)), timeout=30) as r:
            out.update(json.loads(r.read()))
    return out


def day_moves(snaps: dict) -> dict[str, float]:
    """Move since the previous day's close, per symbol."""
    out = {}
    for s, v in snaps.items():
        try:
            last = (v.get("latestTrade") or {}).get("p"); prev = (v.get("prevDailyBar") or {}).get("c")
            if last and prev: out[s] = last / prev - 1
        except Exception:
            pass
    return out


def price_events(moves: dict[str, float], watched: set[str], threshold: float, day: str) -> list[dict]:
    """Watched companies moving more than `threshold` against SPY today (one event per company per day)."""
    spy = moves.get("SPY", 0.0); out = []
    for s, m in moves.items():
        if s == "SPY" or s not in watched: continue
        rel = m - spy
        if abs(rel) >= threshold:
            out.append(dict(id=f"px:{s}:{day}", source="price", ticker=s, kind="move", level="triage",
                            title=f"{s} {m:+.1%} today vs S&P {spy:+.1%} ({rel:+.1%} relative)", url="",
                            extra={"move": m, "spy": spy, "rel": rel}))
    return out


def recent_news(symbol: str, key: str, secret: str) -> list[dict]:
    try:
        with urllib.request.urlopen(urllib.request.Request(NEWS_REST.format(symbols=symbol), headers=headers(key, secret)), timeout=30) as r:
            return json.loads(r.read()).get("news", [])
    except Exception:
        return []


def last_price(symbol: str, key: str, secret: str) -> float | None:
    try:
        v = snapshots([symbol], key, secret).get(symbol, {})
        return (v.get("latestTrade") or {}).get("p")
    except Exception:
        return None
