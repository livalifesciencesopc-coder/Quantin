"""Blind test of the news judge, step 2: how often is it right on past falls it can't recognise? Needs the AI key; at most $12 of the monthly credit.

    python research/news/blind.py --try 6     six cases from start to finish, printed, to check by eye
    python research/news/blind.py             all cases (carries on where it stopped)
    python research/news/blind.py --score     the result; nothing is paid for
    add --500 to use the falls of the 500 largest companies instead of the 200 largest (about four times as many cases, and four times the cost)
For each fall: (1) a cheap model rewrites the company's announcement without names, dates or amounts; (2) the strong model tries to name the company, and
cases it recognises are counted apart; (3) the judge rules twice on the same text, without and with the Buffett and Munger lessons.
Guesses are in guesses.md, written first. Outcomes sit in data/news_truth.csv and are only read by --score.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from quantin.watch import ai, trial  # noqa: E402
from quantin.watch.claude_api import Client  # noqa: E402
from quantin.watch.settings import file_key  # noqa: E402

OUT = Path("data/news"); SAVE = OUT / "blind.jsonl"; ALL = "--500" in sys.argv; LIMIT_USD, CHEAP, STRONG = (45.0 if ALL else 12.0), "claude-haiku-5-5", "claude-opus-5-6"
SHEET = """You rewrite a company's announcement so that nobody can tell which company it is or when it happened. Keep everything an investor needs to judge the news.
- No names at all: company, people, products, brands, places, customers, rivals, lawsuits. Say what they are instead ("its main product", "a large rival", "the drug regulator").
- No dates, years, months or seasons. Say "the quarter", "a year earlier", "next year". Leave out world events that would date it; say "a general downturn" if it matters.
- No amounts of money, numbers of employees or shares. Give growth rates, shares of sales, margins and changes in forecasts, in whole percent.
- Only what the text says: no opinion, no guess, nothing you know about the company.
Answer with one JSON object and nothing else:
{"sheet": "<120 to 250 words: the kind of business; what was announced; results against a year earlier; the new forecast against the old one; the reasons the company gives; debt, cash, orders, customers, accounting or managers if mentioned>",
 "enough": true or false (false when the text doesn't show what the news was)}"""
PROBE = """This is an anonymous summary of an announcement by a large US company. Which company is it, and in which year? Always give your best guess.
Answer with one JSON object and nothing else: {"company": "<name>", "ticker": "<symbol>", "year": n}"""
RULE = """You are the JUDGE at the news desk of a paper portfolio. A large US company's stock has fallen suddenly. You get an anonymous summary of what the company announced. Rule on it.
{means}{odds}{lessons}
"sure" is the chance that your ruling turns out right; you are scored on it. From 0.65 up a scare is bought and a problem is shorted. Don't round up to get a trade, and don't hide
in "neither" when the facts are clear. Think it through briefly, then end with ONE JSON object:
{{"verdict": "scare"|"problem"|"neither", "sure": 0.5-0.99, "why": "<one sentence>"}}"""
ARMS = {"plain": "", "lessons": trial.LESSONS}
DATED = re.compile(r"\b(?:19|20)\d\d\b|\b(?:January|February|March|April|June|July|August|September|October|November|December)\b|\$\s?\d")


def cases() -> list[dict]:
    """One case per fall: its announcements together, press releases with results first."""
    by: dict[str, dict] = {}
    fall = {f"{r['ticker']}-{r['day'][:10]}": r for r in csv.DictReader(open("data/news_shocks_500.csv" if ALL else "data/news_shocks.csv"))}
    for x in map(json.loads, open(OUT / "releases.jsonl")):
        if x["id"] not in fall: continue
        c = by.setdefault(x["id"], dict(id=x["id"], ticker=x["ticker"], day=x["day"], fall=float(fall[x["id"]]["drop"]), parts=[]))
        c["parts"].append((0 if any("Results of Operations" in i for i in x["items"]) else 1, "About: " + "; ".join(x["items"]) + "\n" + (x["release"] or x["main"])))
    for c in by.values(): c["text"] = "\n\n---\n\n".join(t for _, t in sorted(c.pop("parts"), key=lambda p: p[0]))[:16000]
    return sorted((c for c in by.values() if len(c["text"]) > 600), key=lambda c: __import__("hashlib").md5(c["id"].encode()).hexdigest())           # a fixed shuffle


class Bench:
    def __init__(self, client, log=print): self.client, self.usd, self.lock, self.log = client, 0.0, threading.Lock(), log

    def ask(self, model: str, system: str, text: str, tokens: int) -> dict:
        m = self.client.messages.create(model=model, max_tokens=tokens, system=system, messages=[{"role": "user", "content": text}])
        with self.lock: self.usd += ai.cost(model, m.usage)[0]
        return ai.last_json(ai._text(m)) or {}

    def run(self, c: dict) -> dict:
        row = dict(id=c["id"], ticker=c["ticker"], day=c["day"]); s = self.ask(CHEAP, SHEET, c["text"], 3000); sheet = str(s.get("sheet") or "")
        if DATED.search(sheet): s = self.ask(CHEAP, SHEET, f"This rewrite still gives away dates or amounts. Take them out and change nothing else:\n\n{sheet}", 3000); sheet = str(s.get("sheet") or sheet)
        row.update(sheet=sheet, usable=bool(s.get("enough", True)) and len(sheet.split()) >= 40 and not DATED.search(sheet))
        if row["usable"]:
            row["probe"] = self.ask(STRONG, PROBE, sheet, 2000); text = f"The stock fell {abs(c['fall']) * 100:.0f} points more than the S&P 500 in one day.\n\n{sheet}"
            for arm, lessons in ARMS.items(): row[arm] = self.ask(STRONG, RULE.format(means=trial.MEANS, odds=trial.ODDS, lessons=lessons), text, 3000)
        return row


def known(row: dict) -> bool:
    """Did the strong model name the company? Compared by ticker; the digit that marks a delisted stock is ignored."""
    p = row.get("probe") or {}; return str(p.get("ticker", "")).upper().split(".")[0].strip("$ ") == re.sub(r"\d+$", "", row["ticker"]).split(".")[0]


def main(client=None, n: int | None = None) -> None:
    key = file_key()
    if client is None and not key: sys.exit("There is no key in anthropic_key.txt.")
    b = Bench(client or Client(key)); done = {json.loads(l)["id"] for l in open(SAVE)} if SAVE.exists() else set(); todo = [c for c in cases() if c["id"] not in done][:n]; k = 0
    def one(c):
        if b.usd >= LIMIT_USD: return None
        r = b.run(c)
        with b.lock, open(SAVE, "a") as fh: fh.write(json.dumps(r) + "\n")
        return r
    with ThreadPoolExecutor(4 if n is None else 1) as pool:
        for r in pool.map(one, todo):
            k += r is not None
            if n and r: print(json.dumps({x: r.get(x) for x in ("id", "sheet", "probe", "plain", "lessons")}, indent=1))
            elif r and k % 20 == 0: print(f"  {k}/{len(todo)}, ${b.usd:.2f}", flush=True)
    print(f"{k} of {len(todo)} cases done for ${b.usd:.2f}" + (f"; stopped at the limit of ${LIMIT_USD:.0f}" if b.usd >= LIMIT_USD else ""))


def score() -> None:
    import numpy as np
    import pandas as pd
    from shocks import stat
    t = pd.read_csv("data/news_shocks_500.csv" if ALL else "data/news_truth.csv"); t["id"] = t.ticker + "-" + t.day.astype(str).str[:10]; t = t.set_index("id"); R = [json.loads(l) for l in open(SAVE)]; use = [r for r in R if r["usable"] and r["id"] in t.index and t.what.notna()[r["id"]]]
    seen = [r for r in use if known(r)]; print(f"{len(R)} cases, {len(use)} usable with a known outcome, {len(seen)} recognised by the strong model ({len(seen) / max(len(use), 1):.0%}); the tables leave those out")
    use = [r for r in use if not known(r)]; base = t.loc[[r["id"] for r in use]]; print("what they really were:", base.what.value_counts(normalize=True).round(2).to_dict())
    for arm in ARMS:
        d = pd.DataFrame([dict(id=r["id"], says=(r.get(arm) or {}).get("verdict"), sure=(r.get(arm) or {}).get("sure")) for r in use]).set_index("id").join(t[["what", "rel126", "month", "late"]]); d["sure"] = pd.to_numeric(d.sure, errors="coerce"); d["x"] = d.rel126.clip(-.5, .5)
        print(f"\n{arm}: says / was"); print(pd.crosstab(d.says, d.what).to_string())
        for says, side in (("scare", 1), ("problem", -1)):
            for lo in (.5, .65):
                q = d[(d.says == says) & (d.sure >= lo)]; y = (side * q.x).to_numpy(); m, tv = stat(y, q.month.to_numpy()); print(f"  says {says} at {lo:.0%}+: {len(q):3d} times, right {(q.what == says).mean():.0%} (base {(d.what == says).mean():.0%}), result for us over 6 months {100 * np.nanmean(y) if len(y) else np.nan:+.1f} points (t {tv:+.1f})")


if __name__ == "__main__":
    if "--score" in sys.argv: score()
    else: main(n=int(sys.argv[sys.argv.index("--try") + 1]) if "--try" in sys.argv else None)
