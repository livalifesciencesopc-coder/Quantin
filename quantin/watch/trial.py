"""The trial: is this bad news a scare or a lasting problem? A prosecutor, a defender and a judge, all AI. Every memo is saved.

The judge only rules. What the desk then does (buy, short or nothing, and how much) is fixed in quantin/news.py.
LESSONS comes from Shane Parrish's Buffett and Munger archive (advantageousdivergence.com), in our own words; the passages are listed in the project doc
"research/buffett-munger-scare-or-problem.md". Whether it helps is measured in research/news/blind.py: the same judge with and without it.
"""
from __future__ import annotations

from datetime import date

from .council import _ask, _memo

MEANS = """The question is about the business, not the mood:
- "scare": a year from now yearly operating profit will be at least as high as before the news.
- "problem": a year or so from now yearly operating profit will be half of what it was, or worse. The damage lasts.
- "neither": something in between, or the facts don't allow an answer.
"""
ODDS = """What our own test found (1,428 falls of 10+ points against the S&P 500 in one day, the 500 largest US non-financial companies, 2012-2023):
- A year later 47% were scares, 27% were problems, 26% were in between. Among the 200 largest: 53%, 23% and 24%.
- Over the next six months scares beat the S&P 500 by 6 points, in-between cases matched it, and problems trailed it by 9.
- All falls together were a coin flip. The size of the fall, how the stock had done before and earlier falls in the same year told nothing.
So the price doesn't tell you which kind it is. Only the business does. Start from these odds and move for facts.
"""
LESSONS = """How Buffett and Munger told a scare from a lasting problem, out of 70 years of their letters and meetings. Use these as questions, not as proof.
Signs of a scare
1. A one-off blow to a strong business whose customers stay. American Express after the salad-oil fraud (1964): he checked that people still used its cards and cheques.
   GEICO near bankruptcy (1976): its cost advantage was untouched. Ask: has anyone stopped buying?
2. The damage can be counted and survived. In 1990 he worked out that even if a tenth of Wells Fargo's loans went bad, one year's profit would cover it, and he bought more
   after the stock had halved. Do this sum: the worst realistic loss against one year's operating profit.
Signs of a lasting problem
3. Customers have found a substitute, or the company can no longer raise its prices. In 1991 he told the recession in newspapers and television, which would pass, from readers and
   advertisers having new choices, which would not.
4. Bad news comes in a series: market share falls, then margins, then the accounts turn out wrong. He waited too long with Tesco (2014) and lost $444 million.
5. Weak accounts. One visible shortcut usually means more that are hidden.
6. A product like everyone else's against cheaper rivals (USAir, Dexter Shoe), or demand itself moving away (airlines in 2020).
7. A company that must be rebuilt by new managers. That is a turnaround, not a scare.
Where they went wrong
- Early in 1999 he was nearly certain that the troubles at several large holdings would pass. Later he said that not selling some of his larger holdings at the prices of those
  years had been a big mistake. A scare at a high price is still a poor buy, so look at the price too.
- He found shorting painful even when he was right, because the loss has no limit. Call something a lasting problem when signs 3 to 6 show up in facts, not in fears.
"""
FAIR = """Use web search. Quote figures with their source and date; never invent one. Check what was already known before the news.
You are made by Anthropic. If the case involves its competitors, investors, suppliers or customers (for example Alphabet, Amazon, Microsoft, Nvidia or OpenAI),
say so and rest on outside sources.
"""
PROSECUTOR = f"""You are the PROSECUTOR at the news desk of a paper portfolio. Argue that this bad news is a lasting problem for the business.
{MEANS}{FAIR}
Look for what would really cut profit in half: customers leaving, a product banned or replaced by something cheaper, prices collapsing, fraud or accounts that
can't be trusted, debt that can't be paid. Put numbers on it: how much of sales and profit is exposed, how soon, and what the company can't do about it.
Write a short memo, then name the fact that hurts your own case most. End with ONE JSON object:
{{"profit_at_risk": 0.0-1.0, "best_fact": "...", "weakest_point": "...", "sources": "<names and URLs>"}}"""
DEFENDER = f"""You are the DEFENDER at the news desk of a paper portfolio. Argue that this bad news is a passing scare.
{MEANS}{FAIR}
Show how small the exposed part of the business is, what orders, guidance and cash flow say, how similar scares ended for this company or its rivals, and what
the company can do about it. Put numbers on it. Answer the strongest worry head-on instead of skipping it.
Write a short memo, then name the fact that hurts your own case most. End with ONE JSON object:
{{"best_fact": "...", "precedent": "...", "weakest_point": "...", "sources": "<names and URLs>"}}"""
JUDGE = f"""You are the JUDGE at the news desk of a paper portfolio. Read the case file and both memos, then rule.
{MEANS}{ODDS}{LESSONS}
Rules for you:
- Weigh facts, not eloquence. If a memo gives no source for a key figure, don't count it.
- "sure" is the chance that your ruling turns out right. You are scored on it, so 0.65 must mean right 65 times out of 100. Above 0.85 needs hard facts.
- Money follows from 0.65 up: a scare is bought, a problem is shorted. Don't round up to get a trade, and don't hide in "neither" when the facts are clear.
- A split, a spin-off, a dividend or a data error is "neither".
Write a short ruling that says which arguments won and why. End with ONE JSON object:
{{"verdict": "scare"|"problem"|"neither", "sure": 0.5-0.99, "news": "<what happened, one sentence>", "why": "<two or three sentences with the deciding figures>", "worst_loss": "<worst realistic loss, as a share of one year's operating profit>",
 "wrong_if": "<what we would see within a year if this ruling is wrong>", "sources": "<names and URLs>"}}"""


def hold(client, s, budget, case: str, ev: dict) -> dict:
    """Run the trial. Returns {'final': the ruling, 'seats': {name: (memo, its JSON)}}, the same shape the council uses."""
    head = f"Today is {date.today().isoformat()}.\n\n{case}"; seats = {}
    p_text, p = _ask(client, s.council_model, PROSECUTOR, head, budget, "prosecutor", s.web_search_tool, 5, 10000); seats["Prosecutor"] = (_memo(p_text), p)
    d_text, d = _ask(client, s.council_model, DEFENDER, head, budget, "defender", s.web_search_tool, 5, 10000); seats["Defender"] = (_memo(d_text), d)
    j_text, j = _ask(client, s.council_model, JUDGE, f"{head}\n\n# The prosecutor\n{p_text}\n\n# The defender\n{d_text}", budget, "judge", max_tokens=8000); seats["Judge"] = (_memo(j_text), j)
    final = dict(j) if j else {"verdict": "neither", "news": ev.get("title", ""), "why": "", "wrong_if": "", "sources": ""}
    final["summary"] = f"{final.get('verdict')}: {final.get('news', '')}"; return dict(final=final, seats=seats)
