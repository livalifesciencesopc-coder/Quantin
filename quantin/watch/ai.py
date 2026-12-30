"""The AI part: a cheap triage model and the council (strong model with web search). Every call is costed and budgeted.

Paid from the owner's monthly Claude API credit (Max plan). The Console also has a hard $100/month limit.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

# USD per million tokens (input, output), checked 30 Dec 2026. Unknown models are costed at the most expensive rate.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.0, 10.0), "claude-opus-5-6": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-opus-5-5": (4.0, 20.0)}
SEARCH_USD = 10 / 1000
WARN_AT, PAUSE_AT = 0.70, 0.90


def cost(model: str, usage) -> tuple[float, int, int, int]:
    pin, pout = PRICES.get(model, (15.0, 75.0))
    inp = (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
    cached = getattr(usage, "cache_read_input_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    stu = getattr(usage, "server_tool_use", None)
    searches = (getattr(stu, "web_search_requests", 0) or 0) if stu else 0
    usd = inp * pin / 1e6 + cached * pin * 0.1 / 1e6 + out * pout / 1e6 + searches * SEARCH_USD
    return usd, inp + cached, out, searches


class Budget:
    def __init__(self, store, monthly: float, notify):
        self.store, self.monthly, self.notify = store, monthly, notify

    def state(self) -> str:
        share = self.store.month_spend() / self.monthly if self.monthly else 1.0
        return "pause" if share >= PAUSE_AT else ("warn" if share >= WARN_AT else "ok")

    def allowed(self) -> bool:
        st = self.state(); month = date.today().strftime("%Y-%m")
        if st != "ok" and self.store.get(f"budget_{st}_sent") != month:
            spent = self.store.month_spend()
            self.notify("Quantin AI budget", f"${spent:.2f} of ${self.monthly:.0f} used this month. "
                        + ("AI reviews paused until next month; events are still logged." if st == "pause" else "Warning at 70%."),
                        priority="high")
            self.store.put(f"budget_{st}_sent", month)
        return st != "pause"

    def record(self, model: str, purpose: str, usage) -> float:
        usd, inp, out, s = cost(model, usage)
        self.store.add_spend(model, purpose, usd, inp, out, s)
        return usd


TRIAGE_SYSTEM = """You screen events for an investment research council that watches a small portfolio of large US companies.
Answer with JSON only: {"review": true|false, "why": "<one short sentence>"}.
review=true only for something that could change the long-term value of the business or reveal trouble the accounts
do not show yet: fraud or accounting problems, regulators or courts threatening the core business, a key executive
leaving suddenly, a product becoming obsolete, a large new market or order not yet in the numbers.
Routine news, analyst price targets, ordinary earnings beats/misses, index changes and daily price noise are false."""

COUNCIL_SYSTEM = """You are Quantin's council: a red-flag desk and an undercurrents desk for a value-investing paper portfolio.
The portfolio's base is a frozen numbers rule: the 100 largest US non-financial companies, return on capital >= 30% in
each of the last 5 years, operating cash flow >= net income over 3 years, net debt <= 2x EBIT, weighted by size.
You have NO power over the rule. You may write a dated call that is scored later against the S&P 500 and against your
prediction. Your record decides whether you ever get real money, so most events deserve NO call.

Investigate the event with web search (filings, reputable news). Then decide:
- "none": nothing beyond what the numbers rule already sees, or the evidence is thin, or the price already reflects it.
- "call" on the red-flag desk (avoid a company): only concrete trouble - fraud signs or restated accounts, late filings or
  material weaknesses, the auditor quitting or going-concern doubt, legal/regulatory threat to the core business, the
  product becoming obsolete, executives leaving in clusters. A falling price or bad mood alone is not enough.
- "call" on the undercurrents desk (own a company): a shift not yet in the accounts - a new market, orders jumping, a
  competitor collapsing - or a company that passes or nearly passes the numbers rule between checks.
Category: "against" (goes against what the numbers say), "with" (agrees with the numbers rule) or "near" (nearly passes).
Always state the strongest case against your call inside the thesis.

Finish with ONE JSON object and nothing after it:
{"decision": "none"|"call", "summary": "<one line for the owner's phone>",
 "desk": "redflag"|"undercurrent", "ticker": "XYZ", "category": "against"|"with"|"near",
 "probability": 0.5-0.99, "prediction": "<checkable statement>", "resolves_by": "YYYY-MM-DD",
 "thesis": "<15+ words incl. the case against>", "evidence": "<sources: names and URLs>",
 "paper_trade": {"action": "drop"|"add", "weight": 0.0-0.05}}
For decision "none" only "decision" and "summary" are needed."""


def last_json(text: str) -> dict | None:
    """The last top-level {...} object in a model reply that parses as JSON (nested objects stay inside it)."""
    found, i, n = None, 0, len(text)
    while i < n:
        if text[i] != "{":
            i += 1; continue
        depth, j, in_str, esc = 0, i, False, False
        while j < n:
            ch = text[j]
            if in_str:
                if esc: esc = False
                elif ch == "\\": esc = True
                elif ch == '"': in_str = False
            elif ch == '"': in_str = True
            elif ch == "{": depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0: break
            j += 1
        try:
            obj = json.loads(text[i:j + 1])
            if isinstance(obj, dict): found = obj
            i = j + 1
        except json.JSONDecodeError:
            i += 1
    return found


def _text(msg) -> str:
    return "\n".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def describe(ev: dict) -> str:
    x = ev.get("extra", {})
    lines = [f"Event source: {ev['source']}", f"Company: {ev.get('ticker')}", f"What happened: {ev.get('title')}"]
    if ev.get("url"): lines.append(f"Link: {ev['url']}")
    if x.get("summary"): lines.append(f"Summary: {x['summary']}")
    if x.get("items"): lines.append(f"8-K items: {', '.join(x['items'])}")
    if x.get("headlines"): lines.append("Recent headlines:\n" + "\n".join(f"- {h}" for h in x["headlines"][:8]))
    return "\n".join(lines)


def triage(client, model: str, budget: Budget, ev: dict) -> tuple[bool, str]:
    msg = client.messages.create(model=model, max_tokens=2000, system=TRIAGE_SYSTEM,
                                 messages=[{"role": "user", "content": describe(ev)}])
    budget.record(model, "triage", msg.usage)
    j = last_json(_text(msg)) or {}
    return bool(j.get("review")), str(j.get("why", ""))[:200]


def council(client, model: str, tool: str, budget: Budget, ev: dict, context: str) -> dict:
    msg = client.messages.create(
        model=model, max_tokens=6000, system=COUNCIL_SYSTEM,
        tools=[{"type": tool, "name": "web_search", "max_uses": 8}],
        messages=[{"role": "user", "content": f"Today is {date.today().isoformat()}.\n\n{context}\n\nEVENT\n{describe(ev)}"}])
    usd = budget.record(model, "council", msg.usage)
    j = last_json(_text(msg)) or {"decision": "none", "summary": "council reply had no decision"}
    j["_usd"] = usd
    return j


def check_call(j: dict, max_add_weight: float) -> list[str]:
    """Reasons a council 'call' can't be written as is (empty list = fine)."""
    bad = []
    if j.get("desk") not in ("redflag", "undercurrent"): bad.append("desk")
    if not re.fullmatch(r"[A-Z.\-]{1,6}", str(j.get("ticker", ""))): bad.append("ticker")
    if j.get("category") not in ("against", "with", "near"): bad.append("category")
    try:
        p = float(j.get("probability")); assert 0.5 <= p <= 0.99
    except Exception: bad.append("probability")
    try:
        d = date.fromisoformat(str(j.get("resolves_by"))); assert date.today() < d <= date.today() + timedelta(days=800)
    except Exception: bad.append("resolves_by")
    if len(str(j.get("thesis", "")).split()) < 15: bad.append("thesis")
    if not str(j.get("evidence", "")).strip(): bad.append("evidence")
    t = j.get("paper_trade") or {}
    if t.get("action") not in ("drop", "add"): bad.append("paper_trade.action")
    try:
        w = float(t.get("weight", 0)); assert 0 <= w <= max_add_weight
    except Exception: bad.append("paper_trade.weight")
    return bad
