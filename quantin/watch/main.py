"""The always-on loop. Run with `python -m quantin.watch` (the server runs it as a systemd service).

Feeds put events on a queue; one worker handles them in order:
  free filters (in the feed code) -> cheap triage model -> council (strong model + web search) -> desk call + paper trade
Limits: monthly AI budget, reviews per day, calls per day, one open call per company.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone

from .. import net
from . import ai, casefile, council, market, sec, trial, universe
from .outbox import Notifier, git_sync, heartbeat, write_call
from .settings import Settings
from .store import Store

log = logging.getLogger("quantin.watch")


class Watcher:
    def __init__(self, s: Settings, client=None, store: Store | None = None, notifier=None):
        self.s = s
        self.store = store or Store(s.db)
        self.notify = notifier or Notifier(s.ntfy_topic, log=log.info)
        self.budget = ai.Budget(self.store, s.monthly_budget, self.notify)
        self.client = client
        if self.client is None and s.anthropic_key:
            from .claude_api import Client
            self.client = Client(s.anthropic_key)
        self.queue: asyncio.Queue = asyncio.Queue()
        self.started = time.time(); self.last: dict | None = None      # the latest council decision, as JSON

    # ------------------------------------------------------------------ event handling (plain function, tested)
    # levels: "council" = all four seats; "triage" = the cheap model decides whether it goes on; "reading" = the analyst alone, unless he wants a call;
    # "news" = bad news: prosecutor, defender and judge, and the news desk acts on the ruling
    def context(self) -> str:
        w = universe.holdings(self.s.repo)
        top = ", ".join(f"{t} {x:.1%}" for t, x in sorted(w.items(), key=lambda kv: -kv[1]))
        return (f"Core holdings and weights: {top or 'unknown'}.\n"
                f"Open desk calls on: {', '.join(sorted(universe.open_call_tickers(self.s.repo))) or 'none'}.")

    def handle(self, ev: dict) -> str:
        """Process one event. Returns what happened, also stored on the event."""
        if self.store.seen(ev["id"]): return "seen"
        level = ev.get("level", "triage")
        self.store.add_event(ev, level)
        out = self._handle(ev, level)
        self.store.set_outcome(ev["id"], out)
        log.info("%s | %s | %s", ev["id"], ev.get("title", "")[:80], out)
        return out

    def _handle(self, ev: dict, level: str) -> str:
        if not self.client: return "logged (no AI key)"
        if not self.budget.allowed(): return "logged (budget paused)"
        from .. import news
        x = ev.get("extra") or {}
        if level == "news" or (ev["source"] == "price" and x.get("rel", 0) <= -news.FALL) or (ev["source"] == "sec" and news.trouble(dict(form=ev.get("kind") or "", items=" ".join(x.get("items") or [])))): return self._trial(ev)
        if level == "triage":
            go, why = ai.triage(self.client, self.s.triage_model, self.budget, ev)
            if not go: return f"triage: no ({why})"
        if self.store.count_today("council") >= self.s.max_reviews_per_day: return "logged (review limit for today)"
        if ev["source"] == "price" and self.s.alpaca_key:
            ev.setdefault("extra", {})["headlines"] = [n.get("headline", "") for n in
                                                       market.recent_news(ev["ticker"], self.s.alpaca_key, self.s.alpaca_secret)]
        case = casefile.build(self.s.repo, ev, self.s.sec_user_agent, (self.s.alpaca_key, self.s.alpaca_secret))
        result = council.deliberate(self.client, self.s, self.budget, case, ev, full=(level == "council"))
        j = self.last = result["final"]
        outcome, row = self._decide(j, ev)
        journal = council.write_journal(self.s.repo, ev, case, result, outcome)
        if row: council.record_votes(self.s.repo, row["id"], result)
        rel = journal.relative_to(self.s.repo).as_posix()
        git_sync(self.s.repo, f"Council: {outcome[:60]}", self.s.git_push, log.warning)
        if row:
            self.notify(f"Council call {row['id']}: {row['action']} {row['ticker']}",
                        f"{j.get('summary', '')} ({j['category']} the numbers, {float(j['probability']):.0%}). Paper trade: "
                        f"{j['paper_trade']['action']} {float(j['paper_trade'].get('weight', 0)):.1%}. No real money. "
                        f"Tap to read the deliberation.", priority="high", url=self.s.github_blob + rel)
        elif level == "council":
            self.notify(f"Council reviewed {ev.get('ticker')}: no call", str(j.get("summary", ""))[:200],
                        priority="low", url=self.s.github_blob + rel)
        return outcome

    def _trial(self, ev: dict) -> str:
        """A scare or a lasting problem? The ruling goes to the news desk, whose rules decide the paper trade."""
        from .. import news
        case = casefile.build(self.s.repo, ev, self.s.sec_user_agent, (self.s.alpaca_key, self.s.alpaca_secret))
        result = trial.hold(self.client, self.s, self.budget, case, ev); j = self.last = result["final"]
        if news.check(j):
            why = f"The AI's answer could not be used ({', '.join(news.check(j))}), so there is no ruling on this news and no trade."
            j = self.last = result["final"] = dict(verdict="neither", sure=.5, news=ev.get("title", ""), why=why, wrong_if="-", sources="-", summary=why)
        row = news.record(j, ev["ticker"], ev.get("company", ""), ev.get("triggers") or [ev["id"]], ev["fall"] if "fall" in ev else (ev.get("extra") or {}).get("rel"), "AI", self.s.repo)
        outcome = f"news: {row['id']} {row['verdict']}, {row['action']}" + (f" ({row['note']})" if row["note"] else "")
        journal = council.write_journal(self.s.repo, ev, case, result, outcome); git_sync(self.s.repo, f"News desk: {outcome[:60]}", self.s.git_push, log.warning)
        done = {"buy": "buys", "short": "shorts"}.get(row["action"])
        self.notify(f"News desk {done} {row['ticker']} on paper" if done else f"News desk on {row['ticker']}: no trade", f"{row['verdict'].title()}, {float(row['sure']):.0%} sure. {row['news']} {row['note']}".strip()[:300],
                    priority="high" if done else "low", url=self.s.github_blob + journal.relative_to(self.s.repo).as_posix())
        return outcome

    def _decide(self, j: dict, ev: dict):
        """Apply the hard limits to the CIO's decision. Returns (outcome text, desk row or None)."""
        if j.get("decision") != "call":
            return f"council: none ({str(j.get('summary', ''))[:150]})", None
        bad = ai.check_call(j, self.s.max_add_weight)
        if bad: return f"council: call rejected, bad fields {bad}", None
        if j["ticker"] in universe.open_call_tickers(self.s.repo): return f"council: call skipped, {j['ticker']} already has an open call", None
        if self.store.count_today("council: CALL") >= self.s.max_calls_per_day: return "council: call skipped, call limit for today", None
        price = market.last_price(j["ticker"], self.s.alpaca_key, self.s.alpaca_secret) if self.s.alpaca_key else None
        row = write_call(self.s.repo, j, ev, price)
        return f"council: CALL {row['id']} {row['action']} {row['ticker']}", row

    # ------------------------------------------------------------------ feeds
    async def sec_loop(self):
        if "@" not in self.s.sec_user_agent: return
        ciks, loaded = {}, 0.0
        while True:
            try:
                if time.time() - loaded > 86400:
                    ciks = await asyncio.to_thread(sec.cik_map, self.s.sec_user_agent); loaded = time.time()
                for ev in await asyncio.to_thread(sec.poll, self.s.sec_user_agent, ciks, universe.watched(self.s.repo)):
                    if not self.store.seen(ev["id"]): await self.queue.put(ev)
                self.store.put("sec_ok", time.time())
            except Exception as e:
                log.warning("sec loop: %s", e)
            await asyncio.sleep(60)

    async def news_loop(self):
        if not (self.s.alpaca_key and self.s.alpaca_secret): return
        import websockets
        while True:
            try:
                async with websockets.connect(market.NEWS_WS, ping_interval=30, ssl=net.context()) as ws:
                    await ws.send(json.dumps({"action": "auth", "key": self.s.alpaca_key, "secret": self.s.alpaca_secret}))
                    await ws.send(json.dumps({"action": "subscribe", "news": ["*"]}))
                    async for raw in ws:
                        self.store.put("news_ok", time.time())
                        for item in json.loads(raw):
                            if item.get("T") != "n": continue
                            lv, t, desk = market.classify_news(item, universe.watched(self.s.repo))
                            if lv:
                                ev = market.news_event(item, t, desk); ev["level"] = lv
                                if not self.store.seen(ev["id"]): await self.queue.put(ev)
            except Exception as e:
                log.warning("news stream: %s (reconnecting in 30s)", e)
                await asyncio.sleep(30)

    async def price_loop(self):
        if not (self.s.alpaca_key and self.s.alpaca_secret): return
        while True:
            try:
                if market.session_open():
                    w = universe.watched(self.s.repo)
                    snaps = await asyncio.to_thread(market.snapshots, sorted(w | {"SPY"}), self.s.alpaca_key, self.s.alpaca_secret)
                    day = datetime.now(market.ET).strftime("%Y-%m-%d")
                    for ev in market.price_events(market.day_moves(snaps), w, self.s.price_alert_rel, day):
                        if not self.store.seen(ev["id"]): await self.queue.put(ev)
                    self.store.put("price_ok", time.time())
            except Exception as e:
                log.warning("price loop: %s", e)
            await asyncio.sleep(300)

    async def worker(self):
        while True:
            ev = await self.queue.get()
            try:
                await asyncio.to_thread(self.handle, ev)
            except Exception as e:
                log.exception("event %s failed: %s", ev.get("id"), e)
                self.store.set_outcome(ev["id"], f"error: {e}")

    async def heartbeat_loop(self):
        while True:
            stale = [k for k in ("sec_ok",) if "@" in self.s.sec_user_agent and time.time() - (self.store.get(k) or self.started) > 900]
            await asyncio.to_thread(heartbeat, self.s.healthcheck_url, bool(stale))
            await asyncio.sleep(300)

    async def daily_loop(self):
        """Once a day: a short 'alive' summary on the phone, and a git pull so code/holdings changes arrive."""
        while True:
            now = datetime.now(timezone.utc); day = now.strftime("%Y-%m-%d")
            if now.hour >= 3 and self.store.get("daily_sent") != day:   # 03:00 UTC = 08:30 India
                c = self.store.con.execute("SELECT count(*), sum(outcome LIKE 'council%'), sum(outcome LIKE 'council: CALL%') "
                                           "FROM events WHERE ts>=?", (time.time() - 86400,)).fetchone()
                self.notify("Quantin daily", f"Alive. Last 24h: {c[0] or 0} events, {c[1] or 0} council reviews, {c[2] or 0} calls. "
                            f"AI spend this month ${self.store.month_spend():.2f} of ${self.s.monthly_budget:.0f}.", priority="low")
                self.store.put("daily_sent", day)
                await asyncio.to_thread(git_sync, self.s.repo, f"Council log {day}", self.s.git_push, log.warning)
            await asyncio.sleep(600)

    async def run(self):
        for p in self.s.problems(): log.warning(p)
        self.notify("Quantin started", "Watching SEC filings, news and prices. " + ("; ".join(self.s.problems()) or "All feeds on."),
                    priority="low")
        await asyncio.gather(self.sec_loop(), self.news_loop(), self.price_loop(), self.worker(),
                             self.heartbeat_loop(), self.daily_loop())


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    asyncio.run(Watcher(Settings()).run())
