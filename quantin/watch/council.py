"""The council: four seats deliberating like a fund's investment committee, every memo saved to a readable journal.

Analyst   - owns the case: reads the case file, researches, writes the thesis and a proposed decision.
Red team  - argues the other side and runs a pre-mortem ("a year later this was wrong - why?").
Risk      - independent of the trade: sizing, concentration, downside; may cut size or veto; never proposes trades.
CIO       - reads all memos, decides, and says which arguments won.
The scorekeeper (later) scores each seat's stance against outcomes, so voices with better records count for more.
"""
from __future__ import annotations

import csv
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .ai import COUNCIL_SYSTEM, _text, check_call, last_json

BASE_RATES = """What our own tests on US stocks found (use these as your starting odds, then adjust for the facts of the case):
- Large companies, next 12 months against similar companies: after a late-filing notice -23 points (9 cases); after saying past
  accounts can't be relied on -18 (9 cases); after a material write-down -7 (63 cases). After an officer or auditor change: no effect.
- Companies of $1-20bn with sales growing 15%+ a year and a return on capital of 20%+: 4% rose five-fold within five years
  (against 2% of all companies that size), but only 36% beat the S&P 500. After a price fall of 40% or more: 41% beat it.
- Buying after insider purchases, activist stakes, spin-offs or strong earnings reactions worked before about 2012 and lost to the
  S&P 500 since. Copying famous investors did no better than picking large companies at random.
- Of 86 companies that grew into the 100 largest, only 36% beat the S&P 500 after they got there.
"""
RULES = COUNCIL_SYSTEM.split("Finish with ONE JSON object")[0] + BASE_RATES

ANALYST = RULES + """
You are the ANALYST seat. You own this case. Read the case file, research what is missing with web search, then write
a memo: what happened, what it means for the business over years (not days), what the numbers rule already sees,
and what the market price already reflects (markets trade expectations: a good result that was already expected
is not news). Ask "what has actually changed in the business?" before anything else.
Then think in probabilities: give a bull, base and bear case for the stock over the next 12 months, each with a
price change and a probability (summing to 1), and the probability-weighted expected change against the S&P 500.
End with your proposal as ONE JSON object:
{"decision": "none"|"call", "summary": "...", "desk": ..., "ticker": ..., "category": ..., "probability": ...,
 "prediction": ..., "resolves_by": ..., "thesis": ..., "evidence": ..., "paper_trade": {"action": ..., "weight": ...},
 "scenarios": {"bull": {"change": 0.0, "p": 0.0, "story": "..."}, "base": {...}, "bear": {...},
               "expected_vs_sp500": 0.0}}"""

RED_TEAM = RULES + """
You are the RED TEAM seat. Your job is to find what the analyst got wrong. Argue the strongest opposite case, check the
analyst's facts with web search, and run a pre-mortem: assume it is a year later and the proposal turned out wrong -
write the most likely reasons. Check whether the analyst's news is already priced in, and whether the analyst's
scenario probabilities are honest (people overrate bullish news in rallies and bearish news in sell-offs).
If the analyst proposed no call, argue for the call that might have been missed.
Be specific and fair; do not invent facts. End with ONE JSON object:
{"agree": true|false, "strongest_objection": "...", "premortem": "...", "suggested_probability": 0.0-1.0}"""

RISK = """You are the RISK OFFICER of a value-investing paper portfolio. You are independent of the investment side:
you never propose trades, you judge size and downside. Consider: the position size proposed, how much of the portfolio
already sits in the same company, industry or theme (for example AI chips), what the portfolio loses if the call is
wrong, and whether a drop would leave the portfolio badly concentrated. Rules: an added company may be at most
{max_w:.0%} of the portfolio; at most 2 new calls a day; one open call per company.
Write a short risk memo, then ONE JSON object:
{"approve": true|false, "max_weight": 0.0-{max_w}, "note": "..."}"""

CIO = RULES + """
You are the CIO. Read the case file and the three memos (analyst, red team, risk). Decide. You may adopt, shrink,
change or reject the analyst's proposal; you may not exceed the risk officer's max_weight, and if risk did not approve
you may only decide "none". Most events deserve no call - only call when the evidence clearly beats the red team.
A call needs the probability-weighted expected result to favour it clearly, not just a story. Doing nothing is a
valid and often the best decision. Write a short ruling that names which arguments won and why. End with ONE JSON
object in the analyst's format (the same fields, including your own "scenarios"), plus "ruling": "<two sentences>"."""


def _ask(client, model, system, content, budget, purpose, tool=None, searches=0, max_tokens=4000):
    kw = dict(model=model, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": content}])
    if tool and searches: kw["tools"] = [{"type": tool, "name": "web_search", "max_uses": searches}]
    msg = client.messages.create(**kw)
    budget.record(model, purpose, msg.usage)
    text = _text(msg)
    return text, last_json(text) or {}


def _memo(text: str) -> str:
    """Memo text without the trailing JSON block."""
    i = text.rfind("{")
    return text[:i].strip() if i > 0 else text.strip()


def deliberate(client, s, budget, case: str, ev: dict, full: bool) -> dict:
    """Run the council. full=False lets the analyst end it alone when it proposes no call (saves budget on minor events)."""
    today = f"Today is {date.today().isoformat()}.\n\n"
    seats = {}
    a_text, a = _ask(client, s.council_model, ANALYST, today + case, budget, "analyst", s.web_search_tool, 6, 16000)
    seats["Analyst"] = (_memo(a_text), a)
    if a.get("decision") != "call" and not full:
        return dict(final={"decision": "none", "summary": a.get("summary", "analyst: no call"), "verdict": a.get("verdict")}, seats=seats)
    r_text, r = _ask(client, s.council_model, RED_TEAM, f"{today}{case}\n\n# Analyst memo\n{a_text}",
                     budget, "red_team", s.web_search_tool, 3, 12000)
    seats["Red team"] = (_memo(r_text), r)
    risk_sys = RISK.replace("{max_w:.0%}", f"{s.max_add_weight:.0%}").replace("{max_w}", str(s.max_add_weight))
    k_text, k = _ask(client, s.risk_model, risk_sys, f"{today}{case}\n\n# Analyst proposal\n{a}", budget, "risk", max_tokens=8000)
    seats["Risk officer"] = (_memo(k_text), k)
    c_text, c = _ask(client, s.council_model, CIO,
                     f"{today}{case}\n\n# Analyst memo\n{a_text}\n\n# Red team memo\n{r_text}\n\n# Risk memo\n{k_text}",
                     budget, "cio", max_tokens=12000)
    seats["CIO"] = (_memo(c_text), c)
    final = dict(c) if c else {"decision": "none", "summary": "CIO gave no decision"}
    if final.get("decision") == "call":           # hard limits, whatever the CIO wrote
        if not k.get("approve", False):
            final = {"decision": "none", "summary": "risk officer did not approve: " + str(k.get("note", ""))[:150]}
        else:
            t = final.get("paper_trade") or {}
            try: t["weight"] = min(float(t.get("weight", 0)), float(k.get("max_weight", 0)), s.max_add_weight)
            except Exception: pass
            final["paper_trade"] = t
    return dict(final=final, seats=seats)


def slug(ev: dict) -> str:
    kind = re.sub(r"[^a-z0-9]+", "-", f"{ev.get('source')}-{ev.get('kind') or ''}".lower()).strip("-")
    return f"{datetime.now(timezone.utc).strftime('%Y-%m-%d-%H%M')}-{ev.get('ticker') or 'NA'}-{kind}"


def write_journal(repo: Path, ev: dict, case: str, result: dict, outcome: str) -> Path:
    d = repo / "desk" / "deliberations"; d.mkdir(parents=True, exist_ok=True)
    f = d / f"{slug(ev)}.md"
    fin = result["final"]
    L = [f"# Council: {ev.get('ticker')} - {ev.get('title', '')[:120]}", "",
         f"**Outcome:** {outcome}", "", f"**Summary:** {fin.get('summary', '')}", ""]
    if fin.get("ruling"): L += [f"**CIO ruling:** {fin['ruling']}", ""]
    for seat, (memo, j) in result["seats"].items():
        L += [f"## {seat}", "", memo or "(no memo)", "", "```json", _json(j), "```", ""]
    L += ["---", "", "<details><summary>Case file</summary>", "", case, "", "</details>", ""]
    f.write_text("\n".join(L))
    return f


def record_votes(repo: Path, call_id: str, result: dict) -> None:
    """One row per deliberation that produced a call, so the scorekeeper can later score each seat."""
    s = {k: v[1] for k, v in result["seats"].items()}
    f = repo / "desk" / "seat_votes.csv"; new = not f.exists()
    with open(f, "a", newline="") as fh:
        w = csv.writer(fh)
        if new: w.writerow(["call_id", "analyst_decision", "analyst_probability", "red_team_agree",
                            "red_team_probability", "risk_approve", "risk_max_weight", "cio_probability"])
        w.writerow([call_id, s.get("Analyst", {}).get("decision"), s.get("Analyst", {}).get("probability"),
                    s.get("Red team", {}).get("agree"), s.get("Red team", {}).get("suggested_probability"),
                    s.get("Risk officer", {}).get("approve"), s.get("Risk officer", {}).get("max_weight"),
                    result["final"].get("probability")])


def _json(j) -> str:
    import json
    return json.dumps(j, indent=2, ensure_ascii=False)
